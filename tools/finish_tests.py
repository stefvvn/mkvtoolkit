"""Tests for the pure and bookkeeping parts of tools/finish.py.

Run with: python tools/finish_tests.py
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import pathlib
import struct
import tempfile
import unittest

import finish


def make_pe(subsystem: int, magic: int = 0x10B) -> bytes:
    pe_at = 0x80
    optional = pe_at + 24
    image = bytearray(optional + 70)
    image[0:2] = b"MZ"
    struct.pack_into("<I", image, 0x3C, pe_at)
    image[pe_at:pe_at + 4] = b"PE\0\0"
    struct.pack_into("<H", image, optional, magic)
    struct.pack_into("<H", image, optional + 68, subsystem)
    return bytes(image)


def make_ico(frames: list[tuple[int, int, int, bytes]]) -> bytes:
    header = struct.pack("<HHH", 0, 1, len(frames))
    offset = 6 + 16 * len(frames)
    directory = bytearray()
    blobs = bytearray()
    for width, height, bits, blob in frames:
        directory.extend(struct.pack(
            "<BBBBHHII", width, height, 0, 0, 1, bits, len(blob), offset
        ))
        blobs.extend(blob)
        offset += len(blob)
    return header + bytes(directory) + bytes(blobs)


def parse_node(blob: bytes, start: int = 0) -> dict:
    length, value_len, text = struct.unpack_from("<HHH", blob, start)
    end = start + length
    pos = start + 6
    key_end = pos
    while blob[key_end:key_end + 2] != b"\0\0":
        key_end += 2
    key = blob[pos:key_end].decode("utf-16-le")
    pos = (key_end + 2 + 3) & ~3
    value_bytes = value_len * 2 if text == 1 else value_len
    value = blob[pos:pos + value_bytes]
    pos = (pos + value_bytes + 3) & ~3
    children = []
    while pos < end:
        child = parse_node(blob, pos)
        children.append(child)
        pos = (pos + child["length"] + 3) & ~3
    return {
        "length": length,
        "value_len": value_len,
        "text": text,
        "key": key,
        "value": value,
        "children": children,
        "start": start,
        "next": pos,
    }


def find_child(node: dict, key: str) -> dict:
    for child in node["children"]:
        if child["key"] == key:
            return child
    raise AssertionError(f"no child named {key}")


class VersionTests(unittest.TestCase):
    def test_version_parts_pads_and_checks_numbers(self):
        self.assertEqual(finish.version_parts("0.2.2"), (0, 2, 2, 0))
        self.assertEqual(finish.version_parts("1"), (1, 0, 0, 0))
        self.assertEqual(finish.version_parts("1.2.3.4"), (1, 2, 3, 4))
        self.assertEqual(finish.version_parts("1.2.3.4.5"), (1, 2, 3, 4))
        for bad in ("", "v1.2.3", "1..2", "1.2.", ".1", "1.x", "65536.0.0", "1.2.3 4"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    finish.version_parts(bad)

    def test_version_block_structure_and_strings(self):
        block = finish.version_block("0.2.2", "MKV Toolkit", r"C:\Build\out\mkvtoolkit.exe")
        self.assertEqual(len(block) % 4, 0)
        root = parse_node(block)
        self.assertEqual(root["key"], "VS_VERSION_INFO")
        self.assertEqual(root["length"], len(block))
        fixed = struct.unpack("<13I", root["value"])
        self.assertEqual(fixed[0], 0xFEEF04BD)
        self.assertEqual(fixed[1], 0x00010000)
        self.assertEqual((fixed[2], fixed[3]), (0x00000002, 0x00020000))
        self.assertEqual((fixed[4], fixed[5]), (0x00000002, 0x00020000))
        self.assertEqual(fixed[6:10], (0x3F, 0, 0x00040004, 1))

        strings = find_child(find_child(root, "StringFileInfo"), "040904b0")
        got = {}
        for child in strings["children"]:
            raw = child["value"].decode("utf-16-le")
            self.assertTrue(raw.endswith("\0"))
            got[child["key"]] = raw[:-1]
        self.assertEqual(got, {
            "FileDescription": "MKV Toolkit",
            "FileVersion": "0.2.2",
            "ProductName": "MKV Toolkit",
            "ProductVersion": "0.2.2",
            "OriginalFilename": "mkvtoolkit.exe",
        })
        self.assertEqual(list(got), [
            "FileDescription", "FileVersion", "ProductName", "ProductVersion", "OriginalFilename",
        ])
        translation = find_child(find_child(root, "VarFileInfo"), "Translation")
        self.assertEqual(translation["value"], struct.pack("<HH", 0x0409, 0x04B0))

    def test_version_block_with_a_long_title_stays_aligned(self):
        block = finish.version_block("10.20.30.40", "A longer title", "/tmp/tool")
        self.assertEqual(len(block) % 4, 0)
        root = parse_node(block)
        self.assertEqual(root["length"], len(block))
        strings = find_child(find_child(root, "StringFileInfo"), "040904b0")
        description = find_child(strings, "FileDescription")
        self.assertEqual(description["value"].decode("utf-16-le").rstrip("\0"), "A longer title")

    def test_manifest_is_the_expected_bytes(self):
        data = finish.manifest_bytes()
        self.assertEqual(len(data), 877)
        self.assertEqual(hashlib.sha256(data).hexdigest(), "926d80c80eaaecf4327cf86ab12e3443e7850b5ce25739483b59050d1e5f4089")
        self.assertTrue(data.startswith(b'<assembly xmlns="urn:schemas-microsoft-com:asm.v1"'))
        self.assertTrue(data.endswith(b"</assembly>"))
        for marker in (
            b"PerMonitorV2",
            b"UTF-8",
            b"detached",
            b'level="asInvoker"',
            b"{8e0f7a12-bfb3-4fe8-b9a5-48fd50a15a9a}",
        ):
            self.assertIn(marker, data)


class IconTests(unittest.TestCase):
    def test_parse_icon_reads_frames_and_group_repeats_their_fields(self):
        ico = make_ico([(16, 16, 32, b"one"), (0, 0, 8, b"two-longer")])
        frames = finish.parse_icon(ico)
        self.assertEqual(len(frames), 2)
        self.assertEqual((frames[0].width, frames[0].height, frames[0].bits, frames[0].data),
                         (16, 16, 32, b"one"))
        self.assertEqual((frames[1].width, frames[1].height, frames[1].bits, frames[1].data),
                         (0, 0, 8, b"two-longer"))
        group = finish.icon_group(frames)
        self.assertEqual(group[:6], struct.pack("<HHH", 0, 1, 2))
        first = struct.unpack_from("<BBBBHHIH", group, 6)
        second = struct.unpack_from("<BBBBHHIH", group, 20)
        self.assertEqual(first, (16, 16, 0, 0, 1, 32, 3, 1))
        self.assertEqual(second, (0, 0, 0, 0, 1, 8, 10, 2))
        self.assertEqual(len(group), 6 + 2 * 14)

    def test_parse_icon_refuses_broken_files(self):
        for bad in (b"", b"\0\0\1\0", struct.pack("<HHH", 0, 1, 1),
                    struct.pack("<HHH", 0, 2, 0)):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    finish.parse_icon(bad)
        ico = make_ico([(16, 16, 32, b"one")])
        with self.assertRaises(ValueError):
            finish.parse_icon(ico[:-1])
        with self.assertRaises(ValueError):
            finish.icon_group([])


class PeTests(unittest.TestCase):
    def test_pe_subsystem_reads_both_optional_header_forms(self):
        self.assertEqual(finish.pe_subsystem(make_pe(3)), 3)
        self.assertEqual(finish.pe_subsystem(make_pe(2)), 2)
        self.assertEqual(finish.pe_subsystem(make_pe(3, 0x20B)), 3)

    def test_pe_subsystem_refuses_non_pe_images(self):
        for bad in (b"", b"MZ" + b"\0" * 60, make_pe(3)[:0x82], make_pe(3)[:0x90]):
            with self.subTest(length=len(bad)):
                with self.assertRaises(ValueError):
                    finish.pe_subsystem(bad)
        image = bytearray(make_pe(3))
        struct.pack_into("<I", image, 0x3C, 0xFFFF)
        with self.assertRaises(ValueError):
            finish.pe_subsystem(bytes(image))


class ResourceTests(unittest.TestCase):
    def test_program_resources_contain_icons_version_and_manifest(self):
        ico = make_ico([(16, 16, 32, b"a"), (32, 32, 32, b"bb")])
        items = finish.program_resources(r"C:\X\App.exe", "My App", "1.2.3", ico)
        kinds = [(item.kind, item.name, item.language) for item in items]
        self.assertEqual(kinds, [
            (finish.RT_ICON, 1, 0x0409),
            (finish.RT_ICON, 2, 0x0409),
            (finish.RT_GROUP_ICON, 1, 0x0409),
            (finish.RT_VERSION, 1, 0x0409),
            (finish.RT_MANIFEST, 1, 0x0409),
        ])
        self.assertEqual([item.data for item in items[:2]], [b"a", b"bb"])
        self.assertEqual(items[2].data, finish.icon_group(finish.parse_icon(ico)))
        self.assertEqual(items[3].data, finish.version_block("1.2.3", "My App", r"C:\X\App.exe"))
        self.assertEqual(items[4].data, finish.manifest_bytes())


class FakeApi:
    def __init__(self, begin=7, fail_update_at=None, end_ok=True):
        self.begin = begin
        self.fail_update_at = fail_update_at
        self.end_ok = end_ok
        self.calls = []

    def BeginUpdateResourceW(self, path, discard):
        self.calls.append(("begin", path, discard))
        return self.begin

    def UpdateResourceW(self, handle, kind, name, language, data, length):
        self.calls.append(("update", handle, kind, name, language, len(data), length))
        if self.fail_update_at is not None and sum(1 for c in self.calls if c[0] == "update") == self.fail_update_at:
            return False
        return True

    def EndUpdateResourceW(self, handle, discard):
        self.calls.append(("end", handle, discard))
        return self.end_ok or discard


class WriteResourcesTests(unittest.TestCase):
    RESOURCES = [
        finish.Resource(3, 1, 0x409, b"data"),
        finish.Resource(24, 1, 0x409, b"manifest"),
    ]

    def test_success_commits_once(self):
        api = FakeApi()
        finish.write_resources("app.exe", self.RESOURCES, api)
        self.assertEqual(api.calls[0], ("begin", "app.exe", False))
        self.assertEqual(api.calls[1], ("update", 7, 3, 1, 0x409, 4, 4))
        self.assertEqual(api.calls[2], ("update", 7, 24, 1, 0x409, 8, 8))
        self.assertEqual(api.calls[3], ("end", 7, False))
        self.assertEqual(len(api.calls), 4)

    def test_failed_update_is_discarded(self):
        api = FakeApi(fail_update_at=2)
        with self.assertRaises(OSError):
            finish.write_resources("app.exe", self.RESOURCES, api)
        self.assertIn(("end", 7, True), api.calls)
        self.assertNotIn(("end", 7, False), api.calls)

    def test_failed_commit_is_not_ended_twice(self):
        api = FakeApi(end_ok=False)
        with self.assertRaises(OSError):
            finish.write_resources("app.exe", self.RESOURCES, api)
        self.assertEqual([call for call in api.calls if call[0] == "end"], [("end", 7, False)])

    def test_failed_begin_raises(self):
        api = FakeApi(begin=0)
        with self.assertRaises(OSError):
            finish.write_resources("app.exe", self.RESOURCES, api)
        self.assertEqual(api.calls, [("begin", "app.exe", False)])


class CommandLineTests(unittest.TestCase):
    def test_parse_args_accepts_the_three_operands_and_rejects_bad_version(self):
        args = finish.parse_args(["program.exe", "MKV Toolkit", "0.2.2"])
        self.assertEqual((args.program, args.title, args.version), ("program.exe", "MKV Toolkit", "0.2.2"))
        for argv in (
            ["program.exe", "MKV Toolkit"],
            ["program.exe", "MKV Toolkit", "bad"],
        ):
            with self.subTest(argv=argv):
                with contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit) as caught:
                        finish.parse_args(argv)
                self.assertEqual(caught.exception.code, 2)

    def test_main_refuses_missing_files_and_non_console_programs(self):
        with tempfile.TemporaryDirectory() as folder:
            root = pathlib.Path(folder)
            with self.assertRaises(SystemExit) as caught:
                finish.main([str(root / "absent.exe"), "T", "1.0.0"])
            self.assertIn("no such file", str(caught.exception))
            text_file = root / "text.exe"
            text_file.write_bytes(b"not an executable")
            with self.assertRaises(SystemExit) as caught:
                finish.main([str(text_file), "T", "1.0.0"])
            self.assertIn("not a DOS/PE executable", str(caught.exception))
            windowed = root / "windowed.exe"
            windowed.write_bytes(make_pe(2))
            with self.assertRaises(SystemExit) as caught:
                finish.main([str(windowed), "T", "1.0.0"])
            self.assertIn("expected a console program", str(caught.exception))


if __name__ == "__main__":
    unittest.main()

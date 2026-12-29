"""Give a built console executable its icon, version information and manifest.

The Blood linker emits no Windows resources, so this rewrites the executable's
resource table after the build:

    python tools/finish.py PROGRAM.exe TITLE VERSION

Only a PE image whose subsystem is the Windows console subsystem is accepted.
The icon comes from tools/mkvtoolkit.ico; the manifest asks for PerMonitorV2,
UTF-8 and a detached console, and never for elevation.
"""
from __future__ import annotations

import argparse
import ctypes
import pathlib
import struct
from ctypes import wintypes
from dataclasses import dataclass, field

HERE = pathlib.Path(__file__).resolve().parent
ICON_PATH = HERE / "mkvtoolkit.ico"

RT_ICON = 3
RT_GROUP_ICON = 14
RT_VERSION = 16
RT_MANIFEST = 24
LANG_EN_US = 0x0409
UNICODE_CODEPAGE = 0x04B0
CONSOLE_SUBSYSTEM = 3

MANIFEST_LINES = (
    '<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">',
    '<application xmlns="urn:schemas-microsoft-com:asm.v3"><windowsSettings>',
    '<dpiAwareness xmlns="http://schemas.microsoft.com/SMI/2016/WindowsSettings">PerMonitorV2</dpiAwareness>',
    '<activeCodePage xmlns="http://schemas.microsoft.com/SMI/2019/WindowsSettings">UTF-8</activeCodePage>',
    '<consoleAllocationPolicy xmlns="http://schemas.microsoft.com/SMI/2024/WindowsSettings">detached</consoleAllocationPolicy>',
    "</windowsSettings></application>",
    '<compatibility xmlns="urn:schemas-microsoft-com:compatibility.v1"><application>',
    '<supportedOS Id="{8e0f7a12-bfb3-4fe8-b9a5-48fd50a15a9a}"/></application></compatibility>',
    '<trustInfo xmlns="urn:schemas-microsoft-com:asm.v3"><security><requestedPrivileges>',
    '<requestedExecutionLevel level="asInvoker" uiAccess="false"/></requestedPrivileges></security></trustInfo>',
    "</assembly>",
)


@dataclass(frozen=True)
class Resource:
    kind: int
    name: int
    language: int
    data: bytes


@dataclass(frozen=True)
class IconFrame:
    width: int
    height: int
    colours: int
    reserved: int
    planes: int
    bits: int
    data: bytes


@dataclass
class VersionBlock:
    key: str
    value: bytes = b""
    text: bool = False
    children: list["VersionBlock"] = field(default_factory=list)

    def pack(self) -> bytes:
        """Encode this key, value and children as a VS_VERSIONINFO-style node."""
        head = self.key.encode("utf-16-le") + b"\0\0"
        body = _align_from(head, 6) + self.value
        if self.children:
            children = b"".join(child.pack() for child in self.children)
            body = _align_from(body, 6) + children
        value_len = len(self.value) // 2 if self.text else len(self.value)
        raw = struct.pack("<HHH", 6 + len(body), value_len, int(self.text)) + body
        return raw + b"\0" * (-len(raw) % 4)


def _align_from(data: bytes, start: int) -> bytes:
    return data + b"\0" * (-(start + len(data)) % 4)


def _text_block(key: str, text: str) -> VersionBlock:
    return VersionBlock(key, (text + "\0").encode("utf-16-le"), text=True)


def version_parts(version: str) -> tuple[int, int, int, int]:
    """Turn dotted numbers into the four 16-bit fields of a version record."""
    pieces = version.split(".")
    if not pieces or any(piece == "" or not piece.isascii() or not piece.isdigit() for piece in pieces):
        raise ValueError(f"expected dotted numbers such as 0.2.2, not {version!r}")
    numbers = [int(piece) for piece in pieces]
    for number in numbers[:4]:
        if number > 0xFFFF:
            raise ValueError(f"version part {number} does not fit in 16 bits")
    return tuple((numbers + [0, 0, 0, 0])[:4])


def version_block(version: str, title: str, program_path: str) -> bytes:
    """RT_VERSION data: fixed file/product version plus the usual string table."""
    major, minor, build, revision = version_parts(version)
    high = (major << 16) | minor
    low = (build << 16) | revision
    fixed = struct.pack(
        "<13I",
        0xFEEF04BD,
        0x00010000,
        high,
        low,
        high,
        low,
        0x3F,
        0,
        0x00040004,
        1,
        0,
        0,
        0,
    )
    original_name = program_path.replace("\\", "/").rsplit("/", 1)[-1]
    pairs = (
        ("FileDescription", title),
        ("FileVersion", version),
        ("ProductName", "MKV Toolkit"),
        ("ProductVersion", version),
        ("OriginalFilename", original_name),
    )
    strings = [VersionBlock(key, (text + "\0").encode("utf-16-le"), text=True) for key, text in pairs]
    string_table = VersionBlock("StringFileInfo", text=True, children=[
        VersionBlock("040904b0", children=strings),
    ])
    translation = struct.pack("<HH", LANG_EN_US, UNICODE_CODEPAGE)
    var_table = VersionBlock("VarFileInfo", text=True, children=[
        VersionBlock("Translation", translation),
    ])
    root = VersionBlock("VS_VERSION_INFO", fixed, children=[string_table, var_table])
    return root.pack()


def manifest_bytes() -> bytes:
    return "\n".join(MANIFEST_LINES).encode("utf-8")


def parse_icon(ico: bytes) -> list[IconFrame]:
    """Read the directory of a .ico and return one frame per image entry."""
    if len(ico) < 6:
        raise ValueError("icon file is too short for an ICO header")
    reserved, kind, count = struct.unpack_from("<HHH", ico, 0)
    if reserved != 0 or kind != 1:
        raise ValueError("icon file does not start with an ICO directory")
    if count == 0:
        raise ValueError("icon file contains no images")
    table_end = 6 + count * 16
    if len(ico) < table_end:
        raise ValueError("icon directory is cut short")
    frames = []
    for index in range(count):
        at = 6 + index * 16
        width, height, colours, res, planes, bits, size, offset = struct.unpack_from("<BBBBHHII", ico, at)
        if offset + size > len(ico):
            raise ValueError(f"icon image {index + 1} lies past the end of the file")
        frames.append(IconFrame(width, height, colours, res, planes, bits, ico[offset:offset + size]))
    return frames


def icon_group(frames: list[IconFrame]) -> bytes:
    """RT_GROUP_ICON data pointing at the RT_ICON entries numbered from 1."""
    if not frames or len(frames) > 0xFFFF:
        raise ValueError("an icon group needs between 1 and 65535 images")
    out = bytearray(struct.pack("<HHH", 0, 1, len(frames)))
    for number, frame in enumerate(frames, start=1):
        out.extend(struct.pack(
            "<BBBBHHIH",
            frame.width,
            frame.height,
            frame.colours,
            frame.reserved,
            frame.planes,
            frame.bits,
            len(frame.data),
            number,
        ))
    return bytes(out)


def pe_subsystem(image: bytes) -> int:
    """Return IMAGE_OPTIONAL_HEADER.Subsystem from a PE image in memory."""
    if len(image) < 0x40 or image[:2] != b"MZ":
        raise ValueError("not a DOS/PE executable (missing MZ header)")
    pe_at = struct.unpack_from("<I", image, 0x3C)[0]
    if pe_at + 24 > len(image) or image[pe_at:pe_at + 4] != b"PE\0\0":
        raise ValueError("not a PE executable (missing PE signature)")
    optional = pe_at + 24
    magic = struct.unpack_from("<H", image, optional)[0]
    if magic not in (0x10B, 0x20B):
        raise ValueError(f"unknown PE optional header magic {magic:#x}")
    if optional + 70 > len(image):
        raise ValueError("PE optional header is cut short")
    return struct.unpack_from("<H", image, optional + 68)[0]


def program_resources(program_path: str, title: str, version: str, ico: bytes) -> list[Resource]:
    """All resources that finish.py puts into a console executable."""
    frames = parse_icon(ico)
    items = [
        Resource(RT_ICON, number, LANG_EN_US, frame.data)
        for number, frame in enumerate(frames, start=1)
    ]
    items.append(Resource(RT_GROUP_ICON, 1, LANG_EN_US, icon_group(frames)))
    items.append(Resource(RT_VERSION, 1, LANG_EN_US, version_block(version, title, program_path)))
    items.append(Resource(RT_MANIFEST, 1, LANG_EN_US, manifest_bytes()))
    return items


def _kernel32():
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    api.BeginUpdateResourceW.restype = wintypes.HANDLE
    api.BeginUpdateResourceW.argtypes = [wintypes.LPCWSTR, wintypes.BOOL]
    api.UpdateResourceW.argtypes = [
        wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, wintypes.WORD, ctypes.c_char_p, wintypes.DWORD,
    ]
    api.EndUpdateResourceW.argtypes = [wintypes.HANDLE, wintypes.BOOL]
    return api


def write_resources(path: str, resources: list[Resource], api=None) -> None:
    """Write all resources in one update; discard the update if any step fails."""
    if api is None:
        api = _kernel32()
    handle = api.BeginUpdateResourceW(str(path), False)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    committed = False
    try:
        for resource in resources:
            ok = api.UpdateResourceW(
                handle,
                resource.kind,
                resource.name,
                resource.language,
                resource.data,
                len(resource.data),
            )
            if not ok:
                raise ctypes.WinError(ctypes.get_last_error())
        if not api.EndUpdateResourceW(handle, False):
            raise ctypes.WinError(ctypes.get_last_error())
        committed = True
    finally:
        if not committed:
            try:
                api.EndUpdateResourceW(handle, True)
            except Exception:
                pass


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="finish.py",
        description="Add icon, version information and manifest to a built console program.",
    )
    parser.add_argument("program", help="path to the console executable to update")
    parser.add_argument("title", help="file description shown in the executable's properties")
    parser.add_argument("version", help="dotted numeric version, for example 0.2.2")
    args = parser.parse_args(argv)
    try:
        version_parts(args.version)
    except ValueError as error:
        parser.error(f"invalid version: {error}")
    return args


def main(argv=None) -> int:
    args = parse_args(argv)
    program = pathlib.Path(args.program)
    if not program.is_file():
        raise SystemExit(f"{args.program}: no such file")
    icon = ICON_PATH
    if not icon.is_file():
        raise SystemExit(f"missing icon {icon}; run tools/icon.py first")
    try:
        image = program.read_bytes()
    except OSError as error:
        raise SystemExit(f"{args.program}: cannot read: {error}") from error
    try:
        subsystem = pe_subsystem(image)
    except ValueError as error:
        raise SystemExit(f"{args.program}: {error}") from error
    if subsystem != CONSOLE_SUBSYSTEM:
        raise SystemExit(
            f"{args.program}: expected a console program (subsystem {CONSOLE_SUBSYSTEM}), found {subsystem}"
        )
    try:
        ico = icon.read_bytes()
        resources = program_resources(str(program), args.title, args.version, ico)
    except (OSError, ValueError) as error:
        raise SystemExit(f"{icon}: cannot use icon: {error}") from error
    try:
        write_resources(str(program), resources)
    except OSError as error:
        raise SystemExit(f"{args.program}: could not write resources: {error}") from error
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

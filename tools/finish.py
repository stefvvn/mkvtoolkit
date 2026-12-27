"""Finishes the built program: icon, version and manifest.  It stays a console program.

Blood's linker cannot add resources, so this edits the .exe after the build.
    python tools/finish.py PROGRAM.exe "MKV Toolkit" VERSION

The manifest keeps the console allocation detached (fact 6), declares PerMonitorV2 and UTF-8,
and asks for no elevation.  The icon is the app's own, made by tools/icon.py.
"""
import ctypes
import pathlib
import struct
import sys
from ctypes import wintypes as w

if len(sys.argv) != 4:
    sys.stderr.write("usage: finish.py PROGRAM.exe TITLE VERSION\n")
    raise SystemExit(2)

path, title, version = sys.argv[1:4]
icon_path = pathlib.Path(__file__).resolve().parent / "mkvtoolkit.ico"
if not icon_path.exists():
    raise SystemExit(f"missing {icon_path}; run tools/icon.py first")

with open(path, "r+b") as f:
    data = f.read()
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    # IMAGE_OPTIONAL_HEADER.Subsystem: 3 has a console, and the toolkit is started from a terminal too.
    subsystem = struct.unpack_from("<H", data, pe + 24 + 68)[0]
    if subsystem != 3:
        raise SystemExit(f"{path}: expected a console program (subsystem 3), found {subsystem}")

k = ctypes.WinDLL("kernel32", use_last_error=True)
k.BeginUpdateResourceW.restype = w.HANDLE
k.BeginUpdateResourceW.argtypes = [w.LPCWSTR, w.BOOL]
k.UpdateResourceW.argtypes = [w.HANDLE, ctypes.c_void_p, ctypes.c_void_p, w.WORD, ctypes.c_char_p, w.DWORD]
k.EndUpdateResourceW.argtypes = [w.HANDLE, w.BOOL]


def check(ok):
    if not ok:
        raise ctypes.WinError(ctypes.get_last_error())
    return ok


h = check(k.BeginUpdateResourceW(path, False))


def put(kind, name, blob):
    check(k.UpdateResourceW(h, kind, name, 0x409, blob, len(blob)))


ico = icon_path.read_bytes()
n = struct.unpack_from("<H", ico, 4)[0]
group = struct.pack("<HHH", 0, 1, n)
for i in range(n):
    entry = ico[6 + i * 16:6 + i * 16 + 16]
    size, at = struct.unpack_from("<II", entry, 8)
    put(3, i + 1, ico[at:at + size])
    group += entry[:12] + struct.pack("<H", i + 1)
put(14, 1, group)


def node(key, value=b"", children=b"", text=False):
    head = key.encode("utf-16-le") + b"\0\0"
    pad = lambda b, at: b + b"\0" * (-(at + len(b)) % 4)
    body = pad(head, 6) + value
    if children:
        body = pad(body, 6) + children
    out = struct.pack("<HHH", 6 + len(body), len(value) // 2 if text else len(value), int(text)) + body
    return out + b"\0" * (-len(out) % 4)


parts = ([int(p) for p in version.split(".")] + [0, 0, 0, 0])[:4]
hi, lo = parts[0] << 16 | parts[1], parts[2] << 16 | parts[3]
fixed = struct.pack("<13I", 0xFEEF04BD, 0x10000, hi, lo, hi, lo, 0x3F, 0, 0x40004, 1, 0, 0, 0)
strings = b"".join(node(a, b.encode("utf-16-le") + b"\0\0", text=True) for a, b in {
    "FileDescription": title, "FileVersion": version, "ProductName": "MKV Toolkit", "ProductVersion": version,
    "OriginalFilename": path.replace("\\", "/").split("/")[-1]}.items())
put(16, 1, node("VS_VERSION_INFO", fixed,
    node("StringFileInfo", children=node("040904b0", children=strings), text=True)
    + node("VarFileInfo", children=node("Translation", struct.pack("<HH", 0x409, 0x4B0)), text=True)))

put(24, 1, b"""<assembly xmlns="urn:schemas-microsoft-com:asm.v1" manifestVersion="1.0">
<application xmlns="urn:schemas-microsoft-com:asm.v3"><windowsSettings>
<dpiAwareness xmlns="http://schemas.microsoft.com/SMI/2016/WindowsSettings">PerMonitorV2</dpiAwareness>
<activeCodePage xmlns="http://schemas.microsoft.com/SMI/2019/WindowsSettings">UTF-8</activeCodePage>
<consoleAllocationPolicy xmlns="http://schemas.microsoft.com/SMI/2024/WindowsSettings">detached</consoleAllocationPolicy>
</windowsSettings></application>
<compatibility xmlns="urn:schemas-microsoft-com:compatibility.v1"><application>
<supportedOS Id="{8e0f7a12-bfb3-4fe8-b9a5-48fd50a15a9a}"/></application></compatibility>
<trustInfo xmlns="urn:schemas-microsoft-com:asm.v3"><security><requestedPrivileges>
<requestedExecutionLevel level="asInvoker" uiAccess="false"/></requestedPrivileges></security></trustInfo>
</assembly>""")
check(k.EndUpdateResourceW(h, False))

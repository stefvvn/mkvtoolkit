"""Build the headless gallery, the real window pictures, and write their PNGs at 1x and 2x.

Run:  python tools/shots.py [--out DIR]
The pictures go to a temporary folder unless DIR says otherwise; the repository is left alone.
"""
import argparse
import pathlib
import shutil
import struct
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
PARTS = ["main", "question", "tip", "controls", "menu", "menu-long", "states"]
WINDOWS = ["redesign-empty", "redesign-settings", "redesign-settings-update"]
SIZES = ["700x650", "820x780", "1600x900"]
FILMS = [
    "film-main", "film-fast", "film-exact", "film-burn", "film-many", "film-nolength",
    "film-nopicture", "film-onlypicture", "film-unreadable", "film-running", "film-failed", "film-table",
]
SHOTS = [f"{base}-{scale}.png" for base in PARTS for scale in ("1x", "2x")]
for _name in WINDOWS:
    for _size in SIZES:
        SHOTS.append(f"{_name}-{_size}.png")
for _page in ("mockup", "one", "many", "stages", "japanese", "byhand", "unreadable"):
    for _size in SIZES:
        SHOTS.append(f"workbench-{_page}-{_size}.png")
SHOTS.append("workbench-mockup-2560x1300.png")
for _name in FILMS:
    for _size in SIZES:
        SHOTS.append(f"{_name}-{_size}.png")
for _base in ("shelf-films", "shelf-converting", "shelf-empty", "shelf-one", "shelf-scrolled",
              "shelf-stages", "shelf-japanese", "shelf-no-pictures"):
    for _size in SIZES:
        SHOTS.append(f"{_base}-{_size}.png")
SHOTS.append("shelf-films-2560x1300.png")


def png_size(path: pathlib.Path):
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        raise RuntimeError(f"{path} is not a PNG")
    return struct.unpack(">II", data[16:24])


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the gallery and the real window and take headless PNGs.")
    parser.add_argument("--out", help="folder for the PNGs (default: a new temporary folder)")
    args = parser.parse_args()
    out = pathlib.Path(args.out) if args.out else pathlib.Path(tempfile.mkdtemp(prefix="mkvtoolkit-shots-"))
    out.mkdir(parents=True, exist_ok=True)
    build_dir = pathlib.Path(tempfile.mkdtemp(prefix="mkvtoolkit-gallery-"))
    exe = build_dir / ("gallery.exe" if sys.platform == "win32" else "gallery")
    blood = shutil.which("blood") or "blood"
    try:
        built = subprocess.run(
            [blood, "build", "gallery.main", "-o", str(exe)],
            cwd=ROOT, capture_output=True, text=True,
        )
        if built.returncode != 0:
            sys.stderr.write(built.stdout + built.stderr)
            return built.returncode
        ran = subprocess.run([str(exe), str(out)], cwd=ROOT, capture_output=True, text=True)
        if ran.stdout:
            sys.stdout.write(ran.stdout)
        if ran.stderr:
            sys.stderr.write(ran.stderr)
        if ran.returncode != 0:
            return ran.returncode
        missing = [name for name in SHOTS if not (out / name).exists()]
        if missing:
            sys.stderr.write("missing pictures: " + ", ".join(missing) + "\n")
            return 1
        sizes = {}
        for name in SHOTS:
            path = out / name
            sizes[name] = png_size(path)
            print(f"{path.resolve()}  {sizes[name][0]}x{sizes[name][1]}")
        # Every window picture has the dimensions its name says.
        for base in WINDOWS + FILMS:
            for size in SIZES:
                want = tuple(int(part) for part in size.split("x"))
                got = sizes[f"{base}-{size}.png"]
                if got != want:
                    sys.stderr.write(f"{base}-{size}: got {got[0]}x{got[1]}, expected {want[0]}x{want[1]}\n")
                    return 1
        # Every 2x picture has twice the pixels of its 1x companion.
        for base in PARTS:
            w1, h1 = sizes[f"{base}-1x.png"]
            w2, h2 = sizes[f"{base}-2x.png"]
            if (w2, h2) != (w1 * 2, h1 * 2):
                sys.stderr.write(f"{base}: 2x is {w2}x{h2}, expected {w1 * 2}x{h1 * 2}\n")
                return 1
        print(f"{len(SHOTS)} pictures in {out.resolve()}")
        return 0
    finally:
        shutil.rmtree(build_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())

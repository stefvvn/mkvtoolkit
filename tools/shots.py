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
PART_SIZES = {
    "main": (1026, 1040),
    "question": (760, 560),
    "tip": (700, 360),
    "controls": (1024, 1080),
    "menu": (1024, 1080),
    "menu-long": (720, 650),
    "states": (982, 620),
}
WINDOWS = ["redesign-empty", "redesign-settings", "redesign-settings-update"]
# Drawn by one program each, at the same time.
GROUPS = ["controls", "workbench", "film", "shelf", "chrome"]
SIZES = ["700x650", "820x780", "1600x900"]
FILMS = [
    "film-main", "film-open", "film-fast", "film-exact", "film-burn", "film-encode", "film-byhand",
    "film-many", "film-nolength", "film-nopicture", "film-onlypicture", "film-unreadable",
    "film-running", "film-failed", "film-table",
]
SHOTS = [f"{base}-{scale}.png" for base in PARTS for scale in ("1x", "2x")]
for _name in WINDOWS:
    for _size in SIZES:
        SHOTS.append(f"{_name}-{_size}.png")
for _page in ("mockup", "one", "many", "stages", "japanese", "byhand", "unreadable",
              "folded", "unfolded", "search", "search-none", "converted"):
    for _size in SIZES:
        SHOTS.append(f"workbench-{_page}-{_size}.png")
SHOTS.append("workbench-mockup-2560x1300.png")
for _name in FILMS:
    for _size in SIZES:
        SHOTS.append(f"{_name}-{_size}.png")
for _base in ("shelf-films", "shelf-converting", "shelf-empty", "shelf-one", "shelf-scrolled",
              "shelf-stages", "shelf-japanese", "shelf-no-pictures",
              "shelf-folded", "shelf-unfolded", "shelf-search", "shelf-search-none",
              "shelf-converted"):
    for _size in SIZES:
        SHOTS.append(f"{_base}-{_size}.png")
SHOTS.append("shelf-films-2560x1300.png")
CHROME = [
    "chrome-menu-sound-820x780.png",
    "chrome-menu-subtitle-820x780.png",
    "chrome-menu-film-820x780.png",
    "chrome-menu-film-done-820x780.png",
    "chrome-menu-where-820x780.png",
    "chrome-menu-more-820x780.png",
    "chrome-go-films-820x780.png",
    "chrome-go-films-1600x900.png",
    "chrome-go-one-820x780.png",
    "chrome-go-files-820x780.png",
    "chrome-go-reading-820x780.png",
    "chrome-go-nothing-820x780.png",
    "chrome-go-run-820x780.png",
    "chrome-go-cancelling-820x780.png",
    "chrome-go-show-820x780.png",
    "chrome-settings-shelf-700x650.png",
    "chrome-settings-shelf-tv-700x650.png",
    "chrome-settings-shelf-tracks-700x650.png",
    "chrome-settings-shelf-unknown-700x650.png",
    "chrome-settings-shelf-bottom-700x650.png",
    "chrome-settings-workbench-820x780.png",
    "chrome-settings-workbench-tv-820x780.png",
    "chrome-settings-workbench-tracks-820x780.png",
    "chrome-settings-workbench-unknown-820x780.png",
    "chrome-settings-workbench-bottom-820x780.png",
    "chrome-commands-820x780.png",
    "chrome-log-820x780.png",
    "chrome-update-700x650.png",
    "chrome-long-700x650.png",
    "chrome-closing-820x780.png",
    "chrome-replace-originals-820x780.png",
]
SHOTS = SHOTS + CHROME


def png_size(path: pathlib.Path):
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR":
        raise RuntimeError(f"{path} is not a PNG")
    return struct.unpack(">II", data[16:24])


def expected_size(name: str):
    stem = name[:-4]
    for base, (w, h) in PART_SIZES.items():
        if stem == f"{base}-1x":
            return w, h
        if stem == f"{base}-2x":
            return w * 2, h * 2
    dim = stem.rsplit("-", 1)[-1]
    parts = dim.split("x")
    if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
        return int(parts[0]), int(parts[1])
    raise RuntimeError(f"no expected size for {name}")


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
        runs = [
            subprocess.Popen([str(exe), str(out), group], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            for group in GROUPS
        ]
        failed = 0
        for group, run in zip(GROUPS, runs):
            said, _ = run.communicate()
            if said:
                sys.stdout.write(said)
            if run.returncode != 0:
                sys.stderr.write(f"{group}: exit code {run.returncode}\n")
                failed = run.returncode
        if failed:
            return failed
        for scratch in out.glob("_scratch_*"):
            shutil.rmtree(scratch, ignore_errors=True)
        missing = [name for name in SHOTS if not (out / name).exists()]
        if missing:
            sys.stderr.write("missing pictures: " + ", ".join(missing) + "\n")
            return 1
        sizes = {}
        for name in SHOTS:
            path = out / name
            sizes[name] = png_size(path)
            print(f"{path.resolve()}  {sizes[name][0]}x{sizes[name][1]}")
        # Every expected picture has the dimensions its name or base says, wide pictures included.
        for name in SHOTS:
            want = expected_size(name)
            got = sizes[name]
            if got != want:
                sys.stderr.write(f"{name}: got {got[0]}x{got[1]}, expected {want[0]}x{want[1]}\n")
                return 1
        print(f"{len(SHOTS)} pictures in {out.resolve()}")
        return 0
    finally:
        shutil.rmtree(build_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())

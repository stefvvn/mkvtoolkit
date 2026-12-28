"""Draws the MKV Toolkit icon into tools/mkvtoolkit.ico using only the standard library.

    python tools/icon.py [--preview DIR]

A play mark cut like a gem, in the app's blue, on the dark glass and with the gold rim of its buttons;
the colours are those of app/skin.blood.  At 24 pixels and below the inner cut and the glow are left out
and the rim lies on whole pixels, so that it stays sharp.  --preview also writes PNGs at 16, 32, 48 and
256 pixels, and a sheet with all of them enlarged.
"""
import argparse
import math
import pathlib
import struct
import zlib

ROOT = pathlib.Path(__file__).resolve().parent
OUT = ROOT / "mkvtoolkit.ico"
BLOOD_OUT = ROOT.parent / "app" / "icon_data.blood"
SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256]


def rgb(value):
    return ((value >> 16) / 255, (value >> 8 & 255) / 255, (value & 255) / 255)


WHITE = (1.0, 1.0, 1.0)
GLASS_TOP, GLASS_LOW = rgb(0x1b2950), rgb(0x060912)
ACCENT, GLOW = rgb(0x4c7dff), rgb(0x2f5fe0)
GOLD_LIT, GOLD, GOLD_DARK = rgb(0xffe9b8), rgb(0xe0b768), rgb(0x6e5228)
# The three faces round the gem's table, each from one end to the other, and the table itself.
UPPER = (rgb(0xcfe0ff), rgb(0x7fa8ff))
LEFT = (rgb(0x6f9bff), rgb(0x3f6ff2))
LOWER = (rgb(0x2a55cf), rgb(0x173a9c))
TABLE = (rgb(0x86adff), rgb(0x2f60e6))


def clamp(v):
    return 0.0 if v < 0.0 else 1.0 if v > 1.0 else v


def mix(a, b, t):
    return tuple(p + (q - p) * t for p, q in zip(a, b))


def ease(a, b, x):
    t = clamp((x - a) / (b - a))
    return t * t * (3.0 - 2.0 * t)


def lighten(colour, light, amount):
    return tuple(clamp(c + l * amount) for c, l in zip(colour, light))


def round_box(x, y, margin, radius):
    """How far a point is outside a rounded square; negative inside."""
    half = 0.5 - margin - radius
    qx, qy = abs(x - 0.5) - half, abs(y - 0.5) - half
    return math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - radius


def triangle(x, y, corners):
    """How far a point is outside a triangle; negative inside."""
    nearest, inside = 9.0, True
    for i in range(3):
        (ax, ay), (bx, by) = corners[i - 1], corners[i]
        ex, ey, wx, wy = bx - ax, by - ay, x - ax, y - ay
        t = clamp((wx * ex + wy * ey) / (ex * ex + ey * ey))
        nearest = min(nearest, math.hypot(wx - ex * t, wy - ey * t))
        inside = inside and ex * wy - ey * wx >= 0.0
    return -nearest if inside else nearest


def cover(distance, pixel):
    return clamp(0.5 - distance / pixel)


def gem(colour, x, y, pixel, small):
    # Upper left, tip, lower left: clockwise, as `triangle` needs them.
    corners = ((0.32, 0.23), (0.83, 0.51), (0.32, 0.79)) if small else ((0.335, 0.25), (0.81, 0.51), (0.335, 0.77))
    distance = triangle(x, y, corners) - 0.035
    shown = cover(distance, pixel)
    if not small:
        colour = lighten(colour, ACCENT, 0.5 * math.exp(-max(distance, 0.0) / 0.05) * (1.0 - shown))
    if shown <= 0.0:
        return colour
    cx = sum(c[0] for c in corners) / 3.0
    cy = sum(c[1] for c in corners) / 3.0

    # A face reaches from the middle to one side, so its borders run into the corners.
    def left_of(corner):
        return (corner[0] - cx) * (y - cy) - (corner[1] - cy) * (x - cx) >= 0.0
    past_upper, past_tip, past_lower = (left_of(c) for c in corners)
    upper = past_upper and not past_tip
    if upper:
        face = mix(*UPPER, ease(0.3, 0.8, x))
    elif past_tip and not past_lower:
        face = mix(*LOWER, ease(0.3, 0.8, x))
    else:
        face = mix(*LEFT, ease(0.25, 0.8, y))
    if not small:
        inner = tuple((cx + (px - cx) * 0.48, cy + (py - cy) * 0.48) for px, py in corners)
        table = triangle(x, y, inner)
        face = mix(face, mix(*TABLE, ease(cy - 0.14, cy + 0.15, y)), cover(table, pixel))
        face = lighten(face, WHITE, 0.3 * clamp(1.0 - abs(table) / max(pixel, 0.006)))
    edge = clamp(1.0 - abs(distance + pixel * 0.8) / (pixel * 1.1))
    face = lighten(face, WHITE, edge * (0.35 if upper else 0.1))
    return mix(colour, face, shown)


def sample(x, y, size):
    """The colour at a point of the unit square, and how much of the tile is there."""
    pixel = 1.0 / size
    small = size <= 24
    margin = 0.0 if small else 0.03
    distance = round_box(x, y, margin, 0.22)
    shown = cover(distance, pixel)
    if shown <= 0.0:
        return (0.0, 0.0, 0.0), 0.0
    colour = mix(GLASS_TOP, GLASS_LOW, ease(0.0, 0.95, y))
    colour = lighten(colour, GLOW, 0.34 * math.exp(-((x - 0.5) ** 2 + (y - 0.52) ** 2) / 0.055))
    colour = lighten(colour, WHITE, 0.06 * (1.0 - ease(0.03, 0.4, y)))
    # The rim is lit from the upper left.
    width = max(0.022, pixel)
    lit = clamp(1.0 - (y * 0.75 + x * 0.35))
    gold = mix(GOLD, GOLD_LIT, ease(0.45, 1.0, lit)) if lit > 0.45 else mix(GOLD_DARK, GOLD, ease(0.0, 0.45, lit))
    colour = mix(colour, gold, cover(abs(distance + width / 2.0) - width / 2.0, pixel) * (0.85 if small else 0.9))
    return gem(colour, x, y, pixel, small), shown


def render(size):
    """RGBA bytes for one size, from several points of each pixel."""
    points = 4 if size <= 64 else 2
    pixels = bytearray()
    for py in range(size):
        for px in range(size):
            red = green = blue = alpha = 0.0
            for j in range(points):
                for i in range(points):
                    (r, g, b), shown = sample((px + (i + 0.5) / points) / size, (py + (j + 0.5) / points) / size, size)
                    red, green, blue, alpha = red + r * shown, green + g * shown, blue + b * shown, alpha + shown
            if alpha <= 0.0:
                pixels.extend((0, 0, 0, 0))
            else:
                pixels.extend(round(clamp(c / alpha) * 255) for c in (red, green, blue))
                pixels.append(round(alpha / points / points * 255))
    return bytes(pixels)


def png_bytes(size, rgba):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)

    raw = bytearray()
    stride = size * 4
    for y in range(size):
        raw.append(0)
        raw.extend(rgba[y * stride:(y + 1) * stride])
    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))


def write_ico(images, path):
    """ICO with one PNG-compressed entry per size."""
    count = len(images)
    header = struct.pack("<HHH", 0, 1, count)
    offset = 6 + 16 * count
    entries = bytearray()
    blobs = bytearray()
    for size, blob in images:
        width = 0 if size >= 256 else size
        height = 0 if size >= 256 else size
        entries.extend(struct.pack("<BBBBHHII", width, height, 0, 0, 1, 32, len(blob), offset))
        blobs.extend(blob)
        offset += len(blob)
    path.write_bytes(header + bytes(entries) + bytes(blobs))


def escaped_bytes(data):
    out = []
    for b in data:
        if b == 0x5c:
            out.append("\\\\")
        elif b == 0x22:
            out.append('\\"')
        elif 0x20 <= b <= 0x7e:
            out.append(chr(b))
        else:
            out.append(f"\\x{b:02x}")
    return "".join(out)


def write_blood(rendered, path):
    """Writes the header icon PNGs as constants the window uploads at the start."""
    lines = ["// Generated by tools/icon.py. Do not edit.", "namespace app", ""]
    for size in (24, 40, 48):
        blob = png_bytes(size, rendered[size])
        lines.append(f'pub const ICON_{size}: [u8; {len(blob)}] = b"{escaped_bytes(blob)}"')
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))


def zoom(rgba, size, scale):
    out = bytearray()
    for y in range(size):
        row = bytearray()
        for x in range(size):
            at = (y * size + x) * 4
            row.extend(rgba[at:at + 4] * scale)
        for _ in range(scale):
            out.extend(row)
    return bytes(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview", help="also write PNG previews to this folder")
    parser.add_argument(
        "--blood", nargs="?", const=str(BLOOD_OUT), default=str(BLOOD_OUT), metavar="PATH",
        help="also write the header icon constants (default app/icon_data.blood)")
    args = parser.parse_args()

    rendered = {}
    images = []
    for size in SIZES:
        rgba = render(size)
        rendered[size] = rgba
        images.append((size, png_bytes(size, rgba)))
    write_ico(images, OUT)
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes, {len(images)} sizes)")
    if args.blood:
        blood = pathlib.Path(args.blood)
        write_blood(rendered, blood)
        print(f"wrote {blood}")

    if args.preview:
        out = pathlib.Path(args.preview)
        out.mkdir(parents=True, exist_ok=True)
        for size in (16, 32, 48, 256):
            path = out / f"mkvtoolkit-{size}.png"
            path.write_bytes(png_bytes(size, rendered[size]))
            print(f"wrote {path}")
        # A nearest-neighbour contact sheet: 16 at 8x, 32 at 4x, 48 at 4x, 256 at 1x.
        cells = [(16, 8), (32, 4), (48, 4), (256, 1)]
        height = 256
        width = sum(size * scale for size, scale in cells) + 10 * (len(cells) + 1)
        sheet = bytearray(width * height * 4)
        for i in range(len(sheet)):
            sheet[i] = 0
        xoff = 10
        for size, scale in cells:
            tile = zoom(rendered[size], size, scale)
            side = size * scale
            yoff = (height - side) // 2
            for yy in range(side):
                src = yy * side * 4
                dst = ((yoff + yy) * width + xoff) * 4
                sheet[dst:dst + side * 4] = tile[src:src + side * 4]
            xoff += side + 10
        # On a mid grey, so that both the dark tile and its rim can be judged.
        for i in range(0, len(sheet), 4):
            shown = sheet[i + 3] / 255
            sheet[i:i + 4] = bytes((*(round(c * shown + 0x40 * (1.0 - shown)) for c in sheet[i:i + 3]), 0xff))
        sheet_path = out / "mkvtoolkit-sheet.png"
        # png_bytes takes a square size; write the wide sheet directly.
        raw = bytearray()
        stride = width * 4
        for y in range(height):
            raw.append(0)
            raw.extend(sheet[y * stride:(y + 1) * stride])

        def chunk(kind, data):
            return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)
        header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
        sheet_path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
                               + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))
        print(f"wrote {sheet_path}")


if __name__ == "__main__":
    main()

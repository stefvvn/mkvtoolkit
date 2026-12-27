"""Draws the MKV Toolkit icon into tools/mkvtoolkit.ico using only the standard library.

    python tools/icon.py [--preview DIR]

The tile is the app's blue gradient (#4c7dff to #163894) with a white play mark, in the palette
of app/skin.blood.  It stays readable at 16 pixels.  --preview also writes the PNGs at 16, 32,
48 and 256 pixels, plus a zoomed contact sheet for looking at them.
"""
import argparse
import pathlib
import struct
import zlib

ROOT = pathlib.Path(__file__).resolve().parent
OUT = ROOT / "mkvtoolkit.ico"

TEXT = (0xee, 0xf3, 0xfc)
ACCENT = (0x4c, 0x7d, 0xff)
ACCENT_DEEP = (0x16, 0x38, 0x94)
SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256]


def clamp(v):
    return 0.0 if v < 0.0 else 1.0 if v > 1.0 else v


def mix(a, b, t):
    return a + (b - a) * t


def inside_round_rect(x, y, left, top, right, bottom, radius):
    cx = min(max(x, left + radius), right - radius)
    cy = min(max(y, top + radius), bottom - radius)
    if left + radius <= x <= right - radius or top + radius <= y <= bottom - radius:
        # Within the straight spans, the box test is enough except at the corners.
        if left <= x <= right and top <= y <= bottom:
            if (left + radius <= x <= right - radius) or (top + radius <= y <= bottom - radius):
                return True
    dx = x - cx
    dy = y - cy
    return dx * dx + dy * dy <= radius * radius


def inside_triangle(x, y, ax, ay, bx, by, cx, cy):
    d1 = (x - bx) * (ay - by) - (ax - bx) * (y - by)
    d2 = (x - cx) * (by - cy) - (bx - cx) * (y - cy)
    d3 = (x - ax) * (cy - ay) - (cx - ax) * (y - ay)
    has_neg = d1 < 0 or d2 < 0 or d3 < 0
    has_pos = d1 > 0 or d2 > 0 or d3 > 0
    return not (has_neg and has_pos)


def near_line(x, y, ax, ay, bx, by):
    """How far a point is from the line between two others."""
    t = clamp(((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2))
    return ((x - mix(ax, bx, t)) ** 2 + (y - mix(ay, by, t)) ** 2) ** 0.5


def sample(x, y):
    """RGBA in 0..255 at a point in the unit square, or None outside the tile."""
    margin = 0.035
    if not inside_round_rect(x, y, margin, margin, 1.0 - margin, 1.0 - margin, 0.215):
        return None
    # The blue tile gets a little deeper toward the bottom, as the filled buttons do.
    t = clamp((y - margin) / (1.0 - 2.0 * margin))
    t = t * t * (3.0 - 2.0 * t)
    r = mix(ACCENT[0], ACCENT_DEEP[0], t)
    g = mix(ACCENT[1], ACCENT_DEEP[1], t)
    b = mix(ACCENT[2], ACCENT_DEEP[2], t)
    # A soft highlight along the top edge.
    if y < 0.5:
        shine = (1.0 - y / 0.5) * 0.05
        r = mix(r, 255.0, shine)
        g = mix(g, 255.0, shine)
        b = mix(b, 255.0, shine)
    # White play mark: a triangle, and everything as near to it as its corners are round.
    corners = ((0.40, 0.315), (0.40, 0.685), (0.70, 0.5))
    play = inside_triangle(x, y, *corners[0], *corners[1], *corners[2]) or any(
        near_line(x, y, *corners[i], *corners[i - 1]) <= 0.035 for i in range(3))
    if play:
        r, g, b = TEXT
    return (r, g, b, 255.0)


def render(size):
    """RGBA bytes for one size, supersampled 4x4 per pixel."""
    if size <= 24:
        ss = 8
    elif size <= 64:
        ss = 6
    else:
        ss = 4
    pixels = bytearray()
    inv = 1.0 / (size * ss)
    for py in range(size):
        for px in range(size):
            ar = ag = ab = aa = 0.0
            for sy in range(ss):
                y = (py * ss + sy + 0.5) * inv
                for sx in range(ss):
                    x = (px * ss + sx + 0.5) * inv
                    c = sample(x, y)
                    if c is not None:
                        ar += c[0]
                        ag += c[1]
                        ab += c[2]
                        aa += 255.0
            n = float(ss * ss)
            if aa <= 0.0:
                pixels.extend((0, 0, 0, 0))
            else:
                # Un-premultiply the colour over the covered samples.
                cover = aa / 255.0
                pixels.extend((
                    int(round(clamp(ar / cover / 255.0) * 255.0)),
                    int(round(clamp(ag / cover / 255.0) * 255.0)),
                    int(round(clamp(ab / cover / 255.0) * 255.0)),
                    int(round(clamp(aa / n) * 255.0)),
                ))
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
    args = parser.parse_args()

    rendered = {}
    images = []
    for size in SIZES:
        rgba = render(size)
        rendered[size] = rgba
        images.append((size, png_bytes(size, rgba)))
    write_ico(images, OUT)
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes, {len(images)} sizes)")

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
        # Fill the sheet with the dark page colour so transparent corners show.
        for i in range(0, len(sheet), 4):
            if sheet[i + 3] == 0:
                sheet[i:i + 4] = bytes((0x06, 0x09, 0x12, 0xff))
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

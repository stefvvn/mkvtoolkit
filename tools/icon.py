"""Draw the MKV Toolkit application icon and write tools/mkvtoolkit.ico.

    python tools/icon.py [--preview DIR] [--blood [PATH]]

The mark is a blue gem-shaped play triangle with a dark glass tile and a gold
rim, matching the palette in app/skin.blood.  Small sizes skip the inner cut
and glow and keep the rim on whole pixels so it stays crisp.  --preview also
writes PNGs at 16, 32, 48 and 256 pixels plus an enlarged contact sheet.
"""
from __future__ import annotations

import argparse
import math
import pathlib
import struct
import zlib

HERE = pathlib.Path(__file__).resolve().parent
ICO_PATH = HERE / "mkvtoolkit.ico"
BLOOD_PATH = HERE.parent / "app" / "icon_data.blood"

ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
BLOOD_SIZES = (24, 40, 48)
PREVIEW_SIZES = (16, 32, 48, 256)


def rgb(value: int) -> tuple[float, float, float]:
    return ((value >> 16) / 255, (value >> 8 & 255) / 255, (value & 255) / 255)


WHITE = (1.0, 1.0, 1.0)
GLASS_TOP, GLASS_LOW = rgb(0x1B2950), rgb(0x060912)
ACCENT, GLOW = rgb(0x4C7DFF), rgb(0x2F5FE0)
GOLD_LIT, GOLD, GOLD_DARK = rgb(0xFFE9B8), rgb(0xE0B768), rgb(0x6E5228)
UPPER_FACE = (rgb(0xCFE0FF), rgb(0x7FA8FF))
LEFT_FACE = (rgb(0x6F9BFF), rgb(0x3F6FF2))
LOWER_FACE = (rgb(0x2A55CF), rgb(0x173A9C))
TABLE_FACE = (rgb(0x86ADFF), rgb(0x2F60E6))


def clamp01(value: float) -> float:
    if value < 0.0:
        return 0.0
    if value > 1.0:
        return 1.0
    return value


def blend(a, b, amount: float):
    return tuple(first + (second - first) * amount for first, second in zip(a, b))


def smoothstep(edge0: float, edge1: float, at: float) -> float:
    t = clamp01((at - edge0) / (edge1 - edge0))
    return t * t * (3.0 - 2.0 * t)


def brighten(colour, tint, amount: float):
    return tuple(clamp01(channel + light * amount) for channel, light in zip(colour, tint))


def rounded_square_sdf(x: float, y: float, inset: float, corner: float) -> float:
    """Signed distance to a rounded square: negative inside."""
    half = 0.5 - inset - corner
    qx, qy = abs(x - 0.5) - half, abs(y - 0.5) - half
    return math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - corner


def triangle_sdf(x: float, y: float, points) -> float:
    """Signed distance to a counter-clockwise triangle in unit-square space."""
    best, inside = 9.0, True
    for index in range(3):
        (ax, ay), (bx, by) = points[index - 1], points[index]
        ex, ey = bx - ax, by - ay
        wx, wy = x - ax, y - ay
        t = clamp01((wx * ex + wy * ey) / (ex * ex + ey * ey))
        best = min(best, math.hypot(wx - ex * t, wy - ey * t))
        inside = inside and ex * wy - ey * wx >= 0.0
    return -best if inside else best


def coverage(signed_distance: float, pixel: float) -> float:
    return clamp01(0.5 - signed_distance / pixel)


def gem_pixel(colour, x: float, y: float, pixel: float, compact: bool):
    points = (
        ((0.32, 0.23), (0.83, 0.51), (0.32, 0.79))
        if compact
        else ((0.335, 0.25), (0.81, 0.51), (0.335, 0.77))
    )
    distance = triangle_sdf(x, y, points) - 0.035
    opacity = coverage(distance, pixel)
    if not compact:
        colour = brighten(
            colour, ACCENT, 0.5 * math.exp(-max(distance, 0.0) / 0.05) * (1.0 - opacity)
        )
    if opacity <= 0.0:
        return colour
    cx = sum(point[0] for point in points) / 3.0
    cy = sum(point[1] for point in points) / 3.0

    def on_left(point) -> bool:
        return (point[0] - cx) * (y - cy) - (point[1] - cy) * (x - cx) >= 0.0

    above, at_tip, below = (on_left(point) for point in points)
    upper = above and not at_tip
    if upper:
        face = blend(*UPPER_FACE, smoothstep(0.3, 0.8, x))
    elif at_tip and not below:
        face = blend(*LOWER_FACE, smoothstep(0.3, 0.8, x))
    else:
        face = blend(*LEFT_FACE, smoothstep(0.25, 0.8, y))
    if not compact:
        inner = tuple(
            (cx + (px - cx) * 0.48, cy + (py - cy) * 0.48) for px, py in points
        )
        table = triangle_sdf(x, y, inner)
        face = blend(
            face, blend(*TABLE_FACE, smoothstep(cy - 0.14, cy + 0.15, y)), coverage(table, pixel)
        )
        face = brighten(face, WHITE, 0.3 * clamp01(1.0 - abs(table) / max(pixel, 0.006)))
    edge = clamp01(1.0 - abs(distance + pixel * 0.8) / (pixel * 1.1))
    face = brighten(face, WHITE, edge * (0.35 if upper else 0.1))
    return blend(colour, face, opacity)


def sample_unit_square(x: float, y: float, size: int):
    """Colour at a point of the unit square, and the fraction of the tile there."""
    pixel = 1.0 / size
    compact = size <= 24
    inset = 0.0 if compact else 0.03
    distance = rounded_square_sdf(x, y, inset, 0.22)
    opacity = coverage(distance, pixel)
    if opacity <= 0.0:
        return (0.0, 0.0, 0.0), 0.0
    colour = blend(GLASS_TOP, GLASS_LOW, smoothstep(0.0, 0.95, y))
    colour = brighten(
        colour, GLOW, 0.34 * math.exp(-((x - 0.5) ** 2 + (y - 0.52) ** 2) / 0.055)
    )
    colour = brighten(colour, WHITE, 0.06 * (1.0 - smoothstep(0.03, 0.4, y)))
    rim_width = max(0.022, pixel)
    lit = clamp01(1.0 - (y * 0.75 + x * 0.35))
    if lit > 0.45:
        rim = blend(GOLD, GOLD_LIT, smoothstep(0.45, 1.0, lit))
    else:
        rim = blend(GOLD_DARK, GOLD, smoothstep(0.0, 0.45, lit))
    rim_cover = coverage(abs(distance + rim_width / 2.0) - rim_width / 2.0, pixel)
    colour = blend(colour, rim, rim_cover * (0.85 if compact else 0.9))
    return gem_pixel(colour, x, y, pixel, compact), opacity


def render_rgba(size: int) -> bytes:
    """RGBA bytes for one icon size, sampled over several points per pixel."""
    grid = 4 if size <= 64 else 2
    pixels = bytearray()
    for py in range(size):
        for px in range(size):
            red = green = blue = alpha = 0.0
            for sample_y in range(grid):
                for sample_x in range(grid):
                    sx = (px + (sample_x + 0.5) / grid) / size
                    sy = (py + (sample_y + 0.5) / grid) / size
                    (r, g, b), opacity = sample_unit_square(sx, sy, size)
                    red = red + r * opacity
                    green = green + g * opacity
                    blue = blue + b * opacity
                    alpha = alpha + opacity
            if alpha <= 0.0:
                pixels.extend((0, 0, 0, 0))
            else:
                for channel in (red, green, blue):
                    pixels.append(round(clamp01(channel / alpha) * 255))
                pixels.append(round(alpha / grid / grid * 255))
    return bytes(pixels)


def png_chunk(kind: bytes, payload: bytes) -> bytes:
    checksum = zlib.crc32(kind + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + kind + payload + struct.pack(">I", checksum)


def encode_png(width: int, height: int, rows: bytes) -> bytes:
    """Encode 8-bit RGBA scanlines (already including filter bytes)."""
    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + png_chunk(b"IHDR", header)
        + png_chunk(b"IDAT", zlib.compress(rows, 9))
        + png_chunk(b"IEND", b"")
    )


def png_for_square(size: int, rgba: bytes) -> bytes:
    stride = size * 4
    scanlines = bytearray()
    for y in range(size):
        scanlines.append(0)
        scanlines.extend(rgba[y * stride:(y + 1) * stride])
    return encode_png(size, size, bytes(scanlines))


def build_ico(images) -> bytes:
    """Build an ICO whose entries hold PNG-compressed images in the given order."""
    count = len(images)
    header = struct.pack("<HHH", 0, 1, count)
    offset = 6 + 16 * count
    directory = bytearray()
    payload = bytearray()
    for size, blob in images:
        dimension = 0 if size >= 256 else size
        directory.extend(
            struct.pack("<BBBBHHII", dimension, dimension, 0, 0, 1, 32, len(blob), offset)
        )
        payload.extend(blob)
        offset += len(blob)
    return header + bytes(directory) + bytes(payload)


def blood_escape(data: bytes) -> str:
    pieces = []
    for byte in data:
        if byte == 0x5C:
            pieces.append("\\\\")
        elif byte == 0x22:
            pieces.append('\\"')
        elif 0x20 <= byte <= 0x7E:
            pieces.append(chr(byte))
        else:
            pieces.append(f"\\x{byte:02x}")
    return "".join(pieces)


def write_blood_constants(rendered, path) -> None:
    """Write the header PNGs as Blood byte-string constants."""
    lines = [
        "// Generated by tools/icon.py. Do not edit.",
        "namespace app",
        "",
    ]
    for size in BLOOD_SIZES:
        blob = png_for_square(size, rendered[size])
        escaped = blood_escape(blob)
        lines.append(f'pub const ICON_{size}: [u8; {len(blob)}] = b"{escaped}"')
    destination = pathlib.Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))


def enlarge(rgba: bytes, size: int, scale: int) -> bytes:
    enlarged = bytearray()
    for y in range(size):
        row = bytearray()
        for x in range(size):
            at = (y * size + x) * 4
            row.extend(rgba[at:at + 4] * scale)
        for _ in range(scale):
            enlarged.extend(row)
    return bytes(enlarged)


def write_preview(rgba_by_size, folder) -> None:
    out = pathlib.Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    for size in PREVIEW_SIZES:
        target = out / f"mkvtoolkit-{size}.png"
        target.write_bytes(png_for_square(size, rgba_by_size[size]))
        print(f"wrote {target}")

    cells = ((16, 8), (32, 4), (48, 4), (256, 1))
    sheet_h = 256
    sheet_w = sum(size * scale for size, scale in cells) + 10 * (len(cells) + 1)
    sheet = bytearray(sheet_w * sheet_h * 4)
    left = 10
    for size, scale in cells:
        tile = enlarge(rgba_by_size[size], size, scale)
        side = size * scale
        top = (sheet_h - side) // 2
        for row in range(side):
            source = row * side * 4
            target = ((top + row) * sheet_w + left) * 4
            sheet[target:target + side * 4] = tile[source:source + side * 4]
        left += side + 10
    # Put the tile on mid grey so both the glass and the gold rim can be judged.
    for at in range(0, len(sheet), 4):
        alpha = sheet[at + 3] / 255
        sheet[at:at + 4] = bytes(
            (*(round(c * alpha + 0x40 * (1.0 - alpha)) for c in sheet[at:at + 3]), 0xFF)
        )
    stride = sheet_w * 4
    scanlines = bytearray()
    for y in range(sheet_h):
        scanlines.append(0)
        scanlines.extend(sheet[y * stride:(y + 1) * stride])
    sheet_path = out / "mkvtoolkit-sheet.png"
    sheet_path.write_bytes(encode_png(sheet_w, sheet_h, bytes(scanlines)))
    print(f"wrote {sheet_path}")


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preview", help="also write PNG previews to this folder")
    parser.add_argument(
        "--blood",
        nargs="?",
        const=str(BLOOD_PATH),
        default=str(BLOOD_PATH),
        metavar="PATH",
        help="also write the header icon constants (default app/icon_data.blood)",
    )
    args = parser.parse_args(argv)

    rendered = {}
    entries = []
    for size in ICON_SIZES:
        pixels = render_rgba(size)
        rendered[size] = pixels
        entries.append((size, png_for_square(size, pixels)))
    ICO_PATH.write_bytes(build_ico(entries))
    print(f"wrote {ICO_PATH} ({ICO_PATH.stat().st_size} bytes, {len(entries)} sizes)")
    if args.blood:
        blood = pathlib.Path(args.blood)
        write_blood_constants(rendered, blood)
        print(f"wrote {blood}")
    if args.preview:
        write_preview(rendered, args.preview)


if __name__ == "__main__":
    main()

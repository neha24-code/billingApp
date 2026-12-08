"""Draws the BillBook icon and writes billbook/assets/billbook.png and billbook.ico.

Pure Python (no Pillow). Run once after changing the design:  python tools/make_icon.py
"""

import math
import struct
import zlib
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "billbook" / "assets"
SIZES = [16, 24, 32, 48, 64, 128, 256]


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


TEAL_TOP, TEAL_BOTTOM = hex_rgb("#14B8A6"), hex_rgb("#0F5F59")
WHITE, LINE, AMBER = hex_rgb("#FFFFFF"), hex_rgb("#9ED8D1"), hex_rgb("#F59E0B")


# signed distance functions in unit coordinates (0..1, y down); negative = inside
def rounded_rect(x0, y0, x1, y1, r):
    cx, cy, hw, hh = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2 - r, (y1 - y0) / 2 - r

    def f(x, y):
        dx, dy = abs(x - cx) - hw, abs(y - cy) - hh
        return math.hypot(max(dx, 0), max(dy, 0)) + min(max(dx, dy), 0) - r
    return f


def circle(cx, cy, r):
    return lambda x, y: math.hypot(x - cx, y - cy) - r


def capsule(ax, ay, bx, by, r):
    def f(x, y):
        px, py, vx, vy = x - ax, y - ay, bx - ax, by - ay
        t = max(0.0, min(1.0, (px * vx + py * vy) / (vx * vx + vy * vy)))
        return math.hypot(px - vx * t, py - vy * t) - r
    return f


def union(*fs):
    return lambda x, y: min(f(x, y) for f in fs)


def gradient(y):
    return tuple(a + (b - a) * y for a, b in zip(TEAL_TOP, TEAL_BOTTOM))


# layers, bottom to top: (shape, colour or colour-function of y)
LAYERS = [
    (rounded_rect(0.03, 0.03, 0.97, 0.97, 0.22), gradient),
    (rounded_rect(0.24, 0.15, 0.72, 0.83, 0.06), WHITE),                       # the bill
    (union(rounded_rect(0.32, 0.30, 0.64, 0.355, 0.02),                         # its lines
           rounded_rect(0.32, 0.42, 0.64, 0.475, 0.02),
           rounded_rect(0.32, 0.54, 0.50, 0.595, 0.02)), LINE),
    (circle(0.70, 0.71, 0.205), WHITE),                                         # badge ring
    (circle(0.70, 0.71, 0.165), AMBER),                                         # paid badge
    (union(capsule(0.625, 0.715, 0.68, 0.77, 0.028),                            # tick
           capsule(0.68, 0.77, 0.775, 0.655, 0.028)), WHITE),
]


def render(size, ss=4):
    rows = []
    n = ss * ss
    for py in range(size):
        row = bytearray([0])  # PNG filter: none
        for px in range(size):
            r = g = b = a = 0.0
            for sy in range(ss):
                for sx in range(ss):
                    x, y = (px + (sx + 0.5) / ss) / size, (py + (sy + 0.5) / ss) / size
                    cr = cg = cb = ca = 0.0
                    for shape, colour in LAYERS:
                        if shape(x, y) <= 0:
                            c = colour(y) if callable(colour) else colour
                            cr, cg, cb, ca = c[0], c[1], c[2], 1.0
                    r, g, b, a = r + cr * ca, g + cg * ca, b + cb * ca, a + ca
            if a:
                row += bytes((round(r / a * 255), round(g / a * 255), round(b / a * 255),
                              round(a / n * 255)))
            else:
                row += b"\0\0\0\0"
        rows.append(bytes(row))
    return png(size, b"".join(rows))


def png(size, raw):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def ico(images):
    head = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries, blobs = b"", b""
    for size, data in images:
        entries += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), offset)
        blobs += data
        offset += len(data)
    return head + entries + blobs


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    images = [(s, render(s)) for s in SIZES]
    (OUT / "billbook.ico").write_bytes(ico(images))
    (OUT / "billbook.png").write_bytes(dict(images)[256])
    (OUT / "billbook_32.png").write_bytes(dict(images)[32])
    print("Wrote", OUT / "billbook.ico")


if __name__ == "__main__":
    main()

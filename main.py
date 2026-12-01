#!/usr/bin/env python3
"""Cutest Cat Picture Showdown -- make.fun entry.

Draws one AI-generated picture of a cat (procedural vector art, pure
stdlib: no network, no external files, no third-party packages) and
writes it to /output/entry.png.

Scene: a tiny cream-and-ginger kitten wedged in a cardboard box,
caught mid-yawn, paws draped over the edge, tail curled up beside
the box, a yarn ball on the floor. The box is labelled in-scene
("THIS SIDE UP", "1 CAT").

Deterministic: the same PNG bytes on every run.
"""

import math
import os
import struct
import zlib

W = H = 768
OUT = "/output/entry.png"

# ---------------------------------------------------------------- pixels

buf = bytearray(W * H * 3)


def _clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def set_px(x, y, rgb, alpha=1.0):
    if 0 <= x < W and 0 <= y < H and alpha > 0.0:
        i = (y * W + x) * 3
        if alpha >= 1.0:
            buf[i] = rgb[0]
            buf[i + 1] = rgb[1]
            buf[i + 2] = rgb[2]
        else:
            a = alpha
            buf[i] = int(buf[i] * (1.0 - a) + rgb[0] * a + 0.5)
            buf[i + 1] = int(buf[i + 1] * (1.0 - a) + rgb[1] * a + 0.5)
            buf[i + 2] = int(buf[i + 2] * (1.0 - a) + rgb[2] * a + 0.5)


def hspan(y, x0, x1, rgb, alpha=1.0):
    """Fill integer pixels x0..x1 inclusive on row y (clipped)."""
    if y < 0 or y >= H or alpha <= 0.0:
        return
    x0 = max(0, int(x0))
    x1 = min(W - 1, int(x1))
    if x1 < x0:
        return
    i = (y * W + x0) * 3
    n = x1 - x0 + 1
    if alpha >= 1.0:
        buf[i:i + n * 3] = bytes(rgb) * n
    else:
        a = alpha
        for k in range(n):
            j = i + k * 3
            buf[j] = int(buf[j] * (1.0 - a) + rgb[0] * a + 0.5)
            buf[j + 1] = int(buf[j + 1] * (1.0 - a) + rgb[1] * a + 0.5)
            buf[j + 2] = int(buf[j + 2] * (1.0 - a) + rgb[2] * a + 0.5)


def ellipse(cx, cy, rx, ry, rgb, alpha=1.0):
    """Filled ellipse with antialiased edges."""
    y0 = max(0, int(cy - ry) - 1)
    y1 = min(H - 1, int(cy + ry) + 1)
    for y in range(y0, y1 + 1):
        dy = (y + 0.5 - cy) / ry
        if abs(dy) >= 1.0:
            continue
        dx = rx * math.sqrt(1.0 - dy * dy)
        xl, xr = cx - dx, cx + dx
        li = int(math.floor(xl))
        ri = int(math.floor(xr))
        # interior fully covered
        hspan(y, li + 1, ri - 1, rgb, alpha)
        # edge pixels by coverage
        set_px(li, y, rgb, alpha * _clamp(li + 1 - xl, 0.0, 1.0))
        if ri != li:
            set_px(ri, y, rgb, alpha * _clamp(xr - ri, 0.0, 1.0))


def circle(cx, cy, r, rgb, alpha=1.0):
    ellipse(cx, cy, r, r, rgb, alpha)


def polygon(points, rgb, alpha=1.0):
    """Filled polygon (scanline, no AA)."""
    if len(points) < 3:
        return
    ys = [p[1] for p in points]
    y0 = max(0, int(math.floor(min(ys))))
    y1 = min(H - 1, int(math.ceil(max(ys))))
    n = len(points)
    for y in range(y0, y1 + 1):
        yc = y + 0.5
        xs = []
        for i in range(n):
            x1, y1p = points[i]
            x2, y2p = points[(i + 1) % n]
            if (y1p <= yc < y2p) or (y2p <= yc < y1p):
                t = (yc - y1p) / (y2p - y1p)
                xs.append(x1 + t * (x2 - x1))
        xs.sort()
        for k in range(0, len(xs) - 1, 2):
            hspan(y, int(math.ceil(xs[k])), int(math.floor(xs[k + 1])), rgb, alpha)


def rrect(x0, y0, x1, y1, r, rgb, alpha=1.0):
    """Filled rounded rectangle."""
    r = min(r, (x1 - x0) / 2.0, (y1 - y0) / 2.0)
    # middle band
    for y in range(int(y0 + r), int(y1 - r) + 1):
        hspan(y, x0, x1, rgb, alpha)
    # top and bottom caps: ellipse rows
    for y in range(int(y0), int(y0 + r) + 1):
        dy = (y + 0.5 - (y0 + r)) / r
        if abs(dy) < 1.0:
            dx = r * math.sqrt(1.0 - dy * dy)
            hspan(y, x0 + r - dx, x1 - r + dx, rgb, alpha)
    for y in range(int(y1 - r), int(y1) + 1):
        dy = (y + 0.5 - (y1 - r)) / r
        if abs(dy) < 1.0:
            dx = r * math.sqrt(1.0 - dy * dy)
            hspan(y, x0 + r - dx, x1 - r + dx, rgb, alpha)


def thick_line(x0, y0, x1, y1, r, rgb, alpha=1.0):
    """Line drawn as a chain of filled circles (round caps)."""
    dist = math.hypot(x1 - x0, y1 - y0)
    steps = max(1, int(dist / max(0.6, r * 0.7)) + 1)
    for s in range(steps + 1):
        t = s / steps
        circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, r, rgb, alpha)


def arc(cx, cy, r, a0, a1, w, rgb, alpha=1.0):
    """Thick arc (angles in radians)."""
    span = abs(a1 - a0)
    steps = max(2, int(span * r / max(0.8, w * 0.6)) + 1)
    for s in range(steps + 1):
        a = a0 + (a1 - a0) * s / steps
        circle(cx + r * math.cos(a), cy + r * math.sin(a), w, rgb, alpha)


def bezier(points, r, rgb, alpha=1.0, steps=60):
    """Quadratic/cubic bezier as a chain of circles."""
    n = len(points) - 1
    prev = None
    for s in range(steps + 1):
        t = s / steps
        # de Casteljau
        pts = list(points)
        while len(pts) > 1:
            pts = [(pts[i][0] + (pts[i + 1][0] - pts[i][0]) * t,
                    pts[i][1] + (pts[i + 1][1] - pts[i][1]) * t)
                   for i in range(len(pts) - 1)]
        if prev is not None:
            thick_line(prev[0], prev[1], pts[0][0], pts[0][1], r, rgb, alpha)
        prev = pts[0]


# ------------------------------------------------------------------ font
# Minimal 5x7 bitmap font (rows of 5 bits, '1' = ink).

FONT = {
    'A': ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    'B': ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    'C': ("01110", "10001", "10000", "10000", "10000", "10001", "01110"),
    'D': ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    'E': ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    'F': ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    'G': ("01110", "10001", "10000", "10111", "10001", "10001", "01111"),
    'H': ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    'I': ("01110", "00100", "00100", "00100", "00100", "00100", "01110"),
    'K': ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    'L': ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    'M': ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    'N': ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    'O': ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    'P': ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    'R': ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    'S': ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    'T': ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    'U': ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    'W': ("10001", "10001", "10001", "10101", "10101", "10101", "01010"),
    'X': ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    '1': ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    ' ': ("00000", "00000", "00000", "00000", "00000", "00000", "00000"),
    '.': ("00000", "00000", "00000", "00000", "00000", "01100", "01100"),
    '-': ("00000", "00000", "00000", "01110", "00000", "00000", "00000"),
    '^': ("00100", "01110", "10101", "00100", "00100", "00100", "00100"),
}


def draw_text(cx, y, text, scale, rgb):
    """Draw text centred on cx, top at y."""
    adv = 6 * scale
    total = len(text) * adv - scale
    x = cx - total / 2.0
    for ch in text:
        glyph = FONT.get(ch, FONT[' '])
        for row in range(7):
            bits = glyph[row]
            for col in range(5):
                if bits[col] == '1':
                    for yy in range(int(y + row * scale),
                                   int(y + (row + 1) * scale)):
                        hspan(yy, int(x + col * scale),
                              int(x + (col + 1) * scale) - 1, rgb)
        x += adv


def sparkle(cx, cy, r, rgb, alpha=1.0):
    """Small 4-point star."""
    polygon([(cx, cy - r), (cx + r * 0.28, cy - r * 0.28), (cx + r, cy),
             (cx + r * 0.28, cy + r * 0.28), (cx, cy + r),
             (cx - r * 0.28, cy + r * 0.28), (cx - r, cy),
             (cx - r * 0.28, cy - r * 0.28)], rgb, alpha)


# ---------------------------------------------------------------- palette

CREAM = (255, 246, 232)
CREAM_D = (250, 232, 205)
GINGER = (242, 166, 90)
GINGER_D = (224, 138, 58)
PINK = (247, 168, 160)
PINK_D = (232, 120, 130)
DARK = (74, 50, 38)
MOUTH = (107, 50, 38)
KRAFT = (201, 155, 98)
KRAFT_D = (178, 132, 76)
KRAFT_L = (217, 174, 114)
BOX_IN = (110, 69, 38)
YARN = (232, 106, 106)
YARN_D = (198, 74, 74)

# ---------------------------------------------------------------- scene


def draw():
    # 1. Warm background gradient (row bands).
    top = (255, 243, 220)
    mid = (255, 224, 178)
    for y in range(H):
        t = y / (H - 1)
        c = tuple(int(top[i] + (mid[i] - top[i]) * t + 0.5) for i in range(3))
        hspan(y, 0, W - 1, c)

    # 2. Soft halo behind the kitten's head.
    circle(384, 330, 265, (255, 233, 168), 0.35)
    circle(384, 330, 205, (255, 238, 190), 0.35)

    # 3. Floor band + soft shadow under the box.
    for y in range(600, H):
        t = (y - 600) / (H - 1 - 600)
        c = tuple(int((246, 196, 138)[i] + ((233, 168, 104)[i] -
                                            (246, 196, 138)[i]) * t + 0.5)
                  for i in range(3))
        hspan(y, 0, W - 1, c)
    ellipse(384, 692, 265, 26, (185, 127, 69), 0.35)

    # 4. Tail curling up at the right of the box (behind the box).
    bezier([(585, 540), (665, 500), (690, 400), (640, 315)],
           26, GINGER, 1.0, steps=48)
    bezier([(585, 540), (665, 500), (690, 400), (640, 315)],
           26, GINGER_D, 0.25, steps=48)
    # tail tip (cream)
    circle(640, 315, 27, CREAM, 1.0)
    circle(638, 308, 14, GINGER, 0.35)

    # 5. Yarn ball (left of the box) with a loose strand to the box.
    bezier([(185, 640), (240, 600), (290, 560), (330, 520)],
           3.5, YARN_D, 0.9, steps=40)
    circle(148, 652, 46, YARN)
    arc(148, 652, 34, math.radians(200), math.radians(340), 4, YARN_D, 0.8)
    arc(148, 652, 22, math.radians(20), math.radians(160), 4, YARN_D, 0.8)
    arc(148, 652, 42, math.radians(250), math.radians(300), 3, (255, 180, 180), 0.7)

    # 6. Cardboard box.
    #    open top (dark inside) + side flaps
    ellipse(384, 478, 212, 40, BOX_IN)
    polygon([(172, 478), (250, 428), (330, 462), (300, 492)], KRAFT_L)
    polygon([(596, 478), (518, 428), (438, 462), (468, 492)], KRAFT_L)
    #    front panel
    rrect(170, 480, 598, 672, 14, KRAFT)
    #    right-side shading + top edge light
    for y in range(494, 673):
        hspan(y, 560, 598, KRAFT_D, 0.25)
    hspan(482, 184, 584, (232, 196, 138), 0.9)
    hspan(483, 184, 584, (232, 196, 138), 0.6)
    #    in-scene label
    draw_text(384, 566, "THIS SIDE UP ^", 2, (94, 58, 30))
    draw_text(384, 606, "1 CAT", 4, (94, 58, 30))
    #    tiny heart under the label
    circle(374, 656, 5, PINK_D)
    circle(394, 656, 5, PINK_D)
    polygon([(369, 654), (399, 654), (384, 670)], PINK_D)

    # 7. Kitten head (popping out of the box).
    #    ears (behind head)
    polygon([(262, 272), (310, 126), (398, 220)], GINGER)
    polygon([(506, 272), (458, 126), (370, 220)], GINGER)
    polygon([(288, 252), (318, 158), (372, 214)], PINK)
    polygon([(480, 252), (450, 158), (396, 214)], PINK)
    #    head
    circle(384, 335, 148, CREAM)
    #    forehead stripes
    ellipse(344, 208, 9, 20, GINGER, 0.9)
    ellipse(384, 200, 9, 22, GINGER, 0.9)
    ellipse(424, 208, 9, 20, GINGER, 0.9)
    #    cheek patches
    ellipse(272, 380, 26, 16, PINK, 0.45)
    ellipse(496, 380, 26, 16, PINK, 0.45)
    #    happy closed eyes (content arcs)
    arc(318, 322, 26, math.radians(195), math.radians(345), 5.5, DARK)
    arc(450, 322, 26, math.radians(195), math.radians(345), 5.5, DARK)
    #    eyelashes
    thick_line(296, 306, 282, 296, 2.5, DARK, 0.9)
    thick_line(472, 306, 486, 296, 2.5, DARK, 0.9)
    #    nose
    polygon([(372, 366), (396, 366), (384, 382)], PINK_D)
    #    big mid-yawn mouth + tongue
    ellipse(384, 416, 26, 33, MOUTH)
    ellipse(384, 430, 16, 13, (244, 130, 130))
    ellipse(384, 424, 9, 6, (250, 160, 160), 0.8)
    #    whiskers
    for (x0, y0, x1, y1) in [(300, 382, 208, 356), (302, 398, 214, 394),
                             (304, 412, 224, 432), (468, 382, 560, 356),
                             (466, 398, 554, 394), (464, 412, 544, 432)]:
        thick_line(x0, y0, x1, y1, 1.8, DARK, 0.55)

    # 8. Front paws draped over the box edge.
    ellipse(305, 502, 54, 30, CREAM)
    ellipse(463, 502, 54, 30, CREAM)
    ellipse(305, 502, 54, 30, CREAM_D, 0.18)
    ellipse(463, 502, 54, 30, CREAM_D, 0.18)
    #    toe lines + beans
    for cx in (305, 463):
        thick_line(cx - 16, 492, cx - 16, 516, 1.6, (214, 178, 140), 0.9)
        thick_line(cx + 16, 492, cx + 16, 516, 1.6, (214, 178, 140), 0.9)
        circle(cx - 12, 520, 4, PINK, 0.9)
        circle(cx + 12, 520, 4, PINK, 0.9)
        circle(cx, 522, 4.5, PINK, 0.9)

    # 9. Sparkles.
    sparkle(150, 240, 16, (255, 214, 120), 0.95)
    sparkle(618, 210, 13, (255, 214, 120), 0.95)
    sparkle(648, 300, 9, (255, 224, 150), 0.9)

    # 10. Gentle vignette.
    for y in range(H):
        dy = (y + 0.5 - H / 2) / (H / 2)
        for x in range(W):
            dx = (x + 0.5 - W / 2) / (W / 2)
            d2 = dx * dx + dy * dy
            if d2 > 0.72:
                f = 1.0 - 0.10 * min(1.0, (d2 - 0.72) / 0.5)
                i = (y * W + x) * 3
                buf[i] = int(buf[i] * f + 0.5)
                buf[i + 1] = int(buf[i + 1] * f + 0.5)
                buf[i + 2] = int(buf[i + 2] * f + 0.5)


# ------------------------------------------------------------------- PNG


def write_png(path):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)  # filter: None
        raw += buf[y * stride:(y + 1) * stride]
    comp = zlib.compress(bytes(raw), 9)

    def chunk(ctype, data):
        out = struct.pack(">I", len(data)) + ctype + data
        out += struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)
        return out

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
           chunk(b"IDAT", comp) + chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    draw()
    size = write_png(OUT)
    print(f"wrote {OUT} ({W}x{H}, {size} bytes)")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Proud Little Robot Baker.

Draws a 1024x1024 PNG procedurally with the Python standard library only:
a tiny flour-dusted teal kitchen robot in a tilted chef's toque proudly
lifting a giant, hilariously lopsided sourdough loaf overhead like a trophy.

The picture is rendered at 2x and box-downsampled for anti-aliasing.
Output: $MAKEFUN_OUTPUT_DIR/entry.png (default /output/entry.png).
"""
import math
import os
import struct
import zlib

S = 2            # supersampling factor
W = 1024         # final size
CW = W * S       # canvas size

# Palette
CREAM = (247, 232, 201)
CREAM_LOW = (240, 217, 176)
SPOT = (253, 243, 220)
SHADOW = (227, 201, 155)
LOAF = (217, 142, 59)
LOAF_LIGHT = (235, 169, 79)
LOAF_DARK = (185, 111, 39)
SCORE = (246, 227, 188)
TEAL = (47, 168, 160)
TEAL_DARK = (33, 128, 122)
FACE = (255, 246, 232)
MUSTARD = (242, 181, 68)
OUTLINE = (58, 42, 30)
INK = (38, 34, 31)
PINK = (244, 156, 187)
WHITE = (255, 255, 255)

buf = bytearray(CW * CW * 3)


def blend(px, py, color, alpha):
    if 0 <= px < CW and 0 <= py < CW:
        i = (py * CW + px) * 3
        if alpha >= 255:
            buf[i:i + 3] = bytes(color)
        else:
            a = alpha / 255.0
            buf[i] = int(buf[i] * (1 - a) + color[0] * a)
            buf[i + 1] = int(buf[i + 1] * (1 - a) + color[1] * a)
            buf[i + 2] = int(buf[i + 2] * (1 - a) + color[2] * a)


def span(y, x0, x1, color, alpha=255):
    """Fill a horizontal run on canvas row y (canvas coords)."""
    if y < 0 or y >= CW:
        return
    x0 = max(0, x0)
    x1 = min(CW - 1, x1)
    if x1 < x0:
        return
    if alpha >= 255:
        row = bytes(color) * (x1 - x0 + 1)
        i = (y * CW + x0) * 3
        buf[i:i + len(row)] = row
    else:
        for x in range(x0, x1 + 1):
            blend(x, y, color, alpha)


def ellipse(cx, cy, rx, ry, color, alpha=255, rot=0.0):
    """Filled ellipse in 1024-space, optional rotation in degrees."""
    cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
    r = math.radians(rot)
    cosr, sinr = math.cos(r), math.sin(r)
    ext = math.hypot(rx, ry)
    y0, y1 = int(cy - ext), int(cy + ext)
    for y in range(y0, y1 + 1):
        dy = y - cy
        # solve for x extent of rotated ellipse on this row
        # ((dx cos + dy sin)/rx)^2 + ((-dx sin + dy cos)/ry)^2 = 1
        A = (cosr / rx) ** 2 + (sinr / ry) ** 2
        B = 2 * dy * (cosr * sinr / rx ** 2 - sinr * cosr / ry ** 2)
        C = (dy * sinr / rx) ** 2 + (dy * cosr / ry) ** 2 - 1
        disc = B * B - 4 * A * C
        if disc < 0:
            continue
        sq = math.sqrt(disc)
        xa = cx + (-B - sq) / (2 * A)
        xb = cx + (-B + sq) / (2 * A)
        span(y, int(math.ceil(xa)), int(math.floor(xb)), color, alpha)


def polygon(points, color, alpha=255):
    """Filled polygon (even-odd scanline) in 1024-space."""
    pts = [(x * S, y * S) for x, y in points]
    ys = [p[1] for p in pts]
    y0, y1 = int(min(ys)), int(max(ys))
    n = len(pts)
    for y in range(y0, y1 + 1):
        yc = y + 0.5
        xs = []
        for i in range(n):
            x1, yy1 = pts[i]
            x2, yy2 = pts[(i + 1) % n]
            if (yy1 <= yc < yy2) or (yy2 <= yc < yy1):
                xs.append(x1 + (yc - yy1) * (x2 - x1) / (yy2 - yy1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            span(y, int(math.ceil(xs[i])), int(math.floor(xs[i + 1])),
                 color, alpha)


def disc(cx, cy, r, color, alpha=255):
    ellipse(cx, cy, r, r, color, alpha)


def thick_line(points, width, color, alpha=255, closed=False):
    """Polyline with round caps/joins, stamped discs along each segment."""
    pts = list(points) + ([points[0]] if closed else [])
    r = width / 2.0
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(1, int(dist / 2))
        for i in range(steps + 1):
            t = i / steps
            disc(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, color, alpha)


def bezier(p0, p1, p2, n=40):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        pts.append((u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
                    u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1]))
    return pts


def bezier3(p0, p1, p2, p3, n=48):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        pts.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0] +
                    3 * u * t * t * p2[0] + t ** 3 * p3[0],
                    u ** 3 * p0[1] + 3 * u * u * t * p1[1] +
                    3 * u * t * t * p2[1] + t ** 3 * p3[1]))
    return pts


def rounded_rect(x0, y0, x1, y1, r, color, alpha=255):
    polygon([(x0 + r, y0), (x1 - r, y0), (x1, y0 + r), (x1, y1 - r),
             (x1 - r, y1), (x0 + r, y1), (x0, y1 - r), (x0, y0 + r)],
            color, alpha)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                   (x0 + r, y1 - r), (x1 - r, y1 - r)):
        disc(cx, cy, r, color, alpha)
    polygon([(x0, y0 + r), (x1, y0 + r), (x1, y1 - r), (x0, y1 - r)],
            color, alpha)


def outlined_rounded_rect(x0, y0, x1, y1, r, fill, ow=5):
    rounded_rect(x0 - ow, y0 - ow, x1 + ow, y1 + ow, r + ow, OUTLINE)
    rounded_rect(x0, y0, x1, y1, r, fill)


def rot_pt(x, y, cx, cy, deg):
    r = math.radians(deg)
    dx, dy = x - cx, y - cy
    return (cx + dx * math.cos(r) - dy * math.sin(r),
            cy + dx * math.sin(r) + dy * math.cos(r))


def sparkle(cx, cy, r, color=MUSTARD):
    pts = []
    for i in range(8):
        ang = math.pi / 2 + i * math.pi / 4
        rad = r if i % 2 == 0 else r * 0.32
        pts.append((cx + rad * math.cos(ang), cy - rad * math.sin(ang)))
    polygon(pts, color)


def flour_dots(seed, count, region, rmin, rmax, alpha):
    """Deterministic scattered flour specks (LCG, fixed seed)."""
    x0, y0, x1, y1 = region
    state = seed
    for _ in range(count):
        vals = []
        for _ in range(3):
            state = (state * 1103515245 + 12345) & 0x7FFFFFFF
            vals.append(state / 0x7FFFFFFF)
        disc(x0 + vals[0] * (x1 - x0), y0 + vals[1] * (y1 - y0),
             rmin + vals[2] * (rmax - rmin), WHITE, alpha)


def draw():
    # 1-2. Background gradient + spotlight
    for y in range(CW):
        t = y / CW
        col = tuple(int(CREAM[i] + (CREAM_LOW[i] - CREAM[i]) * t)
                    for i in range(3))
        span(y, 0, CW - 1, col)
    ellipse(512, 500, 438, 452, SPOT)
    ellipse(512, 500, 438, 452, WHITE, alpha=70)
    # 3. Far flour specks
    flour_dots(12345, 46, (60, 60, 964, 700), 2.5, 5.5, 120)
    # 4. Floor shadow
    ellipse(512, 956, 305, 36, SHADOW, alpha=200)
    ellipse(512, 956, 240, 27, SHADOW)

    # 5. Arms (outline pass, then teal) reaching up to the loaf
    arm_l = bezier((408, 828), (322, 640), (372, 448))
    arm_r = bezier((618, 828), (700, 650), (652, 478))
    for arm in (arm_l, arm_r):
        thick_line(arm, 50, OUTLINE)
    for arm in (arm_l, arm_r):
        thick_line(arm, 34, TEAL)

    # 6. Feet + body
    for fx in (452, 574):
        ellipse(fx, 952, 64, 25, OUTLINE)
        ellipse(fx, 949, 58, 21, MUSTARD)
    outlined_rounded_rect(400, 788, 626, 946, 56, TEAL, ow=5)
    rounded_rect(452, 820, 574, 922, 42, FACE)
    # little heart on the chest panel
    heart = (bezier3((513, 896), (468, 862), (472, 828), (496, 828), 24) +
             bezier3((496, 828), (508, 828), (513, 838), (513, 846), 12) +
             bezier3((513, 846), (513, 838), (518, 828), (530, 828), 12) +
             bezier3((530, 828), (554, 828), (558, 862), (513, 896), 24))
    polygon(heart, PINK)

    # 7. Ears + head
    for ex in (342, 684):
        disc(ex, 678, 37, OUTLINE)
        disc(ex, 678, 31, MUSTARD)
        disc(ex, 678, 15, TEAL_DARK)
    outlined_rounded_rect(346, 546, 680, 802, 96, TEAL, ow=5)
    rounded_rect(382, 582, 644, 770, 82, FACE)

    # 8. The lopsided loaf: huge swollen left end, sad droopy right tip.
    loaf = []
    loaf += bezier3((262, 408), (188, 372), (178, 252), (252, 168))
    loaf += bezier3((252, 168), (318, 102), (452, 92), (566, 132))
    loaf += bezier3((566, 132), (688, 172), (796, 238), (836, 312))
    loaf += bezier3((836, 312), (866, 398), (838, 492), (770, 516))
    loaf += bezier3((770, 516), (722, 530), (702, 478), (692, 438))
    loaf += bezier3((688, 442), (560, 424), (392, 430), (262, 408))
    polygon(loaf, LOAF)
    # swollen-end highlight + underside shading
    ellipse(368, 238, 148, 82, LOAF_LIGHT, alpha=150, rot=-14)
    ellipse(300, 196, 84, 46, LOAF_LIGHT, alpha=140, rot=-18)
    shade = (bezier((268, 386), (470, 410), (676, 424)) +
             bezier((676, 424), (700, 462), (736, 486)))
    thick_line(shade, 34, LOAF_DARK, alpha=120)
    thick_line(bezier((802, 356), (828, 450), (784, 496)), 30,
               LOAF_DARK, alpha=110)
    # three sourdough scores following the tilt
    for p0, p1, p2 in (((282, 224), (362, 176), (452, 190)),
                       ((472, 238), (548, 196), (632, 222)),
                       ((646, 288), (710, 254), (772, 292))):
        thick_line(bezier(p0, p1, p2), 17, SCORE)
        thick_line(bezier((p0[0], p0[1] + 12), (p1[0], p1[1] + 12),
                          (p2[0], p2[1] + 12)), 6, LOAF_DARK, alpha=90)
    flour_dots(777, 26, (230, 130, 800, 400), 2.5, 6, 110)
    thick_line(loaf, 10, OUTLINE, closed=True)

    # 9. Hands gripping the underside of the loaf + tremble marks
    for hx, hy in ((374, 436), (652, 466)):
        disc(hx, hy, 33, OUTLINE)
        disc(hx, hy, 27, TEAL)
        for dx in (-17, 0, 17):  # finger bumps pressed into the crust
            disc(hx + dx, hy - 22, 11, OUTLINE)
            disc(hx + dx, hy - 22, 8, TEAL)
    for pts in (bezier((262, 560), (242, 592), (262, 626)),
                bezier((764, 570), (784, 602), (764, 636))):
        thick_line(pts, 7, OUTLINE, alpha=170)

    # 10. Tilted chef's toque (tilts the same way as the loaf)
    tcx, tcy, tilt = 513, 536, 11
    puffs = [(446, 502, 50), (513, 476, 60), (580, 502, 50)]
    for px, py, pr in puffs:
        qx, qy = rot_pt(px, py, tcx, tcy, tilt)
        disc(qx, qy, pr + 5, OUTLINE)
    for px, py, pr in puffs:
        qx, qy = rot_pt(px, py, tcx, tcy, tilt)
        disc(qx, qy, pr, WHITE)
    band = [rot_pt(x, y, tcx, tcy, tilt)
            for x, y in ((424, 522), (602, 522), (602, 574), (424, 574))]
    polygon(band, WHITE)
    thick_line(band, 9, OUTLINE, closed=True)
    flour_dots(4242, 10, (450, 452, 580, 530), 3, 6, 200)

    # 11. Face: eyes gazing up at the loaf, proud open smile, blush, flour
    for ex in (446, 580):
        ellipse(ex, 668, 28, 36, INK)
        disc(ex - 9, 646, 10, WHITE)      # highlight, high = looking up
        disc(ex + 8, 684, 5, WHITE)
    thick_line(bezier((408, 618), (444, 600), (482, 614)), 10, OUTLINE)
    thick_line(bezier((544, 614), (582, 600), (618, 618)), 10, OUTLINE)
    ellipse(404, 722, 32, 19, PINK, alpha=190)
    ellipse(622, 722, 32, 19, PINK, alpha=190)
    # open smile: dark half-disc, teeth strip, tongue
    mouth = bezier3((452, 712), (470, 772), (556, 772), (574, 712))
    polygon(mouth + [(574, 712), (452, 712)], INK)
    polygon([(466, 714), (560, 714), (552, 732), (474, 732)], WHITE)
    ellipse(513, 752, 34, 15, PINK)
    thick_line(bezier3((452, 712), (470, 772), (556, 772), (574, 712)),
               8, OUTLINE)
    # flour smudges on forehead and cheek
    for cx, cy, r in ((404, 604, 17), (428, 592, 12), (388, 622, 11),
                      (632, 676, 14), (614, 694, 10)):
        disc(cx, cy, r, WHITE, alpha=215)

    # 12. Wobble lines at the droopy tip, sparkles, foreground flour
    thick_line(bezier((884, 392), (906, 436), (884, 482)), 8, OUTLINE,
               alpha=180)
    thick_line(bezier((922, 416), (938, 446), (922, 476)), 8, OUTLINE,
               alpha=140)
    sparkle(148, 156, 27)
    sparkle(884, 176, 22)
    sparkle(128, 512, 18)
    flour_dots(999, 30, (80, 420, 944, 960), 2.5, 5.5, 130)


def downsample():
    out = bytearray(W * W * 3)
    for y in range(W):
        r0 = (2 * y) * CW * 3
        r1 = (2 * y + 1) * CW * 3
        o = y * W * 3
        for x in range(W):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            j = o + 3 * x
            for c in range(3):
                out[j + c] = (buf[i0 + c] + buf[i0 + 3 + c] +
                              buf[i1 + c] + buf[i1 + 3 + c] + 2) // 4
    return bytes(out)


def png_bytes(rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(W):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", W, W, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
            chunk(b"IEND", b""))


def main():
    draw()
    data = png_bytes(downsample())
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as f:
        f.write(data)
    os.chmod(path, 0o644)


if __name__ == "__main__":
    main()

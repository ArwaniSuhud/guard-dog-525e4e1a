#!/usr/bin/env python3
"""Wordless comedy picture: a proud guard dog pours the cookie jar into a
raccoon's sack on the kitchen counter. Pure stdlib rasterizer + PNG writer,
supersampled for smooth edges. No text anywhere in the picture."""
import math
import os
import struct
import zlib

SS = 3                 # supersampling factor
W = H = 1024
SW, SH = W * SS, H * SS
buf = bytearray(SW * SH * 3)


def C(hexs):
    return (int(hexs[0:2], 16), int(hexs[2:4], 16), int(hexs[4:6], 16))


def mix(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


# palette
INK = C("3a2a20")
WALL_TOP, WALL_BOT = C("f7e3bd"), C("f2cf9e")
TILE, TILE_LINE = C("bfe3dd"), C("9cc9c2")
FLOOR, FLOOR_LINE = C("c98d5a"), C("a96f42")
NIGHT, MOON = C("27406e"), C("ffe9a8")
WOOD, WOOD_D = C("8a5a36"), C("6f4527")
COUNTER_TOP, CABINET, CABINET_D = C("fff3df"), C("5f8f86"), C("4c756d")
FUR, FUR_D, CREAM = C("e8a34c"), C("c67f2e"), C("fff1d6")
EAR = C("a96a28")
NAVY, NAVY_D, GOLD = C("2e4a7a"), C("223a63"), C("ffc93c")
RED, PINK, TONGUE = C("e2493b"), C("ffb3a0"), C("f27d8c")
GREY, GREY_D, GREY_L = C("9aa3ad"), C("5d666f"), C("d7dde3")
MASK = C("3c454e")
COOKIE, CHIP = C("d99a4e"), C("5d3a1e")
SACK, SACK_D = C("b07a45"), C("8f5f33")
GLASS = C("cfeaf2")
WHITE = C("ffffff")
HEART = C("f26d8d")
SHADOW = C("d9b078")


def _span(y, x0, x1, col):
    if y < 0 or y >= SH:
        return
    x0 = max(0, int(x0))
    x1 = min(SW - 1, int(x1))
    if x1 < x0:
        return
    i = (y * SW + x0) * 3
    row = bytes(col) * (x1 - x0 + 1)
    buf[i:i + len(row)] = row


def rect(x0, y0, x1, y1, col):
    for y in range(int(y0 * SS), int(y1 * SS)):
        _span(y, x0 * SS, x1 * SS - 1, col)


def poly(pts, col):
    p = [(x * SS, y * SS) for x, y in pts]
    ys = [q[1] for q in p]
    for y in range(max(0, int(min(ys))), min(SH, int(max(ys)) + 1)):
        xs = []
        n = len(p)
        for i in range(n):
            x1, y1 = p[i]
            x2, y2 = p[(i + 1) % n]
            if (y1 <= y < y2) or (y2 <= y < y1):
                xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _span(y, xs[i], xs[i + 1], col)


def ell(cx, cy, rx, ry, col, rot=0.0):
    if rot == 0.0:
        for dy in range(int(-ry * SS), int(ry * SS) + 1):
            t = 1.0 - (dy / (ry * SS)) ** 2
            if t < 0:
                continue
            dx = rx * SS * math.sqrt(t)
            _span(int(cy * SS) + dy, cx * SS - dx, cx * SS + dx, col)
    else:
        pts = []
        cr, sr = math.cos(rot), math.sin(rot)
        for i in range(48):
            a = 2 * math.pi * i / 48
            ex, ey = rx * math.cos(a), ry * math.sin(a)
            pts.append((cx + ex * cr - ey * sr, cy + ex * sr + ey * cr))
        poly(pts, col)


def circ(cx, cy, r, col):
    ell(cx, cy, r, r, col)


def capsule(p1, p2, w, col):
    (x1, y1), (x2, y2) = p1, p2
    dx, dy = x2 - x1, y2 - y1
    ln = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / ln * w / 2, dx / ln * w / 2
    poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
          (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], col)
    circ(x1, y1, w / 2, col)
    circ(x2, y2, w / 2, col)


def stroke(pts, w, col):
    for a, b in zip(pts, pts[1:]):
        capsule(a, b, w, col)


def arc(cx, cy, rx, ry, a0, a1, w, col):
    steps = max(8, int(abs(a1 - a0) * 28))
    pts = [(cx + rx * math.cos(a0 + (a1 - a0) * i / steps),
            cy + ry * math.sin(a0 + (a1 - a0) * i / steps))
           for i in range(steps + 1)]
    stroke(pts, w, col)


def bez(p0, p1, p2, p3, w, col):
    pts = []
    for i in range(33):
        t = i / 32
        u = 1 - t
        pts.append((u**3 * p0[0] + 3 * u * u * t * p1[0] +
                    3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] +
                    3 * u * t * t * p2[1] + t**3 * p3[1]))
    stroke(pts, w, col)


def rrect(x0, y0, x1, y1, r, col):
    rect(x0 + r, y0, x1 - r, y1, col)
    rect(x0, y0 + r, x1, y1 - r, col)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r),
                   (x0 + r, y1 - r), (x1 - r, y1 - r)):
        circ(cx, cy, r, col)


def star(cx, cy, r, col, rot=-math.pi / 2):
    pts = []
    for i in range(10):
        rr = r if i % 2 == 0 else r * 0.45
        a = rot + i * math.pi / 5
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    poly(pts, col)


def heart(cx, cy, s, col):
    circ(cx - s * 0.42, cy - s * 0.25, s * 0.48, col)
    circ(cx + s * 0.42, cy - s * 0.25, s * 0.48, col)
    poly([(cx - s * 0.86, cy - s * 0.05), (cx + s * 0.86, cy - s * 0.05),
          (cx, cy + s)], col)


def cookie(cx, cy, r, rot=0.0):
    circ(cx, cy, r, COOKIE)
    arc(cx, cy, r * 0.92, r * 0.92, 0.3, 2.4, r * 0.16, mix(COOKIE, CHIP, 0.35))
    for dx, dy in ((-0.4, -0.3), (0.35, -0.45), (0.05, 0.1),
                   (-0.45, 0.4), (0.45, 0.35), (-0.05, -0.65)):
        cr, sr = math.cos(rot), math.sin(rot)
        circ(cx + (dx * cr - dy * sr) * r, cy + (dx * sr + dy * cr) * r,
             r * 0.16, CHIP)


# ---------------------------------------------------------------- scene
def background():
    for y in range(0, 1024, 8):
        rect(0, y, 1024, y + 8, mix(WALL_TOP, WALL_BOT, y / 1024))
    # window, top left: night outside, crescent moon
    rrect(52, 52, 330, 372, 18, WOOD_D)
    rrect(72, 72, 310, 352, 10, NIGHT)
    circ(238, 140, 44, MOON)
    circ(262, 126, 40, NIGHT)
    for sx, sy, sr in ((110, 110, 5), (150, 190, 4), (105, 265, 5),
                       (185, 300, 4), (275, 240, 4), (140, 320, 3)):
        star(sx, sy, sr * 2.2, MOON)
    rect(182, 72, 198, 352, WOOD_D)
    rect(72, 202, 310, 218, WOOD_D)
    rrect(40, 360, 342, 388, 10, WOOD)
    # backsplash tiles behind the counter
    rect(470, 300, 1024, 560, TILE)
    for x in range(470, 1025, 92):
        rect(x, 300, x + 5, 560, TILE_LINE)
    for y in range(300, 561, 65):
        rect(470, y, 1024, y + 5, TILE_LINE)
    # floor
    rect(0, 892, 1024, 1024, FLOOR)
    for x in range(-200, 1200, 170):
        stroke([(x, 1024), (x + 90, 892)], 5, FLOOR_LINE)
    rect(0, 886, 1024, 896, FLOOR_LINE)
    # rug under the dog
    ell(320, 972, 265, 44, C("d96a5a"))
    ell(320, 972, 215, 33, C("e88a72"))


def counter():
    rect(500, 586, 1024, 892, CABINET)
    rect(470, 540, 1024, 592, COUNTER_TOP)
    rect(470, 578, 1024, 592, mix(COUNTER_TOP, WOOD, 0.25))
    for x0 in (528, 712, 896):
        rrect(x0, 624, x0 + 156, 856, 12, CABINET_D)
        rrect(x0 + 14, 638, x0 + 142, 842, 8, CABINET)
        circ(x0 + 128, 740, 10, GOLD)
    pass


def dog_tail():
    # wagging tail with motion arcs, far left
    for r, a0, a1 in ((150, 2.5, 3.6), (185, 2.6, 3.5), (220, 2.7, 3.4)):
        arc(215, 760, r, r * 0.92, a0, a1, 11, mix(FUR, WALL_BOT, 0.45))
    bez((225, 800), (120, 800), (70, 720), (88, 632), 52, FUR)
    bez((225, 800), (120, 800), (70, 720), (88, 632), 30, FUR_D)
    circ(88, 632, 27, CREAM)


def dog():
    ell(330, 962, 210, 30, mix(SHADOW, FLOOR, 0.4))
    dog_tail()
    # hind legs + big feet
    capsule((285, 820), (262, 928), 86, FUR)
    capsule((400, 820), (428, 928), 86, FUR)
    ell(248, 946, 72, 30, FUR)
    ell(452, 946, 72, 30, FUR)
    for fx in (215, 248, 281, 419, 452, 485):
        arc(fx, 938, 13, 15, math.pi * 1.05, math.pi * 1.95, 6, FUR_D)
    # body, leaning proudly toward the counter
    ell(345, 690, 168, 225, FUR, rot=-0.10)
    ell(372, 716, 112, 172, CREAM, rot=-0.10)
    # arms stretched up-right, holding the jar
    capsule((425, 600), (512, 452), 60, FUR)
    capsule((415, 672), (548, 548), 60, FUR_D)
    # head
    ell(212, 330, 52, 118, EAR, rot=0.35)          # far ear
    ell(345, 345, 158, 142, FUR)
    ell(478, 322, 50, 112, EAR, rot=-0.38)         # near ear
    ell(345, 408, 104, 78, CREAM)                  # muzzle
    ell(345, 368, 40, 29, INK)                     # nose
    ell(332, 358, 13, 8, WHITE)
    # huge open grin + lolling tongue
    ell(345, 452, 80, 52, C("7c3b2e"))
    ell(345, 420, 84, 26, CREAM)
    ell(374, 492, 33, 46, TONGUE, rot=0.22)
    stroke([(374, 460), (382, 516)], 6, mix(TONGUE, RED, 0.4))
    arc(345, 428, 80, 58, 0.18 * math.pi, 0.82 * math.pi, 10, INK)
    # one eye squeezed shut in delight, one winking at the viewer
    arc(272, 322, 34, 26, math.pi * 1.08, math.pi * 1.92, 13, INK)
    ell(414, 318, 27, 32, WHITE)
    circ(420, 324, 15, INK)
    circ(426, 316, 5, WHITE)
    arc(414, 306, 34, 24, math.pi * 1.05, math.pi * 1.95, 11, INK)
    arc(272, 282, 36, 20, math.pi * 1.15, math.pi * 1.85, 10, FUR_D)
    arc(414, 268, 36, 20, math.pi * 1.15, math.pi * 1.85, 10, FUR_D)
    circ(238, 398, 30, PINK)                       # blush
    circ(458, 392, 26, PINK)
    # guard cap, tilted high so both eyes show, with a gold star
    ell(338, 214, 138, 54, NAVY, rot=-0.10)
    ell(352, 258, 150, 24, NAVY_D, rot=-0.10)
    star(344, 206, 27, GOLD)
    # red collar + star badge tag
    arc(352, 478, 118, 66, 0.08 * math.pi, 0.92 * math.pi, 30, RED)
    circ(392, 548, 30, GOLD)
    star(392, 548, 19, mix(GOLD, WOOD_D, 0.35))
    # paws gripping the jar (drawn after jar in main flow via jar())
    return


def jar_and_cookies():
    # big glass cookie jar tipped toward the sack, held by the dog
    cx, cy, rot = 582, 378, -0.60
    cr, sr = math.cos(rot), math.sin(rot)

    def pt(x, y):
        return (cx + x * cr - y * sr, cy + x * sr + y * cr)

    body = [pt(-88, -122), pt(88, -122), pt(100, 84), pt(72, 126),
            pt(-72, 126), pt(-100, 84)]
    poly(body, GLASS)
    inner = [pt(-74, -72), pt(74, -72), pt(84, 76), pt(58, 112),
             pt(-58, 112), pt(-84, 76)]
    poly(inner, mix(GLASS, COOKIE, 0.45))
    for lx, ly, lr in ((-40, 52, 33), (32, 66, 34), (-6, 2, 31),
                       (48, -22, 28), (-52, -30, 27), (6, -58, 26)):
        px, py = pt(lx, ly)
        cookie(px, py, lr, rot)
    # glass outline + highlight stripe so it reads as a jar, not a frame
    stroke(body + [body[0]], 9, mix(GLASS, NAVY, 0.45))
    stroke([pt(-66, -104), pt(-78, 60)], 15, WHITE)
    base = pt(0, -122)                            # rounded jar bottom
    ell(base[0], base[1], 88, 26, mix(GLASS, NAVY, 0.30), rot=rot)
    ell(base[0], base[1], 70, 17, GLASS, rot=rot)
    # neck ring + open mouth (lower right after tilt)
    stroke([pt(-84, 96), pt(84, 96)], 16, mix(GLASS, NAVY, 0.35))
    mouth = pt(0, 126)
    ell(mouth[0], mouth[1], 76, 29, mix(GLASS, NAVY, 0.45), rot=rot)
    ell(mouth[0], mouth[1], 56, 18, C("6f4527"), rot=rot)
    cookie(mouth[0] + 16, mouth[1] + 14, 24, 0.5)  # one halfway out
    # lid dropped on the floor, forgotten
    ell(560, 958, 46, 15, RED)
    circ(560, 944, 13, RED)
    # cookie stream pouring out of the mouth into the sack
    for px, py, pr, rr in ((688, 504, 24, 0.4), (714, 480, 22, 1.2)):
        cookie(px, py, pr, rr)
    # dog paws gripping the jar
    ell(508, 448, 42, 33, FUR, rot=-0.5)
    ell(552, 532, 42, 32, FUR_D, rot=-0.4)
    for fx, fy in ((530, 430), (538, 454), (574, 514), (580, 538)):
        arc(fx, fy, 12, 14, -0.4, 1.8, 6, FUR_D)


def sack():
    # bulging sack on the counter catching the pour
    ell(715, 552, 108, 24, mix(SHADOW, COUNTER_TOP, 0.5))
    poly([(637, 458), (793, 458), (821, 538), (765, 566), (665, 566),
          (611, 538)], SACK)
    ell(715, 506, 98, 60, SACK)
    ell(715, 458, 84, 30, SACK_D)                  # open mouth
    ell(715, 454, 68, 21, C("6f4527"))
    cookie(684, 446, 26, 0.7)
    cookie(748, 444, 27, 1.9)
    arc(715, 484, 86, 40, 0.1 * math.pi, 0.9 * math.pi, 9, SACK_D)
    ell(715, 518, 68, 40, mix(SACK, WHITE, 0.18))  # sack belly
    # a cookie patch stitched on the sack
    cookie(715, 522, 25, 0.5)


def raccoon():
    # body standing on the counter
    ell(880, 548, 86, 16, mix(SHADOW, COUNTER_TOP, 0.5))
    capsule((852, 492), (842, 540), 40, GREY_D)
    capsule((908, 492), (920, 540), 40, GREY_D)
    ell(836, 546, 34, 14, GREY_D)
    ell(928, 546, 34, 14, GREY_D)
    ell(880, 452, 82, 96, GREY, rot=0.08)
    ell(872, 470, 52, 66, GREY_L, rot=0.08)
    # striped tail curling up beside the body, drawn over it to stay visible
    bez((938, 528), (1018, 478), (1010, 348), (958, 278), 50, GREY)
    for tx, ty in ((992, 446), (1002, 382), (984, 322)):
        arc(tx, ty, 27, 27, -0.6, 2.2, 16, GREY_D)
    circ(958, 278, 24, GREY_D)
    # one paw holding the sack rim open
    capsule((826, 434), (796, 458), 34, GREY)
    ell(793, 462, 25, 19, GREY_D, rot=0.4)
    # head with mask, stuffed cheeks, smug grin
    poly([(806, 252), (828, 196), (862, 238)], GREY_D)   # ears
    poly([(922, 238), (956, 196), (976, 254)], GREY_D)
    poly([(820, 244), (834, 214), (852, 240)], PINK)
    poly([(932, 240), (950, 214), (962, 246)], PINK)
    ell(891, 308, 92, 80, GREY)
    ell(826, 352, 40, 34, GREY_L)                  # bulging cheeks
    ell(956, 352, 40, 34, GREY_L)
    ell(891, 356, 52, 40, GREY_L)                  # muzzle
    poly([(802, 292), (980, 292), (966, 338), (891, 352), (816, 338)], MASK)
    # half-lidded smug eyes glancing at the loot
    for ex in (850, 928):
        ell(ex, 314, 21, 17, WHITE)
        circ(ex - 7, 318, 9, INK)
        circ(ex - 4, 314, 3, WHITE)
        arc(ex, 306, 23, 15, math.pi * 1.02, math.pi * 1.98, 9, MASK)
    ell(891, 348, 17, 12, INK)                     # nose
    arc(891, 356, 40, 30, 0.12 * math.pi, 0.88 * math.pi, 8, INK)
    cookie(848, 384, 23, 0.8)                      # cookie clamped in grin
    # big thumbs-up, drawn last so nothing covers it
    capsule((928, 462), (952, 440), 36, GREY)
    circ(956, 434, 26, GREY_D)
    capsule((950, 416), (946, 372), 23, GREY_D)    # thumb
    for fx in (938, 956, 974):
        arc(fx, 434, 9, 11, -0.5, 1.9, 5, MASK)
    # crumbs on the counter + a stray cookie rolling away
    cookie(598, 528, 20, 1.4)
    for cx, cy in ((566, 550), (640, 554), (856, 556), (700, 560)):
        circ(cx, cy, 5, COOKIE)


def sparkle(cx, cy, s, col):
    poly([(cx, cy - s), (cx + s * 0.28, cy - s * 0.28), (cx + s, cy),
          (cx + s * 0.28, cy + s * 0.28), (cx, cy + s),
          (cx - s * 0.28, cy + s * 0.28), (cx - s, cy),
          (cx - s * 0.28, cy - s * 0.28)], col)


def foreground():
    heart(150, 470, 30, HEART)
    heart(96, 540, 21, mix(HEART, WHITE, 0.25))
    heart(520, 210, 24, HEART)
    sparkle(716, 252, 24, GOLD)
    sparkle(792, 340, 18, GOLD)
    sparkle(452, 150, 20, GOLD)


def render():
    background()
    counter()
    dog()
    sack()
    jar_and_cookies()
    raccoon()
    foreground()


def downsample():
    out = bytearray(W * H * 3)
    n = SS * SS
    for y in range(H):
        for x in range(W):
            r = g = b = 0
            base = (y * SS * SW + x * SS) * 3
            for dy in range(SS):
                i = base + dy * SW * 3
                for _ in range(SS):
                    r += buf[i]
                    g += buf[i + 1]
                    b += buf[i + 2]
                    i += 3
            j = (y * W + x) * 3
            out[j] = r // n
            out[j + 1] = g // n
            out[j + 2] = b // n
    return bytes(out)


def png_bytes(rgb):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
            chunk(b"IEND", b""))


def main():
    os.umask(0o022)
    render()
    data = png_bytes(downsample())
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, mode=0o755, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as f:
        f.write(data)
    os.chmod(path, 0o644)


if __name__ == "__main__":
    main()

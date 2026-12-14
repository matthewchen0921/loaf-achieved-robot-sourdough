#!/usr/bin/env python3
"""Loaf Achieved: a flour-dusted robot's first sourdough.

Pure-stdlib Python: a tiny rasterizer (2x supersampled, scanline polygon /
ellipse fills, thick strokes, gradients, a 5x7 bitmap font) paints one
1024x1024 picture to /output/entry.png. No packages, no network, no files
read, no randomness beyond a fixed-seed speckle generator, so every run
writes byte-identical output.
"""
import math
import os
import struct
import zlib

SS = 2                      # supersampling factor
W = H = 1024
CW, CH = W * SS, H * SS
buf = bytearray(CW * CH * 3)


def C(hexs):
    return (int(hexs[1:3], 16), int(hexs[3:5], 16), int(hexs[5:7], 16))


def mix(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def span(y, x0, x1, col):
    """Solid horizontal span in supersampled coordinates."""
    if y < 0 or y >= CH:
        return
    x0 = max(0, x0)
    x1 = min(CW - 1, x1)
    if x1 < x0:
        return
    i = (y * CW + x0) * 3
    buf[i:i + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)


def rect(x, y, w, h, col):
    x0, y0 = round(x * SS), round(y * SS)
    x1, y1 = round((x + w) * SS) - 1, round((y + h) * SS) - 1
    for yy in range(y0, y1 + 1):
        span(yy, x0, x1, col)


def ellipse(cx, cy, rx, ry, col):
    y0, y1 = math.floor((cy - ry) * SS), math.ceil((cy + ry) * SS)
    for yy in range(y0, y1 + 1):
        dy = (yy / SS - cy) / ry
        if abs(dy) >= 1:
            continue
        dx = rx * math.sqrt(1 - dy * dy)
        span(yy, round((cx - dx) * SS), round((cx + dx) * SS), col)


def polygon(pts, col):
    """Scanline fill of a simple polygon (points in 1024-space)."""
    ys = [p[1] for p in pts]
    y0, y1 = math.floor(min(ys) * SS), math.ceil(max(ys) * SS)
    n = len(pts)
    for yy in range(y0, y1 + 1):
        y = yy / SS
        nodes = []
        for i in range(n):
            x1, y1p = pts[i]
            x2, y2p = pts[(i + 1) % n]
            if (y1p <= y < y2p) or (y2p <= y < y1p):
                nodes.append(x1 + (y - y1p) * (x2 - x1) / (y2p - y1p))
        nodes.sort()
        for i in range(0, len(nodes) - 1, 2):
            span(yy, round(nodes[i] * SS), round(nodes[i + 1] * SS), col)


def rrect(x, y, w, h, r, col):
    rect(x + r, y, w - 2 * r, h, col)
    rect(x, y + r, w, h - 2 * r, col)
    for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                   (x + r, y + h - r), (x + w - r, y + h - r)):
        ellipse(cx, cy, r, r, col)


def thick(pts, width, col):
    """Thick polyline: filled circles stamped along each segment."""
    r = width / 2
    for i in range(len(pts) - 1):
        x1, y1 = pts[i]
        x2, y2 = pts[i + 1]
        steps = max(1, int(math.hypot(x2 - x1, y2 - y1) / (r * 0.55)))
        for s in range(steps + 1):
            t = s / steps
            ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, r, col)


def bez(p0, p1, p2, p3, n=28):
    out = []
    for i in range(n + 1):
        t = i / n
        u = 1 - t
        out.append((u**3 * p0[0] + 3 * u * u * t * p1[0] +
                    3 * u * t * t * p2[0] + t**3 * p3[0],
                    u**3 * p0[1] + 3 * u * u * t * p1[1] +
                    3 * u * t * t * p2[1] + t**3 * p3[1]))
    return out


def blob(cx, cy, rx, ry, wobble, phase=0.0):
    pts = []
    for i in range(48):
        a = 2 * math.pi * i / 48
        w = 1 + sum(amp * math.sin(k * a + phase) for k, amp in wobble)
        pts.append((cx + rx * w * math.cos(a), cy + ry * w * math.sin(a)))
    return pts


def arc(cx, cy, rx, ry, a0, a1, width, col):
    pts = [(cx + rx * math.cos(a0 + (a1 - a0) * i / 24),
            cy + ry * math.sin(a0 + (a1 - a0) * i / 24)) for i in range(25)]
    thick(pts, width, col)


class Rng:
    def __init__(self, seed):
        self.s = seed

    def next(self):
        self.s = (self.s * 1103515245 + 12345) & 0x7FFFFFFF
        return self.s / 0x7FFFFFFF

    def range(self, a, b):
        return a + (b - a) * self.next()


# 5x7 bitmap font, only the glyphs this picture needs.
FONT = {
    "A": "01110 10001 10001 11111 10001 10001 10001",
    "C": "01110 10001 10000 10000 10000 10001 01110",
    "D": "11100 10010 10001 10001 10001 10010 11100",
    "E": "11111 10000 10000 11110 10000 10000 11111",
    "F": "11111 10000 10000 11110 10000 10000 10000",
    "H": "10001 10001 10001 11111 10001 10001 10001",
    "I": "01110 00100 00100 00100 00100 00100 01110",
    "L": "10000 10000 10000 10000 10000 10000 11111",
    "M": "10001 11011 10101 10101 10001 10001 10001",
    "O": "01110 10001 10001 10001 10001 10001 01110",
    "U": "10001 10001 10001 10001 10001 10001 01110",
    "V": "10001 10001 10001 10001 10001 01010 00100",
    "1": "00100 01100 00100 00100 00100 00100 01110",
    "!": "00100 00100 00100 00100 00100 00000 00100",
    " ": "00000 00000 00000 00000 00000 00000 00000",
}


def text(s, cx, cy, scale, col):
    """Centred bitmap text; scale = pixels per font cell (1024-space)."""
    w = len(s) * 6 * scale - scale
    x = cx - w / 2
    y = cy - 3.5 * scale
    for ch in s:
        rows = FONT[ch].split()
        for r, row in enumerate(rows):
            for c, bit in enumerate(row):
                if bit == "1":
                    rect(x + c * scale, y + r * scale, scale, scale, col)
        x += 6 * scale


# ---------------------------------------------------------------- palette
WALL_TOP, WALL_BOT = C("#f6c98f"), C("#f9e3bd")
TILE, TILE_LINE = C("#a8c3a2"), C("#93b18c")
WOOD_TOP, WOOD_FRONT, WOOD_DARK = C("#c98d55"), C("#a96f3d"), C("#8a5730")
CREAM, FLOUR, FLOUR_SH = C("#fff6e6"), C("#fffdf6"), C("#eadfc8")
MINT, MINT_DK, MINT_LT = C("#7fc8bc"), C("#4f9a8e"), C("#b7e6dc")
FACE, INK = C("#33424a"), C("#26333a")
AMBER, AMBER_LT = C("#ffb340"), C("#ffd98a")
PINK, CORAL = C("#f6a08e"), C("#e2704e")
CRUST, CRUST_DK, CRUST_LT = C("#c97e35"), C("#9c5a1f"), C("#e8ab5e")
SAGE_DK, TERRA = C("#6f8f66"), C("#c96f4a")
STEEL, STEEL_DK = C("#c9d4d6"), C("#8fa3a8")


def kitchen():
    # warm wall, vertical gradient
    for yy in range(CH):
        t = yy / CH
        col = mix(WALL_TOP, WALL_BOT, min(1.0, t * 1.25))
        span(yy, 0, CW - 1, col)
    # soft morning glow, stepped rings behind the hero
    for r, col in ((470, C("#f9dcab")), (400, C("#fbe5ba")),
                   (330, C("#fcecc9"))):
        ellipse(512, 470, r, r * 0.92, col)
    # arched window, left
    polygon([(86, 500), (86, 240)] +
            [(86 + 105 + 105 * math.cos(math.pi + math.pi * i / 20),
              240 + 105 * math.sin(math.pi + math.pi * i / 20))
             for i in range(21)] +
            [(296, 500)], C("#8a5a36"))
    polygon([(102, 486), (102, 248)] +
            [(191 + 89 * math.cos(math.pi + math.pi * i / 20),
              248 + 89 * math.sin(math.pi + math.pi * i / 20))
             for i in range(21)] +
            [(280, 486)], C("#ffe9b8"))
    ellipse(150, 235, 34, 34, C("#ffd873"))          # sun
    polygon([(102, 486), (102, 400), (180, 350), (280, 420), (280, 486)],
            C("#b7d3a4"))                            # hills
    rect(185, 165, 12, 321, C("#8a5a36"))            # mullions
    rect(102, 330, 178, 12, C("#8a5a36"))
    rect(70, 492, 242, 20, WOOD_DARK)                # sill
    # little plant on the sill
    polygon([(238, 492), (246, 452), (282, 452), (290, 492)], TERRA)
    for dx, dy, r in ((-16, -26, 17), (4, -40, 20), (22, -24, 16)):
        ellipse(264 + dx, 452 + dy, r, r * 0.8, SAGE_DK)
    # shelf with jars, right (kept small and high: no clutter near the joke)
    rect(756, 252, 216, 16, WOOD_DARK)
    rect(772, 268, 14, 30, WOOD_DARK)
    rect(942, 268, 14, 30, WOOD_DARK)
    for x, w, h, col in ((776, 44, 62, C("#e8b04b")), (836, 38, 48, TERRA),
                         (888, 46, 70, C("#d9e4d0"))):
        rrect(x, 252 - h, w, h, 8, col)
        rect(x + 4, 252 - h - 10, w - 8, 12, WOOD_DARK)
    # hanging ladle + whisk under the shelf
    thick([(800, 300), (800, 356)], 7, STEEL_DK)
    ellipse(800, 372, 17, 21, STEEL)
    thick([(920, 300), (920, 338)], 7, STEEL_DK)
    for dx in (-14, -5, 5, 14):
        arc(920 + dx * 0.4, 362, abs(dx) + 6, 26, -1.2, 1.2 + 3.14, 3.5,
            STEEL_DK)
    # bunting across the top corners
    for x0, x1, sag in ((0, 330, 46), (694, 1024, 46)):
        pts = [(x0 + (x1 - x0) * i / 24,
                26 + sag * math.sin(math.pi * i / 24)) for i in range(25)]
        thick(pts, 4, C("#a96f3d"))
        for i in range(1, 6):
            t = i / 6
            bx = x0 + (x1 - x0) * t
            by = 26 + sag * math.sin(math.pi * t)
            col = (CORAL, C("#e8b04b"), MINT, PINK, SAGE_DK)[i % 5]
            polygon([(bx - 24, by), (bx + 24, by), (bx, by + 52)], col)
    # sage tile band behind the counter
    rect(0, 612, 1024, 168, TILE)
    for x in range(0, 1025, 128):
        rect(x, 612, 5, 168, TILE_LINE)
    rect(0, 692, 1024, 5, TILE_LINE)
    rect(0, 612, 1024, 8, TILE_LINE)


def counter():
    # counter top (perspective slab) and front
    polygon([(0, 780), (1024, 780), (1024, 856), (0, 856)], WOOD_TOP)
    rect(0, 856, 1024, 168, WOOD_FRONT)
    rect(0, 856, 1024, 10, WOOD_DARK)
    for x in range(64, 1024, 128):                   # plank seams, front
        rect(x, 866, 4, 158, WOOD_DARK)
    rng = Rng(7)
    for _ in range(46):                              # grain on the top
        x, y = rng.range(10, 960), rng.range(788, 848)
        thick([(x, y), (x + rng.range(24, 70), y + rng.range(-2, 2))],
              2.5, C("#b57e46"))
    # flour dusting spread over the worktop
    for cx, cy, rx, ry in ((300, 826, 210, 26), (560, 838, 250, 24),
                           (800, 824, 170, 22)):
        ellipse(cx, cy, rx, ry, C("#f3e3c2"))
    for cx, cy, rx, ry in ((330, 822, 150, 18), (590, 834, 180, 17),
                           (790, 820, 110, 15)):
        ellipse(cx, cy, rx, ry, FLOUR_SH)
    # tipped flour bag, left, spilling its pile
    polygon([(96, 838), (110, 726), (196, 706), (238, 748), (226, 838)],
            C("#e9d9b8"))
    polygon([(110, 726), (196, 706), (238, 748), (196, 764), (128, 758)],
            C("#f7ecd2"))
    polygon([(150, 700), (196, 688), (214, 712), (168, 724)], C("#d9c49a"))
    ellipse(168, 796, 34, 30, TERRA)                 # bag label roundel
    ellipse(168, 796, 24, 20, CREAM)
    thick([(154, 806), (168, 782), (182, 806)], 5, CRUST)   # wheat mark
    ellipse(268, 842, 74, 17, FLOUR)                 # spilled pile
    ellipse(268, 836, 46, 13, C("#ffffff"))
    # starter jar, right: bubbly mother, label "MUM"
    rrect(828, 700, 104, 138, 16, C("#e6efe9"))
    rrect(836, 748, 88, 82, 12, C("#f2d492"))
    for dx, dy, r in ((18, 20, 9), (46, 12, 12), (72, 24, 8), (32, 40, 7),
                      (62, 46, 10)):
        ellipse(836 + dx, 748 + dy, r, r * 0.75, C("#f9e7b8"))
    rect(828, 686, 104, 20, TERRA)                   # cloth lid
    thick([(828, 706), (932, 706)], 5, C("#a9502f"))
    rrect(848, 776, 64, 40, 6, CREAM)
    text("MUM", 880, 797, 4.4, CORAL)
    # (rolling pin is drawn in finishing(), over the robot's shadow)
    # wooden sign on the counter front: the punchline
    rrect(282, 892, 460, 104, 18, C("#7c4f28"))
    rrect(296, 904, 432, 80, 12, C("#96652f"))
    for x in (322, 702):
        ellipse(x, 944, 7, 7, C("#5d3b1d"))
    text("LOAF ACHIEVED!", 512, 945, 7.2, C("#ffe9b8"))


def star(cx, cy, r, col):
    polygon([(cx, cy - r), (cx + r * 0.22, cy - r * 0.22), (cx + r, cy),
             (cx + r * 0.22, cy + r * 0.22), (cx, cy + r),
             (cx - r * 0.22, cy + r * 0.22), (cx - r, cy),
             (cx - r * 0.22, cy - r * 0.22)], col)


def heart(cx, cy, s, col):
    ellipse(cx - s * 0.42, cy - s * 0.28, s * 0.48, s * 0.48, col)
    ellipse(cx + s * 0.42, cy - s * 0.28, s * 0.48, s * 0.48, col)
    polygon([(cx - s * 0.86, cy - s * 0.05), (cx + s * 0.86, cy - s * 0.05),
             (cx, cy + s)], col)


def handprint(cx, cy, s, col, flip=1):
    ellipse(cx, cy, s * 0.55, s * 0.65, col)
    for i, dx in enumerate((-0.55, -0.2, 0.18, 0.52)):
        ellipse(cx + flip * dx * s, cy - s * (0.95 - abs(dx) * 0.35),
                s * 0.17, s * 0.34, col)
    ellipse(cx + flip * s * 0.72, cy + s * 0.1, s * 0.17, s * 0.3, col)


def puff(cx, cy, s, col=FLOUR):
    for dx, dy, r in ((-0.7, 0.15, 0.55), (-0.25, -0.3, 0.7),
                      (0.3, -0.35, 0.75), (0.75, 0.1, 0.55),
                      (0.05, 0.25, 0.8)):
        ellipse(cx + dx * s, cy + dy * s, r * s, r * s * 0.78, col)


def robot():
    # soft shadow on the worktop (stepped solid rings)
    for rx, col in ((215, C("#c79a63")), (180, C("#bb8c55")),
                    (145, C("#b07f49"))):
        ellipse(512, 852, rx, 26, col)
    # legs: left planted, right sliding away in the flour
    thick([(468, 788), (452, 836)], 34, MINT_DK)
    thick([(556, 788), (618, 824)], 34, MINT_DK)
    ellipse(446, 850, 44, 17, CORAL)                 # shoes
    ellipse(446, 843, 40, 14, C("#ef8a68"))
    ellipse(640, 840, 44, 17, CORAL)
    ellipse(640, 833, 40, 14, C("#ef8a68"))
    for r in (58, 76):                               # skid arcs in flour
        arc(640, 848, r, r * 0.3, 3.4, 5.6, 5, FLOUR)
    # arms raised in a straining V (drawn before body so shoulders tuck in)
    for sx, ex, hx in ((424, 322, 374), (600, 702, 650)):
        thick([(sx, 676), (ex, 556), (hx, 404)], 40, MINT_DK)
        thick([(sx, 676), (ex, 556), (hx, 404)], 27, MINT)
        ellipse(ex, 556, 24, 24, STEEL)              # elbow joint
        ellipse(ex, 556, 11, 11, STEEL_DK)
        for t in (0.32, 0.55, 0.78):                 # segment rings
            x = ex + (hx - ex) * t
            y = 556 + (404 - 556) * t
            ellipse(x, y, 17, 17, MINT_LT)
    # body: mint enamel, wider at the base
    polygon(blob(512, 722, 118, 96, [(2, 0.03)], 1.2), MINT_DK)
    polygon(blob(512, 716, 112, 92, [(2, 0.03)], 1.2), MINT)
    ellipse(466, 668, 46, 30, MINT_LT)               # enamel shine
    # apron, dusted white, with a heart pocket
    polygon([(446, 648), (578, 648), (602, 806), (422, 806)], CREAM)
    polygon([(446, 648), (578, 648), (586, 706), (438, 706)], C("#f3e3c2"))
    thick([(462, 648), (486, 614)], 13, CREAM)       # straps
    thick([(562, 648), (538, 614)], 13, CREAM)
    rrect(470, 736, 84, 58, 10, C("#f3e3c2"))
    heart(512, 764, 17, CORAL)
    handprint(466, 716, 21, FLOUR, flip=1)           # flour handprints
    handprint(566, 700, 17, FLOUR, flip=-1)
    puff(512, 818, 34)                               # flour along the hem
    # neck + head shell
    rect(486, 600, 52, 34, STEEL_DK)
    ellipse(356, 522, 26, 40, MINT_DK)               # ear caps
    ellipse(668, 522, 26, 40, MINT_DK)
    ellipse(356, 522, 13, 24, AMBER)
    ellipse(668, 522, 13, 24, AMBER)
    polygon(blob(512, 516, 152, 130, [(2, 0.02), (3, 0.012)], 0.6), MINT_DK)
    polygon(blob(512, 510, 148, 126, [(2, 0.02), (3, 0.012)], 0.6), MINT)
    ellipse(438, 428, 62, 30, MINT_LT)               # shell shine
    # face screen
    rrect(398, 440, 228, 158, 62, FACE)
    rrect(410, 450, 204, 138, 54, C("#3d525c"))
    # left eye: wide, glowing, hopeful
    ellipse(462, 516, 34, 34, C("#6b5a33"))
    ellipse(462, 516, 27, 27, AMBER)
    ellipse(462, 520, 15, 17, INK)
    ellipse(452, 506, 8, 8, C("#ffffff"))
    ellipse(472, 528, 4.5, 4.5, AMBER_LT)
    # right eye: squinting with pride (happy arc, still glowing)
    arc(564, 524, 27, 22, math.pi * 1.08, math.pi * 1.92, 15, C("#6b5a33"))
    arc(564, 524, 27, 22, math.pi * 1.08, math.pi * 1.92, 9, AMBER)
    # brows: one up in hope, one scrunched
    thick([(434, 472), (466, 460), (492, 468)], 9, AMBER_LT)
    thick([(538, 478), (566, 486), (592, 476)], 9, AMBER_LT)
    # open proud grin with tongue
    polygon([(476, 556)] +
            [(512 + 38 * math.cos(math.pi * i / 16),
              556 + 30 * math.sin(math.pi * i / 16)) for i in range(17)] +
            [(548, 556)], C("#7c3b2e"))
    ellipse(512, 578, 20, 10, PINK)
    rect(484, 552, 56, 9, C("#ffffff"))              # top teeth
    # rosy cheeks, one dusted with flour
    ellipse(428, 556, 20, 13, PINK)
    ellipse(598, 556, 20, 13, PINK)
    puff(606, 540, 26)
    puff(512, 446, 30)                               # flour on the brow line
    # tilted chef hat, knocked sideways by the effort
    polygon(blob(348, 438, 70, 44, [(3, 0.1)], 2.0), FLOUR_SH)
    polygon(blob(342, 428, 68, 43, [(3, 0.1)], 2.0), FLOUR)
    polygon([(292, 462), (392, 434), (402, 468), (302, 496)], CREAM)
    polygon([(292, 462), (392, 434), (396, 450), (296, 478)], C("#f3e3c2"))
    puff(300, 402, 26)                               # flour burst off the hat
    star(742, 286, 13, AMBER_LT)


def loaf_and_board():
    # steam curls and a heart rising off the crust
    for x, flip in ((430, 1), (540, -1)):
        pts = (bez((x, 168), (x + 26 * flip, 132), (x - 24 * flip, 108),
                   (x + 6 * flip, 74)) )
        thick(pts, 9, C("#ffffff"))
        thick(pts, 4.5, C("#f3e3c2"))
    heart(486, 96, 17, PINK)
    star(330, 210, 17, AMBER_LT)
    star(716, 168, 14, AMBER_LT)
    star(648, 118, 11, C("#ffffff"))
    # the loaf: proud dome on the left, sagging droop spilling right
    outline = (
        bez((322, 366), (306, 272), (372, 208), (468, 196)) +
        bez((468, 196), (566, 184), (648, 214), (696, 272)) +
        bez((696, 272), (736, 322), (742, 386), (706, 420)) +   # the droop
        bez((706, 420), (676, 444), (636, 424), (618, 392)) +
        bez((618, 392), (520, 374), (410, 372), (322, 366)))
    polygon(outline, CRUST_DK)
    inner = [(512 + (x - 512) * 0.965, 300 + (y - 300) * 0.95)
             for x, y in outline]
    polygon(inner, CRUST)
    # baked shading: pale shoulder, dark belly band
    polygon(blob(452, 262, 118, 62, [(2, 0.05)], 0.4), CRUST_LT)
    polygon(blob(690, 356, 44, 58, [(2, 0.06)], 1.1), C("#b96f2a"))
    belly = (bez((336, 356), (470, 340), (580, 348), (640, 378)) +
             bez((640, 378), (520, 366), (420, 366), (336, 356)))
    polygon(belly, C("#a86424"))
    # flour dusting across the top, heavier where it leaned
    for cx, cy, rx, ry, ph in ((420, 232, 62, 19, 0.7), (540, 218, 54, 16, 2.1),
                               (632, 250, 40, 14, 4.0), (382, 272, 36, 13, 1.3),
                               (486, 246, 34, 11, 5.2)):
        polygon(blob(cx, cy, rx, ry, [(3, 0.16), (5, 0.08)], ph),
                C("#eed3a4"))
    for cx, cy, rx, ry, ph in ((438, 228, 34, 11, 1.9), (550, 216, 28, 9, 0.2)):
        polygon(blob(cx, cy, rx, ry, [(3, 0.18)], ph), C("#f7e8c8"))
    # the score: a pale slash with a crisp lifted ear
    slash = bez((372, 300), (452, 258), (548, 246), (626, 272))
    thick(slash, 17, C("#f2d492"))
    thick(slash, 8, C("#f9e7b8"))
    ear = (bez((398, 288), (478, 240), (566, 234), (624, 262)) +
           bez((624, 262), (540, 252), (460, 264), (398, 288)))
    polygon(ear, C("#8a4f18"))
    thick(bez((410, 282), (486, 240), (562, 238), (612, 260)), 5,
          C("#6f3f10"))
    # cracks and blisters on the crust
    rng = Rng(23)
    for _ in range(26):
        x, y = rng.range(350, 690), rng.range(230, 350)
        if ((x - 512) / 205) ** 2 + ((y - 292) / 92) ** 2 < 0.92:
            ellipse(x, y, rng.range(3, 7), rng.range(2, 4),
                    C("#a86424") if rng.next() < 0.5 else CRUST_LT)
    # wooden board, tilted under the load, drawn over the loaf's base
    polygon([(258, 384), (756, 350), (766, 388), (268, 424)], WOOD_DARK)
    polygon([(258, 384), (756, 350), (760, 372), (262, 406)], WOOD_TOP)
    for t in (0.25, 0.5, 0.75):
        thick([(268 + 10 * t, 384 + 22 * t), (752 + 8 * t, 352 + 20 * t)],
              3, C("#b57e46"))
    ellipse(770, 368, 20, 15, WOOD_DARK)             # board handle knob
    ellipse(770, 368, 9, 6, C("#5d3b1d"))
    # droop tip re-drawn over the board edge: it really is sliding off
    polygon(blob(714, 416, 46, 56, [(2, 0.07), (3, 0.05)], 0.9), CRUST_DK)
    polygon(blob(712, 412, 42, 52, [(2, 0.07), (3, 0.05)], 0.9), CRUST)
    polygon(blob(700, 398, 29, 36, [(2, 0.08)], 0.9), C("#b96f2a"))
    ellipse(692, 374, 19, 10, C("#eed3a4"))
    thick(bez((742, 448), (738, 478), (726, 492), (716, 486)), 13, CRUST)
    ellipse(714, 488, 9, 11, CRUST_LT)              # one drip about to fall
    # hands gripping the underside, fingers curled round the edge
    for hx, hy in ((374, 412), (650, 392)):
        ellipse(hx, hy, 27, 22, MINT)
        ellipse(hx, hy, 27, 22, MINT)
        for dx in (-18, -6, 6, 18):
            thick([(hx + dx, hy - 14), (hx + dx, hy - 30)], 11, MINT_DK)
            ellipse(hx + dx, hy - 32, 6, 6, MINT_LT)
        puff(hx + 16, hy + 12, 17)                   # flour off the fingers
    # crumbs tumbling from the droop
    for x, y, r in ((742, 452, 7), (722, 492, 5), (756, 516, 6),
                    (700, 540, 4)):
        ellipse(x, y, r, r * 0.8, CRUST_LT)
        ellipse(x - 2, y - 2, r * 0.45, r * 0.35, C("#f2d492"))


def finishing():
    # rolling pin, right foreground, flour-dusted
    thick([(596, 868), (724, 856)], 27, C("#dfae72"))
    thick([(572, 870), (600, 868)], 12, WOOD_DARK)
    thick([(718, 857), (748, 854)], 12, WOOD_DARK)
    thick([(610, 860), (712, 849)], 6, C("#f0c48c"))
    ellipse(652, 858, 30, 7, FLOUR)
    # flour cloud puffs at the robot's sides and feet
    puff(296, 812, 36)
    puff(730, 810, 33)
    puff(316, 470, 30)
    puff(712, 452, 27)
    # airborne flour motes, denser near the hero
    rng = Rng(41)
    for _ in range(150):
        x = 512 + (rng.next() + rng.next() - 1) * 470
        y = 470 + (rng.next() + rng.next() - 1) * 400
        r = rng.range(1.6, 4.2)
        ellipse(x, y, r, r, C("#ffffff"))
    # flour footprints trailing across the counter
    for x, y, a in ((300, 846, 0.4), (356, 836, -0.3), (700, 848, 0.3),
                    (756, 838, -0.4)):
        ellipse(x, y, 15, 8, FLOUR)
        for dx in (-9, -3, 3, 9):
            ellipse(x + dx, y - 9 + abs(dx) * 0.3, 3.4, 3.4, FLOUR)
    # corners stay clean; the stepped glow already frames the scene


def downsample():
    out = bytearray(W * H * 3)
    for y in range(H):
        r0 = (2 * y) * CW * 3
        r1 = r0 + CW * 3
        o = y * W * 3
        for x in range(W):
            i = r0 + 6 * x
            j = r1 + 6 * x
            out[o] = (buf[i] + buf[i + 3] + buf[j] + buf[j + 3] + 2) >> 2
            out[o + 1] = (buf[i + 1] + buf[i + 4] + buf[j + 1] +
                          buf[j + 4] + 2) >> 2
            out[o + 2] = (buf[i + 2] + buf[i + 5] + buf[j + 2] +
                          buf[j + 5] + 2) >> 2
            o += 3
    return out


def write_png(path, pixels):
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]

    def chunk(kind, data):
        c = struct.pack(">I", len(data)) + kind + data
        return c + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


def main():
    kitchen()
    counter()
    robot()
    loaf_and_board()
    finishing()
    os.makedirs("/output", exist_ok=True)
    write_png("/output/entry.png", downsample())


if __name__ == "__main__":
    main()

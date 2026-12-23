"""Shiba Inu barista pouring latte art (program/v1).

Pure standard library: a scanline rasterizer draws the scene at 2x and
box-downsamples to 1024x1024 for antialiasing, then a hand-rolled PNG
encoder writes entry.png into MAKEFUN_OUTPUT_DIR (default /output).
"""

import math
import os
import struct
import zlib

W = H = 1024
SS = 2  # supersampling factor
SW, SH = W * SS, H * SS

buf = bytearray(SW * SH * 3)


def _blend_span(y, x0, x1, rgb, alpha):
    if y < 0 or y >= SH:
        return
    x0 = max(0, x0)
    x1 = min(SW - 1, x1)
    if x1 < x0:
        return
    base = (y * SW + x0) * 3
    if alpha >= 255:
        span = bytes(rgb) * (x1 - x0 + 1)
        buf[base:base + len(span)] = span
    else:
        inv = 255 - alpha
        r, g, b = rgb
        i = base
        for _ in range(x0, x1 + 1):
            buf[i] = (r * alpha + buf[i] * inv) // 255
            buf[i + 1] = (g * alpha + buf[i + 1] * inv) // 255
            buf[i + 2] = (b * alpha + buf[i + 2] * inv) // 255
            i += 3


def poly(points, rgb, alpha=255):
    """Scanline polygon fill; points in 1024-space."""
    pts = [(x * SS, y * SS) for x, y in points]
    ys = [p[1] for p in pts]
    y0, y1 = max(0, int(min(ys))), min(SH - 1, int(max(ys)))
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
            _blend_span(y, int(xs[i]), int(xs[i + 1]), rgb, alpha)


def ellipse(cx, cy, rx, ry, rgb, alpha=255, rot=0.0):
    pts = []
    steps = 72
    cr, sr = math.cos(rot), math.sin(rot)
    for i in range(steps):
        a = 2 * math.pi * i / steps
        ex, ey = rx * math.cos(a), ry * math.sin(a)
        pts.append((cx + ex * cr - ey * sr, cy + ex * sr + ey * cr))
    poly(pts, rgb, alpha)


def circle(cx, cy, r, rgb, alpha=255):
    ellipse(cx, cy, r, r, rgb, alpha)


def rrect(x0, y0, x1, y1, rad, rgb, alpha=255):
    pts = []
    for cx, cy, a0 in ((x1 - rad, y0 + rad, -90), (x1 - rad, y1 - rad, 0),
                       (x0 + rad, y1 - rad, 90), (x0 + rad, y0 + rad, 180)):
        for i in range(13):
            a = math.radians(a0 + 90 * i / 12)
            pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
    poly(pts, rgb, alpha)


def bez(p0, p1, p2, steps=24):
    out = []
    for i in range(steps + 1):
        t = i / steps
        u = 1 - t
        out.append((u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
                    u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1]))
    return out


def bez3(p0, p1, p2, p3, steps=32):
    out = []
    for i in range(steps + 1):
        t = i / steps
        u = 1 - t
        out.append((u ** 3 * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3 * p3[0],
                    u ** 3 * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3 * p3[1]))
    return out


def thick_line(points, width, rgb, alpha=255):
    """Polyline stroked with round joints (capsules per segment)."""
    r = width / 2
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / length * r, dx / length * r
        poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
              (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], rgb, alpha)
        circle(x1, y1, r, rgb, alpha)
    circle(points[-1][0], points[-1][1], r, rgb, alpha)


def heart(cx, cy, s, rgb, alpha=255):
    pts = []
    for i in range(64):
        t = 2 * math.pi * i / 64
        x = 16 * math.sin(t) ** 3
        y = 13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)
        pts.append((cx + x * s / 16, cy - y * s / 16))
    poly(pts, rgb, alpha)


def vgrad(y0, y1, top, bottom):
    for y in range(int(y0 * SS), min(SH, int(y1 * SS))):
        t = (y / SS - y0) / max(1.0, y1 - y0)
        rgb = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        _blend_span(y, 0, SW - 1, rgb, 255)


# ---------------------------------------------------------------- palette
CREAM = (247, 232, 208)
ORANGE = (232, 148, 68)
ORANGE_D = (205, 118, 44)
INK = (58, 40, 30)
TEAL = (46, 125, 116)
TEAL_D = (35, 99, 92)
RED = (196, 62, 52)
PINK = (244, 164, 150)
WOOD = (138, 90, 59)
WOOD_D = (110, 68, 42)
COFFEE = (107, 63, 34)
WHITE = (255, 252, 246)


def draw():
    # ---- cafe wall + floor of light
    vgrad(0, 770, (246, 228, 199), (233, 203, 164))
    # wainscot line
    poly([(0, 700), (1024, 700), (1024, 712), (0, 712)], (214, 178, 132))

    # ---- arched window, left
    arch = bez((78, 300), (78, 96), (205, 84)) + bez((205, 84), (332, 96), (332, 300))
    poly(arch + [(332, 580), (78, 580)], WOOD_D)
    arch_in = bez((98, 300), (98, 118), (205, 106)) + bez((205, 106), (312, 118), (312, 300))
    poly(arch_in + [(312, 560), (98, 560)], (178, 216, 232))
    poly(arch_in + [(312, 560), (98, 560)], (255, 240, 200), alpha=70)
    circle(258, 190, 34, (255, 214, 110))                      # sun
    ellipse(160, 215, 46, 17, WHITE, alpha=220)                # clouds
    ellipse(196, 202, 34, 14, WHITE, alpha=220)
    ellipse(140, 320, 38, 13, WHITE, alpha=180)
    # rooftops silhouette
    poly([(98, 560), (98, 470), (150, 430), (205, 470), (205, 560)], (150, 128, 120))
    poly([(205, 560), (205, 495), (258, 458), (312, 495), (312, 560)], (132, 110, 104))
    rrect(128, 492, 152, 524, 4, (255, 226, 150))
    rrect(238, 508, 262, 540, 4, (255, 226, 150))
    # window mullions
    thick_line([(205, 108), (205, 560)], 12, WOOD_D)
    thick_line([(98, 340), (312, 340)], 12, WOOD_D)
    rrect(66, 572, 344, 596, 8, WOOD)                          # sill
    # little plant on the sill
    poly([(128, 572), (140, 528), (176, 528), (188, 572)], (188, 96, 64))
    for ang, ln in ((-0.9, 44), (-0.45, 56), (0.0, 62), (0.45, 56), (0.9, 44)):
        ex = 158 + ln * math.sin(ang)
        ey = 528 - ln * math.cos(ang)
        thick_line(bez((158, 530), (158 + 14 * math.sin(ang), 500), (ex, ey)), 9, (86, 150, 92))
    # sunlight spill
    poly([(120, 596), (330, 596), (560, 1024), (240, 1024)], (255, 236, 180), alpha=46)

    # ---- menu board, right
    rrect(692, 74, 968, 338, 18, WOOD_D)
    rrect(708, 90, 952, 322, 12, (47, 64, 56))
    thick_line([(748, 138), (912, 138)], 7, (240, 238, 220))
    heart(830, 116, 17, (240, 238, 220))
    for i, (yy, w1, w2) in enumerate(((176, 118, 44), (216, 96, 44), (256, 132, 44))):
        thick_line([(744, yy), (744 + w1, yy)], 8, (226, 230, 214), alpha=225)
        thick_line([(916 - w2, yy), (916, yy)], 8, (226, 230, 214), alpha=225)
        circle(728, yy, 5, (240, 200, 120))
    # chalk cup doodle
    thick_line([(788, 292), (872, 292), (862, 316), (798, 316), (788, 292)], 5, (226, 230, 214))
    thick_line(bez((872, 296), (896, 298), (884, 314)), 5, (226, 230, 214))

    # ---- shelf with cups + bean jar
    rrect(684, 452, 960, 472, 6, WOOD)
    poly([(706, 472), (706, 502), (736, 472)], WOOD_D)
    poly([(908, 472), (938, 502), (938, 472)], WOOD_D)
    for cx, col in ((736, RED), (806, TEAL), (876, (232, 170, 66))):
        poly([(cx - 26, 408), (cx + 26, 408), (cx + 20, 450), (cx - 20, 450)], col)
        thick_line(bez((cx + 26, 416), (cx + 46, 424), (cx + 22, 442)), 7, col)
    rrect(912, 388, 952, 452, 8, (210, 226, 228), alpha=200)   # jar glass
    for bx, by in ((924, 432), (940, 424), (928, 412), (942, 442), (920, 446)):
        ellipse(bx, by, 8, 6, COFFEE, rot=0.6)
    rrect(908, 378, 956, 392, 5, WOOD_D)

    # ---- pendant lamps
    for lx in (452, 612):
        thick_line([(lx, 0), (lx, 118)], 6, INK)
        poly([(lx - 52, 168), (lx + 52, 168), (lx + 20, 112), (lx - 20, 112)], (196, 148, 74))
        poly([(lx - 52, 168), (lx + 52, 168), (lx + 44, 156), (lx - 44, 156)], (168, 122, 54))
        circle(lx, 182, 17, (255, 222, 130))
        circle(lx, 182, 64, (255, 224, 150), alpha=42)

    # ---- counter
    poly([(0, 762), (1024, 762), (1024, 1024), (0, 1024)], WOOD)
    poly([(0, 742), (1024, 742), (1024, 780), (0, 780)], (169, 113, 75))
    thick_line([(0, 780), (1024, 780)], 6, WOOD_D)
    for x in range(64, 1024, 128):
        thick_line([(x, 792), (x, 1024)], 5, WOOD_D, alpha=140)

    # ============================================================ shiba
    # tail curl peeking right of the body
    thick_line(bez3((688, 742), (782, 716), (792, 606), (724, 578)), 54, ORANGE)
    thick_line(bez3((724, 578), (700, 566), (684, 584), (690, 606)), 40, CREAM)

    # body
    ellipse(512, 806, 238, 252, ORANGE)
    ellipse(512, 846, 168, 196, (240, 166, 92))

    # ears (behind head): short, wide shiba triangles
    for sgn in (-1, 1):
        tip = (512 + sgn * 178, 138)
        ear = (bez((512 + sgn * 196, 348), (512 + sgn * 216, 232), tip)
               + bez(tip, (512 + sgn * 96, 216), (512 + sgn * 66, 322)))
        poly(ear, ORANGE)
        inner = (bez((512 + sgn * 168, 322), (512 + sgn * 184, 242), (512 + sgn * 168, 184))
                 + bez((512 + sgn * 168, 184), (512 + sgn * 108, 240), (512 + sgn * 96, 308)))
        poly(inner, PINK)

    # head
    ellipse(512, 428, 222, 204, ORANGE)
    # cream cheeks + muzzle (shiba urajiro)
    ellipse(396, 516, 104, 92, CREAM)
    ellipse(628, 516, 104, 92, CREAM)
    ellipse(512, 548, 128, 92, CREAM)
    ellipse(512, 640, 150, 62, CREAM)

    # brows: focused, angled toward the cup
    thick_line(bez((378, 382), (416, 362), (458, 378)), 15, ORANGE_D)
    thick_line(bez((566, 378), (608, 362), (646, 382)), 15, ORANGE_D)
    # eyes glancing down-right at the pour
    for ex in (420, 604):
        ellipse(ex, 446, 30, 38, WHITE)
        ellipse(ex + 11, 458, 19, 26, INK)
        circle(ex + 17, 448, 7, WHITE)
        thick_line(bez((ex - 30, 438), (ex, 408), (ex + 30, 438)), 10, INK)
    # blush
    ellipse(352, 520, 34, 19, PINK, alpha=150)
    ellipse(672, 520, 34, 19, PINK, alpha=150)
    # nose + mouth + concentration tongue
    ellipse(512, 512, 37, 27, (52, 36, 30))
    ellipse(498, 502, 13, 8, (120, 96, 84))
    thick_line(bez((512, 538), (512, 556), (512, 564)), 7, INK)
    thick_line(bez((512, 564), (488, 580), (466, 570)), 7, INK)
    thick_line(bez((512, 564), (534, 578), (552, 572)), 7, INK)
    ellipse(562, 588, 20, 13, (238, 130, 140), rot=0.5)
    thick_line([(552, 580), (572, 596)], 4, (214, 102, 116))

    # bandana
    poly([(404, 624), (620, 624), (512, 716)], RED)
    for dx, dy in ((-56, 20), (0, 34), (56, 20), (-28, 52), (28, 52)):
        circle(512 + dx, 624 + dy, 7, WHITE, alpha=210)
    circle(620, 628, 17, (168, 48, 42))
    thick_line(bez((632, 640), (664, 668), (658, 700)), 20, RED)

    # apron
    poly([(392, 700), (632, 700), (668, 1024), (356, 1024)], TEAL)
    poly([(392, 700), (632, 700), (640, 780), (384, 780)], TEAL_D)
    thick_line([(420, 700), (452, 640)], 26, TEAL_D)           # straps
    thick_line([(604, 700), (572, 640)], 26, TEAL_D)
    heart(512, 742, 30, CREAM)
    rrect(448, 856, 576, 962, 16, TEAL_D)                      # pocket
    thick_line([(448, 884), (576, 884)], 6, (24, 76, 70))
    thick_line(bez((356, 820), (512, 848), (668, 820)), 10, (24, 76, 70))  # waist tie line

    # left arm resting on the counter
    thick_line(bez3((392, 740), (316, 792), (292, 836), (318, 866)), 74, ORANGE)
    ellipse(330, 872, 52, 34, CREAM)
    for fx in (306, 330, 354):
        thick_line([(fx, 856), (fx, 880)], 5, (214, 186, 152))

    # ============================================================ cup on counter
    ellipse(806, 952, 168, 30, (0, 0, 0), alpha=52)            # shadow
    ellipse(806, 930, 158, 34, (238, 228, 214))                # saucer
    ellipse(806, 922, 118, 24, (222, 208, 190))
    # cup body
    cup = (bez((694, 812), (700, 912), (758, 934))
           + bez((758, 934), (806, 946), (854, 934))
           + bez((854, 934), (912, 912), (918, 812)))
    poly(cup, WHITE)
    poly(bez((700, 856), (806, 884), (912, 856)) + [(914, 888), (806, 916), (698, 888)], TEAL)
    heart(806, 884, 21, WHITE)
    # handle
    thick_line(bez3((912, 836), (978, 838), (980, 904), (904, 906)), 26, WHITE)
    thick_line(bez3((912, 836), (978, 838), (980, 904), (904, 906)), 26, (0, 0, 0), alpha=0)
    # coffee surface + latte art: big heart over rosetta leaves
    ellipse(806, 812, 112, 30, COFFEE)
    ellipse(806, 812, 98, 25, (128, 78, 42))
    for dy, wdt in ((-15, 30), (-8, 42)):
        thick_line(bez((806 - wdt, 812 + dy), (806, 812 + dy + 9), (806 + wdt, 812 + dy)),
                   7, (246, 226, 196), alpha=190)
    heart(806, 819, 30, (250, 238, 214))

    # ============================================================ pitcher + pour
    # right arm reaching up to grip the pitcher handle (shaded to read
    # against the same-colour body, with a darker under-edge)
    thick_line(bez3((624, 744), (700, 716), (716, 672), (714, 630)), 76, (222, 132, 56))
    thick_line(bez3((612, 772), (688, 748), (706, 700), (706, 652)), 8, ORANGE_D)
    # handle first, paw wraps over it
    thick_line(bez3((742, 562), (694, 584), (694, 648), (744, 666)), 22, (150, 158, 168))
    # pitcher body, tilted toward the cup, spout low on the right
    body = (bez((736, 536), (806, 522), (852, 556))
            + bez((852, 556), (846, 640), (828, 696))
            + bez((828, 696), (782, 712), (748, 700))
            + bez((748, 700), (726, 616), (736, 536)))
    poly(body, (196, 202, 208))
    shine = (bez((752, 548), (782, 540), (800, 552))
             + bez((800, 552), (794, 630), (784, 692))
             + bez((784, 692), (764, 700), (754, 694))
             + bez((754, 694), (742, 614), (752, 548)))
    poly(shine, (228, 234, 240))
    # spout: pinched lip pointing down-right at the cup
    poly([(828, 548), (892, 604), (862, 626), (820, 588)], (210, 216, 224))
    poly([(852, 574), (892, 604), (862, 626), (838, 600)], (178, 186, 196))
    # milk surface inside the rim
    ellipse(792, 544, 56, 15, WHITE, rot=0.24)
    ellipse(792, 544, 56, 15, (0, 0, 0), alpha=0)
    thick_line(bez((738, 534), (792, 518), (850, 552)), 7, (150, 158, 168))
    # paw gripping the handle
    ellipse(706, 616, 42, 36, CREAM)
    for fx in (688, 708, 728):
        thick_line([(fx, 596), (fx - 5, 624)], 5, (214, 186, 152))
    # milk stream from the spout tip arcing into the cup
    thick_line(bez3((888, 610), (862, 686), (830, 750), (812, 798)), 11, WHITE)
    thick_line(bez3((888, 610), (862, 686), (830, 750), (812, 798)), 5, (240, 246, 250))
    circle(808, 804, 10, (246, 226, 196))

    # one soft steam wisp left of the stream
    pts = [(730 + 12 * math.sin(i * 0.55), 780 - i * 16) for i in range(7)]
    thick_line(pts, 13, WHITE, alpha=44)

    # ============================================================ croissant plate, left
    ellipse(196, 946, 128, 26, (0, 0, 0), alpha=52)
    ellipse(196, 928, 122, 30, (238, 228, 214))
    ellipse(196, 920, 88, 21, (222, 208, 190))
    cro = (bez3((104, 906), (120, 852), (196, 836), (252, 862))
           + bez3((252, 862), (292, 882), (288, 910), (258, 918))
           + bez3((258, 918), (196, 896), (140, 902), (104, 906)))
    poly(cro, (216, 150, 74))
    for cx, cy, rx, ry in ((150, 884, 26, 20), (196, 874, 30, 23), (240, 886, 24, 18)):
        ellipse(cx, cy, rx, ry, (232, 172, 92))
    for lx in (168, 218):
        thick_line(bez((lx, 852), (lx - 6, 884), (lx, 908)), 6, (176, 112, 48))

    # scattered coffee beans on the counter (clear of the apron)
    for bx, by, rot in ((88, 986, 0.2), (952, 978, 0.9), (64, 824, 0.3),
                        (150, 806, -0.5), (936, 814, 0.6), (250, 986, -0.3)):
        ellipse(bx, by, 17, 12, COFFEE, rot=rot)
        dx, dy = 13 * math.cos(rot), 13 * math.sin(rot)
        thick_line([(bx - dx, by - dy), (bx + dx, by + dy)], 4, (74, 42, 22))

    # soft vignette corners
    for cx, cy in ((0, 0), (1024, 0), (0, 1024), (1024, 1024)):
        circle(cx, cy, 340, (90, 58, 34), alpha=26)


def downsample():
    """2x2 box average from the supersampled buffer to 1024x1024 rows."""
    rows = []
    stride = SW * 3
    for y in range(H):
        top = buf[(2 * y) * stride:(2 * y + 1) * stride]
        bot = buf[(2 * y + 1) * stride:(2 * y + 2) * stride]
        row = bytearray(W * 3)
        for x in range(W):
            i = x * 6
            j = x * 3
            row[j] = (top[i] + top[i + 3] + bot[i] + bot[i + 3]) >> 2
            row[j + 1] = (top[i + 1] + top[i + 4] + bot[i + 1] + bot[i + 4]) >> 2
            row[j + 2] = (top[i + 2] + top[i + 5] + bot[i + 2] + bot[i + 5]) >> 2
        rows.append(bytes(row))
    return rows


def png_bytes(rows):
    raw = b"".join(b"\x00" + r for r in rows)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main():
    draw()
    data = png_bytes(downsample())
    assert len(data) <= 1024 * 1024, len(data)
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "entry.png"), "wb") as fh:
        fh.write(data)


if __name__ == "__main__":
    main()

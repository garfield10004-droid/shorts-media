"""일러스트 스타일 에피소드 쇼츠 렌더러 (샘플).

장면 = 2x 해상도로 그린 정적 배경 + 움직이는 레이어(캐릭터 호흡, 떠다니는 소품)
→ 카메라 줌/팬 → 크로스페이드 → 팝인 자막 → 비네트·필름 그레인 → ffmpeg 인코딩.
"""
import math, random, subprocess, wave, pathlib
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageChops, ImageFilter

W, H, SS, FPS = 1080, 1920, 2, 30
CAP_BOTTOM = 1620  # 자막 블록 하단선(쇼츠 하단 UI 위)
FONT_B = "/usr/share/fonts/truetype/nanum/NanumSquareRoundB.ttf"
SKIN, SKIN_SH = (255, 214, 186), (240, 186, 160)
HAIR = (62, 44, 48)
PJ, PJ_STRIPE = (150, 214, 200), (120, 190, 176)


# ───────────────────────── 그리기 도구 ─────────────────────────
class Pen:
    def __init__(s, bg=(0, 0, 0, 0)):
        s.im = Image.new("RGBA", (W * SS, H * SS), bg)
        s.d = ImageDraw.Draw(s.im)

    def _b(s, box): return [v * SS for v in box]
    def rr(s, box, r, fill, outline=None, width=0):
        s.d.rounded_rectangle(s._b(box), r * SS, fill=fill, outline=outline, width=int(width * SS))
    def ell(s, box, fill, outline=None, width=0):
        s.d.ellipse(s._b(box), fill=fill, outline=outline, width=int(width * SS))
    def circ(s, cx, cy, r, fill, outline=None, width=0):
        s.ell((cx - r, cy - r, cx + r, cy + r), fill, outline, width)
    def poly(s, pts, fill): s.d.polygon([(x * SS, y * SS) for x, y in pts], fill=fill)
    def line(s, pts, fill, width, round_ends=True):
        p = [(x * SS, y * SS) for x, y in pts]
        s.d.line(p, fill=fill, width=int(width * SS), joint="curve")
        if round_ends:
            for x, y in (p[0], p[-1]):
                r = width * SS / 2
                s.d.ellipse((x - r, y - r, x + r, y + r), fill=fill)
    def arc(s, box, a0, a1, fill, width):
        s.d.arc(s._b(box), a0, a1, fill=fill, width=int(width * SS))
    def text(s, xy, t, size, fill, anchor="mm", stroke=0, stroke_fill=None, font=FONT_B):
        f = ImageFont.truetype(font, int(size * SS))
        s.d.text((xy[0] * SS, xy[1] * SS), t, font=f, fill=fill, anchor=anchor,
                 stroke_width=int(stroke * SS), stroke_fill=stroke_fill)
    def over(s, layer):  # 반투명 레이어 합성
        s.im = Image.alpha_composite(s.im, layer)
        s.d = ImageDraw.Draw(s.im)


def vgrad(top, bot, y0=0, y1=H, x0=0, x1=W):
    t = np.linspace(0, 1, (y1 - y0) * SS)[:, None, None]
    a = np.array(top, float)[None, None, :] * (1 - t) + np.array(bot, float)[None, None, :] * t
    a = np.repeat(a, (x1 - x0) * SS, axis=1)
    return Image.fromarray(a.astype(np.uint8), "RGB").convert("RGBA")


def radial(cx, cy, r, color, alpha=255, power=1.6):
    """(cx,cy) 중심 부드러운 원형 빛. 전체 캔버스 크기 RGBA."""
    ys, xs = np.mgrid[0:H * SS:1, 0:W * SS:1].astype(np.float32)
    d = np.sqrt((xs - cx * SS) ** 2 + (ys - cy * SS) ** 2) / (r * SS)
    a = np.clip(1 - d, 0, 1) ** power * alpha
    out = np.zeros((H * SS, W * SS, 4), np.uint8)
    out[..., 0], out[..., 1], out[..., 2] = color
    out[..., 3] = a.astype(np.uint8)
    return Image.fromarray(out, "RGBA")


def soft_shadow(p, cx, cy, rx, ry, alpha=90):
    lay = Image.new("RGBA", p.im.size, (0, 0, 0, 0))
    ImageDraw.Draw(lay).ellipse(((cx - rx) * SS, (cy - ry) * SS, (cx + rx) * SS, (cy + ry) * SS),
                                fill=(0, 0, 0, alpha))
    p.over(lay.filter(ImageFilter.GaussianBlur(14 * SS)))


def sparkle(p, cx, cy, r, fill=(255, 255, 255)):
    p.poly([(cx, cy - r), (cx + r * .22, cy - r * .22), (cx + r, cy), (cx + r * .22, cy + r * .22),
            (cx, cy + r), (cx - r * .22, cy + r * .22), (cx - r, cy), (cx - r * .22, cy - r * .22)], fill)


# ───────────────────────── 캐릭터 ─────────────────────────
def character(p, cx, cy, sc=1.0, face="front", eyes="normal", mouth="smile", arms="down",
              brows=None, blush=True, cheeks_puff=False, tilt=0):
    """머리 중심 (cx,cy). 머리 반지름 110*sc. 몸통은 아래로 그린다."""
    r = 110 * sc
    # 몸통
    top, bot, bw = cy + r * .86, cy + r * 3.6, r * 1.55
    p.rr((cx - bw, top, cx + bw, bot), 70 * sc, PJ)
    for i in range(1, 7):  # 줄무늬
        yy = top + i * (bot - top) / 7
        p.line([(cx - bw + 28 * sc, yy), (cx + bw - 28 * sc, yy)], PJ_STRIPE, 14 * sc, False)
    p.rr((cx - r * .34, top - 8 * sc, cx + r * .34, top + 34 * sc), 16 * sc, SKIN_SH)  # 목
    # 팔
    sh_y = top + 70 * sc
    L, R = (cx - bw + 14 * sc, sh_y), (cx + bw - 14 * sc, sh_y)
    aw = 52 * sc
    if arms == "down":
        p.line([L, (L[0] - 26 * sc, L[1] + 250 * sc)], PJ, aw); p.line([R, (R[0] + 26 * sc, R[1] + 250 * sc)], PJ, aw)
        p.circ(L[0] - 26 * sc, L[1] + 262 * sc, 30 * sc, SKIN); p.circ(R[0] + 26 * sc, R[1] + 262 * sc, 30 * sc, SKIN)
    elif arms == "cheeks":
        for s_, q in ((-1, L), (1, R)):
            hx, hy = cx + s_ * r * 1.02, cy + r * .55
            p.line([q, (q[0] + s_ * 60 * sc, q[1] + 110 * sc), (hx, hy + 70 * sc)], PJ, aw)
            p.circ(hx, hy, 36 * sc, SKIN)
    elif arms == "front":  # 앞으로 뻗어 물건을 든 자세
        for s_, q in ((-1, L), (1, R)):
            hx, hy = cx + s_ * r * .72, cy + r * 2.7
            p.line([q, (q[0] + s_ * 10 * sc, q[1] + 150 * sc), (hx, hy)], PJ, aw)
            p.circ(hx, hy, 34 * sc, SKIN)
    elif arms == "lens":  # 오른손 확대경, 왼손 턱
        p.line([L, (L[0] - 8 * sc, L[1] + 200 * sc)], PJ, aw); p.circ(L[0] - 8 * sc, L[1] + 212 * sc, 30 * sc, SKIN)
        hx, hy = cx + r * 1.55, cy + r * 1.35
        p.line([R, (R[0] + 80 * sc, R[1] + 40 * sc), (hx, hy)], PJ, aw); p.circ(hx, hy, 34 * sc, SKIN)
    # 머리
    if face == "back":
        p.circ(cx - r * 1.0, cy + r * .1, 24 * sc, SKIN); p.circ(cx + r * 1.0, cy + r * .1, 24 * sc, SKIN)
        p.circ(cx, cy, r, HAIR)
        p.arc((cx - r * .6, cy - r * .9, cx + r * .6, cy - r * .1), 200, 320, (96, 72, 76), 10 * sc)
        return
    p.circ(cx - r * .98, cy + r * .12, 24 * sc, SKIN_SH); p.circ(cx + r * .98, cy + r * .12, 24 * sc, SKIN_SH)
    p.circ(cx, cy, r, SKIN)
    # 머리카락: 윗부분 + 앞머리
    p.d.pieslice([(cx - r * 1.04) * SS, (cy - r * 1.06) * SS, (cx + r * 1.04) * SS, (cy + r * 1.02) * SS],
                 180, 360, fill=HAIR)
    p.poly([(cx - r * 1.02, cy - r * .05), (cx - r * .5, cy - r * .62), (cx - r * .2, cy - r * .08),
            (cx + r * .15, cy - r * .62), (cx + r * .5, cy - r * .1), (cx + r * .75, cy - r * .5),
            (cx + r * 1.02, cy - r * .05), (cx + r * 1.02, cy - r * .5), (cx - r * 1.02, cy - r * .5)], HAIR)
    p.poly([(cx - r * .1, cy - r * 1.0), (cx + r * .12, cy - r * 1.32), (cx + r * .3, cy - r * .98)], HAIR)  # 삐침
    # 눈
    ey, ex = cy + r * .22, r * .42
    for s_ in (-1, 1):
        x = cx + s_ * ex
        if eyes == "normal":
            p.ell((x - 13 * sc, ey - 20 * sc, x + 13 * sc, ey + 20 * sc), (40, 30, 36))
            p.circ(x + 4 * sc, ey - 8 * sc, 5 * sc, "white")
        elif eyes == "wide":
            p.circ(x, ey, 34 * sc, "white", (70, 55, 60), 4 * sc); p.circ(x, ey, 12 * sc, (40, 30, 36))
            p.circ(x + 4 * sc, ey - 4 * sc, 4 * sc, "white")
        elif eyes == "squint":
            p.line([(x - 26 * sc, ey - 4 * sc), (x + 26 * sc, ey + 4 * sc * -s_ * -1)], (40, 30, 36), 9 * sc)
        elif eyes == "closed":
            p.arc((x - 24 * sc, ey - 22 * sc, x + 24 * sc, ey + 14 * sc), 20, 160, (40, 30, 36), 8 * sc)
        elif eyes == "happy":
            p.arc((x - 24 * sc, ey - 8 * sc, x + 24 * sc, ey + 32 * sc), 200, 340, (40, 30, 36), 9 * sc)
    # 눈썹
    if brows == "up":
        for s_ in (-1, 1):
            p.line([(cx + s_ * ex - 24 * sc, ey - 58 * sc), (cx + s_ * ex + 24 * sc, ey - 70 * sc)] if s_ > 0 else
                   [(cx + s_ * ex - 24 * sc, ey - 70 * sc), (cx + s_ * ex + 24 * sc, ey - 58 * sc)], HAIR, 8 * sc)
    elif brows == "angry":
        p.line([(cx - ex - 26 * sc, ey - 70 * sc), (cx - ex + 24 * sc, ey - 48 * sc)], HAIR, 9 * sc)
        p.line([(cx + ex + 26 * sc, ey - 70 * sc), (cx + ex - 24 * sc, ey - 48 * sc)], HAIR, 9 * sc)
    # 볼터치 + 입
    if blush:
        for s_ in (-1, 1):
            p.ell((cx + s_ * r * .62 - 30 * sc, cy + r * .52 - 15 * sc, cx + s_ * r * .62 + 30 * sc, cy + r * .52 + 15 * sc), (255, 158, 150))
    my = cy + r * .62
    if cheeks_puff:
        for s_ in (-1, 1):
            p.circ(cx + s_ * r * .5, my, 40 * sc, (255, 200, 176))
    if mouth == "smile":
        p.arc((cx - 28 * sc, my - 24 * sc, cx + 28 * sc, my + 16 * sc), 20, 160, (150, 70, 70), 8 * sc)
    elif mouth == "big":
        p.d.pieslice([(cx - 34 * sc) * SS, (my - 30 * sc) * SS, (cx + 34 * sc) * SS, (my + 38 * sc) * SS], 0, 180, fill=(150, 60, 70))
        p.ell((cx - 18 * sc, my + 6 * sc, cx + 18 * sc, my + 34 * sc), (240, 120, 130))
    elif mouth == "o":
        p.ell((cx - 15 * sc, my - 14 * sc, cx + 15 * sc, my + 22 * sc), (150, 60, 70))
    elif mouth == "flat":
        p.line([(cx - 24 * sc, my), (cx + 24 * sc, my)], (150, 70, 70), 8 * sc)
    elif mouth == "wavy":
        p.line([(cx - 34 * sc, my), (cx - 17 * sc, my - 10 * sc), (cx, my + 8 * sc), (cx + 17 * sc, my - 10 * sc), (cx + 34 * sc, my)], (150, 70, 70), 7 * sc)
    elif mouth == "chew":
        p.ell((cx - 22 * sc, my - 8 * sc, cx + 22 * sc, my + 20 * sc), (150, 60, 70))


# ───────────────────────── 소품 ─────────────────────────
def milk(p, x, y, s=1.0):
    p.rr((x, y - 150 * s, x + 90 * s, y), 10 * s, (250, 250, 252)); p.poly([(x, y - 150 * s), (x + 45 * s, y - 190 * s), (x + 90 * s, y - 150 * s)], (225, 232, 240))
    p.rr((x + 10 * s, y - 110 * s, x + 80 * s, y - 50 * s), 8 * s, (110, 170, 240)); p.circ(x + 45 * s, y - 80 * s, 12 * s, "white")


def jar(p, x, y, col, s=1.0):
    p.rr((x, y - 120 * s, x + 90 * s, y), 18 * s, (*col, 255)); p.rr((x - 4 * s, y - 140 * s, x + 94 * s, y - 112 * s), 8 * s, (230, 120, 90))
    p.rr((x + 14 * s, y - 90 * s, x + 76 * s, y - 40 * s), 8 * s, (255, 255, 255))


def bottle(p, x, y, col, s=1.0):
    p.rr((x, y - 170 * s, x + 70 * s, y), 24 * s, col); p.rr((x + 22 * s, y - 210 * s, x + 48 * s, y - 160 * s), 6 * s, (60, 60, 70))
    p.rr((x + 8 * s, y - 110 * s, x + 62 * s, y - 50 * s), 8 * s, (255, 245, 230))


def container(p, cx, cy, s=1.0, food=True, lid=(70, 190, 170)):
    """밀폐용기: 투명 몸체 + 컬러 뚜껑 + 잠금 클립"""
    w, h = 250 * s, 150 * s
    p.rr((cx - w, cy - h * .2, cx + w, cy + h), 34 * s, (214, 236, 246, 255))
    p.rr((cx - w + 14 * s, cy + h * .1, cx + w - 14 * s, cy + h - 14 * s), 26 * s, (232, 246, 252, 255))
    if food:
        for i, c in enumerate([(255, 190, 90), (150, 205, 110), (240, 110, 90), (255, 225, 140), (150, 205, 110), (255, 190, 90)]):
            p.circ(cx - w * .7 + i * w * .28, cy + h * .62 - (i % 2) * 14 * s, 36 * s, c)
    p.rr((cx - w - 12 * s, cy - h * .52, cx + w + 12 * s, cy - h * .1), 22 * s, lid)
    p.rr((cx - w * .4, cy - h * .46, cx + w * .4, cy - h * .36), 5 * s, (255, 255, 255, 120))
    for sx in (-1, 1):
        p.rr((cx + sx * w - 22 * s, cy - h * .5, cx + sx * w + 22 * s, cy + h * .22), 12 * s, tuple(max(0, v - 40) for v in lid))


def fridge_shell(p, interior_top=455):
    # 냉장고 본체 + 열린 문 + 내부
    p.rr((270, 420, 870, 1520), 40, (196, 206, 218))
    p.poly([(270, 450), (120, 520), (120, 1450), (270, 1500)], (224, 232, 240))
    p.poly([(270, 450), (120, 520), (120, 1450), (270, 1500)], (224, 232, 240))
    p.rr((150, 760, 176, 1060), 12, (150, 160, 175))
    p.rr((300, interior_top, 840, 1490), 28, (255, 246, 214))


# ───────────────────────── 장면 ─────────────────────────
class Scene:
    def __init__(s, bg, layers, cam, caption, dur):
        s.bg = bg.convert("RGB"); s.layers = layers; s.cam = cam; s.caption = caption; s.dur = dur


def layer(img, motion):
    """투명 영역 잘라내기 → (img, x, y, motion)"""
    bb = img.getchannel("A").getbbox()
    return (img.crop(bb), bb[0], bb[1], motion)


def bob(amp=8, hz=0.5, ph=0): return lambda t: (0, math.sin(t * 2 * math.pi * hz + ph) * amp * SS, 1.0)
def float_up(amp=40, hz=0.35, ph=0): return lambda t: (math.sin(t * 6 + ph) * 8 * SS, -((t * hz + ph / 6) % 1) * amp * SS, min(1, (t * hz + ph / 6) % 1 * 6) * (1 - ((t * hz + ph / 6) % 1) ** 3))
def static(): return lambda t: (0, 0, 1.0)
def pop_in(delay=0.0, rise=30):
    def m(t):
        u = min(max((t - delay) / 0.35, 0), 1)
        e = 1 - (1 - u) ** 3
        return (0, (1 - e) * rise * SS, e)
    return m
def shake(amp=6, hz=16, delay=0.0):
    return lambda t: ((math.sin(t * hz) * amp * SS) if t > delay else 0, 0, 1.0 if t > delay else 0)


def scene1():
    p = Pen(); p.im = vgrad((18, 26, 54), (36, 42, 82)).copy(); p.d = ImageDraw.Draw(p.im)
    p.im.paste(vgrad((70, 46, 50), (44, 30, 38), 1380, H), (0, 1380 * SS))
    for x in range(0, W, 130): p.line([(x, 1380), (x - 30, H)], (30, 20, 28), 4, False)
    # 창문 + 달
    p.rr((70, 190, 370, 600), 14, (80, 70, 110)); p.rr((90, 210, 350, 580), 8, (24, 44, 100))
    p.over(radial(250, 320, 160, (255, 245, 200), 120)); p.circ(250, 320, 46, (252, 244, 206)); p.circ(268, 306, 40, (24, 44, 100)); p.circ(250, 320, 46, (252, 244, 206)); p.circ(272, 304, 38, (26, 46, 104))
    for sx, sy in ((130, 270), (170, 440), (310, 500), (130, 540), (330, 250)): sparkle(p, sx, sy, 9, (255, 255, 230))
    p.line([(220, 210), (220, 580)], (80, 70, 110), 6, False); p.line([(90, 395), (350, 395)], (80, 70, 110), 6, False)
    # 벽시계 3:00
    p.circ(930, 300, 92, (240, 236, 226), (90, 76, 70), 12); p.line([(930, 300), (930, 238)], (50, 40, 40), 9); p.line([(930, 300), (990, 300)], (50, 40, 40), 11); p.circ(930, 300, 9, (200, 60, 60))
    for k in range(12):
        a = k * math.pi / 6; p.circ(930 + 74 * math.sin(a), 300 - 74 * math.cos(a), 4, (90, 76, 70))
    # 냉장고 빛 번짐
    glow = Image.new("RGBA", p.im.size, (0, 0, 0, 0)); gd = ImageDraw.Draw(glow)
    gd.polygon([(300 * SS, 1490 * SS), (840 * SS, 1490 * SS), (1180 * SS, H * SS), (-100 * SS, H * SS)], fill=(255, 226, 150, 110))
    p.over(glow.filter(ImageFilter.GaussianBlur(30 * SS)))
    fridge_shell(p)
    for y in (760, 1030, 1290): p.rr((300, y, 840, y + 22), 6, (200, 224, 236))
    milk(p, 340, 740, 1.0); jar(p, 480, 740, (255, 196, 90)); bottle(p, 610, 740, (110, 190, 120)); jar(p, 720, 740, (230, 120, 110), .9)
    jar(p, 360, 1012, (150, 205, 240), .95); bottle(p, 760, 1012, (240, 170, 70), .9)
    p.rr((470, 880, 690, 1012), 20, (210, 232, 244))
    p.over(radial(570, 700, 520, (255, 250, 220), 140, 1.4))
    soft_shadow(p, 560, 1450, 270, 36)
    char = Pen(); character(char, 560, 1000, 1.0, face="back", arms="down")
    bgimg = p.im
    return Scene(bgimg, [layer(char.im, bob(7, 0.45))], dict(z0=1.0, z1=1.12, fx=.5, fy=.62, px=0, py=-0.03), "새벽 [3시], 냉장고 앞", 4.2)


def scene2():
    p = Pen(); p.im = vgrad((255, 244, 214), (255, 226, 170)).copy(); p.d = ImageDraw.Draw(p.im)
    p.over(radial(540, 880, 900, (255, 255, 235), 170, 1.2))
    for y in (640, 1160):
        p.rr((0, y, W, y + 34), 8, (196, 226, 240)); p.rr((0, y + 34, W, y + 52), 6, (170, 204, 222)); p.rr((40, y + 6, W - 40, y + 14), 4, (255, 255, 255, 200))
    milk(p, 90, 640, 1.5); jar(p, 330, 640, (255, 196, 90), 1.4); bottle(p, 640, 640, (110, 190, 120), 1.35); jar(p, 860, 640, (230, 120, 110), 1.3)
    bottle(p, 120, 1160, (240, 100, 90), 1.3); jar(p, 840, 1160, (150, 205, 240), 1.3)
    # 비어 있는 자리 (점선 윤곽)
    for i in range(0, 360, 24):
        x = 300 + i; p.line([(x, 1010), (x + 12, 1010)], (200, 150, 110), 7, False); p.line([(x, 1158), (x + 12, 1158)], (200, 150, 110), 7, False)
    for y in range(1010, 1158, 24): p.line([(300, y), (300, y + 12)], (200, 150, 110), 7, False); p.line([(660, y), (660, y + 12)], (200, 150, 110), 7, False)
    p.text((480, 1085), "텅", 110, (214, 170, 130))
    q = Pen(); q.text((820, 880), "?", 260, (255, 90, 100), stroke=10, stroke_fill="white")
    q2 = Pen(); q2.text((230, 930), "?", 150, (255, 150, 60), stroke=8, stroke_fill="white")
    ch = Pen(); character(ch, 540, 1330, 1.0, eyes="wide", mouth="o", brows="up", arms="cheeks")
    dr = Pen(); dr.rr((-20, 1470, W + 20, H + 20), 0, (190, 214, 228)); dr.rr((-20, 1470, W + 20, 1494), 0, (222, 240, 248)); dr.rr((360, 1560, 720, 1592), 16, (150, 176, 194))
    return Scene(p.im, [layer(q.im, float_up(30, .3, 0)), layer(q2.im, float_up(24, .25, 2)), layer(ch.im, bob(6, .6)), layer(dr.im, static())],
                 dict(z0=1.12, z1=1.0, fx=.5, fy=.5, px=0, py=.03), "분명 [어제] 산 반찬인데?", 4.0)


def scene3():
    p = Pen(); p.im = vgrad((40, 66, 80), (24, 40, 54)).copy(); p.d = ImageDraw.Draw(p.im)
    p.rr((-40, 260, W + 40, 1700), 0, (200, 212, 222)); p.rr((-40, 260, W + 40, 300), 0, (230, 238, 244))
    p.over(radial(540, 900, 820, (255, 250, 225), 200, 1.1))
    for (mx, my, c) in ((170, 400, (240, 90, 90)), (930, 1180, (80, 160, 240))): p.circ(mx, my, 44, c); p.circ(mx - 12, my - 12, 14, (255, 255, 255, 140))
    n = Pen()
    n.rr((150, 300, 930, 1100), 12, (0, 0, 0, 70))
    n.rr((130, 280, 910, 1080), 10, (255, 226, 108))
    n.poly([(910, 1000), (910, 1080), (830, 1080)], (232, 196, 70))
    n.rr((400, 240, 640, 320), 6, (255, 255, 255, 170))
    for i, (ln, col) in enumerate((("미안,", (60, 50, 50)), ("네가 안 먹길래", (60, 50, 50)), ("내가 다", (60, 50, 50)), ("먹었어 ♡", (220, 70, 90)))):
        n.text((520, 440 + i * 130), ln, 96 if i != 1 else 84, col)
    note = n.im.rotate(-4, resample=Image.BICUBIC, center=(520 * SS, 700 * SS))
    return Scene(p.im, [layer(note, pop_in(0.1, 80))], dict(z0=1.0, z1=1.1, fx=.5, fy=.45, px=0, py=0), "미안, [내가 다 먹었어]", 4.4)


def scene4():
    p = Pen(); p.im = vgrad((70, 40, 110), (36, 24, 70)).copy(); p.d = ImageDraw.Draw(p.im)
    rays = Image.new("RGBA", p.im.size, (0, 0, 0, 0)); rd = ImageDraw.Draw(rays)
    for k in range(24):
        a0, a1 = k * math.pi / 12, k * math.pi / 12 + math.pi / 24
        rd.polygon([(540 * SS, 900 * SS), ((540 + 2000 * math.cos(a0)) * SS, (900 + 2000 * math.sin(a0)) * SS), ((540 + 2000 * math.cos(a1)) * SS, (900 + 2000 * math.sin(a1)) * SS)], fill=(255, 255, 255, 22))
    p.over(rays); soft_shadow(p, 540, 1400, 330, 40)
    S4, CY4 = 1.3, 820
    ch = Pen(); character(ch, 540, CY4, S4, eyes="squint", mouth="wavy", brows="angry", arms="lens", blush=False)
    hx, hy = 540 + 110 * S4 * 1.55, CY4 + 110 * S4 * 1.35
    ch.circ(hx, hy - 70, 92, (230, 245, 252, 150), (120, 100, 70), 16)
    ch.line([(hx + 62, hy - 5), (hx + 28, hy + 28)], (120, 100, 70), 20)
    q = Pen(); q.text((200, 520), "?", 170, (255, 214, 90), stroke=8, stroke_fill=(70, 40, 20)); q.text((880, 520), "?", 120, (255, 140, 120), stroke=7, stroke_fill=(70, 40, 20))
    bub = Pen(); bub.rr((250, 210, 830, 400), 90, "white"); bub.circ(390, 430, 24, "white"); bub.circ(350, 480, 14, "white"); bub.text((540, 305), "범인은 누구…", 74, (60, 40, 80))
    return Scene(p.im, [layer(ch.im, bob(6, .7)), layer(q.im, float_up(26, .3, 1)), layer(bub.im, pop_in(0.2, 40))],
                 dict(z0=1.0, z1=1.1, fx=.5, fy=.5, px=0, py=0), "범인은 [룸메이트]…?", 4.2)


def scene5():
    p = Pen(); p.im = vgrad((14, 20, 48), (30, 34, 78)).copy(); p.d = ImageDraw.Draw(p.im)
    p.over(radial(830, 330, 420, (255, 245, 200), 130)); p.circ(830, 330, 100, (252, 244, 206)); p.circ(868, 304, 86, (18, 24, 56))
    p.circ(830, 330, 100, (252, 244, 206)); p.circ(872, 300, 84, (20, 26, 60))
    for sx, sy in ((120, 260), (300, 180), (520, 330), (180, 520), (950, 640), (640, 160)): sparkle(p, sx, sy, 12, (255, 255, 230))
    p.im.paste(vgrad((58, 40, 52), (40, 28, 38), 1400, H), (0, 1400 * SS)); soft_shadow(p, 540, 1400, 300, 36)
    ch = Pen(); character(ch, 540, 790, 1.3, eyes="closed", mouth="chew", arms="front", brows=None, cheeks_puff=True)
    container(ch, 540, 1240, 0.62, food=True)
    ch.line([(640, 1050), (600, 1190)], (200, 205, 212), 12); ch.circ(640, 1040, 20, (200, 205, 212))
    z = Pen(); z.text((790, 640), "Z", 130, (200, 214, 255), stroke=6, stroke_fill=(30, 34, 90)); z.text((870, 580), "z", 90, (200, 214, 255), stroke=5, stroke_fill=(30, 34, 90))
    crumbs = Pen()
    for cx_, cy_ in ((470, 900), (620, 920), (400, 1010), (700, 1010), (550, 980)): crumbs.circ(cx_, cy_, 10, (255, 190, 90))
    st = Pen(); st.rr((130, 240, 640, 410), 16, None, (230, 50, 70), 12); st.text((385, 325), "범인 = 나", 100, (230, 50, 70))
    stamp = st.im.rotate(8, resample=Image.BICUBIC)
    return Scene(p.im, [layer(ch.im, bob(8, .8)), layer(z.im, float_up(50, .3, 0)), layer(crumbs.im, float_up(16, .5, 1)), layer(stamp, pop_in(1.4, -60))],
                 dict(z0=1.12, z1=1.0, fx=.5, fy=.45, px=0, py=0), "범인은 [어젯밤의 나]", 5.0)


def scene6():
    p = Pen(); p.im = vgrad((255, 222, 196), (255, 176, 168)).copy(); p.d = ImageDraw.Draw(p.im)
    random.seed(3)
    for _ in range(40):
        x, y = random.randint(0, W), random.randint(60, 1300)
        p.circ(x, y, random.randint(8, 22), random.choice([(255, 255, 255, 170), (255, 236, 150, 190), (150, 226, 214, 170)]))
    p.over(radial(540, 900, 760, (255, 255, 240), 150, 1.2)); soft_shadow(p, 540, 1330, 330, 40)
    ch = Pen(); character(ch, 540, 760, 1.3, eyes="happy", mouth="big", arms="front")
    container(ch, 540, 1160, 0.66, food=True)
    sp = Pen()
    for (x, y, r) in ((230, 640, 46), (860, 700, 36), (150, 1020, 28), (930, 1080, 44), (760, 420, 30)): sparkle(sp, x, y, r, (255, 255, 255))
    tag = Pen(); tag.rr((50, 80, 420, 144), 32, (0, 0, 0, 130)); tag.text((235, 112), "광고 · 쿠팡 파트너스 활동", 28, "white")
    return Scene(p.im, [layer(ch.im, bob(9, .9)), layer(sp.im, float_up(20, .6, 0)), layer(tag.im, static())],
                 dict(z0=1.1, z1=1.0, fx=.5, fy=.5, px=0, py=0), "뚜껑 꼭 닫는 [밀폐용기]\n링크는 설명란에", 5.2)


# ───────────────────────── 자막 / 후처리 ─────────────────────────
def caption_img(text, size=92):
    """[키워드]는 노란색 강조. 2x 해상도 RGBA 반환."""
    f = ImageFont.truetype(FONT_B, size * SS)
    lines = text.split("\n"); lh = int(size * 1.35 * SS)
    img = Image.new("RGBA", (W * SS, lh * len(lines) + 40 * SS), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    for li, ln in enumerate(lines):
        segs, hi, cur = [], False, ""
        for ch in ln:
            if ch == "[": segs.append((cur, hi)); cur, hi = "", True
            elif ch == "]": segs.append((cur, hi)); cur, hi = "", False
            else: cur += ch
        segs.append((cur, hi))
        total = sum(d.textlength(t, font=f) for t, _ in segs); x = (W * SS - total) / 2
        for t, h in segs:
            d.text((x, li * lh + 20 * SS), t, font=f, fill=(255, 226, 70) if h else "white",
                   stroke_width=11 * SS, stroke_fill=(30, 20, 40), anchor="lt")
            x += d.textlength(t, font=f)
    return img


def ease_back(u):
    c1, c3 = 1.9, 2.9
    return 1 + c3 * (u - 1) ** 3 + c1 * (u - 1) ** 2


def render_scene(sc, t, cap):
    z = sc.cam["z0"] + (sc.cam["z1"] - sc.cam["z0"]) * min(t / sc.dur, 1)
    base = sc.bg.copy()
    for img, x, y, mot in sc.layers:
        dx, dy, a = mot(t)
        if a <= 0: continue
        m = img.getchannel("A")
        if a < 1: m = m.point(lambda v: int(v * a))
        base.paste(img.convert("RGB"), (int(x + dx), int(y + dy)), m)
    vw, vh = W * SS / z, H * SS / z
    cx = W * SS * sc.cam["fx"] + sc.cam["px"] * W * SS * (t / sc.dur)
    cy = H * SS * sc.cam["fy"] + sc.cam["py"] * H * SS * (t / sc.dur)
    x0 = min(max(cx - vw / 2, 0), W * SS - vw); y0 = min(max(cy - vh / 2, 0), H * SS - vh)
    fr = base.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + vw, y0 + vh)).convert("RGBA")
    # 팝인 자막
    u = min(max((t - 0.25) / 0.32, 0), 1)
    if u > 0:
        s = (0.6 + 0.4 * ease_back(u)) * 0.5
        ci = cap.resize((max(1, int(cap.width * s)), max(1, int(cap.height * s))), Image.BILINEAR)
        ci.putalpha(ci.getchannel("A").point(lambda v: int(v * min(1, u * 3))))
        fr.alpha_composite(ci, ((W - ci.width) // 2, CAP_BOTTOM - ci.height))
    return fr.convert("RGB")


# ───────────────────────── 오디오 ─────────────────────────
SR = 44100
def _env(n, a=.01, r=.2):
    e = np.ones(n); na, nr = int(a * SR), int(r * SR)
    e[:na] = np.linspace(0, 1, na); e[-nr:] = np.linspace(1, 0, nr) if nr < n else e[-nr:]
    return e
def tone(f, d, vol=.2, harm=(1, .3, .1)):
    t = np.arange(int(d * SR)) / SR
    return sum(h * np.sin(2 * np.pi * f * (i + 1) * t) for i, h in enumerate(harm)) * vol * _env(len(t), .01, min(d * .8, .6))
def mix(track, snd, at):
    i = int(at * SR); track[i:i + len(snd)] += snd[:max(0, len(track) - i)]
def noise_sweep(d, f0, f1, vol=.15):
    n = int(d * SR); x = np.random.RandomState(1).randn(n); t = np.linspace(0, 1, n)
    f = f0 + (f1 - f0) * t; ph = 2 * np.pi * np.cumsum(f) / SR
    return (x * .35 + np.sin(ph) * .65) * vol * np.hanning(n)
def _sum(*xs):
    out = np.zeros(max(len(x) for x in xs))
    for x in xs: out[:len(x)] += x
    return out
def pop_sfx(): return _sum(tone(740, .12, .22, (1, .4)), tone(1480, .08, .08, (1,)))
def ding(): return _sum(tone(1318, 1.0, .25, (1, .35, .12)), tone(1976, .8, .12, (1,)))
def sting(): return _sum(tone(110, .9, .35, (1, .6, .3)), tone(116.5, .9, .3, (1, .6, .3)))

def build_audio(starts, durs, total, path):
    n = int(total * SR); tr = np.zeros(n)
    bpm = 88; beat = 60 / bpm
    chords = [(220, 261.6, 329.6), (174.6, 220, 261.6), (261.6, 329.6, 392), (196, 246.9, 293.7)]
    bar = beat * 4; k = 0
    while k * bar < total:
        ch = chords[k % 4]
        for f in ch: mix(tr, tone(f / 2, bar * 1.05, .06, (1, .4, .15)), k * bar)
        for j in range(8):  # 아르페지오
            f = ch[[0, 1, 2, 1, 2, 1, 0, 1][j]] * 2
            mix(tr, tone(f, beat * .5, .055, (1, .35)), k * bar + j * beat / 2)
        mix(tr, tone(ch[0] / 4, beat * 1.5, .13, (1, .5)), k * bar)
        k += 1
    kick = np.sin(2 * np.pi * (60 + 90 * np.exp(-np.linspace(0, 1, int(.18 * SR)) * 14)) * np.arange(int(.18 * SR)) / SR) * .22 * np.exp(-np.linspace(0, 6, int(.18 * SR)))
    for b in np.arange(beat * 4, total, beat * 2): mix(tr, kick, b)
    hat = np.random.RandomState(4).randn(int(.04 * SR)) * .035 * np.exp(-np.linspace(0, 8, int(.04 * SR)))
    for b in np.arange(beat * 4, total, beat): mix(tr, hat, b + beat / 2)
    for i, s0 in enumerate(starts):
        if i: mix(tr, noise_sweep(.35, 300, 2400), s0 - .15)
        mix(tr, pop_sfx(), s0 + .25 + .1)
    mix(tr, tone(180, .15, .3, (1, .5)), .05)  # 냉장고 문 열리는 '딸깍'
    mix(tr, sting(), starts[2] + .15)
    mix(tr, tone(90, .5, .3, (1, .8)), starts[4] + 1.4)  # 도장 쿵
    mix(tr, ding(), starts[5] + 3.0)
    tr *= np.minimum(1, (total - np.arange(n) / SR) / 1.2)  # 페이드아웃
    tr = tr / max(1e-6, np.abs(tr).max()) * .85
    pcm = (tr * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())


# ───────────────────────── 렌더 ─────────────────────────
def build(out_path, work):
    work = pathlib.Path(work); work.mkdir(parents=True, exist_ok=True)
    scenes = [f() for f in (scene1, scene2, scene3, scene4, scene5, scene6)]
    caps = [caption_img(s.caption) for s in scenes]
    starts, t0 = [], 0.0
    for s in scenes: starts.append(t0); t0 += s.dur
    total = t0
    wav = work / "bgm.wav"; build_audio(starts, [s.dur for s in scenes], total, wav)

    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    vig = 1 - 0.38 * (((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2) / 2
    vig = Image.fromarray((np.clip(vig, 0, 1) * 255).astype(np.uint8)).convert("RGB")
    grains = [Image.fromarray(np.clip(128 + np.random.RandomState(i).randn(H, W) * 9, 0, 255).astype(np.uint8)).convert("RGB") for i in range(6)]

    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-i", str(wav), "-c:v", "libx264", "-preset", "medium", "-crf", "18",
                           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", "-shortest", str(out_path)],
                          stdin=subprocess.PIPE)
    XF = 0.28
    for n in range(int(total * FPS)):
        T = n / FPS
        i = max(k for k, s0 in enumerate(starts) if s0 <= T + 1e-9)
        t = T - starts[i]
        fr = render_scene(scenes[i], t, caps[i])
        if i and t < XF:  # 크로스페이드
            prev = render_scene(scenes[i - 1], T - starts[i - 1], caps[i - 1])
            fr = Image.blend(prev, fr, t / XF)
        fr = ImageChops.multiply(fr, vig)
        fr = ImageChops.soft_light(fr, grains[n % 6])
        ff.stdin.write(fr.tobytes())
    ff.stdin.close(); ff.wait()
    return out_path


if __name__ == "__main__":
    import sys
    pathlib.Path("samples").mkdir(exist_ok=True)
    print(build(sys.argv[1] if len(sys.argv) > 1 else "samples/sample_illust.mp4", "out/illust_work"))

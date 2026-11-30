"""s008: how do rangers predict Old Faithful in Yellowstone? (National Park Service facts)

Scenes: hook (the crowd waits, 'every hour?' clock), pipe (cross-section of the plumbing; modes build / blow),
myth (the every-hour clock gets an X), trick (short eruption = shorter wait, long = go get a snack),
score (9 out of 10 within 10 minutes), wrap (an 1870 expedition names it).
"""

from __future__ import annotations

from kit import *

SKY_T, SKY_B = (0.36, 0.60, 0.90), (0.82, 0.90, 0.97)
SINTER = (0.88, 0.86, 0.78)
SINTER_D = (0.70, 0.66, 0.58)
PINE = (0.10, 0.28, 0.20)
WATER = (0.35, 0.66, 0.92)
RED = (0.85, 0.15, 0.15)
GREEN = (0.20, 0.72, 0.35)


# ------------------------------------------------------------------ pieces

def mountains(c, hz, t):
    for col, amp, ph, dy in (((0.55, 0.64, 0.78), 190, 0.3, 0), ((0.40, 0.50, 0.62), 120, 2.1, 30)):
        c.move_to(-20, hz + 10)
        for x in range(-20, W + 60, 40):
            y = hz - dy - amp * (0.55 + 0.45 * math.sin(x / 230 + ph)) - 30 * math.sin(x / 70 + ph)
            c.line_to(x, y)
        c.line_to(W + 60, hz + 10)
        c.close_path()
        c.set_source_rgb(*col)
        c.fill()
    # snow caps on the far range
    c.set_source_rgba(1, 1, 1, 0.75)
    for x in range(40, W, 230):
        y = hz - 190 * (0.55 + 0.45 * math.sin(x / 230 + 0.3)) - 30 * math.sin(x / 70 + 0.3)
        c.move_to(x - 40, y + 34)
        c.line_to(x, y - 4)
        c.line_to(x + 40, y + 34)
        c.close_path()
        c.fill()


def pines(c, hz, seed=2, n=26, s=1.0):
    rng = random.Random(seed)
    for i in range(n):
        x = rng.random() * (W + 80) - 40
        h = (60 + rng.random() * 70) * s
        y = hz + rng.random() * 14
        c.set_source_rgb(*shade(PINE, 0.8 + 0.4 * rng.random()))
        c.move_to(x, y - h)
        c.line_to(x - h * 0.28, y)
        c.line_to(x + h * 0.28, y)
        c.close_path()
        c.fill()


def landscape(c, st, hz, mound_x=W * 0.6, mound_w=360):
    sky(c, SKY_T, SKY_B, 0, hz + 4)
    clouds(c, st.T, H * 0.05, n=4, alpha=0.9, speed=10, seed=5, scale=0.75)
    mountains(c, hz, st.T)
    pines(c, hz)
    g = cairo.LinearGradient(0, hz, 0, H)
    g.add_color_stop_rgb(0, (0.80, 0.78, 0.66)[0], 0.78, 0.66)
    g.add_color_stop_rgb(1, 0.62, 0.58, 0.45)
    c.set_source(g)
    c.rectangle(0, hz, W, H - hz)
    c.fill()
    # bacterial colour rings of a hot pool, off to the left
    for r, col in ((150, (0.85, 0.50, 0.20)), (110, (0.95, 0.80, 0.30)), (75, (0.30, 0.70, 0.85))):
        c.save()
        c.translate(W * 0.17, hz + 90)
        c.scale(1, 0.25)
        c.arc(0, 0, r, 0, 2 * math.pi)
        c.restore()
        c.set_source_rgb(*col)
        c.fill()
    mound(c, mound_x, hz + 60, mound_w)


def mound(c, x, y, w):
    """The geyser's low cone of sinter (grey-white mineral crust)."""
    c.move_to(x - w / 2, y + 20)
    c.curve_to(x - w * 0.3, y - 40, x - 60, y - 62, x - 26, y - 64)
    c.line_to(x + 26, y - 64)
    c.curve_to(x + 60, y - 62, x + w * 0.3, y - 40, x + w / 2, y + 20)
    c.close_path()
    g = cairo.LinearGradient(x - w / 2, 0, x + w / 2, 0)
    g.add_color_stop_rgb(0, *SINTER)
    g.add_color_stop_rgb(1, *SINTER_D)
    c.set_source(g)
    c.fill_preserve()
    c.set_source_rgba(*INK, 0.6)
    c.set_line_width(4)
    c.stroke()
    c.save()
    c.translate(x, y - 62)
    c.scale(1, 0.3)
    c.arc(0, 0, 26, 0, 2 * math.pi)
    c.restore()
    c.set_source_rgb(0.25, 0.22, 0.20)
    c.fill()


def steam(c, x, y, t, k=1.0, spread=1.0):
    """Lazy steam drifting up from a vent."""
    for j in range(7):
        ph = (t * 0.3 + j / 7) % 1.0
        r = (30 + 90 * ph) * spread
        circle(c, x + 50 * ph * math.sin(j) + 30 * ph, y - ph * 380 * spread, r, (1, 1, 1), 0.45 * k * (1 - ph))


def jet(c, x, base, top, t, k=1.0):
    """An erupting water column from base up to top (y), with spray and steam (k fades it in)."""
    if k <= 0.01 or top >= base:
        return
    h = base - top
    c.save()
    g = cairo.LinearGradient(x - 70, 0, x + 70, 0)
    g.add_color_stop_rgba(0, 0.80, 0.90, 1.0, 0.0)
    g.add_color_stop_rgba(0.3, 0.92, 0.96, 1.0, 0.95 * k)
    g.add_color_stop_rgba(0.6, 1, 1, 1, 0.98 * k)
    g.add_color_stop_rgba(1, 0.75, 0.85, 0.95, 0.0)
    c.set_source(g)
    c.move_to(x - 26, base)
    for i in range(21):
        f = i / 20
        y = base - h * f
        wob = 10 * math.sin(t * 9 + f * 12) * f
        c.line_to(x - 26 - 60 * f ** 1.3 + wob, y)
    for i in range(20, -1, -1):
        f = i / 20
        y = base - h * f
        wob = 10 * math.sin(t * 8 + f * 10 + 1) * f
        c.line_to(x + 26 + 60 * f ** 1.3 + wob, y)
    c.close_path()
    c.fill()
    for j in range(16):                          # spray blobs along the column
        f = ((t * 1.6 + j / 16) % 1.0)
        yy = base - h * f
        circle(c, x + 50 * math.sin(j * 1.7 + t * 4) * f, yy, 20 + 40 * f, (1, 1, 1), 0.55 * k * (1 - 0.5 * f))
    for j in range(8):                           # steam cloud at the top
        circle(c, x + (j - 3.5) * 46 + 14 * math.sin(t * 2 + j), top + 20 * math.sin(t + j * 2), 70 + 20 * (j % 3),
               (0.97, 0.98, 1.0), 0.75 * k)
    for j in range(14):                          # droplets falling back down at the sides
        f = ((t * 0.9 + j / 14) % 1.0)
        side = -1 if j % 2 else 1
        dx = side * (110 + 140 * f)
        yy = top + 60 + (base - top - 60) * f ** 1.6
        circle(c, x + dx, yy, 6, (0.85, 0.93, 1.0), 0.8 * k)
    c.restore()


def boardwalk(c, y):
    c.set_source_rgb(0.55, 0.38, 0.22)
    c.rectangle(-10, y, W + 20, 40)
    c.fill()
    c.set_source_rgb(0.40, 0.26, 0.14)
    c.set_line_width(8)
    c.move_to(-10, y - 60)
    c.line_to(W + 10, y - 60)
    c.stroke()
    for x in range(20, W, 120):
        c.move_to(x, y - 64)
        c.line_to(x, y + 4)
    c.stroke()


def crowd(c, y, t, n=9, seed=3):
    rng = random.Random(seed)
    for i in range(n):
        x = W * 0.36 + i * 72 + rng.random() * 20
        if x > W * 0.92:
            break
        hgt = 90 + rng.random() * 30
        bob = 3 * math.sin(t * 2 + i)
        col = (rng.random() * 0.5 + 0.2, rng.random() * 0.4 + 0.2, rng.random() * 0.5 + 0.3)
        rrect(c, x - 20, y - hgt + bob, 40, hgt - 24, 14)
        c.set_source_rgb(*col)
        c.fill()
        circle(c, x, y - hgt - 18 + bob, 22, (0.93, 0.80, 0.68))


def clock(c, x, y, r, t, k=1.0, spin=1.0):
    if k <= 0:
        return
    c.save()
    c.translate(x, y)
    c.scale(k, k)
    circle(c, 0, 0, r + 14, INK)
    circle(c, 0, 0, r, (1, 1, 1))
    for i in range(12):
        a = i * math.pi / 6
        c.set_source_rgb(*INK)
        c.set_line_width(6 if i % 3 == 0 else 3)
        c.move_to(math.cos(a) * r * 0.82, math.sin(a) * r * 0.82)
        c.line_to(math.cos(a) * r * 0.94, math.sin(a) * r * 0.94)
        c.stroke()
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    a = t * 2.5 * spin - math.pi / 2
    c.set_line_width(10)
    c.move_to(0, 0)
    c.line_to(math.cos(a) * r * 0.75, math.sin(a) * r * 0.75)
    c.stroke()
    a2 = t * 0.2 * spin - math.pi / 2 + 1.0
    c.set_line_width(14)
    c.move_to(0, 0)
    c.line_to(math.cos(a2) * r * 0.5, math.sin(a2) * r * 0.5)
    c.stroke()
    circle(c, 0, 0, 12, RED)
    c.restore()


def big_x(c, x, y, s, k):
    if k <= 0:
        return
    c.save()
    c.translate(x, y)
    c.scale(k, k)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    for col, w in ((INK, 64), (RED, 44)):
        c.set_source_rgb(*col)
        c.set_line_width(w)
        c.move_to(-s, -s)
        c.line_to(s, s)
        c.move_to(s, -s)
        c.line_to(-s, s)
        c.stroke()
    c.restore()


# ------------------------------------------------------------------ 1. hook

def hook(c, st):
    c.save()
    camera(c, st, push=0.08, cy=H * 0.5)
    hz = H * 0.50
    landscape(c, st, hz, mound_x=W * 0.62)
    steam(c, W * 0.62, hz - 10, st.T, 0.9)
    boardwalk(c, H * 0.70)
    crowd(c, H * 0.70, st.T)
    c.restore()
    k = back_out((st.t - 0.15) / 0.45)
    if k > 0:
        gus(c, W * 0.22, H * 0.60 + (1 - k) * 400, 1.0, talk=st.talk, t=st.T, look=0.8, arm="glass",
            prop="stopwatch", brow=0.6 if st.sent == 0 else -0.4, hat=True)
    if st.at(0.15):
        st.cues.append((st.t, "whoosh"))
    # crowd's question marks
    qmarks(c, st, [(W * 0.44, H * 0.58), (W * 0.60, H * 0.565), (W * 0.76, H * 0.58)], 1.4, size=80)
    s = st.since(1)
    if s > 0:
        clock(c, W * 0.62, H * 0.32, 150, st.T, pop_in(st, st.sstart[1]))
        label_tag(c, W * 0.62, H * 0.32 + 235, "EVERY HOUR?", pop_in(st, st.sstart[1] + 0.1), size=52)
        big_x(c, W * 0.62, H * 0.32, 135, pop_in(st, st.sstart[1] + 0.9, 0.3))
        if st.at_sent(1):
            st.cues.append((st.t, "pop"))
        if st.at_sent(1, 0.9):
            st.cues.append((st.t, "slap"))


# ------------------------------------------------------------------ 2. pipe: the plumbing underground

GROUND = H * 0.30
NARROW_Y = H * 0.37


def _rock(c):
    g = cairo.LinearGradient(0, GROUND, 0, H)
    g.add_color_stop_rgb(0, 0.58, 0.50, 0.40)
    g.add_color_stop_rgb(1, 0.30, 0.22, 0.18)
    c.set_source(g)
    c.rectangle(0, GROUND, W, H - GROUND)
    c.fill()
    for j in range(1, 9):                         # wavy rock layers, lit from above
        y = GROUND + j * 150
        c.move_to(0, y)
        for x in range(0, W + 40, 40):
            c.line_to(x, y + 14 * math.sin(x / 160 + j * 1.7))
        c.set_source_rgba(1, 1, 1, 0.10)
        c.set_line_width(5)
        c.stroke_preserve()
        c.set_source_rgba(0, 0, 0, 0.22)
        c.set_line_width(2)
        c.stroke()
    g = cairo.LinearGradient(0, H * 0.80, 0, H)      # heat from far below
    g.add_color_stop_rgba(0, 1, 0.35, 0.1, 0)
    g.add_color_stop_rgba(1, 1, 0.35, 0.1, 0.55)
    c.set_source(g)
    c.rectangle(0, H * 0.80, W, H * 0.2)
    c.fill()


def _plumbing_path(c, x):
    """Pipe from the vent down to a chamber: narrow neck near the top, wider below."""
    c.move_to(x - 22, GROUND - 4)
    c.curve_to(x - 22, NARROW_Y - 20, x - 18, NARROW_Y, x - 20, NARROW_Y + 10)
    c.curve_to(x - 60, NARROW_Y + 80, x - 70, H * 0.48, x - 90, H * 0.55)
    c.curve_to(x - 240, H * 0.58, x - 260, H * 0.70, x - 120, H * 0.72)
    c.curve_to(x - 40, H * 0.73, x + 60, H * 0.74, x + 160, H * 0.70)
    c.curve_to(x + 260, H * 0.66, x + 220, H * 0.57, x + 90, H * 0.54)
    c.curve_to(x + 70, H * 0.47, x + 60, NARROW_Y + 80, x + 20, NARROW_Y + 10)
    c.curve_to(x + 18, NARROW_Y, x + 22, NARROW_Y - 20, x + 22, GROUND - 4)
    c.close_path()


def pipe(c, st):
    mode = st.sc.get("mode", "build")
    x = W * 0.52
    erupt_at = 1.9 if mode == "blow" else 99
    pan = H * 0.42 * ease((st.t - erupt_at) / 0.7) if mode == "blow" else 0.0
    c.save()
    camera(c, st, push=0.03, cy=H * 0.5)
    c.translate(0, pan)
    # surface strip (sky, hills) above the ground line; when panning, the sky above grows
    sky(c, SKY_T, SKY_B, -pan - 10, GROUND + 2)
    clouds(c, st.T, -pan + H * 0.06, n=4, alpha=0.9, speed=10, seed=5, scale=0.7)
    mountains(c, GROUND - 40, st.T)
    pines(c, GROUND - 40, seed=4, n=20, s=0.8)
    c.set_source_rgb(0.80, 0.78, 0.66)
    c.rectangle(0, GROUND - 42, W, 44)
    c.fill()
    _rock(c)
    # the plumbing: dark cavity, then water filling it
    _plumbing_path(c, x)
    c.set_source_rgb(0.12, 0.09, 0.08)
    c.fill_preserve()
    c.save()
    c.clip()
    fill = 0.0 if mode == "build" and st.t < 0.2 else 1.0
    level = H * 0.75 - (H * 0.75 - (GROUND + 10)) * (ease(st.t / 1.6) if mode == "build" else fill)
    g = cairo.LinearGradient(0, GROUND, 0, H * 0.75)
    hot = min(1, st.t / 2.5) if mode == "build" else 1.0
    g.add_color_stop_rgb(0, *lerp(WATER, (0.95, 0.45, 0.30), 0.25 * hot))
    g.add_color_stop_rgb(1, *lerp(WATER, (0.95, 0.30, 0.15), 0.7 * hot))
    c.set_source(g)
    c.rectangle(0, level, W, H)
    c.fill()
    # steam bubbles: few while building, many and growing before the eruption
    nb = 6 if mode == "build" else 18
    for j in range(nb):
        ph = (st.T * (0.35 if mode == "build" else 0.9) + j / nb) % 1.0
        bx = x + 110 * math.sin(j * 2.3) * (1 - ph)
        by = H * 0.71 - ph * (H * 0.71 - NARROW_Y)
        r = (6 + 10 * ph) * (1 if mode == "build" else 1 + 1.5 * min(1, st.t / erupt_at))
        circle(c, bx, by, r, (1, 1, 1), 0.7 * (1 - ph * 0.5))
    c.restore()
    _plumbing_path(c, x)
    c.set_source_rgb(*INK)
    c.set_line_width(6)
    c.stroke()
    mound(c, x, GROUND + 4, 300)
    if mode == "build":
        steam(c, x, GROUND - 60, st.T, 0.7, 0.6)
    else:
        jk = ease_out((st.t - erupt_at) / 0.35)
        top = GROUND - 60 - (GROUND - 60 + pan - H * 0.20) * jk
        jet(c, x, GROUND - 58, top, st.T, min(1, jk * 1.5))
        if st.at(erupt_at):
            st.cues.append((st.t, "whoosh"))
            st.cues.append((st.t, "slap"))
    c.restore()

    # labels (screen space)
    if mode == "build":
        # thermometer
        k = pop_in(st, 0.4)
        if k > 0:
            c.save()
            c.translate(W * 0.16, H * 0.56)
            c.scale(k, k)
            rrect(c, -30, -200, 60, 360, 30)
            c.set_source_rgb(1, 1, 1)
            c.fill_preserve()
            c.set_source_rgb(*INK)
            c.set_line_width(6)
            c.stroke()
            circle(c, 0, 170, 50, RED, stroke=INK)
            lv = 300 * ease((st.t - 0.6) / 1.8)
            rrect(c, -14, 150 - lv, 28, lv + 20, 14)
            c.set_source_rgb(*RED)
            c.fill()
            c.set_source_rgb(*INK)
            c.set_line_width(4)
            c.move_to(-46, 150 - 230)
            c.line_to(46, 150 - 230)
            c.stroke()
            c.restore()
            kb = ease_out((st.t - 1.4) / 0.3)
            if kb > 0:
                tx, ty_ = W * 0.16 + 46 * k, H * 0.56 + (150 - 230) * k       # right end of the boiling tick
                lx, ly = W * 0.30, H * 0.44
                c.set_source_rgba(*INK, kb)
                c.set_line_width(5)
                c.move_to(tx, ty_)
                c.line_to(lx - 60, ty_)
                c.line_to(lx - 60, ly + 22)
                c.stroke()
                circle(c, tx, ty_, 8, INK, kb)
                label_tag(c, lx, ly, "BOILING POINT", kb, size=30)
            label_tag(c, W * 0.21, H * 0.56 + 290, "HOTTER THAN BOILING", ease_out((st.t - 2.0) / 0.3), size=32,
                      bg=RED)
        if st.at(0.4):
            st.cues.append((st.t, "pop"))
        if st.since(1) > 0:                        # the weight of water and rock pressing down
            for i, dx in enumerate((70, 210)):
                kk = ease_out((st.since(1) - 0.2 - i * 0.12) / 0.35)
                bob = 10 * math.sin(st.T * 4 + i)
                arrow(c, x + dx, H * 0.40 + bob, x + dx, H * 0.48 + bob, kk, col=(1, 1, 1), lw=16, head=40)
            label_tag(c, x + 350, H * 0.44, "WEIGHT", pop_in(st, st.sstart[1] + 0.6), size=40)
            if st.at_sent(1, 0.6):
                st.cues.append((st.t, "slap"))
        if st.since(2) > 0:
            k3 = pop_in(st, st.sstart[2] + 0.3)
            if k3 > 0:
                c.save()
                c.translate(x, NARROW_Y + 10)
                c.scale(k3, k3)
                c.set_source_rgb(*YELLOW)
                c.set_line_width(10)
                c.arc(0, 0, 80, 0, 2 * math.pi)
                c.stroke()
                c.restore()
            label_tag(c, x - 270, NARROW_Y + 6, "NARROW!", k3, size=44, bg=RED)
            if st.at_sent(2, 0.3):
                st.cues.append((st.t, "pop"))
    else:
        if st.t < erupt_at + 0.2:
            # pressure gauge
            k = pop_in(st, 0.1)
            if k > 0:
                c.save()
                c.translate(W * 0.20, H * 0.47)
                c.scale(k, k)
                circle(c, 0, 0, 100, (1, 1, 1), stroke=INK, lw=8)
                for i in range(7):
                    a = math.pi * (0.8 + i * 1.4 / 6)
                    c.set_source_rgb(*(RED if i >= 5 else INK))
                    c.set_line_width(6)
                    c.move_to(math.cos(a) * 70, math.sin(a) * 70)
                    c.line_to(math.cos(a) * 88, math.sin(a) * 88)
                    c.stroke()
                p = min(1, st.t / erupt_at) + 0.03 * math.sin(st.T * 30)
                a = math.pi * (0.8 + 1.4 * p)
                c.set_line_width(10)
                c.set_source_rgb(*RED)
                c.move_to(0, 0)
                c.line_to(math.cos(a) * 75, math.sin(a) * 75)
                c.stroke()
                circle(c, 0, 0, 14, INK)
                c.restore()
                label_tag(c, W * 0.20, H * 0.47 + 150, "PRESSURE", k, size=36)
        if st.since(1) > 0:
            # height ruler beside the jet
            k = ease_out((st.since(1) - 0.1) / 0.5)
            rx, ry0, ry1 = W * 0.80, H * 0.69, H * 0.25
            c.set_source_rgba(*INK, 0.85 * k)
            rrect(c, rx - 14, ry1 + (ry0 - ry1) * (1 - k), 28, (ry0 - ry1) * k, 10)
            c.fill()
            for i in range(9):
                yy = ry0 - (ry0 - ry1) * i / 8
                if yy < ry1 + (ry0 - ry1) * (1 - k):
                    continue
                c.set_source_rgb(1, 1, 1)
                c.set_line_width(4)
                c.move_to(rx - 26, yy)
                c.line_to(rx + 26, yy)
                c.stroke()
            stat_card(c, W * 0.70, H * 0.28, "180+ FT", "SOMETIMES", pop_in(st, st.sstart[1] + 0.4), big_size=96)
            if st.at_sent(1, 0.4):
                st.cues.append((st.t, "bell2"))
        # tiny Gus at the boardwalk, getting misted
        gk = ease_out((st.t - erupt_at - 0.4) / 0.4)
        if gk > 0:
            gus(c, W * 0.22, H * 0.62, 0.7, talk=0, t=st.T, look=0.9, brow=1.0, arm="up", wave=st.t, mood="smile")


# ------------------------------------------------------------------ 3. myth: every hour? never.

def gaps(c, st):
    """The real wait between eruptions: a dial from 0 to 3 hours, the band from 1 to 2 hours lit, the needle
    swinging back and forth inside it."""
    c.save()
    camera(c, st, push=0.06, cy=H * 0.4)
    hz = H * 0.56
    landscape(c, st, hz, mound_x=W * 0.70, mound_w=300)
    steam(c, W * 0.70, hz - 4, st.T, 0.7)
    c.set_source_rgba(0.1, 0.12, 0.2, 0.45)
    c.paint()
    c.restore()
    k = pop_in(st, 0.15)
    cx, cy, r = W * 0.5, H * 0.40, 290
    a0, span = 0.75 * math.pi, 1.5 * math.pi            # 0 h at lower left, 3 h at lower right

    def ang(h):
        return a0 + span * h / 3.0

    if k > 0:
        c.save()
        c.translate(cx, cy)
        c.scale(k, k)
        circle(c, 0, 0, r + 16, INK)
        circle(c, 0, 0, r, (1, 1, 1))
        # the 1-to-2-hour band
        kb = ease_out((st.t - 0.8) / 0.5)
        if kb > 0:
            c.set_line_width(70)
            c.set_source_rgba(0.30, 0.80, 0.40, kb)
            c.arc(0, 0, r - 50, ang(1.0), ang(1.0 + 1.0 * kb))
            c.stroke()
        for i in range(13):                             # a tick every 15 minutes
            h = i * 0.25
            a = ang(h)
            big = i % 4 == 0
            c.set_source_rgb(*INK)
            c.set_line_width(7 if big else 3)
            c.move_to(math.cos(a) * r * (0.80 if big else 0.86), math.sin(a) * r * (0.80 if big else 0.86))
            c.line_to(math.cos(a) * r * 0.94, math.sin(a) * r * 0.94)
            c.stroke()
        # needle: settles into the band, then swings between 1 and 2 hours (drawn under the hour labels)
        sw_ = ease_out((st.t - 0.5) / 0.8)
        h = 0.2 + (1.5 + 0.45 * math.sin((st.t - 0.5) * 2.2) - 0.2) * sw_
        a = ang(h)
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        c.set_source_rgb(*RED)
        c.set_line_width(16)
        c.move_to(0, 0)
        c.line_to(math.cos(a) * r * 0.78, math.sin(a) * r * 0.78)
        c.stroke()
        circle(c, 0, 0, 22, INK)
        for h, lab in ((0, "0"), (1, "1 HR"), (2, "2 HR"), (3, "3 HR")):
            a = ang(h)
            text(c, lab, math.cos(a) * r * 0.58, math.sin(a) * r * 0.58 + 14, 40, fill=INK, stroke=(1, 1, 1), sw=8)
        c.restore()
    if st.at(0.15):
        st.cues.append((st.t, "pop"))
    if st.at(0.8):
        st.cues.append((st.t, "paint"))
    label_tag(c, cx, cy + r + 90, "ABOUT 1 TO 2 HOURS", pop_in(st, 1.2), size=44, bg=(0.18, 0.55, 0.28))
    if st.at(1.2):
        st.cues.append((st.t, "bell1"))
    q = st.sent == 1
    gus(c, W * 0.22, H * 0.70, 0.9, talk=st.talk, t=st.T, look=0.5, arm="shrug" if q else "point",
        brow=0.7 if q else 0.3, mood="neutral")
    if q:
        qmarks(c, st, [(W * 0.37, H * 0.655)], st.sstart[1] + 0.2, size=90)


# ------------------------------------------------------------------ 4. trick: time the eruption itself

def mini_geyser(c, x, y, h, t, k):
    """Small card-sized geyser: sinter mound plus a jet of height h."""
    c.save()
    c.translate(x, y)
    c.scale(0.55, 0.55)
    mound(c, 0, 0, 260)
    jet(c, 0, -60, -60 - h, t, k)
    c.restore()


def pretzel(c, x, y, k):
    """A hot dog (the snack)."""
    if k <= 0:
        return
    c.save()
    c.translate(x, y)
    c.scale(k, k)
    c.rotate(-0.12)
    rrect(c, -120, -10, 240, 56, 28)                  # bun
    c.set_source_rgb(0.92, 0.70, 0.38)
    c.fill_preserve()
    c.set_source_rgb(*INK)
    c.set_line_width(6)
    c.stroke()
    rrect(c, -135, -26, 270, 40, 20)                  # sausage
    c.set_source_rgb(0.78, 0.28, 0.18)
    c.fill_preserve()
    c.set_source_rgb(*INK)
    c.stroke()
    c.set_source_rgb(*YELLOW)                         # mustard
    c.set_line_width(8)
    c.move_to(-100, -6)
    for i in range(10):
        c.line_to(-100 + (i + 1) * 20, -6 + (-10 if i % 2 == 0 else 6))
    c.stroke()
    c.restore()


def trick(c, st):
    c.save()
    camera(c, st, push=0.05, cy=H * 0.4)
    landscape(c, st, H * 0.62, mound_x=W * 0.62, mound_w=300)
    c.set_source_rgba(0.08, 0.1, 0.18, 0.40)
    c.paint()
    c.restore()
    # line 0: the stopwatch is the tool
    if st.sent == 0:
        k = pop_in(st, 0.3)
        label_tag(c, W * 0.55, H * 0.33, "TIME THE ERUPTION", k, size=50, bg=INK, fg=YELLOW)
        mini_geyser(c, W * 0.60, H * 0.56, 340, st.T, min(1, k))
        if st.at(0.3):
            st.cues.append((st.t, "pop"))
    rows = [(1, "SHORT ERUPTION", "SHORTER WAIT", 110, GREEN), (2, "LONG ERUPTION", "LONGER WAIT", 260, RED)]
    for i, (si, a, b, jh, col) in enumerate(rows):
        s = st.since(si)
        if s < 0:
            continue
        y = H * (0.27 + 0.20 * i)
        k = pop_in(st, st.sstart[si])
        if k <= 0:
            continue
        c.save()
        c.translate(W * 0.5, y)
        c.scale(k, k)
        c.set_source_rgba(*INK, 0.85)
        rrect(c, -460, -150, 920, 290, 36)
        c.fill()
        c.restore()
        c.save()
        c.rectangle(W * 0.5 - 460, y - 150, 920, 290)
        c.clip()
        mini_geyser(c, W * 0.5 - 330, y + 120, jh * min(1, s / 0.6), st.T, min(1, s / 0.3))
        c.restore()
        text(c, a, W * 0.5 + 80, y - 50, 52, fill=(1, 1, 1), stroke=None, sw=0, alpha=min(1, k))
        arrow(c, W * 0.5 - 40, y + 10, W * 0.5 + 160, y + 10, ease_out((s - 0.4) / 0.4), col=col, lw=12, head=30)
        kb = ease_out((s - 0.7) / 0.3)
        if kb > 0:
            text(c, b, W * 0.5 + 100, y + 95, 56, fill=col, stroke=None, sw=0, alpha=kb)
        if st.at_sent(si):
            st.cues.append((st.t, "pop"))
        if st.at_sent(si, 0.7):
            st.cues.append((st.t, "bell1" if i == 0 else "bell0"))
    if st.since(2) > 0.9:
        pretzel(c, W * 0.62, H * 0.71 + 10 * math.sin(st.T * 3), pop_in(st, st.sstart[2] + 0.9))
        label_tag(c, W * 0.62, H * 0.62, "GO GET A SNACK", pop_in(st, st.sstart[2] + 1.0), size=44, bg=RED)
        if st.at_sent(2, 0.9):
            st.cues.append((st.t, "pop"))
    gus(c, W * 0.22, H * 0.66, 0.9, talk=st.talk, t=st.T, look=0.6, arm="glass", prop="stopwatch",
        brow=0.6, mood="smile")


# ------------------------------------------------------------------ 5. score: 9 out of 10 within 10 minutes

def score(c, st):
    c.save()
    camera(c, st, push=0.05, cy=H * 0.4)
    rays(c, st, H * 0.36)
    c.restore()
    stat_card(c, W * 0.5, H * 0.32, "9 OUT OF 10", "RIGHT WITHIN 10 MINUTES", pop_in(st, 0.15), big_size=120)
    if st.at(0.15):
        st.cues.append((st.t, "bell2"))
    for i in range(10):
        x = W * 0.5 + (i % 5 - 2) * 150
        y = H * 0.47 + (i // 5) * 150
        k = pop_in(st, 0.8 + i * 0.12, 0.3)
        if k <= 0:
            continue
        c.save()
        c.translate(x, y)
        c.scale(k, k)
        good = i != 7
        circle(c, 0, 0, 58, GREEN if good else RED, stroke=INK, lw=6)
        c.set_source_rgb(1, 1, 1)
        c.set_line_width(14)
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        if good:
            c.move_to(-24, 2)
            c.line_to(-6, 22)
            c.line_to(26, -18)
        else:
            c.move_to(-20, -20)
            c.line_to(20, 20)
            c.move_to(20, -20)
            c.line_to(-20, 20)
        c.stroke()
        c.restore()
        if st.at(0.8 + i * 0.12):
            st.cues.append((st.t, "pop"))
    gus(c, W * 0.22, H * 0.70, 0.85, talk=st.talk, t=st.T, look=0.6, arm="up", wave=st.t, brow=0.6, mood="smile")


# ------------------------------------------------------------------ 6. wrap: named for being steady

def wrap(c, st):
    c.save()
    camera(c, st, push=0.06, cy=H * 0.5)
    hz = H * 0.56
    landscape(c, st, hz, mound_x=W * 0.62, mound_w=320)
    jet(c, W * 0.62, hz - 2, H * 0.12, st.T, ease_out((st.t - 0.2) / 0.6))
    # warm old-photo tint
    c.set_source_rgba(0.85, 0.65, 0.35, 0.22)
    c.paint()
    c.restore()
    if st.at(0.2):
        st.cues.append((st.t, "whoosh"))
    # wooden sign drops in
    k = pop_in(st, 1.6, 0.4)
    if k > 0:
        c.save()
        c.translate(W * 0.50, H * 0.42)
        c.rotate(-0.03)
        c.scale(k, k)
        c.set_source_rgb(0.40, 0.25, 0.12)
        c.rectangle(-16, 40, 32, 220)
        c.fill()
        rrect(c, -330, -110, 660, 190, 24)
        c.set_source_rgb(0.62, 0.40, 0.20)
        c.fill_preserve()
        c.set_source_rgb(*INK)
        c.set_line_width(8)
        c.stroke()
        for j in range(3):
            c.set_source_rgba(0, 0, 0, 0.12)
            c.set_line_width(3)
            c.move_to(-310, -60 + j * 55)
            c.line_to(310, -50 + j * 55)
            c.stroke()
        text(c, "OLD FAITHFUL", 0, 10, 86, fill=(1, 0.95, 0.80), stroke=INK, sw=10)
        text(c, "NAMED 1870", 0, 62, 36, fill=YELLOW, stroke=None, sw=0, weight="ExtraBold")
        c.restore()
    if st.at(1.6):
        st.cues.append((st.t, "slap"))
    label_tag(c, W * 0.5, H * 0.28, "NOT HOURLY, BUT STEADY", pop_in(st, 0.6), size=40)
    if st.at(0.6):
        st.cues.append((st.t, "pop"))
    gus(c, W * 0.22, H * 0.66, 0.9, talk=st.talk, t=st.T, look=0.7, arm="up", wave=st.t * 0.2, brow=0.4,
        mood="smile")


PAINTERS = {"s008_hook": hook, "s008_pipe": pipe, "s008_gaps": gaps, "s008_trick": trick, "s008_score": score,
            "s008_wrap": wrap}

"""s010: Why is Oregon's Crater Lake so blue?"""

from __future__ import annotations

from kit import *  # noqa: F401,F403

LAKE = (0.04, 0.24, 0.72)
LAKE_DEEP = (0.01, 0.09, 0.40)
CRAYON = (0.40, 0.66, 0.98)
CLIFF = (0.52, 0.46, 0.43)
CLIFF_DARK = (0.38, 0.33, 0.32)
PINE = (0.13, 0.32, 0.22)
SNOW = (0.97, 0.98, 1.0)
RED = (0.86, 0.17, 0.15)
RAYS = [((0.95, 0.20, 0.15), 0.47), ((1.0, 0.55, 0.10), 0.51), ((1.0, 0.88, 0.20), 0.56), ((0.30, 0.85, 0.35), 0.66),
        ((0.30, 0.62, 1.0), 0.77)]


def crayon(c, x, y, ang, s=1.0, col=CRAYON):
    """A wax crayon centred at (x, y), pointing along ang."""
    c.save()
    c.translate(x, y)
    c.rotate(ang)
    c.scale(s, s)
    L, R = 260, 34
    rrect(c, -L / 2, -R, L, 2 * R, 12)
    c.set_source_rgb(*col)
    c.fill_preserve()
    c.set_source_rgb(*INK)
    c.set_line_width(6)
    c.stroke()
    c.set_source_rgb(*shade(col, 0.7))
    c.rectangle(-L * 0.30, -R + 3, L * 0.55, 2 * R - 6)
    c.fill()
    for xx in (-L * 0.25, L * 0.20):
        c.set_source_rgb(*INK)
        c.set_line_width(4)
        c.move_to(xx, -R + 6)
        c.line_to(xx, R - 6)
        c.stroke()
    poly(c, [(L / 2, -R + 6), (L / 2 + 70, 0), (L / 2, R - 6)], col, stroke=INK, lw=6)
    c.restore()


def pine(c, x, y, h, col=PINE, snow=0.0):
    c.set_source_rgb(0.30, 0.20, 0.12)
    c.rectangle(x - h * 0.05, y - h * 0.18, h * 0.10, h * 0.18)
    c.fill()
    for k in range(3):
        yb = y - h * 0.15 - k * h * 0.25
        w = h * (0.36 - 0.09 * k)
        poly(c, [(x - w, yb), (x, yb - h * 0.42), (x + w, yb)], col)
        if snow:
            poly(c, [(x - w * 0.35, yb - h * 0.28), (x, yb - h * 0.42), (x + w * 0.35, yb - h * 0.28)], SNOW, alpha=snow)


def jagged(c, y, amp, seed, col, y_bottom, step=40):
    rng = random.Random(seed)
    c.move_to(-20, y_bottom)
    for x in range(-20, W + 60, step):
        c.line_to(x, y - rng.random() * amp - amp * 0.4 * math.sin(x / 210 + seed))
    c.line_to(W + 60, y_bottom)
    c.close_path()
    c.set_source_rgb(*col)
    c.fill()


def lake_view(c, st, lake_col=LAKE):
    """Crater Lake from the rim: far cliffs with snow, the deep blue lake, Wizard Island, pines in front."""
    sky(c, DAY_TOP, DAY_BOT, 0, H * 0.46)
    clouds(c, st.T, H * 0.17, n=3, alpha=0.7, speed=10, seed=3, scale=0.8)
    jagged(c, H * 0.395, 46, 2, CLIFF, H * 0.50)
    rng = random.Random(4)                       # snow streaks on the far rim
    for i in range(18):
        x = rng.random() * W
        poly(c, [(x - 40, H * 0.385), (x, H * 0.37 - rng.random() * 20), (x + 50, H * 0.39), (x + 10, H * 0.40)], SNOW,
             alpha=0.85)
    jagged(c, H * 0.43, 20, 5, CLIFF_DARK, H * 0.50)
    sky(c, shade(lake_col, 0.85), lake_col, H * 0.44, H * 0.62)
    for i in range(9):                           # shimmer
        y = H * (0.46 + 0.016 * i)
        x = (st.T * (30 + 8 * i) + i * 170) % (W + 300) - 150
        c.set_source_rgba(1, 1, 1, 0.12 + 0.02 * (i % 3))
        c.set_line_width(4)
        c.move_to(x, y)
        c.line_to(x + 90 + 10 * i, y)
        c.stroke()
    # Wizard Island
    ix, iy = W * 0.30, H * 0.47
    poly(c, [(ix - 170, iy + 10), (ix - 40, iy - 85), (ix + 40, iy - 88), (ix + 190, iy + 10)], (0.26, 0.22, 0.21),
         stroke=INK, lw=4)
    for k in range(5):
        pine(c, ix - 110 + k * 45, iy + 4 - 25 * math.sin(k / 4 * math.pi), 44, col=(0.10, 0.26, 0.18))
    # near rim
    jagged(c, H * 0.62, 30, 8, (0.50, 0.45, 0.40), H)
    sky(c, (0.48, 0.43, 0.38), (0.36, 0.32, 0.28), H * 0.66, H)
    for x, h in ((W * 0.04, 360), (W * 0.93, 420), (W * 0.84, 300), (W * 0.13, 260)):
        pine(c, x, H * 0.70, h, snow=0.9)


def lake_and_gus(c, st, arm="point", crayon_k=0.0, mood="neutral", brow=0.4, lake_col=LAKE):
    c.save()
    camera(c, st, push=0.08, cy=H * 0.5)
    lake_view(c, st, lake_col)
    c.restore()
    gus(c, GUSX - 10, GUSY + 50, 0.95, talk=st.talk, t=st.T, look=0.5, arm=arm, mood=mood, brow=brow)
    if crayon_k > 0:
        s = 0.95
        hx, hy = GUSX - 10 + 186 * s, GUSY + 50 + 101 * s + math.sin(st.T * 2.2) * 3 * s
        crayon(c, hx + 60, hy - 80, -0.9, 0.9 * crayon_k)


# ------------------------------------------------------------------ 1. hook: bluer than my crayon

def hook(c, st):
    n = len(st.sstart)
    s1 = st.since(1) if n > 1 else -1
    ck = pop_in(st, st.sstart[1]) if s1 > 0 else 0.0
    lake_and_gus(c, st, arm="point", crayon_k=ck, brow=0.7 if s1 < 0 else -0.3, mood="neutral")
    if s1 < 0:
        qmarks(c, st, [(W * 0.55, H * 0.36), (W * 0.72, H * 0.34), (W * 0.88, H * 0.37)], st.sstart[0] + 1.2, size=100)
    else:
        k = pop_in(st, st.sstart[1] + 0.3)
        for x, col, lab in ((W * 0.32, CRAYON, "MY CRAYON"), (W * 0.72, LAKE, "THE LAKE")):
            if k > 0:
                circle(c, x, H * 0.29, 105 * k, col, stroke=(1, 1, 1), lw=10)
                label_tag(c, x, H * 0.29 + 160, lab, k, size=40)
        text(c, "VS", W * 0.52, H * 0.29 + 30, 80 * min(1, k), fill=YELLOW, sw=14)
        cue(st, st.sstart[1] + 0.3, "pop")
        cue(st, st.sstart[1], "whoosh")


# ------------------------------------------------------------------ 4. volcano: Mount Mazama erupts and collapses

PEAK = (W * 0.60, H * 0.30)
BASE_Y = H * 0.66


def _slope(side, y):
    """x on the mountain's left (-1) or right (+1) slope at height y."""
    x_base = -100 if side < 0 else W + 100
    f = (BASE_Y - y) / (BASE_Y - PEAK[1])
    return x_base + (PEAK[0] - x_base) * f


def volcano(c, st):
    n = len(st.sstart)
    s1 = st.since(1) if n > 1 else -1
    erupt = max(0.0, min(1.0, (s1 - 1.0) / 1.0)) if s1 > 0 else 0.0
    collapse = ease((s1 - 2.6) / 0.9) if s1 > 0 else 0.0
    fade = 1 - ease((s1 - 3.6) / 1.2) if s1 > 0 else 1.0
    c.save()
    camera(c, st, push=0.14, cy=H * 0.42)
    amp = 3 + 4 * ease(st.t / 2.0) if s1 < 0.9 else (11 if s1 < 3.8 else 0)   # a rumble from the start
    c.translate(amp * math.sin(st.T * 53), 0.7 * amp * math.sin(st.T * 41))
    top = tuple(lerp(a, b, erupt * fade * 0.6) for a, b in zip(DAY_TOP, (0.35, 0.25, 0.25)))
    sky(c, top, DAY_BOT, 0, BASE_Y)
    clouds(c, st.T, H * 0.20, n=3, alpha=0.6, speed=10, seed=6, scale=0.7)
    rim_y = PEAK[1] + 0.40 * (BASE_Y - PEAK[1])          # the top 40% of the cone goes
    lx, rx = _slope(-1, rim_y), _slope(1, rim_y)
    floor_y = H * 0.545
    mid_h = PEAK[1] + 0.20 * (BASE_Y - PEAK[1])
    il = (lerp(_slope(-1, mid_h), lx + 110, collapse), lerp(mid_h, floor_y, collapse))
    ir = (lerp(_slope(1, mid_h), rx - 110, collapse), lerp(mid_h, floor_y, collapse))
    mid = (PEAK[0], lerp(PEAK[1], floor_y + 12, collapse))
    pts = [(-100, BASE_Y), (lx, rim_y), il, mid, ir, (rx, rim_y), (W + 100, BASE_Y)]
    poly(c, pts, (0.46, 0.40, 0.42), stroke=INK, lw=6)
    if collapse < 1:                                     # snow cap
        sy = PEAK[1] + 0.16 * (BASE_Y - PEAK[1])
        cap = [(_slope(-1, sy), sy + 10), il if collapse > 0 else (PEAK[0], PEAK[1]), mid, ir if collapse > 0 else mid,
               (_slope(1, sy), sy + 10)]
        poly(c, cap, SNOW, alpha=1 - collapse)
    if collapse > 0.02:                                  # the far wall of the new bowl, seen over the near rim
        far = [(lx, rim_y), (lx + 50, rim_y - 34 * collapse), (rx - 50, rim_y - 34 * collapse), (rx, rim_y), ir, mid, il]
        poly(c, far, (0.30, 0.25, 0.27), alpha=collapse, stroke=INK, lw=5)
        poly(c, [il, mid, ir, (ir[0] - 40, ir[1] + 4), (il[0] + 40, il[1] + 4)], (0.22, 0.18, 0.20), alpha=collapse)
        for side, x in ((-1, lx), (1, rx)):
            poly(c, [(x - 60, rim_y + 22), (x, rim_y - 2), (x + 60, rim_y + 22)], SNOW, alpha=collapse)
        if collapse < 1:                                 # chunks of the old summit tumble in
            rng = random.Random(9)
            for i in range(10):
                x0 = PEAK[0] + rng.uniform(-150, 150)
                y0 = lerp(PEAK[1] + 40, floor_y - 20, ease(collapse * (1 + rng.random() * 0.5)))
                r = 18 + 22 * rng.random()
                poly(c, [(x0 - r, y0), (x0, y0 - r), (x0 + r, y0 + 4), (x0 + 4, y0 + r)], CLIFF_DARK, stroke=INK, lw=3)
        if collapse < 1 or s1 < 4.6:                     # dust from the collapse
            for i in range(7):
                circle(c, lerp(lx + 60, rx - 60, i / 6), floor_y - 40 - 30 * math.sin(i * 1.7 + st.T), 70,
                       (0.62, 0.56, 0.52), alpha=0.5 * min(collapse * 2, 1) * (1 - ease((s1 - 3.6) / 1.0)))
    if s1 < 1.0:                                         # steam puffs from the summit from the very start
        rng = random.Random(4)
        for i in range(8):
            ph = (st.T * 0.35 + i / 8) % 1.0
            x = PEAK[0] + 30 * math.sin(i * 2.1) + ph * 160
            y = PEAK[1] - 20 - ph * 300
            circle(c, x, y, 26 + 60 * ph, (0.92, 0.92, 0.94), alpha=0.7 * (1 - ph) * min(1, st.t / 0.4))
    mid_y = mid[1]
    # eruption: ash column and glow
    if erupt > 0 and fade > 0:
        a = erupt * fade
        glow(c, PEAK[0], mid_y, 260, (1, 0.55, 0.15), 0.8 * a)
        rng = random.Random(3)
        for i in range(16):
            ph = (st.T * 0.5 + i / 16) % 1.0
            r = 50 + 120 * ph
            x = PEAK[0] + rng.uniform(-60, 60) + ph * rng.uniform(-200, 200)
            y = mid_y - 40 - ph * 520 * erupt
            circle(c, x, y, r, (0.42, 0.38, 0.38), alpha=0.75 * a * (1 - 0.6 * ph))
        for side in (-1, 1):
            c.set_source_rgba(1, 0.45, 0.10, 0.9 * a)
            c.set_line_width(14)
            c.move_to(PEAK[0] + side * 30, mid_y + 10)
            c.line_to(PEAK[0] + side * (60 + 120 * erupt), mid_y + 140 * erupt)
            c.stroke()
    cue(st, st.sstart[1] + 1.0 if n > 1 else 99, "slap")
    cue(st, st.sstart[1] + 2.6 if n > 1 else 99, "whoosh")
    # forest in front
    sky(c, (0.24, 0.38, 0.26), (0.16, 0.28, 0.18), BASE_Y, H)
    for i in range(9):
        pine(c, W * (0.05 + 0.12 * i), BASE_Y + 40 + (i % 2) * 30, 150 + (i % 3) * 30)
    c.restore()
    gus(c, GUSX - 20, GUSY + 70, 0.92, talk=st.talk, t=st.T, look=0.8, arm="point" if s1 < 0 else "shrug",
        brow=0.5 if erupt == 0 else -0.8, mood="neutral")
    if s1 < 0:
        label_tag(c, W * 0.60, H * 0.24, "MOUNT MAZAMA", pop_in(st, st.sstart[0] + 1.0), size=52)
        cue(st, st.sstart[0] + 1.0, "pop")
    else:
        label_tag(c, W * 0.55, H * 0.24, "ABOUT 7,700 YEARS AGO", pop_in(st, st.sstart[1] + 0.2), size=46)
        k = pop_in(st, st.sstart[1] + 3.6)
        if k > 0:
            label_tag(c, PEAK[0], H * 0.40, "GIANT BOWL", k, size=46, bg=(0.75, 0.15, 0.13))
            cue(st, st.sstart[1] + 3.6, "pop")


# ------------------------------------------------------------------ 5. fill: no rivers, just rain and snow; 1,943 ft

BX, BTOP, BRX = W * 0.54, H * 0.33, W * 0.40     # rim well above Wizard Island, both rims on screen
BBOT = H * 0.77


def bowl_y(x):
    u = (x - BX) / BRX
    if abs(u) >= 1:
        return BTOP
    return BTOP + (BBOT - BTOP) * math.sqrt(1 - u * u)


def fill(c, st):
    n = len(st.sstart)
    s1 = st.since(1) if n > 1 else -1
    s2 = st.since(2) if n > 2 else -1
    s3 = st.since(3) if n > 3 else -1
    level = lerp(BBOT, H * 0.50, ease(s1 / 4.5)) if s1 > 0 else BBOT
    precip = ease_out(s1 / 0.6) * (1 - ease(s2 / 1.0) if s2 > 0 else 1.0) if s1 > 0 else 0.0
    c.save()
    camera(c, st, push=0.05, cy=H * 0.5)
    sky(c, DAY_TOP, DAY_BOT, 0, BTOP)
    if precip > 0:
        clouds(c, st.T, H * 0.17, n=6, alpha=0.95 * precip, speed=8, seed=11, col=(0.82, 0.85, 0.90), scale=1.0)
    # rock around the bowl
    sky(c, CLIFF, CLIFF_DARK, BTOP, H)
    for k in range(1, 6):
        c.set_source_rgba(*shade(CLIFF_DARK, 0.85), 0.5)
        c.set_line_width(5)
        yy = BTOP + k * 140
        c.move_to(0, yy)
        for xx in range(0, W + 40, 40):
            c.line_to(xx, yy + 10 * math.sin(xx / 140 + k))
        c.stroke()
    # bowl (air), then water up to the level
    c.move_to(BX - BRX, BTOP)
    for i in range(61):
        x = BX - BRX + 2 * BRX * i / 60
        c.line_to(x, bowl_y(x))
    c.close_path()
    c.save()
    c.clip()
    sky(c, (0.80, 0.90, 0.98), (0.70, 0.80, 0.90), BTOP, BBOT)
    if level < BBOT:
        sky(c, LAKE, LAKE_DEEP, level, BBOT)
        c.set_source_rgba(1, 1, 1, 0.5)
        c.set_line_width(5)
        c.move_to(0, level)
        for xx in range(0, W + 30, 30):
            c.line_to(xx, level + 4 * math.sin(xx / 50 + st.T * 3))
        c.stroke()
    c.restore()
    # Wizard Island: a cone rising from the bowl floor
    ix = BX - 150
    top_y = H * 0.395                                  # 767 ft above a 1,943 ft deep lake, to scale
    cone = [(ix - 260, BBOT + 30), (ix - 120, top_y + 150), (ix - 45, top_y), (ix - 14, top_y + 18),
            (ix + 14, top_y + 18), (ix + 45, top_y), (ix + 130, top_y + 150), (ix + 260, BBOT + 30)]
    c.save()
    c.move_to(BX - BRX, BTOP - 400)
    c.line_to(BX - BRX, BTOP)
    for i in range(61):
        x = BX - BRX + 2 * BRX * i / 60
        c.line_to(x, bowl_y(x))
    c.line_to(BX + BRX, BTOP - 400)
    c.close_path()
    c.clip()
    poly(c, cone, (0.30, 0.24, 0.22), stroke=INK, lw=5)
    c.restore()
    for k in range(3):
        pine(c, ix - 50 + k * 50, top_y + 70 + (k % 2) * 12, 52, col=(0.10, 0.30, 0.18))
    if level < BBOT:                                   # redraw the water over the island's base, a little see-through
        c.save()
        c.move_to(BX - BRX, BTOP)
        for i in range(61):
            x = BX - BRX + 2 * BRX * i / 60
            c.line_to(x, bowl_y(x))
        c.close_path()
        c.clip()
        c.set_source_rgba(*LAKE, 0.55)
        c.rectangle(0, level + 3, W, H)
        c.fill()
        c.restore()
    c.move_to(BX - BRX, BTOP)
    for i in range(61):
        x = BX - BRX + 2 * BRX * i / 60
        c.line_to(x, bowl_y(x))
    c.set_source_rgb(*INK)
    c.set_line_width(8)
    c.stroke()
    # rain and snow
    if precip > 0:
        rng = random.Random(6)
        for i in range(60):
            x0 = W * 0.12 + rng.random() * W * 0.8
            sp = 260 + 200 * rng.random()
            y0 = H * 0.20 + (rng.random() * 600 + st.T * sp) % (level - H * 0.20)
            if i % 2:
                circle(c, x0 + 8 * math.sin(st.T * 3 + i), y0, 9, SNOW, alpha=precip)
            else:
                c.set_source_rgba(0.70, 0.82, 1.0, 0.8 * precip)
                c.set_line_width(4)
                c.move_to(x0, y0)
                c.line_to(x0 - 6, y0 + 36)
                c.stroke()
    c.restore()
    # Gus on the left rim with a spyglass, collecting snow on his hat
    gx, gy, gs = W * 0.09, BTOP - 345 * 0.72 + 8, 0.72
    gus(c, gx, gy, gs, talk=st.talk, t=st.T, look=0.8, arm="glass" if s1 < 0 else "shrug", prop="spyglass" if s1 < 0 else None,
        brow=0.6 if s1 < 0 else -0.4)
    if precip > 0:
        pile = min(1, max(0, s1 / 3.0))
        c.save()
        c.translate(gx, gy - 118 * gs + math.sin(st.T * 2.2) * 3 * gs)
        c.scale(1, 0.55)
        circle(c, 0, 0, 70 * gs * pile, SNOW, stroke=INK, lw=3)
        c.restore()
    if s1 < 0:
        qmarks(c, st, [(W * 0.92, H * 0.38), (W * 0.62, H * 0.33)], st.sstart[0] + 0.5, size=90)
        label_tag(c, W * 0.70, H * 0.395, "RIVER?", pop_in(st, st.sstart[0] + 0.4), size=44)
    elif s2 < 0:
        stamp(c, W * 0.60, H * 0.34, "NO RIVERS", pop_in(st, st.sstart[1], 0.25), size=84)
        cue(st, st.sstart[1], "slap")
    if s2 > 0 and s3 < 0:
        k = pop_in(st, st.sstart[2] + 0.5)
        label_tag(c, ix + 140, H * 0.345, "A LITTLE VOLCANO", k, size=44, bg=(0.75, 0.15, 0.13))
        arrow(c, ix + 90, H * 0.36, ix + 30, H * 0.40, k)
        cue(st, st.sstart[2] + 0.5, "pop")
    if s3 > 0:
        lx = W * 0.70
        k = ease((s3 - 0.4) / 1.4)
        y0, y1 = level + 6, bowl_y(lx) - 6
        c.set_source_rgb(*YELLOW)
        c.set_line_width(8)
        c.set_dash([18, 12])
        c.move_to(lx, y0)
        c.line_to(lx, y0 + (y1 - y0) * k)
        c.stroke()
        c.set_dash([])
        if k > 0:
            ft = int(round(count_up(st, st.sstart[3] + 0.4, 1.4, 1943)))
            text(c, f"{ft:,} FT", W * 0.74, H * 0.37, 100, fill=(1, 1, 1), sw=14)
            label_tag(c, W * 0.74, H * 0.41, "DEEPEST IN THE U.S.", pop_in(st, st.sstart[3] + 1.9), size=36,
                      bg=(0.75, 0.15, 0.13))
        cue(st, st.sstart[3] + 1.9, "bell1")


# ------------------------------------------------------------------ 6. light: water soaks up reds and yellows, blue bounces back

SURF = H * 0.40
ENTRY = (W * 0.60, SURF)
SUN_XY = (W * 0.86, H * 0.09)


def boat(c, x, y, t):
    yy = y + 6 * math.sin(t * 2)
    poly(c, [(x - 190, yy - 30), (x + 190, yy - 30), (x + 140, yy + 50), (x - 140, yy + 50)], (0.62, 0.34, 0.18),
         stroke=INK, lw=6)
    c.set_source_rgba(1, 1, 1, 0.4)
    c.set_line_width(5)
    c.move_to(x - 160, yy - 8)
    c.line_to(x + 160, yy - 8)
    c.stroke()
    return yy


def gus_in_boat(c, st, x, y, arm="point", brow=0.4, mood="neutral", look=0.6, prop=None, gs=0.72):
    yy = y + 6 * math.sin(st.T * 2)
    gus(c, x, yy - 235 * gs, gs, talk=st.talk, t=st.T, look=look, arm=arm, brow=brow, mood=mood, prop=prop)
    boat(c, x, y, st.T)
    return x, yy - 235 * gs


def water_column(c, st, top_col=(0.10, 0.45, 0.85), bot_col=LAKE_DEEP):
    sky(c, top_col, bot_col, SURF, H)
    rng = random.Random(1)
    for i in range(30):
        ph = (st.T * 0.08 + rng.random()) % 1.0
        circle(c, rng.random() * W, SURF + (1 - ph) * (H - SURF), 3 + 3 * rng.random(), (1, 1, 1), alpha=0.12)
    c.set_source_rgba(1, 1, 1, 0.7)
    c.set_line_width(6)
    c.move_to(0, SURF)
    for xx in range(0, W + 30, 30):
        c.line_to(xx, SURF + 5 * math.sin(xx / 60 + st.T * 2.5))
    c.stroke()


def light(c, st):
    n = len(st.sstart)
    s0 = st.since(0)
    s1 = st.since(1) if n > 1 else -1
    s2 = st.since(2) if n > 2 else -1
    c.save()
    camera(c, st, push=0.05, cy=H * 0.45)
    sky(c, DAY_TOP, DAY_BOT, 0, SURF)
    sun(c, *SUN_XY, r=80, t=st.T)
    water_column(c, st)
    # white sunlight beam to the water
    kb = ease((s0 - 0.6) / 0.6)
    if kb > 0:
        ex = SUN_XY[0] + (ENTRY[0] - SUN_XY[0]) * kb
        ey = SUN_XY[1] + (ENTRY[1] - SUN_XY[1]) * kb
        for col, w in ((INK, 30), ((1, 1, 0.92), 20)):
            c.set_source_rgb(*col)
            c.set_line_width(w)
            c.set_line_cap(cairo.LINE_CAP_ROUND)
            c.move_to(*SUN_XY)
            c.line_to(ex, ey)
            c.stroke()
    # the colours fan out under the water
    kr = ease((s0 - 1.3) / 1.0)
    soak = ease(s1 / 1.6) if s1 > 0 else 0.0
    ends = []
    for i, (col, stop) in enumerate(RAYS):
        x1 = W * (0.50 + 0.065 * i)
        full = H * 0.78
        y_end = full - (full - H * stop) * (soak if i < 3 else 0)
        y1 = SURF + (y_end - SURF) * kr
        fx = ENTRY[0] + (x1 - ENTRY[0]) * (y1 - SURF) / (full - SURF)
        if kr > 0:
            for cc, w in ((INK, 24), (col, 15)):
                c.set_source_rgb(*cc)
                c.set_line_width(w)
                c.set_line_cap(cairo.LINE_CAP_ROUND)
                c.move_to(*ENTRY)
                c.line_to(fx, y1)
                c.stroke()
        ends.append((fx, y1))
        if i < 3 and soak > 0.05:              # fizz where the colour gets soaked up
            for j in range(5):
                ph = (st.T * 1.2 + j / 5 + i * 0.13) % 1.0
                circle(c, fx + 26 * math.sin(j * 2.1 + st.T * 3), y1 - ph * 90, 7 * (1 - ph) + 2, col,
                       alpha=0.8 * (1 - ph) * soak)
    if s1 > 0:
        cue(st, st.sstart[1] + 0.3, "bubble")
    # blue bounces back up to Gus's eye
    gx, gy = W * 0.22, SURF
    if s2 > 0:
        kb2 = ease(s2 / 1.6)
        bx, by = ends[4]
        p0 = (ENTRY[0] + (bx - ENTRY[0]) * 0.55, SURF + (by - SURF) * 0.55)
        path = [p0, (p0[0] - 110, p0[1] - 40), (p0[0] - 150, p0[1] - 160), (gx + 240, SURF + 60), (gx + 70, SURF - 160)]
        tot = len(path) - 1
        upto = kb2 * tot
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        for cc, w in ((INK, 22), (RAYS[4][0], 13)):
            c.set_source_rgb(*cc)
            c.set_line_width(w)
            c.move_to(*path[0])
            for i in range(tot):
                if i >= upto:
                    break
                f = min(1, upto - i)
                (x0, y0), (x1_, y1_) = path[i], path[i + 1]
                c.line_to(x0 + (x1_ - x0) * f, y0 + (y1_ - y0) * f)
            c.stroke()
        if kb2 >= 1:
            glow(c, gx + 70, SURF - 160, 90, RAYS[4][0], 0.6 + 0.3 * math.sin(st.T * 6))
        cue(st, st.sstart[2] + 1.5, "bell0")
    c.restore()
    gus_in_boat(c, st, gx, gy, arm="point" if s2 < 0 else "up", brow=0.5, mood="smile" if s2 > 1.5 else "neutral",
                look=0.8)
    label_tag(c, W * 0.56, H * 0.255, "SUNLIGHT = EVERY COLOR", pop_in(st, st.sstart[0] + 1.6), size=42)
    cue(st, st.sstart[0] + 1.6, "pop")
    if s1 > 0:
        label_tag(c, W * 0.27, H * 0.52, "REDS & YELLOWS:", pop_in(st, st.sstart[1] + 0.8), size=40,
                  bg=(0.75, 0.15, 0.13))
        label_tag(c, W * 0.27, H * 0.52 + 72, "SOAKED UP", pop_in(st, st.sstart[1] + 0.9), size=40,
                  bg=(0.75, 0.15, 0.13))
    if s2 > 0:
        label_tag(c, W * 0.27, H * 0.66, "BLUE BOUNCES BACK", pop_in(st, st.sstart[2] + 1.0), size=40,
                  bg=(0.12, 0.35, 0.75))


# ------------------------------------------------------------------ 7. clear: nothing to muddy it; the 1997 disk

def jar(c, x, y, w, h, water, specks, t, seed=1):
    c.save()
    rrect(c, x - w / 2, y - h / 2, w, h, 40)
    c.clip_preserve()
    c.set_source_rgba(1, 1, 1, 0.25)
    c.fill_preserve()
    c.new_path()
    g = cairo.LinearGradient(0, y - h / 2 + 50, 0, y + h / 2)
    g.add_color_stop_rgb(0, *water)
    g.add_color_stop_rgb(1, *shade(water, 0.8))
    c.set_source(g)
    c.rectangle(x - w / 2, y - h / 2 + 50, w, h)
    c.fill()
    rng = random.Random(seed)
    for i in range(specks):
        ph = (t * 0.05 * (0.5 + rng.random()) + rng.random()) % 1.0
        circle(c, x - w / 2 + rng.random() * w, y - h / 2 + 60 + ph * (h - 70), 4 + 6 * rng.random(), (0.30, 0.20, 0.10),
               alpha=0.85)
    c.restore()
    rrect(c, x - w / 2, y - h / 2, w, h, 40)
    c.set_source_rgb(*INK)
    c.set_line_width(9)
    c.stroke()
    c.set_source_rgba(1, 1, 1, 0.6)
    c.set_line_width(10)
    c.move_to(x - w / 2 + 34, y - h / 2 + 90)
    c.line_to(x - w / 2 + 34, y + h / 2 - 60)
    c.stroke()


def clear(c, st):
    n = len(st.sstart)
    s1 = st.since(1) if n > 1 else -1
    mix = ease((s1 + 0.15) / 0.5) if s1 > -0.15 else 0.0
    if mix < 1:
        c.save()
        camera(c, st, push=0.06, cy=H * 0.45)
        rays(c, st, H * 0.45)
        k1 = pop_in(st, 0.2)
        k2 = pop_in(st, 0.5)
        if k1 > 0:
            c.save()
            c.translate(W * 0.29, H * 0.45)
            c.scale(k1, k1)
            jar(c, 0, 0, 300, 420, (0.55, 0.42, 0.24), 34, st.T, seed=2)
            c.restore()
        if k2 > 0:
            c.save()
            c.translate(W * 0.71, H * 0.45)
            c.scale(k2, k2)
            jar(c, 0, 0, 300, 420, LAKE, 0, st.T)
            c.restore()
        label_tag(c, W * 0.29, H * 0.29, "MUDDY POND", k1, size=40, bg=(0.45, 0.30, 0.15))
        label_tag(c, W * 0.71, H * 0.29, "CRATER LAKE", k2, size=40, bg=(0.06, 0.25, 0.70))
        cue(st, 0.2, "pop")
        cue(st, 0.5, "pop")
        c.restore()
        gus(c, W * 0.50, H * 0.71, 0.62, talk=st.talk, t=st.T, look=0.3, arm="point", brow=0.5, mood="smile")
    if mix > 0:
        c.push_group()
        c.save()
        camera(c, st, push=0.05, cy=H * 0.45)
        sky(c, DAY_TOP, DAY_BOT, 0, SURF)
        clouds(c, st.T, H * 0.20, n=3, alpha=0.6, speed=10, seed=2, scale=0.7)
        water_column(c, st, top_col=(0.16, 0.55, 0.92), bot_col=LAKE)
        dx = W * 0.40
        d = ease((s1 - 0.4) / 2.6) if s1 > 0 else 0.0
        dy = SURF + 40 + d * (H * 0.73 - SURF - 40)
        c.set_source_rgba(1, 1, 1, 0.9)
        c.set_line_width(3)
        c.move_to(W * 0.22 + 150, SURF - 150)
        c.line_to(dx, dy - 20)
        c.stroke()
        c.save()
        c.translate(dx, dy)
        c.scale(1, 0.42)
        circle(c, 0, 0, 70, (1, 1, 1), stroke=INK, lw=8)
        c.restore()
        glow(c, dx, dy, 110, (1, 1, 1), 0.25)
        c.restore()
        gus_in_boat(c, st, W * 0.22, SURF, arm="point", brow=0.7, look=0.6, mood="smile" if d >= 1 else "neutral")
        ft = int(round(142 * d))
        if d > 0:
            text(c, f"{ft} FT", dx + 290, min(dy + 30, H * 0.74), 92, fill=(1, 1, 1), sw=14)
        label_tag(c, W * 0.74, H * 0.25, "1997", pop_in(st, st.sstart[1] + 0.2) if s1 > 0 else 0, size=50)
        if d >= 1:
            label_tag(c, dx + 290, min(dy + 30, H * 0.74) - 140, "STILL VISIBLE!", pop_in(st, st.sstart[1] + 3.0),
                      size=44, bg=(0.12, 0.45, 0.20))
        cue(st, st.sstart[1] + 3.0 if n > 1 else 99, "bell2")
        c.pop_group_to_source()
        c.paint_with_alpha(mix)


# ------------------------------------------------------------------ 9. wrap: deep + clean = blue

def wrap(c, st):
    n = len(st.sstart)
    lake_and_gus(c, st, arm="up", mood="smile", brow=0.6)
    k1, k2 = pop_in(st, st.sstart[0] + 0.1), pop_in(st, st.sstart[0] + 0.9)
    label_tag(c, W * 0.62, H * 0.245, "SUPER DEEP", k1, size=54)
    text(c, "+", W * 0.62, H * 0.30 + 6, 80 * min(1, max(0, k2)), fill=YELLOW, sw=12)
    label_tag(c, W * 0.62, H * 0.335, "SUPER CLEAN", k2, size=54)
    cue(st, st.sstart[0] + 0.1, "pop")
    cue(st, st.sstart[0] + 0.9, "pop")
    if n > 1:
        k3 = pop_in(st, st.sstart[1] + 0.05)
        if k3 > 0:
            c.save()
            c.translate(W * 0.62, H * 0.43)
            c.rotate(-0.06)
            c.scale(k3, k3)
            text(c, "= BLUE!", 0, 40, 130, fill=CRAYON, sw=18)
            c.restore()
        cue(st, st.sstart[1] + 0.05, "bell0")


PAINTERS = {"s010_hook": hook, "s010_volcano": volcano, "s010_fill": fill, "s010_light": light, "s010_clear": clear,
            "s010_wrap": wrap}

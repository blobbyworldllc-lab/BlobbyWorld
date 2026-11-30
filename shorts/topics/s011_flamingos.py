"""s011: why flamingos are pink (Smithsonian's National Zoo, San Diego Zoo, Los Angeles Zoo, Smithsonian Magazine)."""

from kit import *

PINK = (0.98, 0.48, 0.63)
GREY = (0.78, 0.78, 0.81)
PALE = (0.97, 0.91, 0.92)
ORANGE = (1.0, 0.55, 0.12)
TOMATO = (0.90, 0.16, 0.14)
LEAF = (0.22, 0.66, 0.26)
ALGAE = (0.36, 0.72, 0.30)
BILL = (0.97, 0.93, 0.86)

# Neck poses: (control 1, control 2, head position, bill angle); the neck always starts at the chest (95, -505).
POSES = {
    "stand": ((185, -600), (-30, -720), (50, -845), 0.20),
    "feed": ((235, -520), (250, -330), (195, -205), math.pi * 0.70),
    "low": ((200, -640), (270, -560), (250, -400), 1.10),
    "preen": ((170, -720), (10, -740), (-30, -578), 2.30),
}


# ------------------------------------------------------------------ drawings

def _line(c, pts, w, col, ink=True):
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    for cc, ww in (((INK, w + 9),) if ink else ()) + ((col, w),):
        c.move_to(*pts[0])
        for p in pts[1:]:
            c.line_to(*p)
        c.set_source_rgb(*cc)
        c.set_line_width(ww)
        c.stroke()


def _ellipse(c, x, y, rx, ry, rot, col, lw=7):
    c.save()
    c.translate(x, y)
    c.rotate(rot)
    c.scale(rx, ry)
    c.arc(0, 0, 1, 0, 2 * math.pi)
    c.restore()
    c.set_source_rgb(*col)
    if lw:
        c.fill_preserve()
        c.set_source_rgb(*INK)
        c.set_line_width(lw)
        c.stroke()
    else:
        c.fill()


def bill(c, x, y, ang, s=1.0, straight=False):
    c.save()
    c.translate(x, y)
    c.rotate(ang)
    c.scale(s, s)
    if straight:
        pts = [(16, -12), (78, -6), (80, 6), (16, 12)]
        poly(c, pts, (0.45, 0.45, 0.48), stroke=INK, lw=5)
    else:
        c.move_to(16, -16)
        c.line_to(68, -14)
        c.curve_to(96, -10, 106, 10, 104, 30)
        c.line_to(90, 26)
        c.curve_to(84, 12, 70, 8, 58, 8)
        c.line_to(16, 12)
        c.close_path()
        c.set_source_rgb(*BILL)
        c.fill_preserve()
        c.save()
        c.clip_preserve()
        c.set_source_rgb(*INK)
        c.rectangle(74, -40, 60, 90)
        c.fill()
        c.restore()
        c.set_source_rgb(*INK)
        c.set_line_width(5)
        c.stroke()
    c.restore()


def flamingo(c, x, y, s, col, t, pose="stand", pose2=None, k=0.0, face=1, one_leg=False, phase=0.0):
    """A flamingo standing with its feet at (x, y). pose/pose2/k blend two neck poses; face -1 looks left."""
    c.save()
    c.translate(x, y)
    c.scale(s * face, s)
    leg = shade(col, 0.82)
    bob = 5 * math.sin(t * 1.6 + phase)
    _line(c, [(-5, -440), (12, -215), (0, -6)], 9, leg)
    _line(c, [(-12, -4), (22, -4)], 8, leg)
    if one_leg:
        _line(c, [(-22, -440), (-48, -330), (-100, -372)], 9, leg)
    else:
        _line(c, [(-28, -440), (-18, -215), (-36, -6)], 9, leg)
        _line(c, [(-50, -4), (-16, -4)], 8, leg)
    c.translate(0, bob)
    poly(c, [(-112, -500), (-180, -530), (-166, -462)], shade(col, 0.8), stroke=INK, lw=6)       # tail
    _ellipse(c, -10, -485, 128, 74, -0.12, col)                                                   # body
    _ellipse(c, -38, -495, 84, 40, -0.18, shade(col, 0.88), lw=5)                                 # wing
    _ellipse(c, -112, -478, 26, 13, -0.15, INK, lw=0)                                             # black wing tips
    a = POSES[pose]
    b = POSES[pose2] if pose2 else a
    kk = ease(k)
    c1 = (lerp(a[0][0], b[0][0], kk), lerp(a[0][1], b[0][1], kk))
    c2 = (lerp(a[1][0], b[1][0], kk), lerp(a[1][1], b[1][1], kk))
    p3 = (lerp(a[2][0], b[2][0], kk), lerp(a[2][1], b[2][1], kk))
    ang = lerp(a[3], b[3], kk)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    for cc, ww in ((INK, 40), (col, 28)):
        c.move_to(95, -505)
        c.curve_to(*c1, *c2, *p3)
        c.set_source_rgb(*cc)
        c.set_line_width(ww)
        c.stroke()
    bill(c, p3[0], p3[1], ang)
    circle(c, p3[0], p3[1], 36, col, stroke=INK, lw=6)
    ex, ey = p3[0] + 14 * math.cos(ang - 1.2), p3[1] + 14 * math.sin(ang - 1.2)
    circle(c, ex, ey, 7, INK)
    circle(c, ex + 2, ey - 2, 2.5, (1, 1, 1))
    c.restore()


def chick(c, x, y, s, t, col=GREY, face=1, head_down=0.0):
    c.save()
    c.translate(x, y)
    c.scale(s * face, s)
    _line(c, [(-20, -90), (-24, -4)], 8, (0.35, 0.35, 0.38))
    _line(c, [(18, -90), (24, -4)], 8, (0.35, 0.35, 0.38))
    bob = 4 * math.sin(t * 3)
    c.translate(0, bob)
    for i in range(10):                                   # fluffy outline
        a = i / 10 * 2 * math.pi
        circle(c, 25 * math.cos(a), -150 + 22 * math.sin(a), 52, col, stroke=INK, lw=6)
    circle(c, 0, -150, 66, col)
    hx, hy = lerp(62, 95, head_down), lerp(-232, -120, head_down)
    circle(c, hx, hy, 46, col, stroke=INK, lw=6)
    bill(c, hx + 10, hy + 4, lerp(0.05, 1.1, head_down), 0.9, straight=True)
    circle(c, hx + 8, hy - 12, 7, INK)
    c.restore()


def carrot(c, x, y, s=1.0, rot=0.0):
    c.save()
    c.translate(x, y)
    c.rotate(rot)
    c.scale(s, s)
    for dx in (-14, 0, 14):
        poly(c, [(dx - 8, -60), (dx, -110), (dx + 8, -60)], LEAF, stroke=INK, lw=4)
    poly(c, [(-34, -62), (34, -62), (4, 90), (-4, 90)], ORANGE, stroke=INK, lw=6)
    c.set_source_rgba(0, 0, 0, 0.25)
    c.set_line_width(4)
    for yy in (-20, 20, 55):
        c.move_to(-14, yy)
        c.line_to(6, yy)
    c.stroke()
    c.restore()


def tomato(c, x, y, s=1.0):
    c.save()
    c.translate(x, y)
    c.scale(s, s)
    circle(c, 0, 0, 70, TOMATO, stroke=INK, lw=6)
    circle(c, -22, -24, 14, (1, 0.6, 0.55))
    poly(c, [(0, -70), (-34, -84), (-12, -60), (-30, -46), (0, -58), (30, -46), (12, -60), (34, -84)], LEAF,
         stroke=INK, lw=4)
    c.restore()


def shrimp(c, x, y, s, rot, col=(1.0, 0.62, 0.50)):
    c.save()
    c.translate(x, y)
    c.rotate(rot)
    c.scale(s, s)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    for cc, ww in ((INK, 22), (col, 14)):
        c.arc(0, 0, 22, math.pi * 0.9, math.pi * 2.2)
        c.set_source_rgb(*cc)
        c.set_line_width(ww)
        c.stroke()
    circle(c, 22, 8, 4, INK)
    c.restore()


def sparkle(c, x, y, r, a=1.0, col=(1, 1, 1)):
    if a <= 0:
        return
    c.save()
    c.translate(x, y)
    c.set_source_rgba(*col, a)
    for i in range(8):
        ang = i * math.pi / 4 - math.pi / 2
        rr = r if i % 2 == 0 else r * 0.25
        c.line_to(rr * math.cos(ang), rr * math.sin(ang))
    c.close_path()
    c.fill()
    c.restore()


def heart(c, x, y, s, a=1.0):
    c.save()
    c.translate(x, y)
    c.scale(s, s)
    c.move_to(0, 30)
    c.curve_to(-60, -10, -30, -60, 0, -28)
    c.curve_to(30, -60, 60, -10, 0, 30)
    c.set_source_rgba(0.95, 0.20, 0.38, a)
    c.fill_preserve()
    c.set_source_rgba(*INK, a)
    c.set_line_width(5)
    c.stroke()
    c.restore()


def tag(c, x, y, s, col, k=1.0, size=44, fg=(1, 1, 1)):
    if k > 0:
        c.save()
        c.translate(x, y)
        c.scale(k, k)
        pill(c, 0, 0, s, size=size, bg=col, fg=fg)
        c.restore()


def lagoon(c, st, wy=H * 0.60, push=0.06, cy=H * 0.5):
    camera(c, st, push=push, cy=cy)
    sky(c, DAY_TOP, DAY_BOT, 0, wy)
    sun(c, W * 0.82, H * 0.10, 60, st.T)
    clouds(c, st.T, H * 0.17, n=4, alpha=0.8, seed=11, scale=0.7)
    hills(c, wy + 8, (0.52, 0.70, 0.62), amp=70, wl=420, phase=1.0, y_bottom=wy + 40)
    sea(c, wy, st.T * 0.6, night=False)


def sandbank(c, x0=-40, x1=W * 0.50, y=H * 0.775):
    c.move_to(x0, H + 20)
    c.line_to(x0, y)
    c.curve_to(x1 * 0.55, y - 20, x1 * 0.8, y, x1, H + 20)
    c.close_path()
    c.set_source_rgb(0.92, 0.82, 0.60)
    c.fill()


def mix(a, b, k):
    k = max(0.0, min(1.0, k))
    return tuple(lerp(a[i], b[i], k) for i in range(3))


# ------------------------------------------------------------------ 1. hook

def s011_hook(c, st):
    c.save()
    lagoon(c, st, push=0.08, cy=H * 0.55)
    flamingo(c, W * 0.66, H * 0.78, 0.95, PINK, st.T, one_leg=True)
    c.restore()
    s1 = st.since(1)
    if s1 > 0.4:                                          # the baby photo: a grey chick
        k = pop_in(st, st.sstart[1] + 0.4)
        chick(c, W * 0.50, H * 0.79, 0.75 * k, st.T)
        tag(c, W * 0.52, H * 0.645, "BABY PHOTO", INK, pop_in(st, st.sstart[1] + 0.8), size=38)
    cue(st, st.sstart[1] + 0.4, "pop")
    sandbank(c)
    k = back_out((st.t - 0.1) / 0.45)
    gus(c, GUSX - 30, GUSY - 20 + (1 - k) * 420, 0.95, talk=st.talk, t=st.T, look=0.8, arm="glass", prop="spyglass",
        brow=0.8 if st.sent == 0 else 0.4, mood="neutral")
    cue(st, 0.1, "whoosh")
    qmarks(c, st, [(W * 0.52, H * 0.40), (W * 0.84, H * 0.33), (W * 0.60, H * 0.27)], st.sstart[0] + 0.9, size=100)


# ------------------------------------------------------------------ 3. chicks hatch grey with straight bills

def s011_chick(c, st):
    s0, s1 = st.since(0), st.since(1)
    c.save()
    lagoon(c, st, wy=H * 0.46, push=0.10, cy=H * 0.62)
    nx, ny = W * 0.50, H * 0.74                           # a mud nest
    poly(c, [(nx - 230, ny + 40), (nx - 130, ny - 120), (nx + 130, ny - 120), (nx + 230, ny + 40)],
         (0.50, 0.38, 0.28), stroke=INK, lw=7)
    _ellipse(c, nx, ny - 120, 130, 26, 0, (0.38, 0.28, 0.20), lw=6)
    hatch = ease_out((s0 - 0.3) / 0.6)
    if hatch < 1:                                         # the egg wobbles, cracks, then the chick pops up
        wob = 0.12 * math.sin(st.t * 30) * (1 - hatch)
        c.save()
        c.translate(nx, ny - 150)
        c.rotate(wob)
        c.scale(1, 1.25)
        c.arc(0, 0, 60, 0, 2 * math.pi)
        c.restore()
        c.set_source_rgb(0.98, 0.97, 0.94)
        c.fill_preserve()
        c.set_source_rgb(*INK)
        c.set_line_width(6)
        c.stroke()
    else:
        for side in (-1, 1):                              # broken shell halves
            c.save()
            c.translate(nx + side * 120, ny - 128)
            c.rotate(side * 0.5)
            c.arc(0, 0, 44, 0, math.pi)
            c.close_path()
            c.set_source_rgb(0.98, 0.97, 0.94)
            c.fill_preserve()
            c.set_source_rgb(*INK)
            c.set_line_width(5)
            c.stroke()
            c.restore()
    ck = back_out((s0 - 0.8) / 0.4)
    if ck > 0:
        chick(c, nx - 30, ny - 120, 1.5 * ck, st.T)
    c.restore()
    cue(st, st.sstart[0] + 0.3, "pop")
    cue(st, st.sstart[0] + 0.8, "bubble")
    tag(c, W * 0.25, H * 0.33, "GREY + FLUFFY", INK, pop_in(st, st.sstart[0] + 1.3), size=42)
    tag(c, W * 0.75, H * 0.40, "STRAIGHT BILL", INK, pop_in(st, st.sstart[0] + 2.4), size=42)
    arrow(c, W * 0.74, H * 0.425, W * 0.67, H * 0.475, ease_out((s0 - 2.6) / 0.3), lw=10, head=28)
    cue(st, st.sstart[0] + 1.3, "pop")
    cue(st, st.sstart[0] + 2.4, "pop")
    if s1 > 0:                                            # a pink feather drifts down: where from?
        fy = H * 0.20 + s1 * 160
        fx = W * 0.5 + 90 * math.sin(s1 * 2.4)
        c.save()
        c.translate(fx, fy)
        c.rotate(0.6 * math.sin(s1 * 2.4))
        _ellipse(c, 0, 0, 22, 70, 0.0, PINK, lw=5)
        c.set_source_rgb(*shade(PINK, 0.7))
        c.set_line_width(4)
        c.move_to(0, -70)
        c.line_to(0, 90)
        c.stroke()
        c.restore()
        qmarks(c, st, [(W * 0.22, H * 0.30), (W * 0.80, H * 0.26)], st.sstart[1] + 0.7, size=100)


# ------------------------------------------------------------------ 4. lunch: algae and brine shrimp, full of carotenoids

def s011_eat(c, st):
    s1, s2, s3 = st.since(1), st.since(2), st.since(3)
    wy = H * 0.50
    c.save()
    camera(c, st, push=0.05, cy=H * 0.6)
    sky(c, DAY_TOP, DAY_BOT, 0, wy)
    clouds(c, st.T, H * 0.10, n=3, alpha=0.8, seed=12, scale=0.6)
    sky(c, (0.30, 0.62, 0.66), (0.14, 0.36, 0.42), wy, H)        # under the water
    for i in range(7):                                    # light rays under water
        x = W * (0.1 + 0.14 * i) + 30 * math.sin(st.T * 0.7 + i)
        poly(c, [(x, wy), (x + 60, wy), (x + 160, H), (x + 40, H)], (1, 1, 1), alpha=0.06)
    c.set_source_rgb(0.42, 0.36, 0.26)
    c.rectangle(0, H * 0.82, W, H)
    c.fill()
    dip = ease((st.since(0) - 0.8) / 0.9)
    fx, fy, fs = W * 0.36, H * 0.83, 1.12
    flamingo(c, fx, fy, fs, PINK, st.T, pose="stand", pose2="feed", k=dip)
    c.set_source_rgba(1, 1, 1, 0.55)                       # the water surface line, over the bird
    c.set_line_width(6)
    c.move_to(0, wy)
    for x in range(0, W + 30, 30):
        c.line_to(x, wy + 6 * math.sin(x / 70 + st.T * 2))
    c.stroke()
    # food drifting into the bill
    hx, hy = fx + 195 * fs, fy - 205 * fs
    glowk = ease_out((s2 - 0.2) / 0.6) if s2 > 0 else 0.0
    rng = random.Random(3)
    for i in range(26):
        ph = rng.random()
        u = (ph + st.T * 0.22) % 1.0
        x0, y0 = W * (0.70 + 0.14 * rng.random()), H * (0.56 + 0.22 * rng.random())
        x = lerp(x0, hx + 30, u ** 1.4)
        y = lerp(y0, hy + 10, u ** 1.4) + 14 * math.sin(st.T * 2 + i)
        a = min(1, (1 - u) * 4) * min(1, (st.since(0) - 1.0) * 2)
        if a <= 0:
            continue
        if i % 3 == 0:
            col = mix((1.0, 0.70, 0.62), (1.0, 0.45, 0.25), glowk)
            if glowk > 0:
                glow(c, x, y, 50, (1, 0.5, 0.2), 0.5 * glowk * a)
            shrimp(c, x, y, 0.9, st.T * 1.5 + i, col)
        else:
            col = mix(ALGAE, (0.98, 0.52, 0.18), glowk)
            if glowk > 0:
                glow(c, x, y, 34, (1, 0.5, 0.2), 0.45 * glowk * a)
            circle(c, x, y, 11, col, alpha=a, stroke=INK, lw=3)
    c.restore()
    cue(st, st.sstart[0] + 0.8, "bubble")
    if s1 > 0 and s2 < 0:
        tag(c, W * 0.72, H * 0.28, "ALGAE", ALGAE, pop_in(st, st.sstart[1] + 1.0), size=44)
        tag(c, W * 0.72, H * 0.36, "BRINE SHRIMP", (0.92, 0.42, 0.34), pop_in(st, st.sstart[1] + 1.8), size=44)
    cue(st, st.sstart[1] + 1.0, "pop")
    cue(st, st.sstart[1] + 1.8, "pop")
    if s2 > 0 and s3 < 0:
        k = back_out((s2 - 0.2) / 0.4)
        if k > 0:
            c.save()
            c.translate(W * 0.5, H * 0.32)
            c.rotate(-0.04)
            c.scale(k, k)
            text(c, "CAROTENOIDS", 0, 0, 112, fill=ORANGE, sw=16)
            c.restore()
        tag(c, W * 0.5, H * 0.38, "natural color pigments", INK, pop_in(st, st.sstart[2] + 0.7), size=38)
    cue(st, st.sstart[2] + 0.2, "slap")
    if s3 > 0:                                            # the same pigments: carrots orange, tomatoes red
        kc, kt = pop_in(st, st.sstart[3] + 1.3), pop_in(st, st.sstart[3] + 2.2)
        if kc > 0:
            carrot(c, W * 0.30, H * 0.31, 1.05 * kc, -0.3)
        if kt > 0:
            tomato(c, W * 0.70, H * 0.31, 1.0 * kt)
        tag(c, W * 0.5, H * 0.23 + 2, "SAME PIGMENTS", INK, pop_in(st, st.sstart[3] + 0.3), size=40)
    cue(st, st.sstart[3] + 1.3, "pop")
    cue(st, st.sstart[3] + 2.2, "pop")


# ------------------------------------------------------------------ 5. pigment to feathers, over years

def s011_turn(c, st):
    s0, s1 = st.since(0), st.since(1)
    pinkness = ease((s0 - 0.6) / 2.4) * 0.55 + (ease((s1 - 0.3) / 1.8) * 0.45 if s1 > 0 else 0)
    col = mix(GREY, PINK, pinkness)
    c.save()
    lagoon(c, st, push=0.06, cy=H * 0.55)
    fx, fy = W * 0.50, H * 0.80
    flamingo(c, fx, fy, 0.86, col, st.T)
    if 0 < s0 < 4.0:                                      # sparkles spread through the feathers
        for i in range(8):
            u = (st.T * 0.9 + i / 8) % 1
            a = math.sin(u * math.pi)
            sparkle(c, fx - 30 + 120 * math.cos(i * 2.3), fy - 420 + 60 * math.sin(i * 1.7) - u * 60, 30, a)
    c.restore()
    cue(st, st.sstart[0] + 0.6, "paint")
    # the pink-o-meter
    x0, x1, y = W * 0.20, W * 0.80, H * 0.265
    k = pop_in(st, 0.2)
    if k > 0:
        c.save()
        c.translate(W / 2, y)
        c.scale(k, k)
        c.translate(-W / 2, -y)
        text(c, "PINK-O-METER", W / 2, y - 46, 46, fill=(1, 1, 1), sw=10)
        c.set_source_rgb(*INK)
        rrect(c, x0 - 8, y - 8, x1 - x0 + 16, 56, 28)
        c.fill()
        c.set_source_rgb(*col)
        rrect(c, x0, y, max(40, (x1 - x0) * (0.06 + 0.94 * pinkness)), 40, 20)
        c.fill()
        c.restore()
    if s1 > 0:
        tag(c, W * 0.5, y + 105, "a couple of years or more", INK, pop_in(st, st.sstart[1] + 0.8), size=40)
        for j, lab in enumerate(("YEAR 1", "YEAR 2+")):
            tag(c, x0 + 60 if j == 0 else x1 - 70, y + 105 + 85, lab, (0.35, 0.35, 0.40) if j == 0 else PINK,
                pop_in(st, st.sstart[1] + 1.2 + j * 0.6), size=38)
    cue(st, st.sstart[1] + 0.8, "pop")
    cue(st, st.sstart[1] + 1.8, "bell1")


# ------------------------------------------------------------------ 6. gag: Gus and the carrot mountain

def wing(c, x, y, s, flap, side):
    """A pale pink paper wing Gus holds out (no colour change on Gus himself)."""
    c.save()
    c.translate(x, y)
    c.scale(side * s, s * (0.75 + 0.35 * flap))
    for k, col in ((0, PALE), (1, PINK)):
        poly(c, [(0, 0), (90 - k * 20, -40 + k * 10), (110 - k * 30, 10), (70 - k * 20, 40)], col, stroke=INK, lw=5)
    c.restore()


def s011_gag(c, st):
    s1 = st.since(1)
    pose_at = st.sstart[1] - 1.5                          # "...and stands on one leg"
    posing = st.t > pose_at and s1 < 0.7
    sky(c, (1.0, 0.90, 0.70), (1.0, 0.78, 0.52))
    c.save()
    camera(c, st, push=0.07, cy=H * 0.5)
    k = ease_out((s1 - 0.7) / 0.5) if s1 > 0 else 0.0     # a smug flamingo rises from behind the table
    if k > 0:
        flamingo(c, W * 0.64, H * 0.80 + (1 - k) * 600, 0.8, PINK, st.T, face=-1)
    c.set_source_rgb(0.80, 0.55, 0.34)                    # a table
    rrect(c, -40, H * 0.70, W + 80, 60, 10)
    c.fill()
    c.set_source_rgb(0.62, 0.40, 0.22)
    c.rectangle(-40, H * 0.73, W + 80, H)
    c.fill()
    eaten = ease(st.since(0) / max(0.5, pose_at - 0.3))
    left = 9 - int(eaten * 8)
    bx, by = W * 0.52, H * 0.66
    for i in range(left):                                 # the mountain shrinks as Gus eats
        row = [0, 0, 0, 0, 1, 1, 1, 2, 2][i]
        col_ = [0, 1, 2, 3, 0, 1, 2, 0, 1][i]
        n = [4, 3, 2][row]
        x = bx + (col_ - (n - 1) / 2) * 62
        y = by - row * 86
        carrot(c, x, y - 30, 0.70, -0.2 + 0.13 * col_)
    _ellipse(c, bx, by + 40, 200, 44, 0, (0.92, 0.92, 0.95), lw=7)
    c.restore()
    for j in range(5):
        cue(st, 0.4 + j * (pose_at - 0.6) / 5, "pop")
    chomp = 0.5 + 0.5 * math.sin(st.T * 14) if 0.3 < st.t < pose_at - 0.2 else 0.0
    gx, gy, gs = W * 0.29, H * 0.50, 1.05
    if posing:                                            # hopeful flamingo pose: one leg, arms out as wings
        p = ease_out((st.t - pose_at) / 0.3)
        wob = 0.07 * math.sin(st.T * 5) * p
        fx, fy = gx + gs * 34, gy + gs * 362              # pivot on the standing foot
        c.save()
        c.translate(fx, fy)
        c.rotate(wob)
        c.translate(-fx, -fy)
        c.save()
        c.rectangle(-W, -H, 3 * W, 3 * H)                 # hide one leg, then draw it tucked up
        c.rectangle(gx - gs * 70, gy + gs * 266, gs * 66, gs * 110)
        c.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
        c.clip()
        gus(c, gx, gy, gs, talk=st.talk, t=st.T, look=0.4, arm="shrug", mood="smile", brow=0.9)
        c.restore()
        _line(c, [(gx - gs * 34, gy + gs * 272), (gx - gs * 92, gy + gs * 300), (gx - gs * 40, gy + gs * 316)],
              10 * gs, INK, ink=False)
        flap = math.sin(st.T * 14)
        for side in (-1, 1):
            wing(c, gx + side * gs * 183, gy + gs * 90, gs * 0.9 * p, flap, side)
        c.restore()
        for i in range(3):
            sparkle(c, gx + gs * (140 * math.cos(i * 2.1 + st.T)), gy - gs * 170 + 30 * math.sin(i + st.T * 3), 26,
                    p * (0.5 + 0.5 * math.sin(st.T * 6 + i)), col=YELLOW)
    else:
        gus(c, gx, gy, gs, talk=max(st.talk, chomp), t=st.T, look=0.7 if s1 < 0 else 0.5,
            arm="point" if s1 < 0 else "down", mood="flat" if s1 > 0 else "smile", brow=-0.5 if s1 > 0 else 0.6)
    cue(st, pose_at, "whoosh")
    if s1 > 0.15:
        stamp(c, W * 0.40, H * 0.30, "NOPE", min(1, (s1 - 0.15) / 0.25), col=(0.85, 0.15, 0.15), size=120)
    cue(st, st.sstart[1] + 0.15, "slap")
    cue(st, st.sstart[1] + 0.7, "whoosh")


# ------------------------------------------------------------------ 7. parents fade feeding crop milk

def s011_parents(c, st):
    s0, s1, s2 = st.since(0), st.since(1), st.since(2)
    fade = ease((s1 - 0.1) / 1.6) if s1 > 0 else 0.0
    back = ease((s2 - 0.8) / 1.6) if s2 > 0 else 0.0
    col = mix(mix(PINK, PALE, fade), PINK, back)
    c.save()
    lagoon(c, st, push=0.06, cy=H * 0.55)
    px, py = W * 0.62, H * 0.79
    lean = ease((s0 - 0.4) / 0.7) * (1 - ease(s2 / 0.6) if s2 > 0 else 1)
    flamingo(c, px, py, 0.92, col, st.T, pose="stand", pose2="low", k=lean, face=-1)
    walk = ease((s2 - 0.2) / 1.0) if s2 > 0 else 0.0
    chick(c, W * 0.30 - 70 * walk, H * 0.80, 0.8, st.T, face=1 if walk < 0.5 else -1, head_down=ease((s2 - 1.0) / 0.6) if s2 > 0 else 0)
    if s0 > 0.9 and s2 < 0:                               # crop milk droplets
        for j in range(3):
            u = ((st.T * 1.2 + j / 3) % 1)
            circle(c, lerp(W * 0.43, W * 0.36, u), lerp(H * 0.62, H * 0.66, u), 9, (1, 0.96, 0.9),
                   alpha=math.sin(u * math.pi), stroke=INK, lw=3)
    if back > 0:
        for i in range(6):
            u = (st.T * 1.1 + i / 6) % 1
            sparkle(c, px + 120 * math.cos(i * 2.1), py - 440 * 0.92 + 70 * math.sin(i * 1.3) - u * 70, 26,
                    math.sin(u * math.pi) * back)
    c.restore()
    tag(c, W * 0.30, H * 0.30, "CROP MILK", INK, pop_in(st, st.sstart[0] + 1.6) if s1 < 0 else 0, size=44)
    cue(st, st.sstart[0] + 1.6, "pop")
    if s1 > 0 and s2 < 0:
        tag(c, W * 0.5, H * 0.30, "nearly white!", INK, pop_in(st, st.sstart[1] + 1.0), size=46)
    cue(st, st.sstart[1] + 1.0, "pop")
    if s2 > 0.8:
        tag(c, W * 0.5, H * 0.30, "PINK AGAIN", PINK, pop_in(st, st.sstart[2] + 1.6), size=46)
    cue(st, st.sstart[2] + 1.6, "bell2")


# ------------------------------------------------------------------ 8. wrap: brighter wins, makeup, what they eat

def s011_wrap(c, st):
    s0, s1, s2 = st.since(0), st.since(1), st.since(2)
    c.save()
    lagoon(c, st, push=0.05, cy=H * 0.55)
    preen = ease((s1 - 0.3) / 0.6) * (1 - ease((s2 - 0.1) / 0.5) if s2 > 0 else 1) if s1 > 0 else 0.0
    flamingo(c, W * 0.27, H * 0.79, 0.82, mix(PINK, PALE, 0.65), st.T, phase=1.0)
    flamingo(c, W * 0.66, H * 0.79, 0.92, shade(PINK, 0.95), st.T, pose="stand", pose2="preen", k=preen, face=-1)
    if preen > 0.6:
        for i in range(5):
            u = (st.T * 1.4 + i / 5) % 1
            sparkle(c, W * 0.66 + 40 - 50 * math.cos(i * 2.4), H * 0.79 - 560 * 0.92 + 40 * math.sin(i) - u * 60, 24,
                    math.sin(u * math.pi))
    c.restore()
    if s0 > 0 and s1 < 0:                                 # hearts float up from the brighter bird
        for i in range(4):
            u = ((s0 - 1.0) * 0.7 + i / 4) % 1
            if s0 > 1.0 + i * 0.25:
                heart(c, W * 0.66 + 60 * math.sin(u * 6 + i), H * 0.40 - u * 160, 0.9, math.sin(u * math.pi))
        tag(c, W * 0.27, H * 0.30, "PALER", (0.55, 0.55, 0.58), pop_in(st, st.sstart[0] + 0.6), size=40)
        tag(c, W * 0.70, H * 0.24, "BRIGHTER", PINK, pop_in(st, st.sstart[0] + 1.0), size=40)
    cue(st, st.sstart[0] + 1.0, "pop")
    if s1 > 0 and s2 < 0:
        tag(c, W * 0.5, H * 0.27, "MAKEUP MODE", PINK, pop_in(st, st.sstart[1] + 1.2), size=46)
    cue(st, st.sstart[1] + 1.2, "paint")
    if s2 > 0:
        k = back_out((s2 - 0.3) / 0.4)
        if k > 0:
            c.save()
            c.translate(W * 0.5, H * 0.30)
            c.rotate(-0.05)
            c.scale(k, k)
            text(c, "YOU ARE", 0, -40, 96, fill=(1, 1, 1), sw=16)
            text(c, "WHAT YOU EAT", 0, 70, 96, fill=PINK, sw=16)
            c.restore()
    cue(st, st.sstart[2] + 0.3, "slap")


PAINTERS = {"s011_hook": s011_hook, "s011_chick": s011_chick, "s011_eat": s011_eat, "s011_turn": s011_turn,
            "s011_gag": s011_gag, "s011_parents": s011_parents, "s011_wrap": s011_wrap}

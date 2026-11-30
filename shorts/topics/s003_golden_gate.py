"""s003: why is San Francisco's Golden Gate Bridge orange?

Facts (goldengate.org): the steel came coated in red-lead primer; Consulting Architect Irving F. Morrow was
inspired by it; black was rejected as unattractive, aluminum because the towers would look tiny; "International
Orange" blends with the hills and contrasts with the sea and sky; "Golden Gate" is the strait, named by John C.
Fremont (noticed in 1846) two years before gold was found; the bridge is painted continuously because of the
salty air, by a crew of 28 painters.
"""

from __future__ import annotations

from kit import *

IO = (0.80, 0.26, 0.13)          # International Orange (cartoon)
PRIMER = (0.70, 0.20, 0.14)      # red-lead primer
SILVER = (0.74, 0.76, 0.80)
HILL_G = (0.42, 0.56, 0.30)
HILL_D = (0.66, 0.58, 0.34)      # California summer hills
GOLDC = (1.0, 0.80, 0.20)
SKY_TOP, SKY_BOT = (0.40, 0.66, 0.94), (0.86, 0.93, 0.99)


# ------------------------------------------------------------------ drawing helpers

def tower(c, x, base, h, col=IO, alpha=1.0):
    """One Art Deco bridge tower seen from the front: two legs, cross struts, stepped top. base = water line."""
    w = h * 0.17
    leg = w * 0.30
    dark = shade(col, 0.72)
    for sx in (-1, 1):
        lx = x + sx * (w / 2 - leg / 2)
        # leg tapers in three steps toward the top
        for j, (y0, y1, shrink) in enumerate(((0.0, 0.45, 1.0), (0.45, 0.78, 0.86), (0.78, 1.0, 0.72))):
            lw = leg * shrink
            c.set_source_rgba(*col, alpha)
            c.rectangle(lx - lw / 2, base - h * y1, lw, h * (y1 - y0) + 1)
            c.fill()
            c.set_source_rgba(*dark, alpha)          # shaded right face
            c.rectangle(lx + lw * 0.12, base - h * y1, lw * 0.38, h * (y1 - y0) + 1)
            c.fill()
    # cross struts (portals)
    for yy, th in ((0.36, 0.035), (0.60, 0.032), (0.80, 0.03), (0.97, 0.045)):
        c.set_source_rgba(*col, alpha)
        c.rectangle(x - w / 2 + leg * 0.4, base - h * yy - h * th / 2, w - leg * 0.8, h * th)
        c.fill()
        c.set_source_rgba(*dark, alpha)
        c.rectangle(x - w / 2 + leg * 0.4, base - h * yy + h * th * 0.15, w - leg * 0.8, h * th * 0.35)
        c.fill()
    c.set_source_rgba(*INK, 0.55 * alpha)
    c.set_line_width(3)
    c.rectangle(x - w / 2, base - h, w, h)
    c.stroke()


def bridge(c, cx, deck_y, span, th, col=IO, t=0.0, alpha=1.0, water=None):
    """Side view of the whole bridge: two towers `span` apart, catenary cables, suspenders and deck.
    th = tower height above the water line (water line = deck_y + th * 0.22)."""
    base = water if water is not None else deck_y + th * 0.22
    xa, xb = cx - span / 2, cx + span / 2
    top = base - th * 0.97
    sag = deck_y - th * 0.06
    side = span * 0.42
    dark = shade(col, 0.70)
    # cables (behind the towers): main span parabola, side spans down to the anchorages
    c.set_line_cap(cairo.LINE_CAP_ROUND)

    def cable_y(x):
        if xa <= x <= xb:
            u = (x - cx) / (span / 2)
            return sag + (top - sag) * u * u
        if x < xa:
            u = (xa - x) / side
            return top + (deck_y - 6 - top) * (u ** 0.85)
        u = (x - xb) / side
        return top + (deck_y - 6 - top) * (u ** 0.85)

    c.set_source_rgba(*col, alpha)
    c.set_line_width(max(2, th * 0.006))
    n = 26
    for i in range(1, n):
        x = xa + span * i / n
        c.move_to(x, cable_y(x))
        c.line_to(x, deck_y)
    for i in range(1, 7):
        for x in (xa - side * i / 7, xb + side * i / 7):
            c.move_to(x, cable_y(x))
            c.line_to(x, deck_y)
    c.stroke()
    c.set_line_width(max(4, th * 0.016))
    c.move_to(xa - side, cable_y(xa - side))
    x = xa - side
    while x <= xb + side:
        c.line_to(x, cable_y(x))
        x += 6
    c.stroke()
    # deck with a truss edge
    dh = th * 0.05
    c.set_source_rgba(*col, alpha)
    c.rectangle(xa - side - 40, deck_y, span + side * 2 + 80, dh)
    c.fill()
    c.set_source_rgba(*dark, alpha)
    c.rectangle(xa - side - 40, deck_y + dh * 0.62, span + side * 2 + 80, dh * 0.38)
    c.fill()
    c.set_line_width(2)
    step = max(10, dh * 0.9)
    x = xa - side - 40
    k = 0
    while x < xb + side + 40:
        c.move_to(x, deck_y + (dh * 0.62 if k % 2 else 0))
        c.line_to(x + step, deck_y + (0 if k % 2 else dh * 0.62))
        x += step
        k += 1
    c.stroke()
    # tiny cars crossing
    for i in range(5):
        xx = (xa - side) + ((t * (70 + 15 * i) + i * 260) % (span + side * 2))
        c.set_source_rgba(*((0.95, 0.95, 0.98) if i % 2 else (0.20, 0.42, 0.78)), alpha)
        rrect(c, xx, deck_y - th * 0.022, th * 0.05, th * 0.022, 3)
        c.fill()
    tower(c, xa, base, th, col, alpha)
    tower(c, xb, base, th, col, alpha)


def headland(c, x0, x1, y_top, y_bot, col, flip=False, seed=0):
    """A lumpy hill from x0 to x1 sloping down toward the water (on the right unless flip)."""
    rng = random.Random(seed)
    pts = []
    for i in range(13):
        u = i / 12
        x = x0 + (x1 - x0) * u
        k = (1 - u) if not flip else u
        y = y_bot - (y_bot - y_top) * (k ** 0.7) - rng.random() * 14
        pts.append((x, y))
    c.move_to(x0, y_bot + 400)
    for p in pts:
        c.line_to(*p)
    c.line_to(x1, y_bot + 400)
    c.close_path()
    c.set_source_rgb(*col)
    c.fill()


def scenery(c, st, deck_y, th, span, cx=W / 2, hills=True, col=IO, alpha=1.0, water_y=None):
    """Sky, hills on both ends, bay water and the bridge."""
    wy = water_y or deck_y + th * 0.22
    sky(c, SKY_TOP, SKY_BOT, 0, wy)
    sun(c, W * 0.82, H * 0.10, 60, st.T)
    clouds(c, st.T, H * 0.07, n=3, speed=14, seed=3, scale=0.8)
    if hills:
        headland(c, -40, W * 0.34, wy - th * 0.55, wy + 4, HILL_D, seed=1)
        headland(c, W * 0.70, W + 40, wy - th * 0.45, wy + 4, HILL_G, flip=True, seed=2)
    sea(c, wy, st.T, night=False)
    bridge(c, cx, deck_y, span, th, col=col, t=st.T, alpha=alpha, water=wy)


def viewpoint(c, x1=W * 0.62):
    """Grassy foreground slope that Gus stands on (lower left)."""
    c.move_to(-60, H + 20)
    c.line_to(-60, H * 0.79)
    c.curve_to(W * 0.15, H * 0.775, W * 0.40, H * 0.78, x1, H * 0.86)
    c.line_to(x1 + 80, H + 20)
    c.close_path()
    c.set_source_rgb(0.36, 0.55, 0.26)
    c.fill_preserve()
    c.set_source_rgb(*INK)
    c.set_line_width(5)
    c.stroke()
    c.set_source_rgba(0.25, 0.42, 0.18, 1)
    for i in range(14):
        x = 30 + i * 45
        y = H * 0.80 + (i % 3) * 30
        c.move_to(x, y)
        c.line_to(x + 8, y - 22)
        c.move_to(x + 12, y)
        c.line_to(x + 22, y - 16)
    c.set_line_width(4)
    c.stroke()


def person(c, x, y, s=1.0, coat=(0.30, 0.30, 0.36), hat=(0.25, 0.20, 0.16), t=0.0, arm=0.0, face="smile"):
    """A little cartoon grown-up (architect / explorer). (x, y) = head centre."""
    c.save()
    c.translate(x, y + math.sin(t * 2.4) * 2 * s)
    c.scale(s, s)
    c.set_source_rgb(*coat)
    rrect(c, -48, 60, 96, 150, 30)
    c.fill_preserve()
    c.set_source_rgb(*INK)
    c.set_line_width(6)
    c.stroke()
    c.set_line_width(10)
    for lx in (-22, 22):
        c.move_to(lx, 205)
        c.line_to(lx, 260)
    c.stroke()
    # arms: left down, right raised by `arm` (0 down .. 1 up)
    c.set_line_width(10)
    c.move_to(-46, 90)
    c.line_to(-70, 170)
    a = -0.3 - 1.9 * arm
    c.move_to(46, 90)
    c.line_to(46 + 80 * math.cos(a + 1.6), 90 + 80 * math.sin(a + 1.6))
    c.stroke()
    circle(c, 0, 0, 62, (0.98, 0.86, 0.72), stroke=INK, lw=6)
    c.set_source_rgb(*INK)
    for sx in (-20, 20):
        c.arc(sx, -6, 7, 0, 2 * math.pi)
        c.fill()
    c.set_line_width(5)
    if face == "smile":
        c.arc(0, 14, 20, 0.4, math.pi - 0.4)
    else:
        c.arc(0, 30, 12, 0, 2 * math.pi)
    c.stroke()
    # hat
    c.set_source_rgb(*hat)
    rrect(c, -80, -58, 160, 18, 8)
    c.fill()
    rrect(c, -48, -110, 96, 60, 16)
    c.fill()
    c.restore()


def heart(c, x, y, r, col=(0.95, 0.25, 0.35), a=1.0):
    c.save()
    c.translate(x, y)
    c.move_to(0, r * 0.9)
    c.curve_to(-r * 1.4, -r * 0.1, -r * 0.6, -r * 1.2, 0, -r * 0.45)
    c.curve_to(r * 0.6, -r * 1.2, r * 1.4, -r * 0.1, 0, r * 0.9)
    c.close_path()
    c.set_source_rgba(*col, a)
    c.fill_preserve()
    c.set_source_rgba(*INK, a)
    c.set_line_width(5)
    c.stroke()
    c.restore()


def sparkle(c, x, y, r, a):
    if a <= 0:
        return
    c.set_source_rgba(1, 0.97, 0.75, a)
    c.move_to(x, y - r)
    for k in range(1, 9):
        ang = -math.pi / 2 + k * math.pi / 4
        rr = r if k % 2 == 0 else r * 0.28
        c.line_to(x + rr * math.cos(ang), y + rr * math.sin(ang))
    c.close_path()
    c.fill()


# ------------------------------------------------------------------ 1. hook: GOLDEN gate... orange?

def hook(c, st):
    c.save()
    camera(c, st, push=0.10, cy=H * 0.40)
    scenery(c, st, H * 0.40, 600, 680, cx=W * 0.55)
    # a gold "GOLDEN" sparkle that turns into a big orange "?"
    s1 = st.since(1)
    a_gold = ease_out((st.t - 0.6) / 0.4) * (1 - ease(s1 / 0.25) if s1 >= 0 else 1)   # gone before ORANGE?! comes
    if a_gold > 0:
        text(c, "GOLDEN?", W * 0.55, H * 0.12, 120, fill=GOLDC, sw=16, alpha=a_gold)
        for i in range(5):
            sparkle(c, W * (0.2 + 0.15 * i), H * (0.08 + 0.05 * ((i * 7) % 3)), 30 + 10 * math.sin(st.T * 5 + i),
                    a_gold * (0.6 + 0.4 * math.sin(st.T * 6 + i * 2)))
    c.restore()
    if s1 >= 0.25:
        k = back_out((s1 - 0.25) / 0.35)
        c.save()
        c.translate(W * 0.55, H * 0.13)
        c.rotate(-0.06)
        c.scale(k, k)
        text(c, "ORANGE?!", 0, 0, 132, fill=IO, sw=18)
        c.restore()
        cue(st, st.sstart[1] + 0.25, "slap")
    # Gus on the viewpoint hill, lower left
    viewpoint(c)
    k = back_out((st.t - 0.2) / 0.45)
    if k > 0:
        gus(c, GUSX, GUSY + (1 - k) * 420, 1.0, talk=st.talk, t=st.T, look=0.7, arm="point",
            brow=0.8 if st.sent == 0 else -0.5, hat=True)
    cue(st, 0.2, "whoosh")


# ------------------------------------------------------------------ 2. the Golden Gate is the water

def strait(c, st):
    c.save()
    camera(c, st, push=0.06, cy=H * 0.45)
    wy = H * 0.50
    sky(c, SKY_TOP, SKY_BOT, 0, wy)
    clouds(c, st.T, H * 0.06, n=3, speed=12, seed=5, scale=0.8)
    sea(c, wy, st.T, night=False)
    # two headlands framing the strait
    headland(c, -40, W * 0.30, wy - 260, wy + 6, HILL_D, seed=4)
    headland(c, W * 0.72, W + 40, wy - 220, wy + 6, HILL_G, flip=True, seed=6)
    # the bridge fades away: in 1846 there was only water
    s1 = st.since(1)
    fade = 1 - ease(s1 / 0.6) if s1 >= 0 else 1.0
    if fade > 0.01:
        bridge(c, W * 0.51, wy - 120, 470, 420, t=st.T, alpha=fade, water=wy)
    # gold shimmer on the water + label
    if s1 >= 0:
        a = ease_out((s1 - 0.3) / 0.5)
        g = cairo.LinearGradient(W * 0.3, 0, W * 0.72, 0)
        g.add_color_stop_rgba(0, 1, 0.82, 0.2, 0)
        g.add_color_stop_rgba(0.5, 1, 0.82, 0.2, 0.55 * a)
        g.add_color_stop_rgba(1, 1, 0.82, 0.2, 0)
        c.set_source(g)
        c.rectangle(W * 0.28, wy + 4, W * 0.46, 70)
        c.fill()
        for i in range(6):
            sparkle(c, W * (0.34 + 0.06 * i), wy + 30 + 14 * math.sin(i * 2.1), 18 + 6 * math.sin(st.T * 6 + i),
                    a * (0.5 + 0.5 * math.sin(st.T * 5 + i)))
        label_tag(c, W * 0.51, wy + 150, "THE GOLDEN GATE = THIS WATER", k=pop_in(st, st.sstart[1] + 0.3), size=44)
        cue(st, st.sstart[1] + 0.3, "pop")
    c.restore()
    # explorer on the left headland
    s2 = st.since(2)
    if s2 >= 0:
        k = back_out(s2 / 0.4)
        person(c, W * 0.17, wy - 330 + (1 - k) * 60, 0.75 * k, coat=(0.45, 0.32, 0.20), hat=(0.30, 0.22, 0.12),
               t=st.T, arm=0.8)
        cue(st, st.sstart[2], "pop")
        label_tag(c, W * 0.20, wy - 470, "JOHN FREMONT", k=pop_in(st, st.sstart[2] + 0.2), size=42)
    # timeline cards across the top
    if s2 >= 0:
        stat_card(c, W * 0.30, H * 0.13, "1846", "NAMED", pop_in(st, st.sstart[2] + 0.5), big_size=110)
        cue(st, st.sstart[2] + 0.5, "pop")
    s3 = st.since(3)
    if s3 >= 0:
        arrow(c, W * 0.45, H * 0.12, W * 0.55, H * 0.12, ease_out(s3 / 0.4))
        stat_card(c, W * 0.71, H * 0.13, "1848", "GOLD FOUND", pop_in(st, st.sstart[3] + 0.35), big_size=110,
                  col=GOLDC)
        cue(st, st.sstart[3] + 0.35, "bell1")


# ------------------------------------------------------------------ 3. gag: no gold in the bridge. I checked.

def gag(c, st):
    c.save()
    camera(c, st, push=0.06, cy=H * 0.5)
    sky(c, SKY_TOP, SKY_BOT, 0, H)
    clouds(c, st.T, H * 0.10, n=4, speed=18, seed=8)
    # close-up on the bridge deck: a tower leg on the right, railing, road
    tower(c, W * 0.86, H * 0.78, 1500)
    dy = H * 0.70
    c.set_source_rgb(*IO)
    c.rectangle(0, dy, W, 26)
    c.fill()
    c.set_line_width(10)
    for i in range(13):
        x = i * 90 - 20
        c.move_to(x, dy - 150)
        c.line_to(x, dy)
    c.move_to(0, dy - 150)
    c.line_to(W, dy - 150)
    c.stroke()
    c.set_source_rgb(0.30, 0.30, 0.33)
    c.rectangle(0, dy + 26, W, H - dy)
    c.fill()
    c.set_source_rgb(1, 1, 1)
    for i in range(6):
        rrect(c, ((i * 260 - st.T * 120) % (W + 260)) - 200, dy + 140, 140, 18, 8)
        c.fill()
    c.restore()
    # Gus sweeping a metal detector
    sweep = math.sin(st.T * 3.2)
    gx, gy = W * 0.36, H * 0.50
    c.save()
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    hx, hy = gx + 120, gy + 170
    ex, ey = hx + 150 + 70 * sweep, gy + 430
    c.set_source_rgb(*INK)
    c.set_line_width(16)
    c.move_to(hx, hy)
    c.line_to(ex, ey)
    c.stroke()
    c.set_source_rgb(0.35, 0.36, 0.40)
    c.set_line_width(10)
    c.move_to(hx, hy)
    c.line_to(ex, ey)
    c.stroke()
    c.save()
    c.translate(ex, ey)
    c.scale(1, 0.4)
    circle(c, 0, 0, 70, (0.20, 0.20, 0.24), stroke=INK, lw=12)
    c.restore()
    c.restore()
    gus(c, gx, gy, 1.0, talk=st.talk, t=st.T, look=0.6, arm="point", brow=0.5 if st.sent == 0 else -0.6,
        mood="flat")
    # detector screen: GOLD 0
    k = pop_in(st, 0.4)
    if k > 0:
        c.save()
        c.translate(W * 0.70, H * 0.30)
        c.scale(k, k)
        c.set_source_rgba(*INK, 0.9)
        rrect(c, -190, -110, 380, 220, 30)
        c.fill()
        text(c, "GOLD FOUND", 0, -40, 44, fill=YELLOW, stroke=None, sw=0, weight="ExtraBold")
        blink = 0.6 + 0.4 * math.sin(st.T * 8)
        text(c, "0", 0, 80, 120, fill=(0.4, 1.0, 0.5), stroke=None, sw=0, alpha=blink)
        c.restore()
    cue(st, 0.4, "pop")
    if len(st.sstart) > 1:
        stamp(c, W * 0.30, H * 0.765, "CHECKED", pop_in(st, st.sstart[1] + 0.2, 0.25), size=70, rot=-0.06)
        cue(st, st.sstart[1] + 0.2, "slap")


# ------------------------------------------------------------------ 4. the primer + Irving Morrow

def primer(c, st):
    c.save()
    camera(c, st, push=0.06, cy=H * 0.45)
    wy = H * 0.52
    sky(c, SKY_TOP, SKY_BOT, 0, wy)
    clouds(c, st.T, H * 0.06, n=3, speed=12, seed=11, scale=0.8)
    sea(c, wy, st.T, night=False)
    headland(c, -40, W * 0.40, wy - 120, wy + 8, HILL_D, seed=12)
    # a barge slides in carrying primer-red steel beams
    bx = W * 0.62 + (1 - ease_out(st.t / 1.2)) * 700
    by = wy + 60 + 6 * math.sin(st.T * 1.5)
    c.set_source_rgb(0.22, 0.24, 0.30)
    poly(c, [(bx - 330, by), (bx + 330, by), (bx + 290, by + 90), (bx - 290, by + 90)], (0.22, 0.24, 0.30),
         stroke=INK, lw=6)
    for j in range(3):                       # stacked I-beams
        for i in range(3 - j):
            x = bx - 230 + i * 170 + j * 85
            y = by - 60 - j * 64
            c.set_source_rgb(*PRIMER)
            c.rectangle(x - 80, y, 160, 60)
            c.fill()
            c.set_source_rgb(*shade(PRIMER, 0.7))
            c.rectangle(x - 80, y + 22, 160, 16)
            c.fill()
            c.set_source_rgb(*INK)
            c.set_line_width(4)
            c.rectangle(x - 80, y, 160, 60)
            c.stroke()
    label_tag(c, bx, by - 300, "RED-LEAD PRIMER", k=pop_in(st, st.sstart[0] + 0.6), size=44, bg=PRIMER)
    cue(st, st.sstart[0] + 0.6, "pop")
    s0 = st.since(0)
    if s0 > 0.9:
        label_tag(c, bx, by - 210, "fights rust", k=pop_in(st, st.sstart[0] + 1.2), size=34)
    c.restore()
    # Irving Morrow on the left, falls in love with the colour
    s1 = st.since(1)
    if s1 >= 0:
        k = back_out(s1 / 0.4)
        px, py = W * 0.22, H * 0.52 - 390
        person(c, px, py + (1 - k) * 80, 0.95, coat=(0.25, 0.27, 0.33), hat=(0.18, 0.18, 0.20), t=st.T, arm=0.4,
               face="o" if s1 > 1.0 else "smile")
        # round glasses
        c.save()
        c.translate(px, py + (1 - k) * 80)
        c.scale(0.95, 0.95)
        c.set_source_rgb(*INK)
        c.set_line_width(4)
        for sx in (-20, 20):
            c.arc(sx, -6, 16, 0, 2 * math.pi)
            c.stroke()
        c.restore()
        label_tag(c, W * 0.30, py - 250, "ARCHITECT", k=pop_in(st, st.sstart[1] + 0.2), size=34, bg=PRIMER)
        label_tag(c, W * 0.30, py - 180, "IRVING MORROW", k=pop_in(st, st.sstart[1] + 0.2), size=44)
        cue(st, st.sstart[1], "pop")
        for i in range(3):
            hk = pop_in(st, st.sstart[1] + 1.0 + i * 0.2)
            if hk > 0:
                heart(c, px + 130 + i * 60, py + 40 - i * 70 - 20 * math.sin(st.T * 3 + i), 26 * hk)
            cue(st, st.sstart[1] + 1.0 + i * 0.2, "bubble") if i == 0 else None


# ------------------------------------------------------------------ 5. other colours: black? silver?

def tests(c, st):
    c.save()
    camera(c, st, push=0.04, cy=H * 0.45)
    sky(c, SKY_TOP, SKY_BOT, 0, H * 0.62)
    hills(c, H * 0.60, HILL_D, amp=50, phase=1.2)
    sea(c, H * 0.62, st.T, night=False)
    base = H * 0.66
    xs = (W * 0.20, W * 0.50, W * 0.80)
    s1, s2 = st.since(1), st.since(2)
    # black tower
    k0 = pop_in(st, 0.2)
    if k0 > 0:
        tower(c, xs[0], base, 760 * k0, col=(0.13, 0.13, 0.15))
    # silver tower shrinks while "tiny" is said
    if s1 >= 0 or st.t > 0.4:
        k1 = pop_in(st, 0.45)
        shrink = 1 - 0.55 * ease((s2 - 1.0) / 0.8) if s2 >= 0 else 1
        tower(c, xs[1], base, 760 * k1 * shrink, col=SILVER)
    # orange tower comes last
    k2 = pop_in(st, st.dur - 1.3) if st.dur > 2 else 0
    if k2 > 0:
        tower(c, xs[2], base, 760 * k2, col=IO)
    cue(st, 0.2, "pop")
    cue(st, 0.45, "pop")
    for i, (x, s) in enumerate(zip(xs[:2], ("BLACK", "SILVER"))):
        label_tag(c, x, base - 830, s, k=pop_in(st, 0.3 + 0.25 * i), size=40)
    c.restore()
    if s1 >= 0:
        stamp(c, xs[0], H * 0.38, "UGLY", pop_in(st, st.sstart[1] + 0.3, 0.25), size=72)
        cue(st, st.sstart[1] + 0.3, "slap")
    if s2 >= 0:
        stamp(c, xs[1], H * 0.38, "TINY", pop_in(st, st.sstart[2] + 1.3, 0.25), size=72, rot=0.1)
        cue(st, st.sstart[2] + 1.3, "slap")
    k2 = pop_in(st, st.dur - 1.3) if st.dur > 2 else 0
    if k2 > 0:
        label_tag(c, xs[2], base - 830, "ORANGE", k=k2, size=40, bg=IO)
        cue(st, st.dur - 1.3, "bell2")


# ------------------------------------------------------------------ 6. International Orange: hills vs sea + sky

def why(c, st):
    c.save()
    camera(c, st, push=0.08, cy=H * 0.40)
    scenery(c, st, H * 0.42, 520, 600, cx=W * 0.52)
    c.restore()
    k = pop_in(st, 0.3)
    if k > 0:
        c.save()
        c.translate(W / 2, H * 0.10)
        c.scale(k, k)
        text(c, "INTERNATIONAL", 0, 0, 92, fill=(1, 1, 1), sw=14)
        text(c, "ORANGE", 0, 112, 120, fill=IO, sw=16)
        c.restore()
    cue(st, 0.3, "bell1")
    s1 = st.since(1)
    if s1 >= 0:
        arrow(c, W * 0.22, H * 0.555, W * 0.07, H * 0.465, ease_out((s1 - 0.3) / 0.4))
        label_tag(c, W * 0.36, H * 0.585, "BLENDS WITH THE HILLS", k=pop_in(st, st.sstart[1] + 0.3), size=44,
                  bg=(0.25, 0.42, 0.18))
        cue(st, st.sstart[1] + 0.3, "pop")
        label_tag(c, W * 0.48, H * 0.665, "POPS AGAINST SEA + SKY", k=pop_in(st, st.sstart[1] + 1.6), size=44,
                  bg=(0.10, 0.30, 0.55))
        cue(st, st.sstart[1] + 1.6, "pop")


# ------------------------------------------------------------------ 7. painted all the time

def painters(c, st):
    c.save()
    camera(c, st, push=0.07, cy=H * 0.45, pan=-60)
    sky(c, SKY_TOP, SKY_BOT, 0, H)
    clouds(c, st.T, H * 0.08, n=4, speed=16, seed=14)
    sea(c, H * 0.80, st.T, night=False)
    tower(c, W * 0.52, H * 0.82, 1600)
    # salty spray particles drifting
    rng = random.Random(4)
    for i in range(40):
        x = (rng.random() * W + st.T * 60 * (0.5 + rng.random())) % W
        y = H * 0.78 - ((st.T * 40 + rng.random() * 900) % 900)
        c.set_source_rgba(1, 1, 1, 0.5)
        c.arc(x, y, 3 + 3 * rng.random(), 0, 2 * math.pi)
        c.fill()
    # painters dangling on ropes from the struts, rollers going up and down
    n = min(8, int(1 + st.t * 4))
    spots = [(0.36, 0.30), (0.67, 0.36), (0.40, 0.46), (0.64, 0.52), (0.36, 0.60), (0.69, 0.24), (0.43, 0.20),
             (0.62, 0.66)]
    for i, (fx, fy) in enumerate(spots[:n]):
        x, y = W * fx, H * fy + 18 * math.sin(st.T * 2 + i)
        c.set_source_rgb(*INK)
        c.set_line_width(3)
        c.move_to(x, y - 200)
        c.line_to(x, y)
        c.stroke()
        circle(c, x, y, 26, (0.98, 0.86, 0.72), stroke=INK, lw=5)
        c.save()
        c.arc(x, y - 6, 28, math.pi, 2 * math.pi)                # white hard hat
        c.set_source_rgb(1, 1, 1)
        c.fill_preserve()
        c.set_source_rgb(*INK)
        c.set_line_width(4)
        c.stroke()
        c.restore()
        rrect(c, x - 24, y + 24, 48, 66, 12)
        c.set_source_rgb(1, 1, 1)
        c.fill_preserve()
        c.set_source_rgb(*INK)
        c.set_line_width(4)
        c.stroke()
        rx = x + (52 if fx < 0.5 else -52)
        ry = y + 40 + 30 * math.sin(st.T * 5 + i)
        c.move_to(x + (20 if fx < 0.5 else -20), y + 50)
        c.line_to(rx, ry)
        c.stroke()
        c.set_source_rgb(*IO)
        rrect(c, rx - 13, ry - 34, 26, 68, 8)
        c.fill_preserve()
        c.set_source_rgb(*INK)
        c.stroke()
    c.restore()
    if st.at(0.3):
        st.cues.append((st.t, "paint"))
    s1 = st.since(1)
    stat_card(c, W * 0.5, H * 0.12, "28", "PAINTERS", pop_in(st, st.sstart[1] + 1.4 if s1 >= 0 else 99),
              big_size=130)
    if s1 >= 0:
        cue(st, st.sstart[1] + 1.4, "bell0")
        cue(st, st.sstart[1] + 0.2, "paint")
    s2 = st.since(2)
    if s2 >= 0:
        k = pop_in(st, st.sstart[2])
        if k > 0:
            c.save()
            c.translate(W * 0.5, H * 0.33)
            c.rotate(-0.05)
            c.scale(k, k)
            text(c, "GOLDEN NAME.", 0, 0, 96, fill=GOLDC, sw=16)
            text(c, "ORANGE BRIDGE.", 0, 110, 96, fill=IO, sw=16)
            c.restore()
        cue(st, st.sstart[2], "pop")


PAINTERS = {"s003_hook": hook, "s003_strait": strait, "s003_gag": gag, "s003_primer": primer, "s003_tests": tests,
            "s003_why": why, "s003_paint": painters}

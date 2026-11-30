"""s005: Why does Paris keep repainting the Eiffel Tower?

Facts (toureiffel.paris, paris.fr): puddle iron protected from rust by paint; Eiffel (1900) "the more meticulous
the paint job, the longer the Tower shall endure"; repainted about every 7 years, 20 times in 136 years, about
60 tonnes of paint, about 50 painters, mostly by hand with brushes; 1968-2019 "Eiffel Tower Brown" in three
shades, darkest at the bottom, for "a visual impression of uniformity"; 2019 back to the 1907 yellow-brown
(Eiffel's choice), ready for Paris 2024.
"""

from __future__ import annotations

from kit import *

# ------------------------------------------------------------------ colours

YB = (0.70, 0.53, 0.30)                    # yellow-brown (1907, and again since 2019)
BROWN3 = ((0.27, 0.18, 0.12), (0.45, 0.33, 0.24), (0.66, 0.53, 0.40))     # 1968-2019, bottom to top
RUST = (0.66, 0.30, 0.12)
IRON = (0.40, 0.42, 0.45)


def three_shades(u):
    return BROWN3[0] if u < 0.34 else BROWN3[1] if u < 0.67 else BROWN3[2]


# ------------------------------------------------------------------ the tower

def _hw(u, h):
    return 0.19 * h * (1 - u) ** 2.6 + 0.014 * h


def _outline(c, x, base, h):
    """Tower silhouette with the big arch and the opening between the legs (even-odd fill)."""
    us = [i / 60 * 0.92 for i in range(61)]
    c.move_to(x - _hw(0, h), base)
    for u in us:
        c.line_to(x - _hw(u, h), base - u * h)
    for u in reversed(us):
        c.line_to(x + _hw(u, h), base - u * h)
    c.close_path()
    # the big arch under the first floor
    a0 = _hw(0.10, h) * 0.70
    c.move_to(x - _hw(0, h) * 0.70, base)
    c.line_to(x - a0, base - 0.10 * h)
    for i in range(1, 25):
        a = math.pi - math.pi * i / 24
        c.line_to(x + math.cos(a) * a0, base - 0.10 * h - math.sin(a) * 0.05 * h)
    c.line_to(x + _hw(0, h) * 0.70, base)
    c.close_path()
    # the gap between the legs, up to where they meet at the second floor
    pts = []
    for i in range(13):
        u = 0.19 + 0.15 * i / 12
        half = _hw(u, h) * 0.62 * (1 - (u - 0.19) / 0.155) ** 0.6
        pts.append((half, base - u * h))
    c.move_to(x - pts[0][0], pts[0][1])
    for px, py in pts[1:]:
        c.line_to(x - px, py)
    for px, py in reversed(pts):
        c.line_to(x + px, py)
    c.close_path()


def tower(c, x, base, h, colfn=lambda u: YB, alpha=1.0):
    """The Eiffel Tower, base centre (x, base), height h. colfn(u) gives the paint colour at height u (0..1)."""
    g = cairo.LinearGradient(0, base, 0, base - h)
    for i in range(0, 101, 2):
        g.add_color_stop_rgba(i / 100, *colfn(i / 100), alpha)
    c.save()
    c.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
    _outline(c, x, base, h)
    c.set_source(g)
    c.fill_preserve()
    c.save()
    c.clip_preserve()
    c.new_path()
    sp = h / 30                              # the iron lattice
    c.set_line_width(max(1.5, h / 420))
    c.set_source_rgba(0.1, 0.07, 0.05, 0.32 * alpha)
    for j in range(-40, 40):
        c.move_to(x - h * 0.3 + j * sp, base)
        c.line_to(x - h * 0.3 + j * sp + h * 0.6, base - h * 1.2)
        c.move_to(x + h * 0.3 - j * sp, base)
        c.line_to(x + h * 0.3 - j * sp - h * 0.6, base - h * 1.2)
    c.stroke()
    c.restore()
    _outline(c, x, base, h)
    c.set_source_rgba(*INK, alpha)
    c.set_line_width(max(3, h / 170))
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    c.stroke()
    c.restore()
    for u, wk, th in ((0.17, 1.14, 0.024), (0.345, 1.22, 0.017), (0.855, 1.7, 0.012)):   # the three floors
        hw = _hw(u, h) * wk
        c.rectangle(x - hw, base - u * h - th * h, hw * 2, th * h)
        c.set_source_rgba(*shade(colfn(u), 0.72), alpha)
        c.fill_preserve()
        c.set_source_rgba(*INK, alpha)
        c.set_line_width(max(2.5, h / 220))
        c.stroke()
    hw = _hw(0.92, h)                        # top and antenna
    c.rectangle(x - hw * 1.3, base - 0.955 * h, hw * 2.6, 0.035 * h)
    c.set_source_rgba(*shade(colfn(0.95), 0.8), alpha)
    c.fill_preserve()
    c.set_source_rgba(*INK, alpha)
    c.stroke()
    c.set_line_width(max(3, h / 200))
    c.move_to(x, base - 0.955 * h)
    c.line_to(x, base - 1.02 * h)
    c.stroke()


def tower_point(x, base, h, u, side):
    """A point on the tower's surface: side -1..1 across its width at height u."""
    return x + side * _hw(u, h) * 0.8, base - u * h


# ------------------------------------------------------------------ Paris backdrop

def paris_bg(c, st, horizon=H * 0.80, seed=4):
    sky(c, DAY_TOP, DAY_BOT, 0, horizon + 10)
    sun(c, W * 0.86, H * 0.10, 64, st.T)
    clouds(c, st.T, H * 0.06, n=4, alpha=0.85, speed=14, seed=seed, scale=0.85)
    clouds(c, st.T * 0.6, H * 0.34, n=3, alpha=0.55, speed=10, seed=seed + 3, scale=0.6)


def rooftops(c, horizon=H * 0.80, seed=7, near=True):
    """A row of cream Paris buildings with blue-grey mansard roofs, then the street."""
    rng = random.Random(seed)
    x = -30
    while x < W + 30:
        w = rng.uniform(130, 210)
        hh = rng.uniform(120, 200) * (1 if near else 0.7)
        top = horizon - hh
        c.rectangle(x, top, w, H - top)
        c.set_source_rgb(0.93, 0.88, 0.77)
        c.fill_preserve()
        c.set_source_rgb(*shade((0.93, 0.88, 0.77), 0.7))
        c.set_line_width(3)
        c.stroke()
        poly(c, [(x - 6, top), (x + 18, top - 52), (x + w - 18, top - 52), (x + w + 6, top)], (0.42, 0.50, 0.60),
             stroke=shade((0.42, 0.50, 0.60), 0.7), lw=3)
        cx = x + w * rng.uniform(0.2, 0.8)
        c.rectangle(cx, top - 80, 22, 34)
        c.set_source_rgb(0.72, 0.45, 0.35)
        c.fill()
        c.set_source_rgb(0.38, 0.47, 0.60)
        for wx in range(int(x + 22), int(x + w - 30), 46):
            for wy in range(int(top + 30), int(horizon + 120), 70):
                c.rectangle(wx, wy, 22, 38)
        c.fill()
        x += w + 4
    c.rectangle(0, horizon + 140, W, H)
    c.set_source_rgb(0.78, 0.74, 0.66)
    c.fill()


def painter_guy(c, x, y, s, t, phase, alpha=1.0):
    """A tiny rope-access painter with a brush, swinging gently."""
    sw = 0.18 * math.sin(t * 2.2 + phase)
    c.save()
    c.translate(x, y - 70 * s)
    c.rotate(sw)
    c.set_source_rgba(*INK, 0.7 * alpha)
    c.set_line_width(2 * s)
    c.move_to(0, -90 * s)
    c.line_to(0, 0)
    c.stroke()
    c.set_source_rgba(0.95, 0.95, 0.95, alpha)          # white overalls
    rrect(c, -9 * s, 8 * s, 18 * s, 30 * s, 6 * s)
    c.fill()
    c.set_source_rgba(0.95, 0.75, 0.55, alpha)
    c.arc(0, 0, 9 * s, 0, 2 * math.pi)
    c.fill()
    c.set_source_rgba(1.0, 0.55, 0.10, alpha)            # helmet
    c.arc(0, -2 * s, 9.5 * s, math.pi, 0)
    c.fill()
    br = 0.6 * math.sin(t * 9 + phase)
    c.set_source_rgba(0.55, 0.35, 0.15, alpha)
    c.set_line_width(3 * s)
    c.move_to(8 * s, 16 * s)
    c.line_to(8 * s + 20 * s * math.cos(br - 0.6), 16 * s + 20 * s * math.sin(br - 0.6))
    c.stroke()
    c.restore()


def brush(c, x, y, s=1.0, ang=-0.6, col=YB):
    c.save()
    c.translate(x, y)
    c.rotate(ang)
    c.set_source_rgb(0.55, 0.35, 0.15)
    rrect(c, -6 * s, -4 * s, 70 * s, 12 * s, 5 * s)
    c.fill_preserve()
    c.set_source_rgb(*INK)
    c.set_line_width(4)
    c.stroke()
    c.set_source_rgb(0.75, 0.75, 0.78)
    c.rectangle(64 * s, -8 * s, 16 * s, 20 * s)
    c.fill_preserve()
    c.set_source_rgb(*INK)
    c.stroke()
    c.set_source_rgb(*col)
    rrect(c, 78 * s, -10 * s, 26 * s, 24 * s, 6 * s)
    c.fill_preserve()
    c.set_source_rgb(*INK)
    c.stroke()
    c.restore()


def gus_hand(x, y, s, arm="point"):
    a = -0.25 if arm == "point" else -1.0
    return x + (70 + 120 * math.cos(a)) * s, y + (85.8 + 45 + 120 * math.sin(a)) * s


# ------------------------------------------------------------------ scenes

TX = W * 0.64


def s005_hook(c, st):
    c.save()
    camera(c, st, push=0.08, cy=H * 0.45)
    paris_bg(c, st)
    p = ease((st.since(0) - 0.6) / 2.6) if st.sent == 0 else 1.0       # fresh paint climbs the tower
    if st.sent >= 1:
        k = ease((st.since(1) - 0.2) / 0.7)
        col = lambda u: tuple(lerp(YB[i], three_shades(u)[i], k) for i in range(3))
    else:
        col = lambda u: YB if u < p else (0.52, 0.40, 0.26)
    tower(c, TX, H * 0.79, 1100, col)
    if st.sent == 0:
        for i in range(7):
            u = min(0.9, p) - 0.02
            x, y = tower_point(TX, H * 0.79, 1100, u, -0.9 + 0.3 * i)
            painter_guy(c, x, y, 1.0, st.T, i)
    rooftops(c)
    c.restore()
    qmarks(c, st, [(TX - 250, H * 0.33), (TX + 250, H * 0.30), (TX + 10, H * 0.24)], st.sstart[0] + 1.3, 0.2)
    if st.sent >= 1:                                     # "darker at the bottom?" arrows
        k = back_out((st.since(1) - 0.9) / 0.4)
        if k > 0:
            arrow(c, TX - 300, H * 0.55, TX - 170, H * 0.68, k)
            label_tag(c, TX - 300, H * 0.51, "DARKER?", k, size=48)
        if st.at_sent(1, 0.9):
            st.cues.append((st.t, "pop"))
    k = back_out((st.t - 0.25) / 0.45)
    if k > 0:
        gus(c, GUSX - 20, GUSY + 80 + (1 - k) * 400, 1.0, talk=st.talk, t=st.T, look=0.6, arm="glass",
            prop="spyglass", brow=0.6 if st.sent == 0 else -0.4)
    cue(st, 0.25, "whoosh")
    if st.at_sent(0, 0.6):
        st.cues.append((st.t, "paint"))


def s005_iron(c, st):
    """Close-up of a girder: iron, rust creeping in, then paint rolling over it."""
    c.save()
    camera(c, st, push=0.06, cy=H * 0.42)
    sky(c, DAY_TOP, DAY_BOT)
    clouds(c, st.T, H * 0.10, n=3, alpha=0.7, speed=18, seed=11)
    rust_k = ease((st.since(1) - 0.1) / 1.2) if st.sent >= 1 else 0.0
    paint_k = ease((st.since(2) - 0.1) / 1.0) if st.sent >= 2 else 0.0
    c.save()
    c.translate(W * 0.52, H * 0.44)
    c.rotate(-0.42)
    for (bx, by, bw, bh) in ((-900, -90, 1800, 180), (-900, 320, 1800, 70), (-900, -480, 1800, 70)):
        c.rectangle(bx, by, bw, bh)
        c.set_source_rgb(*IRON)
        c.fill_preserve()
        c.set_source_rgb(*INK)
        c.set_line_width(7)
        c.stroke()
    for j in range(-6, 7):                               # lattice struts between the chords
        x0 = j * 150
        poly(c, [(x0 - 18, -410), (x0 + 18, -410), (x0 + 168, -90), (x0 + 132, -90)], IRON, stroke=INK, lw=5)
        poly(c, [(x0 + 132, 90), (x0 + 168, 90), (x0 + 18, 320), (x0 - 18, 320)], IRON, stroke=INK, lw=5)
    for j in range(-12, 13):                             # rivets
        for yy in (-55, 55):
            circle(c, j * 72, yy, 12, shade(IRON, 1.25), stroke=INK, lw=3)
    rng = random.Random(3)
    for i in range(26):                                  # rust spreads
        x, y, r = rng.uniform(-700, 700), rng.uniform(-470, 380), rng.uniform(30, 90)
        rk = min(1, max(0, rust_k * 1.6 - i / 26 * 0.6))
        if rk > 0:
            circle(c, x, y, r * rk, RUST, 0.8)
            circle(c, x + r * 0.3, y - r * 0.2, r * 0.45 * rk, shade(RUST, 0.7), 0.7)
    if paint_k > 0:                                      # a wall of fresh paint sweeps across
        c.rectangle(-900, -520, 1800 * paint_k, 1000)
        c.set_source_rgb(*YB)
        c.fill()
        for j in range(-6, 7):
            x0 = j * 150
            if x0 + 900 < 1800 * paint_k:
                poly(c, [(x0 - 18, -410), (x0 + 18, -410), (x0 + 168, -90), (x0 + 132, -90)], shade(YB, 0.8), stroke=INK, lw=4)
                poly(c, [(x0 + 132, 90), (x0 + 168, 90), (x0 + 18, 320), (x0 - 18, 320)], shade(YB, 0.8), stroke=INK, lw=4)
        rx = -900 + 1800 * paint_k                       # the roller
        c.rectangle(rx - 30, -520, 60, 1000)
        c.set_source_rgb(*shade(YB, 1.2))
        c.fill_preserve()
        c.set_source_rgb(*INK)
        c.set_line_width(6)
        c.stroke()
    c.restore()
    c.restore()
    if st.sent == 0:
        k = back_out((st.since(0) - 0.8) / 0.4)
        label_tag(c, W * 0.62, H * 0.30, "PUDDLE IRON", k, size=46)
        cue(st, st.sstart[0] + 0.8, "pop")
    if st.sent >= 1:
        k = back_out((st.since(1) - 0.3) / 0.4)
        fade = max(0.0, 1.0 - paint_k * 3.0)              # fades out as the paint slides on
        if fade > 0:
            c.push_group()
            stamp(c, W * 0.62, H * 0.30, "RUST!", k, col=(0.85, 0.25, 0.08), size=110)
            c.pop_group_to_source()
            c.paint_with_alpha(fade)
        if st.at_sent(1, 0.3):
            st.cues.append((st.t, "slap"))
    if st.at_sent(2, 0.1):
        st.cues.append((st.t, "paint"))
    gus(c, GUSX - 20, GUSY + 60, 0.95, talk=st.talk, t=st.T, look=0.5,
        brow=-0.8 if st.sent == 1 else 0.6, mood="smile" if st.sent >= 2 else "neutral",
        arm="shrug" if st.sent == 1 else "point")


def s005_quote(c, st):
    """Gustave Eiffel's own line, on an old paper card."""
    c.save()
    camera(c, st, push=0.05, cy=H * 0.40)
    sky(c, (0.30, 0.22, 0.16), (0.55, 0.40, 0.26))
    tower(c, W * 0.80, H * 0.86, 1300, lambda u: (0.42, 0.30, 0.20), alpha=0.35)
    k = back_out((st.t - 0.15) / 0.5)
    c.translate(W * 0.47, H * 0.42)
    c.rotate(-0.03)
    c.scale(k, k)
    c.set_source_rgba(0, 0, 0, 0.3)
    rrect(c, -395, -250, 800, 520, 26)
    c.fill()
    c.set_source_rgb(*PAPER)
    rrect(c, -410, -270, 800, 520, 26)
    c.fill_preserve()
    c.set_source_rgb(*INK)
    c.set_line_width(6)
    c.stroke()
    text(c, "“", -350, -175, 120, fill=YELLOW, stroke=INK, sw=8)
    for j, line in enumerate(("The more meticulous", "the paint job, the longer", "the Tower shall endure.")):
        text(c, line, -10, -150 + j * 78, 54, fill=INK, stroke=None, sw=0, weight="ExtraBold")
    text(c, "GUSTAVE EIFFEL, 1900", -10, 150, 40, fill=(0.62, 0.30, 0.12), stroke=None, sw=0, weight="ExtraBold")
    c.restore()
    cue(st, 0.15, "pop")


STATS = [("7 YEARS", "ABOUT, BETWEEN COATS", 0, 0.19), ("20 TIMES", "SO FAR", 1, 0.335),
         ("60 TONNES", "OF PAINT, EACH TIME", 2, 0.48)]


def s005_stats(c, st):
    c.save()
    camera(c, st, push=0.06, cy=H * 0.5)
    paris_bg(c, st, seed=8)
    tower(c, W * 0.27, H * 0.80, 900, lambda u: YB)
    rooftops(c, seed=12)
    c.restore()
    if st.sent >= 2:                                      # paint cans raining onto the pile
        for i in range(9):
            tt = st.since(2) - 0.3 - i * 0.12
            if tt > 0:
                yy = min(H * 0.66, H * 0.30 + tt * tt * 2600)
                x = W * (0.47 + 0.035 * (i % 5)) + (i // 5) * 40
                yy -= (i // 5) * 70
                c.save()
                c.translate(x, yy)
                rrect(c, -34, -44, 68, 88, 10)
                c.set_source_rgb(0.80, 0.82, 0.85)
                c.fill_preserve()
                c.set_source_rgb(*INK)
                c.set_line_width(5)
                c.stroke()
                c.rectangle(-34, -12, 68, 30)
                c.set_source_rgb(*YB)
                c.fill()
                c.restore()

    for big, small, sent, yy in STATS:
        k = pop_in(st, st.sstart[sent] + 0.25) if sent <= st.sent else 0
        stat_card(c, W * 0.60, H * yy, big, small, k, big_size=110)
        if st.at_sent(sent, 0.25):
            st.cues.append((st.t, "pop"))

def s005_crew(c, st):
    c.save()
    camera(c, st, push=0.10, cy=H * 0.40)
    paris_bg(c, st, seed=9)
    tower(c, W * 0.52, H * 0.80, 1150, lambda u: YB)
    rng = random.Random(21)
    spots = []
    for i in range(50):
        u = rng.uniform(0.03, 0.80)
        spots.append(tower_point(W * 0.52, H * 0.80, 1150, u, rng.uniform(-0.95, 0.95)))
    spots.sort(key=lambda p: -p[1])
    for i, (x, y) in enumerate(spots):
        k = min(1, max(0, (st.t - 0.4 - i * 0.04) / 0.2))
        if k > 0:
            painter_guy(c, x, y, 1.25 * k, st.T, i)
    rooftops(c, seed=15)
    c.restore()
    n = int(min(50, max(0, (st.t - 0.4) / 0.04)))
    if n > 0:
        label_tag(c, W * 0.50, H * 0.31, f"{n} PAINTERS", 1.0, size=56)
    if st.sent >= 1:
        k = back_out((st.since(1) - 0.3) / 0.4)
        stat_card(c, W * 0.50, H * 0.68, "BY HAND", "MOSTLY WITH BRUSHES", k, big_size=96)
        if st.at_sent(1, 0.3):
            st.cues.append((st.t, "slap"))
    for i in range(5):
        cue(st, 0.4 + i * 0.4, "pop")


def s005_gag(c, st):
    """Gus at the foot of one giant leg with one tiny brush."""
    c.save()
    camera(c, st, push=0.05, cy=H * 0.7)
    sky(c, DAY_TOP, DAY_BOT)
    clouds(c, st.T, H * 0.05, n=3, alpha=0.8, speed=16, seed=17)
    # one leg of the tower, huge, rising out of the frame
    c.save()
    c.translate(W * 0.70, H * 0.78)
    poly(c, [(-260, 0), (60, 0), (-60, -1900), (-380, -1900)], (0.52, 0.40, 0.26), stroke=INK, lw=8)
    c.restore()
    c.save()
    poly(c, [(W * 0.70 - 260, H * 0.78), (W * 0.70 + 60, H * 0.78), (W * 0.70 - 60, H * 0.78 - 1900),
             (W * 0.70 - 380, H * 0.78 - 1900)], None)
    c.clip()
    c.set_source_rgba(0.1, 0.07, 0.05, 0.35)
    c.set_line_width(5)
    for j in range(-20, 30):
        c.move_to(W * 0.3 + j * 70, H)
        c.line_to(W * 0.3 + j * 70 + 900, 0)
        c.move_to(W * 0.3 + j * 70 + 900, H)
        c.line_to(W * 0.3 + j * 70, 0)
    c.stroke()
    patch = min(1, max(0, st.t - 0.6) / 6)                 # his freshly painted patch: tiny
    c.rectangle(W * 0.70 - 250, H * 0.78 - 90 - 60 * patch, 70 + 40 * patch, 60 + 60 * patch)
    c.set_source_rgb(*YB)
    c.fill()
    c.restore()
    sky(c, (0.70, 0.66, 0.58), (0.62, 0.58, 0.50), H * 0.78, H)
    c.restore()
    gx, gy, gs = W * 0.33, H * 0.62, 0.95
    bob = 0.15 * math.sin(st.T * 10)
    gus(c, gx, gy, gs, talk=st.talk, t=st.T, look=0.6, arm="point", brow=-0.6 if st.sent >= 1 else 0.6,
        mood="flat" if st.sent >= 1 else "smile")
    hx, hy = gus_hand(gx, gy, gs)
    brush(c, hx, hy, 1.3, ang=-0.3 + bob)
    k = back_out((st.since(1) - 0.2) / 0.4) if st.sent >= 1 else 0
    if k > 0:                                              # progress bar that has barely moved
        c.save()
        c.translate(W * 0.42, H * 0.30)
        c.scale(k, k)
        c.set_source_rgba(*INK, 0.88)
        rrect(c, -330, -80, 660, 160, 30)
        c.fill()
        text(c, "TOWER PAINTED", 0, -18, 46, fill=(1, 1, 1), stroke=None, sw=0)
        c.set_source_rgb(0.3, 0.3, 0.32)
        rrect(c, -280, 12, 560, 40, 14)
        c.fill()
        c.set_source_rgb(*YELLOW)
        rrect(c, -280, 12, 14, 40, 7)
        c.fill()
        c.restore()
        if st.at_sent(1, 0.2):
            st.cues.append((st.t, "slap"))
    if st.at(0.5):
        st.cues.append((st.t, "paint"))


def s005_shades(c, st):
    """1968-2019: three shades of Eiffel Tower Brown, darkest at the bottom."""
    c.save()
    camera(c, st, push=0.06, cy=H * 0.5)
    paris_bg(c, st, seed=2)
    reveal = max(0.0, (st.t - st.sstart[0] - 1.0) / 0.45)
    blend = ease((st.since(2) - 0.6) / 1.0) if st.sent >= 2 else 0

    def col(u):
        band = 0 if u < 0.34 else 1 if u < 0.67 else 2
        base = three_shades(u) if band < reveal else (0.66, 0.62, 0.56)
        if blend > 0:     # the "looks like one colour" demo: soften the band edges a little
            smooth = tuple(BROWN3[0][i] + (BROWN3[2][i] - BROWN3[0][i]) * min(1, u / 0.95) for i in range(3))
            base = tuple(lerp(base[i], smooth[i], blend * 0.6) for i in range(3))
        return base

    tower(c, W * 0.62, H * 0.80, 1150, col)
    rooftops(c, seed=3)
    c.restore()
    k = back_out((st.since(0) - 0.2) / 0.4) if st.sent >= 0 else 0
    label_tag(c, W * 0.30, H * 0.235, "1968 – 2019", k, size=52)
    cue(st, st.sstart[0] + 0.2, "pop")
    if st.sent >= 1:
        for j, (lab, u) in enumerate((("DARKEST", 0.14), ("MEDIUM", 0.50), ("LIGHTEST", 0.80))):
            kk = back_out((st.since(1) - 0.1 - [0.0, 0.6, 1.1][j]) / 0.35)
            y = H * 0.80 - u * 1150
            if j == 0:
                y = H * 0.80 - 0.24 * 1150
            if kk > 0:
                tx_ = W * 0.62 - _hw(max(u, 0.24) if j == 0 else u, 1150) * 0.9
                c.set_source_rgba(1, 1, 1, 0.9)
                c.set_line_width(5)
                c.set_dash([10, 8])
                c.move_to(W * 0.21 + 110, y)
                c.line_to(tx_, y)
                c.stroke()
                c.set_dash([])
            label_tag(c, W * 0.21, y, lab, kk, size=44, bg=BROWN3[j] if j < 2 else shade(BROWN3[2], 0.8))
            if st.at_sent(1, 0.1 + [0.0, 0.6, 1.1][j]):
                st.cues.append((st.t, "pop"))
    if True:
        for j in range(3):
            if st.at_sent(0, 1.0 + j * 0.45):
                st.cues.append((st.t, "paint"))
    if st.sent >= 2:
        k = back_out((st.since(2) - 1.2) / 0.4)
        stamp(c, W * 0.47, H * 0.72, "ONE EVEN COLOR", k, col=(0.95, 0.25, 0.15), size=70, rot=-0.08)
        if st.at_sent(2, 1.2):
            st.cues.append((st.t, "slap"))


def s005_payoff(c, st):
    """2019: back to the yellow-brown Eiffel chose, ready for Paris 2024."""
    c.save()
    camera(c, st, push=0.08, cy=H * 0.5)
    paris_bg(c, st, seed=6)
    p = ease((st.t - 0.4) / 2.6)
    tower(c, W * 0.60, H * 0.80, 1050, lambda u: YB if u < p else three_shades(u))
    for i in range(6):
        x, y = tower_point(W * 0.60, H * 0.80, 1050, min(0.9, p), -0.8 + 0.32 * i)
        if p < 0.98:
            painter_guy(c, x, y, 1.0, st.T, i)
    rooftops(c, seed=5)
    c.restore()
    k = back_out((st.t - 0.25) / 0.4)
    label_tag(c, W * 0.26, H * 0.30, "2019", k, size=64)
    cue(st, 0.25, "pop")
    cue(st, 0.4, "paint")
    k2 = back_out((st.t - 0.9) / 0.4)
    label_tag(c, W * 0.26, H * 0.38, "YELLOW-BROWN", k2, size=46, bg=shade(YB, 0.6))
    cue(st, 0.9, "pop")
    if st.sent >= 1 or st.sp > 0.6:
        t0 = st.since(1) if st.sent >= 1 else (st.t - st.sstart[0]) - 2.4
        k3 = back_out((t0 - 0.1) / 0.4)
        if k3 > 0:
            stamp(c, W * 0.30, H * 0.48, "PARIS 2024", k3, col=(0.15, 0.35, 0.80), size=80, rot=-0.1)
    # confetti once it is done
    if p > 0.95:
        rng = random.Random(9)
        for i in range(40):
            x = rng.uniform(0, W)
            y = (rng.uniform(-400, 0) + (st.t - 3.0) * rng.uniform(300, 600)) % (H * 0.8)
            c.save()
            c.translate(x, y)
            c.rotate(st.T * 3 + i)
            c.rectangle(-8, -14, 16, 28)
            c.set_source_rgb(*[(1, 0.85, 0.2), (0.2, 0.6, 1), (1, 0.3, 0.3), (0.3, 0.85, 0.4)][i % 4])
            c.fill()
            c.restore()


def s005_wrap(c, st):
    """The answer: paint is the tower's raincoat."""
    c.save()
    camera(c, st, push=0.06, cy=H * 0.45)
    sky(c, (0.45, 0.52, 0.62), (0.70, 0.76, 0.82))
    clouds(c, st.T, H * 0.02, n=5, alpha=0.9, speed=10, seed=31, col=(0.62, 0.66, 0.72))
    tx = W * 0.62
    tower(c, tx, H * 0.80, 950, lambda u: YB)
    # "No paint?" orange rust blotches spread over the tower, then wash off under the raincoat
    grow = ease((st.since(0) - 0.25) / 1.1) if st.sent >= 0 else 0.0
    wash = 1.0 - ease(st.since(1) / 0.6) if st.sent >= 1 else 1.0
    rk = grow * wash
    if rk > 0:
        rng2 = random.Random(77)
        for i in range(26):
            u = rng2.uniform(0.02, 0.80)
            side = rng2.uniform(-0.85, 0.85)
            x, y = tower_point(tx, H * 0.80, 950, u, side)
            r = rng2.uniform(26, 46) * (1.0 - 0.45 * u)
            delay = i / 26 * 0.5
            kk = max(0.0, min(1.0, (grow - delay) / 0.5)) * wash
            if kk > 0:
                circle(c, x, y, r * kk, RUST, 0.85)
                circle(c, x + r * 0.35, y - r * 0.25, r * 0.5 * kk, shade(RUST, 0.7), 0.8)
    if st.at_sent(0, 0.3):
        st.cues.append((st.t, "slap"))
    rooftops(c, seed=19)
    # rain, bouncing off the tower
    rng = random.Random(4)
    c.set_line_width(4)
    for i in range(90):
        x = rng.uniform(0, W)
        y = (rng.uniform(0, H) + st.T * 1400) % (H * 0.95)
        c.set_source_rgba(0.85, 0.92, 1.0, 0.55)
        c.move_to(x, y)
        c.line_to(x - 8, y + 40)
        c.stroke()
    c.restore()
    if st.sent >= 1:                                       # a see-through yellow raincoat, hood on top
        k = back_out((st.since(1) - 0.2) / 0.45)
        if k > 0:
            c.save()
            c.translate(tx, H * 0.80)
            c.scale(1.0 + 0.08 * min(1, k), 1.0)
            c.translate(-tx, -H * 0.80)
            c.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
            _outline(c, tx, H * 0.80, 950)
            c.set_source_rgba(1.0, 0.85, 0.10, 0.55 * min(1, k))
            c.fill()
            c.restore()
            c.save()
            c.translate(tx, H * 0.80 - 950 * 0.90)
            c.scale(k * 0.75, k * 0.75)
            c.move_to(-120, 60)
            c.curve_to(-120, -110, 120, -110, 120, 60)
            c.curve_to(60, 30, -60, 30, -120, 60)
            c.close_path()
            c.set_source_rgb(1.0, 0.82, 0.10)
            c.fill_preserve()
            c.set_source_rgb(*INK)
            c.set_line_width(8)
            c.stroke()
            c.restore()
        if st.at_sent(1, 0.2):
            st.cues.append((st.t, "pop"))
        k2 = back_out((st.since(1) - 0.8) / 0.4)
        label_tag(c, W * 0.32, H * 0.30, "PAINT = RAINCOAT", k2, size=50)
    gus(c, GUSX - 30, GUSY + 60, 0.95, talk=st.talk, t=st.T, look=0.6,
        mood="flat" if st.sent == 0 else "smile",
        arm="shrug" if st.sent == 0 else "point", brow=-0.7 if st.sent == 0 else 0.5)


PAINTERS = {"s005_hook": s005_hook, "s005_iron": s005_iron, "s005_quote": s005_quote, "s005_stats": s005_stats,
            "s005_crew": s005_crew, "s005_gag": s005_gag, "s005_shades": s005_shades, "s005_payoff": s005_payoff,
            "s005_wrap": s005_wrap}

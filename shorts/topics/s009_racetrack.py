"""s009: How do Death Valley's rocks move by themselves? (Racetrack Playa sailing stones)."""

from __future__ import annotations

from kit import *  # noqa: F401,F403

DESERT_TOP, DESERT_BOT = (0.42, 0.64, 0.90), (0.99, 0.86, 0.66)
STORM_TOP, STORM_BOT = (0.36, 0.40, 0.48), (0.66, 0.68, 0.72)
MUD = (0.86, 0.78, 0.64)
MUD_DARK = (0.70, 0.60, 0.46)
CRACK = (0.58, 0.48, 0.36)
ROCK = (0.36, 0.33, 0.31)
TRAIL = (0.76, 0.67, 0.53)
ICE = (0.80, 0.93, 1.0)
RED = (0.86, 0.17, 0.15)
GREEN = (0.30, 0.85, 0.40)


# ------------------------------------------------------------------ ground-plane helpers

def proj(X, D, yh):
    """A point on the flat playa (X sideways, D distance; D = 1 is the bottom of the frame) to the screen."""
    return W / 2 + X * W * 0.5 / D, yh + (H - yh) / D


_JIT = {}


def _jitter(seed):
    if seed not in _JIT:
        rng = random.Random(seed)
        _JIT[seed] = {(i, j): (rng.uniform(-0.17, 0.17), rng.uniform(-0.12, 0.12))
                      for i in range(-40, 41) for j in range(0, 40)}
    return _JIT[seed]


def playa(c, yh, seed=3, col=MUD, dark=MUD_DARK, crack=CRACK, crack_a=0.55):
    """Flat cracked-mud lakebed from the horizon yh down to the bottom of the frame."""
    sky(c, shade(col, 0.93), dark, yh, H)
    g = cairo.LinearGradient(0, yh, 0, H)
    g.add_color_stop_rgba(0, *col, 0.0)
    g.add_color_stop_rgba(0.35, *col, 0.7)
    g.add_color_stop_rgba(1, *shade(col, 1.08), 1.0)
    c.set_source(g)
    c.rectangle(0, yh, W, H - yh)
    c.fill()
    jit = _jitter(seed)
    step_x, ds = 0.55, 0.42

    def vert(i, j):
        jx, jd = jit[(i, j)]
        X = (i + jx) * step_x
        D = 0.92 + (j + jd) * ds
        return proj(X, D, yh), D

    c.set_line_cap(cairo.LINE_CAP_ROUND)
    for j in range(0, 22):
        for i in range(-30, 30):
            (p, D), (q, _), (r, _) = vert(i, j), vert(i + 1, j), vert(i, j + 1)
            if p[0] < -200 or p[0] > W + 200:
                continue
            a = crack_a * min(1, 3.2 / D)
            c.set_source_rgba(*crack, a)
            c.set_line_width(max(0.8, 4.5 / D))
            c.move_to(*p)
            c.line_to(*q)
            c.move_to(*p)
            c.line_to(*r)
            c.stroke()


def desert_bg(c, st, yh, top=DESERT_TOP, bot=DESERT_BOT, sun_xy=(W * 0.80, H * 0.10), sun_a=1.0, cloud_a=0.6):
    sky(c, top, bot, 0, yh + 4)
    if sun_a > 0:
        sun(c, *sun_xy, r=64, t=st.T, alpha=sun_a)
    if cloud_a > 0:
        clouds(c, st.T, H * 0.05, n=3, alpha=cloud_a * 0.7, speed=10, seed=9, scale=0.7)
    hills(c, yh - 10, (0.62, 0.48, 0.42), amp=150, wl=420, phase=1.2, y_bottom=yh + 6)
    hills(c, yh + 2, (0.52, 0.40, 0.36), amp=80, wl=300, phase=2.6, y_bottom=yh + 8)


def rock(c, x, y, s, seed=1, col=ROCK):
    """A lumpy rock sitting with its base centre at (x, y), about 220 * s wide."""
    rng = random.Random(seed)
    n = 10
    rx, ry = 110 * s, 75 * s
    pts = []
    for i in range(n):
        a = math.pi + i * math.pi / (n - 1)
        rr = 1 + rng.uniform(-0.13, 0.13)
        pts.append((x + math.cos(a) * rx * rr, y - 8 * s + math.sin(a) * ry * 2 * rr * (0.85 if i in (0, n - 1) else 1)))
    c.save()
    c.translate(0, 0)
    c.set_source_rgba(0, 0, 0, 0.16)
    c.save()
    c.translate(x + 40 * s, y - 4 * s)
    c.scale(1, 0.07)
    c.arc(0, 0, rx * 1.05, 0, 2 * math.pi)
    c.restore()
    c.fill()
    poly(c, pts + [(x + rx * 0.95, y), (x - rx * 0.95, y)], col, stroke=INK, lw=max(2, 6 * s))
    hl = [(x - rx * 0.55, y - ry * 1.05), (x - rx * 0.10, y - ry * 1.45), (x + rx * 0.25, y - ry * 1.25),
          (x - rx * 0.25, y - ry * 0.85)]
    poly(c, hl, shade(col, 1.35), alpha=0.8)
    c.restore()


def ground_rock(c, X, D, yh, size=0.55, seed=1, gps=False, t=0.0):
    x, y = proj(X, D, yh)
    s = size / D * 2.0
    rock(c, x, y, s, seed)
    if gps:
        top = y - 150 * s
        c.set_source_rgb(*INK)
        c.set_line_width(max(2, 6 * s))
        c.move_to(x + 20 * s, top + 20 * s)
        c.line_to(x + 20 * s, top - 70 * s)
        c.stroke()
        on = 0.5 + 0.5 * math.sin(t * 6 + X)
        glow(c, x + 20 * s, top - 72 * s, 40 * s, GREEN, 0.7 * on)
        circle(c, x + 20 * s, top - 72 * s, 12 * s, GREEN, stroke=INK, lw=max(1.5, 4 * s))
    return x, y, s


def trail(c, pts, yh, width=0.42, col=TRAIL, k=1.0):
    """A flat groove lying on the mud along ground points [(X, D), ...], from far to near; width is in ground units,
    so it narrows toward the horizon. k = how much of it is drawn (from the first point)."""
    if k <= 0 or len(pts) < 2:
        return
    n = len(pts) - 1
    upto = k * n
    gp = [pts[0]]
    for i in range(n):
        if i >= upto:
            break
        f = min(1.0, upto - i)
        (X0, D0), (X1, D1) = pts[i], pts[i + 1]
        gp.append((X0 + (X1 - X0) * f, D0 + (D1 - D0) * f))
    if len(gp) < 2:
        return
    left, right = [], []
    for i, (X, D) in enumerate(gp):
        a, b = gp[max(0, i - 1)], gp[min(len(gp) - 1, i + 1)]
        tx, td = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(tx, td) or 1.0
        nx, nd = -td / ln * width / 2, tx / ln * width / 2
        left.append(proj(X + nx, D + nd, yh))
        right.append(proj(X - nx, D - nd, yh))
    poly(c, left + right[::-1], col, alpha=0.95)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    for edge in (left, right):              # low berms of pushed-up mud on both sides
        for i in range(len(edge) - 1):
            D = (gp[i][1] + gp[i + 1][1]) / 2
            c.set_source_rgba(0.96, 0.91, 0.80, 0.95)
            c.set_line_width(max(1.2, 9.0 / D))
            c.move_to(*edge[i])
            c.line_to(*edge[i + 1])
            c.stroke()


def curve(p0, p1, bend, n=24):
    """Ground points from p0 to p1 with a sideways bend."""
    out = []
    for i in range(n + 1):
        u = i / n
        X = p0[0] + (p1[0] - p0[0]) * u + bend * math.sin(u * math.pi)
        D = p0[1] + (p1[1] - p0[1]) * u
        out.append((X, D))
    return out


def legs(c, x, y, s, k, t):
    """Two silly cartoon legs under a rock (k 0..1 grows them)."""
    if k <= 0:
        return
    c.set_source_rgb(*INK)
    c.set_line_width(12 * s)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    for i, dx in enumerate((-40, 40)):
        sw = 18 * math.sin(t * 9 + i * math.pi)
        c.move_to(x + dx * s, y - 6 * s)
        c.line_to(x + (dx + sw) * s, y + 70 * s * k)
        c.stroke()
        rrect(c, x + (dx + sw - 10) * s, y + 64 * s * k, 46 * s, 18 * s, 8 * s)
        c.fill()


def big_x(c, x, y, r, k):
    if k <= 0:
        return
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    for col, w in ((INK, 40), (RED, 26)):
        c.set_source_rgb(*col)
        c.set_line_width(w)
        for sgn in (1, -1):
            c.move_to(x - r * k, y - sgn * r * k)
            c.line_to(x + r * k, y + sgn * r * k)
            c.stroke()


YH = H * 0.52


# ------------------------------------------------------------------ 1. hook: a rock with a trail behind it

HOOK_TRAIL = curve((2.5, 3.5), (0.35, 2.1), 0.25)


def hook(c, st):
    c.save()
    camera(c, st, push=0.10, cy=H * 0.55)
    desert_bg(c, st, YH)
    playa(c, YH, seed=3)
    trail(c, HOOK_TRAIL, YH, width=0.6, k=ease((st.since(1) - 0.2) / 1.6) if st.sent >= 1 else 0.0)
    x, y, s = ground_rock(c, 0.35, 2.1, YH, size=1.0, seed=4)
    if st.sent == 0:
        legs(c, x, y, s, ease_out((st.t - 0.5) / 0.3), st.T)
        big_x(c, x, y - 40, 150, back_out((st.since(0) - 1.0) / 0.3))
        cue(st, st.sstart[0] + 1.0, "slap")
    else:
        qmarks(c, st, [(x - 90, y - 280), (x + 70, y - 330), (W * 0.42, H * 0.47)], st.sstart[1] + 1.6, size=100)
    cue(st, st.sstart[1] + 0.2, "whoosh") if len(st.sstart) > 1 else None
    c.restore()
    k = back_out((st.t - 0.15) / 0.45)
    if k > 0:
        gus(c, GUSX - 20, GUSY + 60 + (1 - k) * 400, 0.95, talk=st.talk, t=st.T, look=0.8, arm="glass",
            prop="spyglass", brow=0.6 if st.sent == 0 else -0.3)


# ------------------------------------------------------------------ 4. mystery: 700 lb, puzzling since the 1940s

MYS_TRAIL = curve((2.3, 3.4), (0.35, 2.0), -0.2)
FAR_ROCKS = [(-3.0, 5.0, 7, (-4.6, 6.2)), (2.4, 3.6, 8, (3.4, 4.6)), (-1.2, 3.2, 9, (-2.8, 4.4))]


def mystery(c, st):
    c.save()
    camera(c, st, push=0.08, cy=H * 0.6, pan=-30)
    desert_bg(c, st, YH)
    playa(c, YH, seed=5)
    for X, D, sd, (X0, D0) in FAR_ROCKS:
        trail(c, curve((X0, D0), (X, D), 0.5 * (sd % 2 - 0.5)), YH, width=0.42)
        ground_rock(c, X, D, YH, size=0.6, seed=sd)
    trail(c, MYS_TRAIL, YH, width=0.6)
    x, y, s = ground_rock(c, 0.35, 2.0, YH, size=1.0, seed=11)
    c.restore()
    gus(c, GUSX - 40, GUSY + 70, 0.9, talk=st.talk, t=st.T, look=0.7, arm="shrug" if st.sent == 1 else "point",
        brow=0.7 if st.sent == 0 else -0.2)
    k0 = pop_in(st, st.sstart[0] + 1.3)
    k1 = pop_in(st, st.sstart[1] + 0.9) if len(st.sstart) > 1 else 0
    if st.sent == 0 or k1 <= 0:
        stat_card(c, W * 0.56, H * 0.43, "700 LB", "SOME WEIGH UP TO", k0, big_size=130)
        cue(st, st.sstart[0] + 1.3, "slap")
    else:
        stat_card(c, W * 0.56, H * 0.43, "1940s", "A MYSTERY SINCE THE", k1, big_size=130)
        cue(st, st.sstart[1] + 0.9, "pop")
        qmarks(c, st, [(W * 0.12, H * 0.37), (W * 0.91, H * 0.37), (W * 0.72, H * 0.575)], st.sstart[1] + 1.4,
               size=90)


# ------------------------------------------------------------------ 5. pond: winter rain, then night ice

POND_Y = H * 0.70           # mud surface in this side view


def mud_section(c, mud):
    sky(c, mud, shade(mud, 0.7), POND_Y, H)
    for k_ in range(1, 5):                 # layers of old lake mud
        c.set_source_rgba(*shade(mud, 0.82), 0.6)
        c.set_line_width(5)
        yy = POND_Y + k_ * 95
        c.move_to(0, yy)
        for xx in range(0, W + 40, 40):
            c.line_to(xx, yy + 8 * math.sin(xx / 120 + k_))
        c.stroke()
    rng = random.Random(2)
    for i in range(40):
        circle(c, rng.random() * W, POND_Y + 30 + rng.random() * (H - POND_Y), 4 + rng.random() * 6, shade(mud, 0.8),
               0.6)


def pond(c, st):
    night = ease((st.since(1) + 0.1) / 0.9) if len(st.sstart) > 1 and st.sent >= 1 else 0.0
    rain = 1 - ease(night * 1.4)
    c.save()
    camera(c, st, push=0.06, cy=H * 0.6)
    top = tuple(lerp(a, b, night) for a, b in zip(STORM_TOP, NIGHT_TOP))
    bot = tuple(lerp(a, b, night) for a, b in zip(STORM_BOT, NIGHT_BOT))
    sky(c, top, bot, 0, POND_Y)
    if night > 0:
        stars(c, st.T, alpha=night)
        moon(c, W * 0.78, H * 0.30, 60, alpha=night)
    clouds(c, st.T, H * 0.03, n=5, alpha=0.85 * rain, speed=14, seed=4, col=(0.55, 0.58, 0.64), scale=1.1)
    hills(c, POND_Y - 120, tuple(lerp(a, b, night) for a, b in zip((0.48, 0.40, 0.40), (0.16, 0.16, 0.26))),
          amp=120, wl=380, phase=0.6, y_bottom=POND_Y)
    # mud cross-section
    mud = tuple(lerp(a, b, night * 0.6) for a, b in zip(MUD_DARK, (0.30, 0.28, 0.32)))
    mud_section(c, mud)
    rx = W * 0.62
    rock(c, rx, POND_Y, 1.0, seed=4)
    # water rises while it rains
    depth = 64 * ease((st.t - 0.6) / 2.6)
    if depth > 0:
        wave_y = lambda x: POND_Y - depth + 4 * math.sin(x / 60 + st.T * 3)
        c.move_to(0, POND_Y)
        for xx in range(0, W + 20, 20):
            c.line_to(xx, wave_y(xx))
        c.line_to(W, POND_Y)
        c.close_path()
        wc = tuple(lerp(a, b, night) for a, b in zip((0.45, 0.62, 0.80), ICE))
        c.set_source_rgba(*wc, 0.62 + 0.3 * night)
        c.fill()
        if night > 0:                      # the ice skin: a thin bright line with glints
            c.set_source_rgba(1, 1, 1, night)
            c.set_line_width(6)
            c.move_to(0, wave_y(0))
            for xx in range(0, W + 20, 20):
                c.line_to(xx, wave_y(xx))
            c.stroke()
            for i in range(9):
                gx = (i * 137 + 40) % W
                glow(c, gx, wave_y(gx), 30, (1, 1, 1), night * (0.5 + 0.5 * math.sin(st.T * 5 + i)))
    # rain
    if rain > 0.02:
        c.set_source_rgba(0.85, 0.90, 1.0, 0.7 * rain)
        c.set_line_width(4)
        r2 = random.Random(5)
        for i in range(70):
            x0 = r2.random() * (W + 300)
            sp = 1500 + 400 * r2.random()
            y0 = (r2.random() * H + st.T * sp) % (POND_Y + 200) - 200
            c.move_to(x0 - y0 * 0.18, y0)
            c.line_to(x0 - y0 * 0.18 - 10, y0 + 46)
        c.stroke()
    c.restore()
    gx, gy, gs = GUSX - 30, POND_Y - 345 * 0.9 + 6, 0.9
    shiver = 4 * math.sin(st.T * 40) * night
    gus(c, gx + shiver, gy, gs, talk=st.talk, t=st.T, look=0.6, arm="shrug" if night > 0.5 else "point",
        brow=0.7 if night < 0.5 else -0.6, mood="flat" if night > 0.5 else "neutral")
    # labels
    k = pop_in(st, st.sstart[0] + 3.4)
    if st.sent == 0 and k > 0:
        label_tag(c, rx, POND_Y - 250, "A FEW INCHES DEEP", k, size=44)
        arrow(c, rx + 150, POND_Y - 220, rx + 150, POND_Y - 72, k)
        cue(st, st.sstart[0] + 3.4, "bubble")
    if night > 0.3:
        k2 = pop_in(st, st.sstart[1] + 1.6)
        stat_card(c, W * 0.55, H * 0.43, "THIN ICE", "THINNER THAN A WINDOW", k2, big_size=110)
        cue(st, st.sstart[1] + 1.6, "pop")


# ------------------------------------------------------------------ 6. push: side view; ice cracks, drifts, shoves the rock

DEPTH = 64                                  # a few inches of water over the mud
ROCK_X = W * 0.47
CRACKS = [W * 0.20, W * 0.72, W * 0.92]      # where the sheet splits (besides around the rock)
GAP = 26


def ice_panel(c, x0, x1, y, bob):
    """A floating ice panel seen from the side: a thin front face plus a sliver of its top."""
    y = y + bob
    top = [(x0, y - 8), (x1, y - 8), (x1 + 22, y - 24), (x0 + 22, y - 24)]
    poly(c, top, (0.93, 0.98, 1.0), alpha=0.92, stroke=INK, lw=3)
    front = [(x0, y - 8), (x1, y - 8), (x1, y + 12), (x0, y + 12)]
    poly(c, front, ICE, alpha=0.88, stroke=INK, lw=3)
    c.set_source_rgba(1, 1, 1, 0.9)
    c.set_line_width(3)
    c.move_to(x0 + 10, y - 2)
    c.line_to(x1 - 10, y - 2)
    c.stroke()


def push(c, st):
    n = len(st.sstart)
    s0 = st.since(0)
    s1 = st.since(1) if n > 1 else -1
    s2 = st.since(2) if n > 2 else -1
    crack_k = ease((s0 - 0.9) / 1.2)
    drift = 110 * ease(s1 / 2.0) if s1 > 0 else 0.0                 # the breeze moves the loose sheets
    shove = 190 * ease(s2 / max(0.5, st.dur - st.sstart[2] - 0.4)) if s2 > 0 else 0.0
    rx = ROCK_X + shove
    ws = POND_Y - DEPTH
    c.save()
    camera(c, st, push=0.05, cy=H * 0.6)
    sky(c, DESERT_TOP, DESERT_BOT, 0, POND_Y)
    sun_y = lerp(POND_Y - 160, H * 0.25, ease(s0 / 1.4))
    sun(c, W * 0.80, sun_y, r=72, t=st.T)
    hills(c, POND_Y - 120, (0.62, 0.48, 0.42), amp=120, wl=380, phase=0.6, y_bottom=POND_Y)
    rock(c, rx, POND_Y + 14, 1.0, seed=4)                             # base sunk a little into the mud
    mud = MUD_DARK
    mud_section(c, mud)
    if shove > 2:                                                      # the groove it leaves behind
        poly(c, [(ROCK_X - 95, POND_Y), (rx - 95, POND_Y), (rx - 105, POND_Y + 14), (ROCK_X - 85, POND_Y + 14)],
             shade(mud, 0.62))
    # water
    wave = lambda x: ws + 4 * math.sin(x / 60 + st.T * 2.5)
    c.move_to(0, POND_Y)
    for xx in range(0, W + 20, 20):
        c.line_to(xx, wave(xx))
    c.line_to(W, POND_Y)
    c.close_path()
    c.set_source_rgba(0.45, 0.62, 0.80, 0.6)
    c.fill()
    # ice: one sheet hugging the rock until it cracks, then panels
    left_edge = rx - 98                                                # where the rock meets the waterline
    right_edge = rx + 98
    bob = lambda i: 3 * math.sin(st.T * 2.2 + i) * crack_k
    if crack_k <= 0:
        ice_panel(c, -60, left_edge, ws, 0)
        ice_panel(c, right_edge, W + 60, ws, 0)
    else:
        g = GAP * crack_k
        # left of the rock: the far-left panel and the pushing panel (they move with the rock)
        lp = [(-60, CRACKS[0] - g), (CRACKS[0] + g, ROCK_X - 98)]
        for i, (x0, x1) in enumerate(lp):
            ice_panel(c, x0 + shove, x1 + shove, ws, bob(i))
        # right of the rock: the breeze carries them off ahead of it
        rp = [(ROCK_X + 98, CRACKS[1] - g), (CRACKS[1] + g, CRACKS[2] - g), (CRACKS[2] + g, W + 80)]
        for i, (x0, x1) in enumerate(rp):
            off = drift * (1 + 0.15 * i) + shove * 1.15
            ice_panel(c, x0 + off, x1 + off, ws, bob(i + 3))
        if crack_k < 1:                                                # the cracks flash white
            for cx in CRACKS[:2]:
                glow(c, cx + (shove if cx < ROCK_X else 0), ws, 70, (1, 1, 1), 0.9 * (1 - crack_k))
    cue(st, st.sstart[0] + 0.9, "slap")
    if s2 > 0 and shove > 2:                                           # mud squishes ahead of the rock
        glow(c, rx + 100, POND_Y - 6, 50, (0.95, 0.88, 0.70), 0.5)
    c.restore()
    gs = 0.8
    gus(c, W * 0.14, POND_Y - 345 * gs + 6, gs, talk=st.talk, t=st.T, look=0.6, arm="point", brow=0.5, mood="smile")
    label_tag(c, W * 0.50, H * 0.37, "SUN CRACKS THE ICE", pop_in(st, st.sstart[0] + 1.2), size=56)
    if s1 > 0:
        ka = ease_out(s1 / 0.5)
        for k_, (ax, ay) in enumerate(((W * 0.30, ws - 150), (W * 0.62, ws - 230))):
            ph = (st.T * 0.8 + k_ * 0.5) % 1.0
            x0 = ax + ph * 120
            arrow(c, x0, ay, x0 + 170, ay, ka * min(1, 4 * (1 - ph)), col=(1, 1, 1), lw=12, head=32)
        label_tag(c, W * 0.50, H * 0.37 + 105, "GENTLE BREEZE", pop_in(st, st.sstart[1] + 0.2), size=56,
                  bg=(0.12, 0.35, 0.60))
        cue(st, st.sstart[1] + 0.1, "whoosh")
    if s2 > 0:
        label_tag(c, W * 0.50, H * 0.37 + 210, "ICE SHOVES THE ROCK", pop_in(st, st.sstart[2] + 0.5), size=56,
                  bg=(0.75, 0.15, 0.13))
        cue(st, st.sstart[2] + 0.5, "pop")


# ------------------------------------------------------------------ 7. gps: scientists' rocks, a long wait, 60+ rocks move

GPS_ROCKS = [(-0.55, 3.6, 31), (0.15, 2.9, 32), (0.9, 2.1, 33)]
MANY = [(-4.6 + (i % 7) * 1.5 + (i // 7) * 0.6, 4.6 + (i // 7) * 2.8 + (i % 3) * 0.5, 40 + i) for i in range(14)]


def gps(c, st):
    n = len(st.sstart)
    s1 = st.since(1) if n > 1 else -1
    s2 = st.since(2) if n > 2 else -1
    waiting = 0 <= s1 and s2 < 0
    c.save()
    camera(c, st, push=0.06, cy=H * 0.55)
    if waiting:                                 # time-lapse: days and nights flick by
        ph = (s1 * 1.6) % 1.0
        dayk = 0.5 + 0.5 * math.cos(ph * 2 * math.pi)
        top = tuple(lerp(b, a, dayk) for a, b in zip(DESERT_TOP, NIGHT_TOP))
        bot = tuple(lerp(b, a, dayk) for a, b in zip(DESERT_BOT, NIGHT_BOT))
        desert_bg(c, st, YH, top=top, bot=bot, sun_xy=(W * (0.1 + 0.8 * ph), H * (0.20 - 0.12 * math.sin(ph * math.pi))),
                  sun_a=dayk, cloud_a=0)
        if dayk < 0.5:
            stars(c, st.T, alpha=1 - 2 * dayk)
    else:
        desert_bg(c, st, YH)
    playa(c, YH, seed=7)
    slide = ease(s2 / 3.0) if s2 > 0 else 0.0
    if s2 > 0:
        for X, D, sd in MANY:
            dx = 0.9 * slide
            trail(c, [(X - 0.0, D), (X + dx, D - 0.15 * slide)], YH, width=0.3)
            ground_rock(c, X + dx, D - 0.15 * slide, YH, size=0.42, seed=sd)
        cue(st, st.sstart[2] + 0.2, "whoosh")
    for X, D, sd in sorted(GPS_ROCKS, key=lambda r: -r[1]):
        dx = 0.5 * slide
        if slide > 0:
            trail(c, [(X, D), (X + dx, D - 0.1 * slide)], YH, width=0.5)
        x, y, s = ground_rock(c, X + dx, D - 0.1 * slide, YH, size=0.8, seed=sd, gps=True, t=st.T)
        if st.sent == 0:
            label_tag(c, x, y - 230 * s, "GPS", pop_in(st, st.sstart[0] + 1.5 + 0.25 * (sd - 31)), size=34,
                      bg=(0.10, 0.45, 0.20))
            cue(st, st.sstart[0] + 1.5 + 0.25 * (sd - 31), "pop")
    c.restore()
    if waiting:
        gus(c, GUSX - 30, GUSY + 60, 0.92, talk=0.0, t=st.T, look=0.0, mood="flat", brow=-0.8, arm="down",
            prop="stopwatch")
        for i in range(3):
            ph = (s1 * 0.7 + i / 3) % 1.0
            text(c, "Z", GUSX + 90 + ph * 140, GUSY - 140 - ph * 220, 60 + 40 * ph, fill=(1, 1, 1), sw=10,
                 alpha=min(1, 4 * (1 - ph)) * min(1, s1 * 3))
    else:
        gus(c, GUSX - 30, GUSY + 60, 0.92, talk=st.talk, t=st.T, look=0.7, prop="stopwatch" if s2 < 0 else None,
            arm="up" if s2 > 0 else "down", mood="smile" if s2 > 0 else "neutral", brow=0.8 if s2 > 0 else 0.2,
            wave=st.t if s2 > 0 else 0.0)
    if s2 > 0:
        stat_card(c, W * 0.60, H * 0.42, "60+ ROCKS", "DECEMBER 2013", pop_in(st, st.sstart[2] + 1.0), big_size=104)
        cue(st, st.sstart[2] + 1.0, "slap")
    s3 = st.since(3) if n > 3 else -1
    if s3 > 0:
        k = pop_in(st, st.sstart[3])
        label_tag(c, W * 0.60, H * 0.53, "SEEN FOR THE FIRST TIME", k, size=40, bg=(0.75, 0.15, 0.13))
        cue(st, st.sstart[3], "pop")
        blink = 1.0 if (st.T * 2) % 1 < 0.6 else 0.25
        text(c, "REC", W * 0.84, H * 0.335, 58, fill=(1, 1, 1), sw=10, alpha=min(1, k))
        circle(c, W * 0.84 - 105, H * 0.335 - 20, 22, RED, alpha=blink * min(1, k), stroke=INK, lw=5)


# ------------------------------------------------------------------ 8. wrap: not monster winds; the rule

def sign(c, x, y, k, lines):
    if k <= 0:
        return
    c.save()
    c.translate(x, y)
    c.scale(k, k)
    wood, dark = (0.47, 0.31, 0.18), (0.30, 0.19, 0.10)
    for px in (-170, 170):
        c.set_source_rgb(*dark)
        c.rectangle(px - 16, 60, 32, 260)
        c.fill()
    c.set_source_rgb(*wood)
    rrect(c, -300, -150, 600, 270, 24)
    c.fill_preserve()
    c.set_source_rgb(*dark)
    c.set_line_width(10)
    c.stroke()
    for i, ln in enumerate(lines):
        text(c, ln, 0, -70 + i * 78, 62, fill=(0.98, 0.94, 0.82), stroke=None, sw=0)
    c.restore()


def wrap(c, st):
    n = len(st.sstart)
    s1 = st.since(1) if n > 1 else -1
    c.save()
    camera(c, st, push=0.06, cy=H * 0.55)
    desert_bg(c, st, YH, top=SKY_DUSK[0], bot=SKY_DUSK[1], sun_xy=(W * 0.70, YH - 30))
    playa(c, YH, seed=9)
    trail(c, curve((-0.7, 4.2), (1.2, 3.0), 0.2), YH, width=0.5)
    ground_rock(c, 1.2, 3.0, YH, size=0.7, seed=12)
    c.restore()
    if s1 <= 0:
        s0 = st.since(0)
        storm_k = pop_in(st, st.sstart[0])
        out_k = 1 - ease((s0 - 1.3) / 0.3)
        if out_k > 0:
            stat_card(c, W * 0.55, H * 0.43, "MONSTER WINDS?", "NOPE", storm_k * out_k, big_size=70)
            big_x(c, W * 0.55, H * 0.43 - 40, 160, back_out((s0 - 0.6) / 0.25) * out_k)
            cue(st, st.sstart[0] + 0.6, "slap")
        for i, (big, y, at) in enumerate((("THIN ICE", 0.36, 1.45), ("LIGHT BREEZE", 0.47, 2.0),
                                           ("PATIENCE", 0.58, 2.7))):
            k = pop_in(st, st.sstart[0] + at)
            label_tag(c, W * 0.62, H * y, big, k, size=64)
            if i and k > 0:
                text(c, "+", W * 0.62, H * (y - 0.055) + 30, 80 * min(1, k), fill=YELLOW, sw=12)
            cue(st, st.sstart[0] + at, "pop")
    else:
        sign(c, W * 0.62, H * 0.42, pop_in(st, st.sstart[1] + 0.1, 0.45), ["PLEASE", "DON'T MOVE", "THE ROCKS"])
        cue(st, st.sstart[1] + 0.1, "slap")
    gus(c, GUSX - 40, GUSY + 70, 0.9, talk=st.talk, t=st.T, look=0.6, arm="point" if s1 > 0 else "shrug",
        mood="smile", brow=0.5)


PAINTERS = {"s009_hook": hook, "s009_mystery": mystery, "s009_pond": pond, "s009_push": push, "s009_gps": gps,
            "s009_wrap": wrap}

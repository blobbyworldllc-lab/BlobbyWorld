"""s004: why is New York's Statue of Liberty green?

Facts (National Park Service, Statue of Liberty National Monument): the exterior is copper, 3/32 of an inch thick
("the thickness of two pennies placed together"), 176,000 lbs of copper; in 1886 she was brown like a penny; the
copper naturally oxidized into a green patina, which took about thirty years; the patina protects the copper from
wearing away; dedicated October 28, 1886; a gift from the French people; engineer: Eiffel and Company.
"""

from __future__ import annotations

from kit import *

COPPER = (0.78, 0.46, 0.24)
PATINA = (0.45, 0.74, 0.64)
STONE = (0.80, 0.76, 0.68)
FLAME = (1.0, 0.80, 0.22)
SKY_TOP, SKY_BOT = (0.40, 0.66, 0.94), (0.86, 0.93, 0.99)


def skin(g):
    """Copper (g = 0) to fully green patina (g = 1)."""
    return lerp(COPPER, PATINA, max(0.0, min(1.0, g)))


# ------------------------------------------------------------------ drawing helpers

def _robe(c, x, f, u):
    c.move_to(x - 0.17 * u, f)
    c.curve_to(x - 0.15 * u, f - 0.30 * u, x - 0.12 * u, f - 0.50 * u, x - 0.09 * u, f - 0.63 * u)
    c.line_to(x + 0.09 * u, f - 0.62 * u)
    c.curve_to(x + 0.12 * u, f - 0.45 * u, x + 0.14 * u, f - 0.25 * u, x + 0.16 * u, f)
    c.close_path()


def statue(c, x, f, u, g=1.0, t=0.0, xray=0.0, shine=0.0):
    """Lady Liberty facing us. (x, f) = her feet, u = height from feet to the top of the torch flame.
    g: 0 copper brown .. 1 green. xray: 0..1 shows the inner frame. shine: 0..1 new-penny sparkle."""
    col = skin(g)
    dark = shade(col, 0.72)
    lw = max(3, u * 0.007)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    # raised right arm (our left) + torch, drawn behind the head
    sx, sy = x - 0.07 * u, f - 0.60 * u
    hx, hy = x - 0.115 * u, f - 0.89 * u
    for w, cc in ((0.062 * u, INK), (0.050 * u, col)):
        c.set_line_width(w)
        c.set_source_rgb(*cc)
        c.move_to(sx, sy)
        c.line_to(hx, hy)
        c.stroke()
    poly(c, [(hx - 0.012 * u, hy), (hx + 0.012 * u, hy), (hx + 0.010 * u, hy - 0.05 * u), (hx - 0.010 * u, hy - 0.05 * u)],
         col, stroke=INK, lw=lw)
    poly(c, [(hx - 0.035 * u, hy - 0.05 * u), (hx + 0.035 * u, hy - 0.05 * u), (hx + 0.022 * u, hy - 0.075 * u),
             (hx - 0.022 * u, hy - 0.075 * u)], col, stroke=INK, lw=lw)
    fy = hy - 0.075 * u
    flick = 1 + 0.06 * math.sin(t * 9)
    glow(c, hx, fy - 0.04 * u, 0.12 * u, (1, 0.85, 0.4), 0.35)
    c.move_to(hx - 0.028 * u, fy)
    c.curve_to(hx - 0.04 * u, fy - 0.04 * u * flick, hx - 0.005 * u, fy - 0.07 * u * flick, hx + 0.004 * u, fy - 0.095 * u * flick)
    c.curve_to(hx + 0.012 * u, fy - 0.06 * u * flick, hx + 0.04 * u, fy - 0.04 * u * flick, hx + 0.028 * u, fy)
    c.close_path()
    c.set_source_rgb(*FLAME)
    c.fill_preserve()
    c.set_source_rgb(*INK)
    c.set_line_width(lw)
    c.stroke()
    # robe
    _robe(c, x, f, u)
    c.set_source_rgb(*col)
    c.fill_preserve()
    c.set_source_rgb(*INK)
    c.set_line_width(lw)
    c.stroke()
    c.save()
    _robe(c, x, f, u)
    c.clip()
    g2 = cairo.LinearGradient(x - 0.17 * u, 0, x + 0.17 * u, 0)
    g2.add_color_stop_rgba(0, 0, 0, 0, 0.22)
    g2.add_color_stop_rgba(0.55, 1, 1, 1, 0.10)
    g2.add_color_stop_rgba(1, 0, 0, 0, 0.25)
    c.set_source(g2)
    c.paint()
    c.set_source_rgb(*dark)                      # folds and the diagonal sash
    c.set_line_width(lw * 1.2)
    for i in range(5):
        xx = x - 0.10 * u + i * 0.05 * u
        c.move_to(xx, f)
        c.curve_to(xx + 0.01 * u, f - 0.15 * u, xx - 0.01 * u, f - 0.30 * u, xx + 0.005 * u * i, f - 0.42 * u)
    c.stroke()
    c.set_line_width(lw * 3)
    c.move_to(x - 0.10 * u, f - 0.40 * u)
    c.line_to(x + 0.09 * u, f - 0.58 * u)
    c.stroke()
    if xray > 0:                                 # the inner frame, seen through her skin
        c.set_source_rgba(0.06, 0.08, 0.12, 0.78 * xray)
        c.paint()
        c.set_source_rgba(0.75, 0.88, 1.0, xray)
        c.set_line_width(lw * 1.3)
        c.move_to(x, f)
        c.line_to(x, f - 0.62 * u)
        c.stroke()
        c.set_line_width(lw * 0.8)
        for i in range(8):
            yy = f - i * 0.08 * u
            c.move_to(x - 0.18 * u, yy)
            c.line_to(x + 0.18 * u, yy)
            c.move_to(x - 0.18 * u, yy)
            c.line_to(x + 0.18 * u, yy - 0.08 * u)
        c.stroke()
    c.restore()
    # left arm (our right) holding the tablet
    c.set_line_width(0.05 * u)
    c.set_source_rgb(*INK)
    c.move_to(x + 0.07 * u, f - 0.59 * u)
    c.line_to(x + 0.11 * u, f - 0.47 * u)
    c.stroke()
    c.set_line_width(0.038 * u)
    c.set_source_rgb(*col)
    c.move_to(x + 0.07 * u, f - 0.59 * u)
    c.line_to(x + 0.11 * u, f - 0.47 * u)
    c.stroke()
    c.save()
    c.translate(x + 0.115 * u, f - 0.50 * u)
    c.rotate(-0.22)
    c.rectangle(-0.035 * u, -0.07 * u, 0.07 * u, 0.14 * u)
    c.set_source_rgb(*shade(col, 0.88))
    c.fill_preserve()
    c.set_source_rgb(*INK)
    c.set_line_width(lw)
    c.stroke()
    c.restore()
    # neck, head, crown
    c.rectangle(x - 0.022 * u, f - 0.665 * u, 0.044 * u, 0.04 * u)
    c.set_source_rgb(*col)
    c.fill()
    hy0 = f - 0.705 * u
    for i in range(7):                            # crown rays
        a = math.pi * (1.17 + i * 0.11)
        r0, r1 = 0.05 * u, 0.115 * u
        bx, by = x + r0 * math.cos(a), hy0 + r0 * math.sin(a)
        px_, py_ = -math.sin(a), math.cos(a)
        poly(c, [(bx + px_ * 0.011 * u, by + py_ * 0.011 * u), (x + r1 * math.cos(a), hy0 + r1 * math.sin(a)),
                 (bx - px_ * 0.011 * u, by - py_ * 0.011 * u)], col, stroke=INK, lw=lw)
    circle(c, x, hy0, 0.052 * u, col, stroke=INK, lw=lw)
    c.rectangle(x - 0.055 * u, hy0 - 0.045 * u, 0.11 * u, 0.018 * u)
    c.set_source_rgb(*dark)
    c.fill()
    c.set_source_rgb(*shade(col, 0.45))
    c.set_line_width(lw * 0.9)
    for ex in (-0.018, 0.018):
        c.move_to(x + ex * u - 0.008 * u, hy0 - 0.004 * u)
        c.line_to(x + ex * u + 0.008 * u, hy0 - 0.004 * u)
    c.move_to(x - 0.012 * u, hy0 + 0.025 * u)
    c.line_to(x + 0.012 * u, hy0 + 0.025 * u)
    c.stroke()
    if shine > 0:
        for i, (dx, dy) in enumerate(((-0.06, -0.3), (0.05, -0.15), (-0.03, -0.70), (0.08, -0.5))):
            r = 0.035 * u * (0.6 + 0.4 * math.sin(t * 6 + i * 1.7))
            sparkle(c, x + dx * u, f + dy * u, r, shine * (0.5 + 0.5 * math.sin(t * 5 + i)))


def sparkle(c, x, y, r, a):
    if a <= 0 or r <= 0:
        return
    c.set_source_rgba(1, 1, 0.85, a)
    c.move_to(x, y - r)
    for k in range(1, 9):
        ang = -math.pi / 2 + k * math.pi / 4
        rr = r if k % 2 == 0 else r * 0.28
        c.line_to(x + rr * math.cos(ang), y + rr * math.sin(ang))
    c.close_path()
    c.fill()


def pedestal(c, x, top, w, h):
    """Stone pedestal on a little star-shaped island: top centre at (x, top)."""
    y = top
    for ww, hh in ((0.78, 0.10), (0.66, 0.55), (0.82, 0.12), (1.0, 0.23)):
        c.rectangle(x - w * ww / 2, y, w * ww, h * hh)
        c.set_source_rgb(*STONE)
        c.fill_preserve()
        c.set_source_rgb(*INK)
        c.set_line_width(4)
        c.stroke()
        c.set_source_rgba(0, 0, 0, 0.12)
        c.rectangle(x + w * ww * 0.18, y, w * ww * 0.32, h * hh)
        c.fill()
        y += h * hh
    return y


def penny(c, x, y, r, g=0.0, t=0.0, shine=0.0):
    col = skin(g)
    circle(c, x, y, r, col, stroke=INK, lw=max(3, r * 0.08))
    c.set_source_rgb(*shade(col, 0.75))
    c.set_line_width(max(2, r * 0.05))
    c.arc(x, y, r * 0.80, 0, 2 * math.pi)
    c.stroke()
    text(c, "1¢", x, y + r * 0.22, r * 0.62, fill=shade(col, 0.62), stroke=None, sw=0)
    if shine > 0:
        sparkle(c, x - r * 0.4, y - r * 0.45, r * 0.35 * (0.7 + 0.3 * math.sin(t * 6)), shine)


def harbor(c, st, wy=H * 0.56, skyline=True):
    sky(c, SKY_TOP, SKY_BOT, 0, wy)
    clouds(c, st.T, H * 0.06, n=3, speed=12, seed=21, scale=0.8)
    if skyline:                                   # far-off city skyline
        rng = random.Random(7)
        x = -20
        c.set_source_rgba(0.55, 0.62, 0.74, 0.8)
        while x < W:
            w = 40 + rng.random() * 50
            h = 50 + rng.random() * 160
            c.rectangle(x, wy - h, w, h + 4)
            x += w + 6
        c.fill()
    sea(c, wy, st.T, night=False)


# ------------------------------------------------------------------ 1. hook: why is she green? (clue: a penny)

def hook(c, st):
    c.save()
    camera(c, st, push=0.10, cy=H * 0.35)
    wy = H * 0.57
    harbor(c, st, wy)
    top = wy - 250
    pedestal(c, W * 0.64, top, 300, 250)
    statue(c, W * 0.64, top, 600, g=1.0, t=st.T)
    c.restore()
    ship_deck(c, st, night=False)
    k = back_out((st.t - 0.2) / 0.45)
    if k > 0:
        gx, gy = GUSX, GUSY + (1 - k) * 400
        gus(c, gx, gy, 1.0, talk=st.talk, t=st.T, look=0.7, arm="up", wave=0.0, brow=0.7 if st.sent == 0 else 0.2)
        s1 = st.since(1)
        bump = 1 + 0.25 * math.sin(math.pi * min(1, max(0, s1 / 0.4))) if s1 >= 0 else 1
        hb = math.sin(st.T * 2.2) * 3
        penny(c, gx + 135, gy + 30 + hb - 70, 62 * bump, g=0.0, t=st.T, shine=1.0)
        if s1 >= 0:
            cue(st, st.sstart[1], "pop")
    cue(st, 0.2, "whoosh")
    k2 = pop_in(st, 1.4)
    if k2 > 0:
        c.save()
        c.translate(W * 0.30, H * 0.12)
        c.rotate(-0.06)
        c.scale(k2, k2)
        text(c, "GREEN?!", 0, 0, 112, fill=PATINA, sw=18)
        c.restore()
    cue(st, 1.4, "slap")


# ------------------------------------------------------------------ 2. copper skin, two pennies thick

def copper(c, st):
    c.save()
    camera(c, st, push=0.05, cy=H * 0.40)
    sky(c, (0.98, 0.93, 0.82), (0.95, 0.84, 0.66))
    c.restore()
    # line 0: statue skin = penny
    s1, s2 = st.since(1), st.since(2)
    k0 = pop_in(st, 0.2)
    a0 = 1 - ease(s1 / 0.4) if s1 >= 0 else 1.0
    if a0 > 0.01:
        c.save()
        c.push_group()
        statue(c, W * 0.30, H * 0.58, 820, g=1.0, t=st.T)
        penny(c, W * 0.74, H * 0.36, 150 * k0, g=0.0, t=st.T, shine=1.0)
        text(c, "=", W * 0.53, H * 0.38, 150, fill=(1, 1, 1), sw=14)
        label_tag(c, W * 0.52, H * 0.50, "COPPER", k=pop_in(st, st.sstart[0] + 0.8), size=48, bg=(0.55, 0.30, 0.14))
        c.pop_group_to_source()
        c.paint_with_alpha(a0)
        c.restore()
    cue(st, 0.2, "pop")
    cue(st, st.sstart[0] + 0.8, "pop")
    if s2 >= 0:                                   # pennies rain down behind the panel while the count runs
        rng = random.Random(5)
        for i in range(22):
            x = W * (0.04 + 0.92 * rng.random())
            t0 = st.sstart[2] + rng.random() * 1.2
            y = -80 + (st.t - t0) * (700 + 300 * rng.random())
            if st.t > t0 and y < H * 0.64:
                c.save()
                c.translate(x, y)
                c.scale(max(0.15, abs(math.cos(st.T * 5 + i))), 1)
                penny(c, 0, 0, 34, g=0.0)
                c.restore()
    if s1 >= 0:
        # side-on slice of her skin; two pennies slide in and stack against it: same thickness
        a1 = ease_out((s1 - 0.2) / 0.4)
        span = max(1.0, st.dur - st.sstart[1])
        kz = 1 + 0.10 * ease(s1 / span)           # slow push on the panel
        c.save()
        c.translate(W / 2, H * 0.36 + (1 - a1) * 80)
        c.scale(kz, kz)
        c.translate(-W / 2, -H * 0.36)
        by = H * 0.33
        c.set_source_rgba(*INK, a1)
        rrect(c, W * 0.08, H * 0.16, W * 0.84, H * 0.40, 40)
        c.fill()
        text(c, "HER SKIN", W * 0.30, H * 0.235, 54, fill=YELLOW, stroke=None, sw=0, alpha=a1)
        sk = ease_out((s1 - 0.4) / 0.5)
        c.set_source_rgba(*PATINA, a1)
        c.rectangle(W * 0.14, by - 38, W * 0.32 * sk, 30)
        c.fill()
        c.set_source_rgba(*COPPER, a1)
        c.rectangle(W * 0.14, by - 8, W * 0.32 * sk, 46)
        c.fill()
        c.set_source_rgba(*INK, a1)
        c.set_line_width(3)
        c.rectangle(W * 0.14, by - 38, W * 0.32 * sk, 76)
        c.stroke()
        for j in range(2):                        # pennies edge-on, sliding in from the right
            t0 = st.sstart[1] + 0.5 + 0.3 * j
            m = ease_out((st.t - t0) / 0.6)
            if st.t > t0:
                x = W * (0.96 - 0.50 * m)
                c.set_source_rgba(*COPPER, a1)
                rrect(c, x, by - 38 + j * 38 + 1, W * 0.26, 36, 8)
                c.fill_preserve()
                c.set_source_rgba(*INK, a1)
                c.set_line_width(3)
                c.stroke()
            cue(st, t0, "whoosh")
        text(c, "2 PENNIES", W * 0.60, H * 0.235, 54, fill=YELLOW, stroke=None, sw=0,
             alpha=a1 * ease_out((s1 - 0.6) / 0.3))
        mk = pop_in(st, st.sstart[1] + 1.5)
        if mk > 0:
            text(c, "SAME!", W * 0.50, by + 110, 70 * mk, fill=(0.55, 1.0, 0.65), stroke=None, sw=0, alpha=a1)
        cue(st, st.sstart[1] + 1.5, "bell2")
        text(c, "3/32 INCH", W * 0.50, H * 0.50, 96, fill=(1, 1, 1), stroke=None, sw=0,
             alpha=a1 * ease_out((s1 - 1.8) / 0.4))
        c.restore()
    if s2 >= 0:
        v = count_up(st, st.sstart[2] + 0.1, 0.9, 176000)
        pulse = 1 + 0.03 * math.sin(st.T * 6) * ease((s2 - 1.0) / 0.3)
        stat_card(c, W * 0.5, H * 0.635, f"{int(v):,}", "POUNDS OF COPPER", pop_in(st, st.sstart[2]) * pulse,
                  big_size=120)
        cue(st, st.sstart[2], "bell1")
        cue(st, st.sstart[2] + 1.0, "pop")


# ------------------------------------------------------------------ 3. 1886: shiny brown

def sunglasses(c, gx, gy, s, t, k):
    """Shades that drop onto Gus's eyes (k 0..1), following his head bob."""
    if k <= 0:
        return
    c.save()
    c.translate(gx, gy + math.sin(t * 2.2) * 3 * s - (1 - k) * 160 * s)
    c.scale(s, s)
    c.set_source_rgb(*INK)
    for sx in (-36, 36):
        rrect(c, sx - 30, -34, 60, 40, 14)
        c.fill()
    c.set_line_width(7)
    c.move_to(-8, -20)
    c.line_to(8, -20)
    c.move_to(-66, -22)
    c.line_to(-104, -30)
    c.move_to(66, -22)
    c.line_to(104, -30)
    c.stroke()
    c.set_source_rgba(1, 1, 1, 0.55)
    for sx in (-50, 22):
        rrect(c, sx, -30, 14, 8, 4)
        c.fill()
    c.restore()


def dock(c, gx, gy, s):
    c.set_source_rgb(0.48, 0.30, 0.15)
    rrect(c, -40, gy + s * 300, W * 0.36, 40, 8)
    c.fill_preserve()
    c.set_source_rgb(*INK)
    c.set_line_width(5)
    c.stroke()
    for px in (20, W * 0.16, W * 0.30):
        c.set_source_rgb(0.40, 0.24, 0.12)
        c.rectangle(px - 12, gy + s * 300 + 40, 24, 70)
        c.fill()


def brown(c, st):
    c.save()
    camera(c, st, push=0.16, cy=H * 0.30)
    wy = H * 0.60
    harbor(c, st, wy)
    top = wy - 240
    pedestal(c, W * 0.5, top, 300, 240)
    statue(c, W * 0.5, top, 720, g=0.0, t=st.T, shine=ease_out((st.t - 0.6) / 0.5))
    c.restore()
    stat_card(c, W * 0.76, H * 0.13, "1886", "SHINY BROWN", pop_in(st, 0.3), big_size=110, small_col=(1.0, 0.70, 0.45))
    cue(st, 0.3, "pop")
    k = pop_in(st, st.sstart[0] + 1.6)
    if k > 0:
        penny(c, W * 0.79, H * 0.38, 90 * k, g=0.0, t=st.T, shine=1.0)
        label_tag(c, W * 0.76, H * 0.30, "LIKE A NEW PENNY", k=k, size=34)
    cue(st, st.sstart[0] + 1.6, "bell2")
    # Gus on a dock, squinting at the shine; shades drop on at "Very not green"
    gx, gy, gs = W * 0.16, H * 0.555, 0.7
    dock(c, gx, gy, gs)
    s1 = st.since(1) if len(st.sstart) > 1 else -1
    gus(c, gx, gy, gs, talk=st.talk, t=st.T, look=0.8, arm="point", brow=-0.6 if s1 < 0 else 0.6,
        mood="smile" if s1 >= 0 else "flat")
    if s1 >= 0:
        sunglasses(c, gx, gy, gs, st.T, back_out((s1 - 0.1) / 0.3))
        cue(st, st.sstart[1] + 0.1, "slap")
        for i in range(8):                         # glare lines off the shiny statue
            a_ = i * math.pi / 4 + st.T * 0.6
            r0, r1 = 70, 120 + 20 * math.sin(st.T * 8 + i)
            c.set_source_rgba(1, 0.95, 0.6, 0.8)
            c.set_line_width(8)
            c.move_to(W * 0.5 + r0 * math.cos(a_), H * 0.36 + r0 * math.sin(a_))
            c.line_to(W * 0.5 + r1 * math.cos(a_), H * 0.36 + r1 * math.sin(a_))
            c.stroke()


# ------------------------------------------------------------------ 4. thirty years of weather

def years(c, st):
    s1 = st.since(1)
    s2 = st.since(2) if len(st.sstart) > 2 else -1
    # greening runs from the start of line 0 to the end of line 1
    g_end = st.sstart[2] - 0.3 if len(st.sstart) > 2 else st.dur
    g = ease((st.t - 0.4) / max(0.5, g_end - 0.4))
    c.save()
    camera(c, st, push=0.05, cy=H * 0.38)
    wy = H * 0.58
    # sky flickers day / storm as the years pass
    storm = 0.5 + 0.5 * math.sin(st.T * 7)
    sky(c, lerp(SKY_TOP, (0.35, 0.40, 0.50), storm * 0.5 * (1 - g ** 3)), SKY_BOT, 0, wy)
    clouds(c, st.T * 6, H * 0.05, n=5, speed=40, seed=3, scale=0.9, col=(0.92, 0.93, 0.96))
    sea(c, wy, st.T, night=False)
    top = wy - 230
    pedestal(c, W * 0.42, top, 290, 230)
    statue(c, W * 0.42, top, 700, g=g, t=st.T)
    # rain + salty wind streaks
    rng = random.Random(9)
    c.set_line_width(3)
    for i in range(70):
        x = (rng.random() * (W + 300) + st.T * 260) % (W + 300) - 150
        y = (rng.random() * H * 0.6 + st.T * 900 * (0.8 + rng.random() * 0.4)) % (H * 0.62)
        c.set_source_rgba(0.85, 0.92, 1.0, 0.45 * (1 - g ** 4))
        c.move_to(x, y)
        c.line_to(x - 14, y + 34)
    c.stroke()
    c.restore()
    label_tag(c, W * 0.42, H * 0.08, "AIR + WATER + TIME", k=pop_in(st, 0.4), size=46)
    cue(st, 0.4, "whoosh")
    if s1 >= 0:
        yrs = int(round(30 * g))
        stat_card(c, W * 0.80, H * 0.24, f"{yrs}", "YEARS", pop_in(st, st.sstart[1]), w=280, big_size=130)
        cue(st, st.sstart[1], "pop")
        if st.at(g_end - 0.05):
            st.cues.append((st.t, "bell1"))
    # Gus with his own penny, bottom left, it greens too
    gx, gy = W * 0.16, H * 0.555
    c.set_source_rgb(0.48, 0.30, 0.15)              # a little wooden dock for Gus
    rrect(c, -40, gy + 0.7 * 300, W * 0.36, 40, 8)
    c.fill_preserve()
    c.set_source_rgb(*INK)
    c.set_line_width(5)
    c.stroke()
    for px in (20, W * 0.16, W * 0.30):
        c.set_source_rgb(0.40, 0.24, 0.12)
        c.rectangle(px - 12, gy + 0.7 * 300 + 40, 24, 70)
        c.fill()
    gus(c, gx, gy, 0.7, talk=st.talk, t=st.T, look=0.8, arm="point", brow=0.7 if s2 >= 0 else 0.0,
        mood="smile")
    penny(c, gx + 140, gy - 10, 44, g=g, t=st.T)


# ------------------------------------------------------------------ 5. the patina is a shield

def shield(c, st):
    c.save()
    camera(c, st, push=0.05, cy=H * 0.45)
    sky(c, (0.30, 0.40, 0.55), (0.62, 0.72, 0.84))
    c.restore()
    # close-up cross-section of her skin: green patina on top of copper
    y0 = H * 0.50
    s1 = st.since(1)
    gk = ease_out((s1 - 0.2) / 0.6) if s1 >= 0 else 0.0
    c.set_source_rgb(*COPPER)
    c.rectangle(-10, y0, W + 20, 170)
    c.fill()
    c.set_source_rgb(*shade(COPPER, 0.8))
    c.rectangle(-10, y0 + 120, W + 20, 50)
    c.fill()
    c.set_source_rgb(*PATINA)
    c.rectangle(-10, y0 - 150, W + 20, 150)
    c.fill()
    c.set_source_rgb(*INK)
    c.set_line_width(6)
    for yy in (y0 - 150, y0, y0 + 170):
        c.move_to(-10, yy)
        c.line_to(W + 10, yy)
    c.stroke()
    # patina texture
    rng = random.Random(2)
    for i in range(60):
        circle(c, rng.random() * W, y0 - 140 + rng.random() * 130, 4 + rng.random() * 8, shade(PATINA, 0.85))
    # raindrops falling and bouncing off the green layer
    for i in range(14):
        ph = (st.T * 1.3 + i * 0.37) % 1.6
        x = W * (0.05 + 0.065 * i)
        if ph < 1.0:
            y = -40 + (y0 - 150 + 40) * ph
            circle(c, x, y, 10, (0.75, 0.88, 1.0))
        else:
            b = (ph - 1.0) / 0.6
            for sgn in (-1, 1):
                circle(c, x + sgn * 40 * b, y0 - 160 - 60 * math.sin(math.pi * b), 6 * (1 - b) + 1, (0.75, 0.88, 1.0))
    label_tag(c, W * 0.30, y0 - 75, "GREEN PATINA", k=pop_in(st, 0.4), size=46, bg=(0.18, 0.45, 0.38))
    label_tag(c, W * 0.30, y0 + 85, "COPPER", k=pop_in(st, 0.7), size=46, bg=(0.50, 0.26, 0.12))
    cue(st, 0.4, "pop")
    cue(st, 0.7, "pop")
    stamp(c, W * 0.66, H * 0.20, "NOT DAMAGE", pop_in(st, 1.1, 0.25), size=72, col=(0.85, 0.15, 0.15))
    cue(st, 1.1, "slap")
    if gk > 0:
        # shield icon
        c.save()
        c.translate(W * 0.74, y0 - 75)
        c.scale(gk, gk)
        c.move_to(0, -90)
        c.curve_to(50, -70, 80, -70, 80, -70)
        c.curve_to(80, 20, 40, 70, 0, 100)
        c.curve_to(-40, 70, -80, 20, -80, -70)
        c.curve_to(-80, -70, -50, -70, 0, -90)
        c.close_path()
        c.set_source_rgb(1, 1, 1)
        c.fill_preserve()
        c.set_source_rgb(*INK)
        c.set_line_width(8)
        c.stroke()
        c.set_source_rgb(0.18, 0.62, 0.40)
        c.set_line_width(14)
        c.move_to(-34, 0)
        c.line_to(-8, 28)
        c.line_to(38, -26)
        c.stroke()
        c.restore()
        cue(st, st.sstart[1] + 0.2, "bell2")


# ------------------------------------------------------------------ 6. wrap: gift from France, Eiffel inside, raincoat

def wrap(c, st):
    s1, s2 = st.since(1), st.since(2)
    c.save()
    camera(c, st, push=0.06, cy=H * 0.40)
    wy = H * 0.60
    harbor(c, st, wy)
    top = wy - 230
    sx = W * 0.62
    pedestal(c, sx, top, 300, 230)
    xr = 0.0
    if s1 >= 0:
        xr = ease_out((s1 - 0.1) / 0.4) * (1 - ease((s2 - 0.1) / 0.4) if s2 >= 0 else 1)
    statue(c, sx, top, 720, g=1.0, t=st.T, xray=xr)
    if s2 >= 0:                                   # rain bounces off her
        for i in range(16):
            ph = (st.T * 1.4 + i * 0.29) % 1.2
            x = sx + (i - 8) * 22
            ysurf = top - 720 * (0.62 if abs(i - 8) < 4 else 0.3)
            if ph < 0.85:
                y = H * 0.0 + (ysurf - 0) * ph / 0.85
                circle(c, x, y, 8, (0.75, 0.88, 1.0))
            else:
                b = (ph - 0.85) / 0.35
                circle(c, x + (30 if i % 2 else -30) * b, ysurf - 40 * math.sin(math.pi * b), 5, (0.75, 0.88, 1.0))
    c.restore()
    label_tag(c, W * 0.27, H * 0.20, "A GIFT FROM FRANCE", k=pop_in(st, 0.3), size=40, bg=(0.15, 0.25, 0.55))
    cue(st, 0.3, "pop")
    if s1 >= 0:
        label_tag(c, W * 0.27, H * 0.285, "ENGINEERED BY", k=pop_in(st, st.sstart[1] + 0.3), size=34)
        label_tag(c, W * 0.27, H * 0.335, "EIFFEL & CO.", k=pop_in(st, st.sstart[1] + 0.3), size=48, bg=(0.55, 0.30, 0.14))
        cue(st, st.sstart[1] + 0.3, "whoosh")
    if s2 >= 0:
        k = pop_in(st, st.sstart[2] + 0.6)
        if k > 0:
            c.save()
            c.translate(W * 0.25, H * 0.42)
            c.rotate(-0.05)
            c.scale(k, k)
            text(c, "SELF-GROWN", 0, 0, 64, fill=PATINA, sw=14)
            text(c, "RAINCOAT", 0, 72, 64, fill=(1, 1, 1), sw=14)
            c.restore()
        cue(st, st.sstart[2] + 0.6, "slap")


PAINTERS = {"s004_hook": hook, "s004_copper": copper, "s004_brown": brown, "s004_years": years,
            "s004_shield": shield, "s004_wrap": wrap}

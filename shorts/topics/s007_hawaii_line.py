"""s007: why are Hawaii's islands in a straight line? (USGS Hawaiian Volcano Observatory facts)

Scenes: hook (a line of islands, like ducklings), plate (cross-section: hot spot, moving plate, new volcanoes;
modes grow / slide / baby), candle (candle under sliding paper), ages (the real island chain by age).
"""

from __future__ import annotations

from kit import *
import geo

SEA_Y = H * 0.34          # sea surface in the cross-section
FLOOR_Y = H * 0.56        # sea floor (top of the plate's front face)
PLATE_B = H * 0.67        # bottom of the plate
PX = W * 0.60             # the hot spot's x
SKY_TOP, SKY_BOT = (0.30, 0.58, 0.90), (0.78, 0.90, 0.98)
ROCK_L, ROCK_D = (0.46, 0.39, 0.35), (0.20, 0.17, 0.17)
GREEN_L, GREEN_D = (0.36, 0.70, 0.32), (0.14, 0.42, 0.20)
SAND = (0.93, 0.84, 0.60)
LAVA = (1.0, 0.45, 0.10)


# ------------------------------------------------------------------ pieces

def _profile(u, h, crater):
    y = h * (1 - u * u) ** 1.7
    if crater:
        y -= h * 0.05 * math.exp(-(u / 0.07) ** 2)
    return y


def volcano(c, x, base_y, w, h, t, active=0.0, sea_y=None, palm=True, seed=0):
    """Side view of a volcano standing on base_y; parts above sea_y get green slopes and a beach."""
    if h <= 2:
        return
    n = 40
    pts = [(x + u * w / 2, base_y - _profile(u, h, active > 0.05)) for u in [i / n * 2 - 1 for i in range(n + 1)]]

    def path():
        c.move_to(x - w / 2, base_y + 2)
        for p in pts:
            c.line_to(*p)
        c.line_to(x + w / 2, base_y + 2)
        c.close_path()

    path()
    g = cairo.LinearGradient(x - w / 2, 0, x + w / 2, 0)
    g.add_color_stop_rgb(0, *ROCK_L)
    g.add_color_stop_rgb(0.45, *shade(ROCK_L, 0.85))
    g.add_color_stop_rgb(1, *ROCK_D)
    c.set_source(g)
    c.fill_preserve()
    c.set_source_rgba(*INK, 0.8)
    c.set_line_width(4)
    c.stroke()
    # lava streaks on the flanks of a young volcano
    for j in range(3):
        u0 = -0.5 + 0.45 * j
        c.set_source_rgba(0.12, 0.08, 0.08, 0.35)
        c.set_line_width(5)
        c.move_to(x + u0 * 0.15 * w / 2, base_y - _profile(u0 * 0.15, h, False) + 10)
        c.line_to(x + u0 * w / 2 * 0.8, base_y - _profile(u0 * 0.8, h, False) + 6)
        c.stroke()
    if sea_y is not None and base_y - h < sea_y:
        c.save()
        path()
        c.clip()
        c.rectangle(0, 0, W, sea_y - 10)
        g = cairo.LinearGradient(x - w / 2, 0, x + w / 2, 0)
        g.add_color_stop_rgb(0, *GREEN_L)
        g.add_color_stop_rgb(1, *GREEN_D)
        c.set_source(g)
        c.fill()
        if active > 0.05:                         # bare black lava rock near the summit of a young island
            c.rectangle(0, 0, W, base_y - h * 0.86)
            c.set_source_rgb(0.18, 0.15, 0.15)
            c.fill()
        c.rectangle(0, sea_y - 14, W, 16)
        c.set_source_rgb(*SAND)
        c.fill()
        c.restore()
        path()
        c.set_source_rgba(*INK, 0.8)
        c.set_line_width(4)
        c.stroke()
        if palm:
            # where the slope meets the beach on the left
            for u in [i / 200 * 2 - 1 for i in range(200)]:
                if base_y - _profile(u, h, False) < sea_y - 30:
                    px = x + u * w / 2 + 34
                    break
            else:
                px = None
            if px is not None:
                palm_tree(c, px, sea_y - 18, 0.8, t + seed)
    if active > 0.05:
        top = base_y - h * 0.96
        glow(c, x, top, 70, LAVA, 0.8 * active)
        for k in range(6):                        # smoke puffs rising from the summit
            ph = (t * 0.45 + k / 6) % 1.0
            r = 18 + 50 * ph
            sx = x + 30 * math.sin(t * 0.8 + k) * ph + 40 * ph
            sy = top - 20 - ph * 230
            circle(c, sx, sy, r, (0.88, 0.88, 0.90), 0.55 * active * (1 - ph))


def palm_tree(c, x, y, s, t):
    c.save()
    c.translate(x, y)
    c.scale(s, s)
    c.set_source_rgb(0.45, 0.30, 0.16)
    c.set_line_width(12)
    c.move_to(0, 0)
    c.curve_to(6, -40, 14, -80, 20, -110)
    c.stroke()
    sway = 0.08 * math.sin(t * 1.6)
    for a in (-2.6, -2.0, -1.2, -0.6, 0.1):
        c.save()
        c.translate(20, -110)
        c.rotate(a + sway)
        c.set_source_rgb(0.18, 0.55, 0.22)
        c.move_to(0, 0)
        c.curve_to(30, -22, 60, -18, 78, 8)
        c.curve_to(55, -4, 28, -2, 0, 0)
        c.fill()
        c.restore()
    c.restore()


def boat(c, x, y, t, s=1.0):
    """Gus's little boat, bobbing at the sea surface (x, y = waterline centre)."""
    c.save()
    c.translate(x, y + 4 * math.sin(t * 1.8))
    c.rotate(0.04 * math.sin(t * 1.3))
    c.scale(s, s)
    c.move_to(-120, -40)
    c.line_to(120, -40)
    c.curve_to(110, 10, 60, 24, 0, 24)
    c.curve_to(-60, 24, -110, 10, -120, -40)
    c.close_path()
    c.set_source_rgb(0.85, 0.28, 0.20)
    c.fill_preserve()
    c.set_source_rgb(*INK)
    c.set_line_width(6)
    c.stroke()
    c.set_source_rgb(1, 1, 1)
    c.rectangle(-112, -32, 224, 10)
    c.fill()
    c.restore()


def underwater(c, t, y0, y1, alpha=0.62):
    g = cairo.LinearGradient(0, y0, 0, y1)
    g.add_color_stop_rgba(0, 0.16, 0.56, 0.78, alpha * 0.75)
    g.add_color_stop_rgba(1, 0.03, 0.18, 0.38, alpha)
    c.set_source(g)
    c.rectangle(0, y0, W, y1 - y0)
    c.fill()
    for j in range(5):                            # soft light shafts from the surface
        x = (j * 260 + t * 14) % (W + 300) - 150
        c.move_to(x, y0)
        c.line_to(x + 80, y0)
        c.line_to(x + 220, y1)
        c.line_to(x + 120, y1)
        c.close_path()
        c.set_source_rgba(1, 1, 1, 0.045)
        c.fill()
    c.set_line_width(4)                           # the surface line
    c.set_source_rgba(1, 1, 1, 0.7)
    c.move_to(0, y0)
    for x in range(0, W + 30, 30):
        c.line_to(x, y0 + 5 * math.sin(x / 70 + t * 2.2))
    c.stroke()


def crust(c, st, offset):
    """Pacific Plate (sea floor + front face) over the glowing mantle, with the hot spot plume at PX."""
    # mantle
    g = cairo.LinearGradient(0, PLATE_B, 0, H)
    g.add_color_stop_rgb(0, 0.36, 0.19, 0.14)
    g.add_color_stop_rgb(1, 0.20, 0.10, 0.08)
    c.set_source(g)
    c.rectangle(0, PLATE_B, W, H - PLATE_B)
    c.fill()
    rng = random.Random(4)
    for j in range(22):                           # solid rock: darker and lighter patches, no glow
        bx = rng.random() * W
        by = PLATE_B + 40 + rng.random() * (H - PLATE_B - 40)
        c.save()
        c.translate(bx, by)
        c.scale(1, 0.55)
        c.arc(0, 0, 40 + rng.random() * 70, 0, 2 * math.pi)
        c.restore()
        c.set_source_rgba(*((0, 0, 0) if j % 2 else (1, 0.85, 0.7)), 0.10)
        c.fill()
    # plume: a glowing column with blobs rising up it
    g = cairo.LinearGradient(PX - 120, 0, PX + 120, 0)
    g.add_color_stop_rgba(0, 1, 0.7, 0.2, 0)
    g.add_color_stop_rgba(0.5, 1, 0.92, 0.45, 0.95)
    g.add_color_stop_rgba(1, 1, 0.7, 0.2, 0)
    c.set_source(g)
    c.move_to(PX - 70, H)
    c.curve_to(PX - 60, H * 0.85, PX - 110, PLATE_B + 60, PX - 190, PLATE_B)
    c.line_to(PX + 190, PLATE_B)
    c.curve_to(PX + 110, PLATE_B + 60, PX + 60, H * 0.85, PX + 70, H)
    c.close_path()
    c.fill()
    glow(c, PX, PLATE_B + 20, 240, (1, 0.85, 0.4), 0.55 + 0.15 * math.sin(st.T * 3))
    for j in range(7):
        ph = (st.T * 0.35 + j / 7) % 1.0
        circle(c, PX + 22 * math.sin(j * 2.1 + st.T), H - ph * (H - PLATE_B - 30), 16 + 10 * (j % 3),
               (1, 0.96, 0.7), 0.8 * (1 - ph * 0.6))
    # plate front face, with joints that move with the plate
    g = cairo.LinearGradient(0, FLOOR_Y, 0, PLATE_B)
    g.add_color_stop_rgb(0, 0.36, 0.32, 0.30)
    g.add_color_stop_rgb(1, 0.20, 0.17, 0.16)
    c.set_source(g)
    c.rectangle(0, FLOOR_Y, W, PLATE_B - FLOOR_Y)
    c.fill()
    c.set_source_rgba(0, 0, 0, 0.25)
    c.set_line_width(3)
    for j in range(1, 4):
        y = FLOOR_Y + j * (PLATE_B - FLOOR_Y) / 4
        c.move_to(0, y)
        for x in range(0, W + 40, 40):
            c.line_to(x, y + 4 * math.sin(x / 50 + j))
        c.stroke()
    sp = 150
    for j in range(-1, W // sp + 3):
        x = j * sp - (offset % sp)
        c.move_to(x, FLOOR_Y + 8)
        c.line_to(x + 12, PLATE_B - 4)
        c.stroke()
    glow(c, PX, PLATE_B, 200, (1, 0.6, 0.2), 0.5)     # the plate's underside glows only over the plume
    # top face of the sea floor (the plate seen slightly from above)
    c.set_source_rgb(0.47, 0.42, 0.37)
    c.rectangle(0, FLOOR_Y - 26, W, 26)
    c.fill()
    c.set_source_rgba(*INK, 0.9)
    c.set_line_width(4)
    c.move_to(0, FLOOR_Y)
    c.line_to(W, FLOOR_Y)
    c.stroke()


def conduit(c, x, k, t):
    """Magma rising from the plume, through the plate, into the volcano at x (k: 0..1 strength)."""
    if k <= 0.02:
        return
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    for w, col, a in ((40, (1, 0.5, 0.1), 0.35), (16, (1, 0.75, 0.2), 0.9), (6, (1, 1, 0.75), 0.9)):
        c.set_source_rgba(*col, a * k)
        c.set_line_width(w)
        c.move_to(PX, PLATE_B + 10)
        c.curve_to(PX, PLATE_B - 40, x, FLOOR_Y + 60, x, FLOOR_Y - 30)
        c.stroke()


def sky_bg(c, st):
    sky(c, SKY_TOP, SKY_BOT, 0, SEA_Y + 10)
    sun(c, W * 0.12, H * 0.065, 60, st.T)
    clouds(c, st.T, H * 0.20, n=4, alpha=0.85, speed=10, seed=7, scale=0.7)


# ------------------------------------------------------------------ 1. hook: islands in a line, like ducklings

HOOK_ISLES = [(0.84, 0.43, 0.42), (0.76, 0.455, 0.55), (0.66, 0.49, 0.74), (0.54, 0.535, 0.96), (0.42, 0.595, 1.2)]


def hook(c, st):
    c.save()
    camera(c, st, push=0.08, cy=H * 0.45)
    hz = H * 0.42
    sky(c, SKY_TOP, SKY_BOT, 0, hz + 4)
    sun(c, W * 0.86, H * 0.25, 60, st.T)
    clouds(c, st.T, H * 0.06, n=4, alpha=0.9, speed=12, seed=3, scale=0.8)
    sea(c, hz, st.T, night=False)
    q0 = 0.5
    for i, (fx, fy, s) in enumerate(HOOK_ISLES):          # pop up one by one, back to front
        k = back_out((st.t - q0 - i * 0.32) / 0.4)
        if st.at(q0 + i * 0.32):
            st.cues.append((st.t, "pop"))
        if k <= 0:
            continue
        x, y = W * fx, H * fy
        c.save()
        c.translate(x, y)
        c.scale(k, k)
        glow(c, 0, 4, 220 * s, (1, 1, 1), 0.18)
        c.set_source_rgba(1, 1, 1, 0.5)                    # surf ring
        c.save()
        c.scale(1, 0.22)
        c.arc(0, 0, 200 * s, 0, 2 * math.pi)
        c.restore()
        c.fill()
        volcano(c, 0, 0, 380 * s, 190 * s, st.T, active=1.0 if i == 4 else 0.0, sea_y=4, palm=i >= 2, seed=i)
        c.restore()
    # a dotted "ruler" line through them: perfectly lined up
    k = ease_out((st.t - q0 - 1.9) / 0.8)
    if k > 0:
        x0, y0 = W * HOOK_ISLES[-1][0], H * HOOK_ISLES[-1][1] - 40
        x1, y1 = W * HOOK_ISLES[0][0], H * HOOK_ISLES[0][1] - 30
        c.set_source_rgba(*YELLOW, 0.95)
        c.set_line_width(8)
        c.set_dash([18, 14])
        c.move_to(x0, y0)
        c.line_to(x0 + (x1 - x0) * k, y0 + (y1 - y0) * k)
        c.stroke()
        c.set_dash([])
    c.restore()
    # sand bar in the front with Gus on it
    c.move_to(-20, H * 0.80)
    c.curve_to(W * 0.2, H * 0.735, W * 0.5, H * 0.75, W * 0.62, H * 0.80)
    c.line_to(W * 0.62, H)
    c.line_to(-20, H)
    c.close_path()
    c.set_source_rgb(*SAND)
    c.fill()
    k = back_out((st.t - 0.15) / 0.45)
    if k > 0:
        arm = "shrug" if st.sent == 1 and st.since(1) < 1.4 else ("point" if st.sent == 1 else "glass")
        gus(c, W * 0.20, H * 0.62 + (1 - k) * 400, 1.0, talk=st.talk, t=st.T, look=0.8,
            arm=arm, prop="spyglass" if arm == "glass" else None, brow=0.6 if st.sent == 0 else -0.3)
    if st.at(0.15):
        st.cues.append((st.t, "whoosh"))
    s = st.since(1)
    if s > 1.25:
        stamp(c, W * 0.50, H * 0.33, "THE SEA FLOOR DID IT", pop_in(st, st.sstart[1] + 1.25, 0.3), size=60)
        if st.at_sent(1, 1.25):
            st.cues.append((st.t, "slap"))


# ------------------------------------------------------------------ 2. plate: the cross-section

def plate(c, st):
    mode = st.sc.get("mode", "grow")
    HMAX = 470
    c.save()
    camera(c, st, push=0.04, cy=H * 0.5)
    sky_bg(c, st)
    vols = []          # (x, w, h, active)
    offset = 0.0
    if mode == "grow":
        s1 = st.since(1)
        h = HMAX * ease((s1 + 0.2) / 2.6) if s1 > -0.2 else 0
        vols.append((PX, 540, h, min(1, h / HMAX) ** 3))
        conduit_k = 0.0 if st.t < 0.6 else min(1, (st.t - 0.6) / 0.6)
        conduit_x = PX
        if st.at_sent(1, 2.0):
            st.cues.append((st.t, "bubble"))
    elif mode == "slide":
        SP = 420
        e = ease((st.t - 0.5) / (st.dur - 1.2))
        offset = e * SP
        xa = PX - offset
        vols.append((xa, 540, HMAX, max(0, 1 - e * 2.2)))
        g = ease((e - 0.4) / 0.6)
        vols.append((PX, 540, HMAX * g, g ** 3))
        conduit_k = 1.0
        conduit_x = xa if e < 0.35 else PX
        if st.at(0.5):
            st.cues.append((st.t, "whoosh"))
        if st.at_sent(1, 1.6):
            st.cues.append((st.t, "bubble"))
    elif mode == "baby":
        vols.append((W * 0.30, 600, HMAX, 1.0))
        g = ease_out(st.t / 1.6)
        vols.append((W * 0.70, 400, 250 * g, 0.0))
        conduit_k, conduit_x = 1.0, W * 0.70
    crust(c, st, offset)
    conduit(c, conduit_x, conduit_k, st.T)
    for (x, w, h, act) in vols:
        volcano(c, x, FLOOR_Y - 10, w, h, st.T, active=act, sea_y=SEA_Y, seed=x)
    underwater(c, st.T, SEA_Y, FLOOR_Y - 10)
    # bubbles over a growing volcano
    if mode in ("grow", "baby"):
        bx = PX if mode == "grow" else W * 0.70
        for j in range(6):
            ph = (st.T * 0.6 + j / 6) % 1.0
            circle(c, bx - 40 + j * 16 + 10 * math.sin(st.T * 3 + j), FLOOR_Y - 150 - ph * (FLOOR_Y - 150 - SEA_Y),
                   6 + 3 * (j % 2), (1, 1, 1), 0.6 * (1 - ph))
    if mode == "baby":
        _construction(c, st, W * 0.70, FLOOR_Y - 10 - 250 * ease_out(st.t / 1.6))
    c.restore()
    # labels
    if mode == "grow":
        label_tag(c, W * 0.28, H * 0.745, "HOT SPOT", pop_in(st, 0.5), size=44, bg=INK)
        arrow(c, W * 0.42, H * 0.745, PX - 110, H * 0.745, ease_out((st.t - 0.7) / 0.4), lw=10, head=28)
        label_tag(c, W * 0.24, FLOOR_Y + 70, "SEA FLOOR", pop_in(st, 1.0), size=38)
        if st.at(0.5):
            st.cues.append((st.t, "pop"))
        if st.since(1) > 0.3:
            label_tag(c, W * 0.22, H * 0.43, "MAGMA", pop_in(st, st.sstart[1] + 0.3), size=40, bg=(0.75, 0.25, 0.08))
    elif mode == "slide":
        k = pop_in(st, 0.4)
        label_tag(c, W * 0.42, FLOOR_Y + 62, "SEA FLOOR MOVES NORTHWEST", k, size=38)
        arrow(c, W * 0.42 + 230, PLATE_B - 50, W * 0.42 - 230, PLATE_B - 50, ease_out((st.t - 0.6) / 0.6), lw=12, head=32)
        label_tag(c, W * 0.30, H * 0.745, "A FEW INCHES A YEAR", pop_in(st, 1.6), size=38, bg=(0.75, 0.25, 0.08))
        if st.since(1) > 0:
            label_tag(c, PX, H * 0.43 - 0 * st.t, "NEW!", pop_in(st, st.sstart[1] + 1.4), size=46, bg=(0.85, 0.15, 0.15))
            if st.at_sent(1, 1.4):
                st.cues.append((st.t, "pop"))
    elif mode == "baby":
        label_tag(c, W * 0.30, H * 0.185 + 300, "BIG ISLAND", pop_in(st, 0.3), size=40)
        s = st.since(1)
        if s > 0:
            _eta(c, st, s)
    # Gus in his boat
    if True:
        gx = W * 0.86 if mode != "baby" else W * 0.78
        boat(c, gx, SEA_Y + 6, st.T, 0.62)
        surprised = (mode == "slide" and st.since(1) > 1.2) or (mode == "grow" and st.since(1) > 1.8)
        gus(c, gx, SEA_Y - 168 + 4 * math.sin(st.T * 1.8), 0.5, talk=0, t=st.T, look=-0.9,
            brow=0.9 if surprised else 0.2, mood="smile" if not surprised else "neutral",
            arm="glass" if mode == "baby" else ("up" if surprised else "down"),
            prop="spyglass" if mode == "baby" else None, wave=st.t)


def _construction(c, st, x, top):
    """Hard hat and a little 'under construction' sign on the young underwater volcano."""
    k = pop_in(st, 1.0)
    if k <= 0:
        return
    c.save()
    c.translate(x, top + 6)
    c.scale(k, k)
    c.set_source_rgb(*YELLOW)                  # hard hat
    c.arc(0, 0, 46, math.pi, 0)
    c.close_path()
    c.fill_preserve()
    c.set_source_rgb(*INK)
    c.set_line_width(5)
    c.stroke()
    rrect(c, -62, -6, 124, 14, 6)
    c.set_source_rgb(*YELLOW)
    c.fill_preserve()
    c.set_source_rgb(*INK)
    c.stroke()
    # sign on a post
    c.set_source_rgb(*INK)
    c.set_line_width(8)
    c.move_to(-150, 150)
    c.line_to(-150, 60)
    c.stroke()
    c.save()
    c.translate(-150, 10)
    c.rotate(-0.06)
    c.rectangle(-95, -52, 190, 100)
    c.set_source_rgb(1, 0.6, 0.1)
    c.fill_preserve()
    c.set_source_rgb(*INK)
    c.set_line_width(5)
    c.stroke()
    text(c, "UNDER", 0, -10, 34, fill=INK, stroke=None, sw=0)
    text(c, "CONSTRUCTION", 0, 30, 22, fill=INK, stroke=None, sw=0, weight="ExtraBold")
    c.restore()
    c.restore()
    if st.at(1.0):
        st.cues.append((st.t, "pop"))


def _eta(c, st, s):
    k = pop_in(st, st.sstart[1], 0.35)
    if k <= 0:
        return
    cx, cy = W * 0.42, H * 0.735
    c.save()
    c.translate(cx, cy)
    c.scale(k, k)
    c.set_source_rgba(*INK, 0.88)
    rrect(c, -330, -90, 660, 180, 30)
    c.fill()
    text(c, "SURFACING IN:", 0, -38, 40, fill=YELLOW, stroke=None, sw=0, weight="ExtraBold")
    rrect(c, -280, -10, 560, 40, 20)
    c.set_source_rgb(0.3, 0.3, 0.34)
    c.fill()
    p = 0.02 + 0.01 * math.sin(st.T * 2)
    rrect(c, -280, -10, max(40, 560 * p), 40, 20)
    c.set_source_rgb(0.95, 0.35, 0.15)
    c.fill()
    text(c, "THOUSANDS OF YEARS", 0, 72, 40, fill=(1, 1, 1), stroke=None, sw=0)
    c.restore()


# ------------------------------------------------------------------ 3. candle under a sliding sheet of paper

def candle(c, st):
    c.save()
    camera(c, st, push=0.05, cy=H * 0.5)
    sky(c, (0.98, 0.90, 0.76), (0.92, 0.78, 0.60))            # warm wall
    for j in range(7):                                          # wallpaper stripes
        c.set_source_rgba(1, 1, 1, 0.12)
        c.rectangle(j * 170, 0, 70, H * 0.62)
        c.fill()
    ty = H * 0.62                                               # table top
    c.set_source_rgb(0.55, 0.34, 0.18)
    c.rectangle(0, ty, W, H - ty)
    c.fill()
    c.set_source_rgb(0.66, 0.43, 0.24)
    c.rectangle(0, ty, W, 26)
    c.fill()
    py0, py1 = H * 0.40, H * 0.455          # paper: back edge, front edge (seen slightly from above)
    cx = W * 0.52
    ctop = ty - 200                         # top of the candle's wax
    # candle: saucer, wax body with a drip, wick
    c.save()
    c.translate(cx, ty + 4)
    c.scale(1, 0.25)
    c.arc(0, 0, 90, 0, 2 * math.pi)
    c.restore()
    c.set_source_rgb(0.85, 0.82, 0.76)
    c.fill_preserve()
    c.set_source_rgb(*INK)
    c.set_line_width(5)
    c.stroke()
    g = cairo.LinearGradient(cx - 40, 0, cx + 40, 0)
    g.add_color_stop_rgb(0, 0.98, 0.42, 0.36)
    g.add_color_stop_rgb(1, 0.70, 0.18, 0.18)
    c.set_source(g)
    rrect(c, cx - 40, ctop, 80, ty - ctop, 12)
    c.fill_preserve()
    c.set_source_rgb(*INK)
    c.set_line_width(5)
    c.stroke()
    c.set_source_rgb(1, 0.6, 0.55)
    rrect(c, cx - 26, ctop + 6, 14, 70, 7)
    c.fill()
    c.set_source_rgb(*INK)
    c.set_line_width(4)
    c.move_to(cx, ctop)
    c.line_to(cx, ctop - 16)
    c.stroke()
    # flickering flame, tip just under the paper
    fl = 1 + 0.10 * math.sin(st.T * 13) + 0.06 * math.sin(st.T * 7.3)
    sway = 0.10 * math.sin(st.T * 5.1)
    glow(c, cx, ctop - 50, 170, (1, 0.8, 0.4), 0.6 + 0.08 * math.sin(st.T * 11))
    c.save()
    c.translate(cx, ctop - 14)
    c.rotate(sway)
    c.scale(1, fl)
    c.move_to(0, 0)
    c.curve_to(-30, -12, -20, -62, 0, -96)
    c.curve_to(20, -62, 30, -12, 0, 0)
    c.set_source_rgb(1, 0.58, 0.10)
    c.fill()
    c.move_to(0, -4)
    c.curve_to(-14, -12, -10, -42, 0, -62)
    c.curve_to(10, -42, 14, -12, 0, -4)
    c.set_source_rgb(1, 0.96, 0.62)
    c.fill()
    c.restore()
    # the sliding sheet of paper
    v = 150.0                               # px per second, sliding left
    c.set_source_rgba(0, 0, 0, 0.10)
    c.rectangle(-20, py1 + 14, W + 40, 18)
    c.fill()
    c.move_to(-40, py1)
    c.line_to(W + 40, py1)
    c.line_to(W + 10, py0)
    c.line_to(-10, py0)
    c.close_path()
    c.set_source_rgb(0.99, 0.98, 0.95)
    c.fill_preserve()
    c.set_source_rgb(*INK)
    c.set_line_width(4)
    c.stroke()
    c.set_source_rgb(0.85, 0.84, 0.80)
    c.rectangle(-40, py1, W + 80, 10)
    c.fill()
    glow(c, cx, py1 + 8, 90, (1, 0.7, 0.3), 0.45)
    # scorch dots: one burned every 0.55 s right over the flame, carried left by the paper
    my = (py0 + py1) / 2
    period = 0.55
    n = int(max(0, st.t - 0.3) / period) + 1
    for i in range(n):
        born = 0.3 + i * period
        age = st.t - born
        x = cx - v * age
        if x < -60:
            continue
        r = 40 * min(1, age / 0.25 + 0.3)
        fresh = max(0, 1 - age / 1.2)
        c.save()
        c.translate(x, my)
        c.scale(1, 0.42)
        c.arc(0, 0, r, 0, 2 * math.pi)
        c.restore()
        c.set_source_rgba(0.30 + 0.6 * fresh, 0.16 + 0.25 * fresh, 0.06, 0.85)
        c.fill()
        if fresh > 0:
            glow(c, x, my, 50, (1, 0.6, 0.2), 0.6 * fresh)
        if st.at(born):
            st.cues.append((st.t, "paint"))
    c.restore()
    # Gus behind the paper on the left, pulling it
    worried = st.sent == 1
    gus(c, W * 0.16, H * 0.30, 0.95, talk=st.talk, t=st.T, look=0.8, brow=-0.8 if worried else 0.5,
        arm="point", mood="neutral")
    label_tag(c, W * 0.66, H * 0.36, "PAPER = SEA FLOOR", pop_in(st, 0.6), size=36)
    k = pop_in(st, 1.1)
    from draw import text_size
    pw = text_size(c, "CANDLE = HOT SPOT", 32, "ExtraBold").x_advance + 32 * 1.1
    lx = min(1030 - pw / 2, cx + 140 + pw / 2)          # pill clear of the candle and the right edge
    label_tag(c, lx, H * 0.53, "CANDLE = HOT SPOT", k, size=32, bg=(0.75, 0.25, 0.08))
    arrow(c, lx - pw / 2 - 12, H * 0.53, cx + 58, H * 0.53, ease_out((st.t - 1.3) / 0.3), lw=8, head=24)
    for w in (0.6, 1.1):
        if st.at(w):
            st.cues.append((st.t, "pop"))
    if st.since(1) > 0.2:
        stamp(c, W * 0.60, H * 0.245, "DON'T TRY THIS AT HOME", pop_in(st, st.sstart[1] + 0.2, 0.3), size=46)
        if st.at_sent(1, 0.2):
            st.cues.append((st.t, "slap"))


# ------------------------------------------------------------------ 4. ages: the real chain, oldest to youngest

ISLES = ["Kauai", "Niihau", "Oahu", "Molokai", "Maui", "Lanai", "Big Island"]   # ring order in geo.json
AGE_RANK = {"Niihau": 0, "Kauai": 0, "Oahu": 1, "Molokai": 2, "Lanai": 3, "Maui": 3, "Big Island": 4}
OLD_COL, YOUNG_COL = (0.55, 0.50, 0.38), (0.98, 0.42, 0.14)


def ages(c, st):
    c.save()
    camera(c, st, push=0.05, cy=H * 0.42)
    v = geo.View(20.55, -157.2, 6.4, cy=H * 0.42)
    geo.draw_map(c, v, states=False, t=st.T)
    rings = geo.data()["us_states"]["Hawaii"]
    for i, (ring, _bb) in enumerate(rings):
        name = ISLES[i] if i < len(ISLES) else "?"
        rank = AGE_RANK.get(name, 2)
        k = ease_out((st.t - 0.3 - rank * 0.28) / 0.4)
        col = lerp(OLD_COL, YOUNG_COL, rank / 4)
        if k > 0:
            geo._ring_path(c, v, ring)
            c.set_source_rgba(*col, k)
            c.fill_preserve()
            c.set_source_rgba(1, 1, 1, 0.9 * k)
            c.set_line_width(3)
            c.stroke()
        if st.at(0.3 + rank * 0.28) and name not in ("Niihau", "Lanai"):
            st.cues.append((st.t, "pop"))
    bx, by = v.xy(19.55, -155.5)
    if st.sent == 2:
        glow(c, bx + 20, by - 10, 150, (1, 0.5, 0.15), 0.5 + 0.2 * math.sin(st.T * 5))
        for k in range(5):
            ph = (st.T * 0.5 + k / 5) % 1
            circle(c, bx - 10 + 30 * ph, by - 30 - ph * 180, 16 + 34 * ph, (0.9, 0.9, 0.92), 0.6 * (1 - ph))
    c.restore()
    # arrow under the chain: older this way
    ax0, ay0 = v.xy(19.3, -156.6)
    ax1, ay1 = v.xy(21.6, -159.9)
    arrow(c, ax0, ay0 + 80, ax1, ay1 + 80, ease_out((st.t - 0.6) / 1.0), lw=12, head=34)
    label_tag(c, (ax0 + ax1) / 2 - 70, (ay0 + ay1) / 2 + 205, "OLDER THIS WAY", pop_in(st, 1.4), size=36)
    if st.at(1.4):
        st.cues.append((st.t, "whoosh"))
    kx, ky = v.xy(22.05, -159.55)
    if st.since(1) > 0:
        kk = pop_in(st, st.sstart[1] + 0.2)
        label_tag(c, kx + 150, ky - 150, "KAUAI", kk, size=46)
        label_tag(c, kx + 150, ky - 82, "ABOUT 5 MILLION YEARS", kk, size=30, bg=(0.25, 0.22, 0.18), fg=YELLOW)
        if st.at_sent(1, 0.2):
            st.cues.append((st.t, "bell0"))
    if st.since(2) > 0:
        kk = pop_in(st, st.sstart[2] + 0.2)
        label_tag(c, bx - 60, by + 200, "BIG ISLAND", kk, size=46, bg=(0.85, 0.15, 0.15))
        label_tag(c, bx - 60, by + 268, "THE BABY", kk, size=34, bg=INK, fg=YELLOW)
        if st.at_sent(2, 0.2):
            st.cues.append((st.t, "bell2"))
    gus(c, W * 0.20, H * 0.70, 0.85, talk=st.talk, t=st.T, look=0.6, arm="point",
        brow=0.6 if st.sent == 2 else 0.2, mood="smile")


# ------------------------------------------------------------------ 5. chain (payoff)
# The Hawaiian-Emperor chain, young end first: main islands, the northwest atolls to Kure, the bend, then the
# Emperor seamounts north toward Kamchatka. Longitudes past -180 keep going negative so the line stays continuous.
CHAIN = [(19.4, -155.3), (20.8, -156.4), (21.4, -158.0), (22.0, -159.5), (23.1, -161.9), (23.6, -164.7),
         (23.8, -166.3), (25.0, -168.0), (25.8, -171.7), (26.0, -174.0), (27.8, -175.8), (28.2, -177.4),
         (28.4, -178.3), (30.0, -181.5), (32.0, -187.0), (34.5, -188.5), (38.0, -189.5), (42.0, -191.0),
         (46.0, -192.5), (50.0, -195.0), (51.5, -196.0)]
CHAIN_N = 46
CHAIN_START, CHAIN_END = (20.55, -157.2, 6.4), (36.0, -173.5, 50.0)


def _chain_points():
    seg = [math.hypot(CHAIN[i + 1][0] - CHAIN[i][0], CHAIN[i + 1][1] - CHAIN[i][1]) for i in range(len(CHAIN) - 1)]
    total = sum(seg)
    pts = []
    for j in range(CHAIN_N):
        d = total * j / (CHAIN_N - 1)
        i = 0
        while i < len(seg) - 1 and d > seg[i]:
            d -= seg[i]
            i += 1
        u = min(1, d / seg[i])
        pts.append((CHAIN[i][0] + (CHAIN[i + 1][0] - CHAIN[i][0]) * u, CHAIN[i][1] + (CHAIN[i + 1][1] - CHAIN[i][1]) * u))
    return pts


def chain(c, st):
    cy = H * 0.42
    z = min(1, max(0, (st.t - 0.3) / 2.2))
    v = geo.View(*geo.lerp_view(CHAIN_START, CHAIN_END, z), cy=cy)
    geo.draw_map(c, v, states=False, t=st.T)
    rings = geo.data()["us_states"]["Hawaii"]
    for i, (ring, _bb) in enumerate(rings):
        geo._ring_path(c, v, ring)
        rank = AGE_RANK.get(ISLES[i] if i < len(ISLES) else "?", 2)
        c.set_source_rgba(*lerp(OLD_COL, YOUNG_COL, 0.5 + rank / 8), 1)
        c.fill_preserve()
        c.set_source_rgba(1, 1, 1, 0.9)
        c.set_line_width(3)
        c.stroke()
    bx, by = v.xy(19.55, -155.5)
    glow(c, bx, by, 90 + 20 * math.sin(st.T * 4), (1, 0.5, 0.15), 0.55)
    # the underwater volcanoes pop in one by one along the chain, colour fading from young to old
    pts = _chain_points()
    for j, (lat, lon) in enumerate(pts):
        if j < 4:
            continue                           # the main islands are already drawn as land
        born = 0.9 + 2.6 * j / CHAIN_N
        k = back_out((st.t - born) / 0.3)
        if k <= 0:
            continue
        x, y = v.xy(lat, lon)
        col = lerp(YOUNG_COL, OLD_COL, j / CHAIN_N)
        circle(c, x, y, 13 * k, col, 0.95, stroke=(1, 1, 1), lw=3)
        if j % 6 == 0 and st.at(born):
            st.cues.append((st.t, "pop"))
    if st.at(0.3):
        st.cues.append((st.t, "whoosh"))
    # the bend
    kx, ky = v.xy(32.0, -187.0)
    kb = pop_in(st, 3.0)
    if kb > 0:
        label_tag(c, kx + 150, ky + 10, "THE BEND", kb, size=32, bg=(0.25, 0.22, 0.18), fg=YELLOW)
    # the payoff numbers
    t1 = st.sstart[1] + 0.2 if len(st.sstart) > 1 else 3.6
    stat_card(c, W * 0.25, H * 0.72, "125+", "VOLCANOES", pop_in(st, t1), w=380, big_size=96)
    stat_card(c, W * 0.63, H * 0.72, "3,700+", "MILES LONG", pop_in(st, t1 + 0.5), w=380, big_size=96)
    if st.at(t1):
        st.cues.append((st.t, "bell1"))
    if st.at(t1 + 0.5):
        st.cues.append((st.t, "bell2"))
    kg = ease_out((st.t - 1.0) / 0.5)                   # Gus slides in once the islands have moved away
    if kg > 0:
        gus(c, W * 0.78 + (1 - kg) * 500, H * 0.37, 0.75, talk=st.talk, t=st.T, look=-0.7, arm="glass",
            prop="spyglass", brow=0.7, mood="smile")


def locator(c, st):
    """The standard locator map, with the pin's name drawn below the pin so it never covers the other islands."""
    orig = geo.pin
    m = st.sc["map"]
    zoom0 = m.get("pin_at", 0.7) + 0.9
    where = {}

    def pin_below(c_, x, y, k, label=None, sub=None, t=0.0, label_side=None):
        orig(c_, x, y, k, None, None, t=t)
        where["xy"] = (x, y)
        a = ease_out((k - 0.55) / 0.35)
        if a > 0 and label:
            lx = max(260, min(W * 0.84 - 230, x - 120))
            c_.save()
            c_.translate(lx, y + 120)
            sc_ = 0.85 + 0.15 * back_out(a)
            c_.scale(sc_, sc_)
            c_.set_source_rgba(*INK, 0.86 * a)
            rrect(c_, -230, -62, 460, 112, 22)
            c_.fill()
            text(c_, label, 0, -6, 54, fill=(1, 1, 1), stroke=None, sw=0, alpha=a)
            text(c_, sub or "", 0, 36, 32, fill=YELLOW, stroke=None, sw=0, weight="ExtraBold", alpha=a)
            c_.restore()

    geo.pin = pin_below
    try:
        geo.locator(c, st)
    finally:
        geo.pin = orig
    # "PACIFIC OCEAN" sits well below the pin's name box and fades out as the zoom starts
    a = ease_out((st.t - 0.3) / 0.4) * (1 - ease(min(1, max(0, (st.t - zoom0) / 0.4))))
    if a > 0 and "xy" in where:
        x, y = where["xy"]
        lx = max(260, min(W * 0.84 - 230, x - 120))
        text(c, "PACIFIC OCEAN", lx, y + 256, 38, fill=(0.85, 0.92, 1.0), stroke=INK, sw=6, weight="ExtraBold",
             alpha=a * 0.9)


PAINTERS = {"s007_hook": hook, "s007_locator": locator, "s007_plate": plate, "s007_candle": candle, "s007_ages": ages, "s007_chain": chain}

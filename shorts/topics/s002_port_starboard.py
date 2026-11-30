"""s002: why sailors say port and starboard (NOAA National Ocean Service; Navigation Rules, Rule 21).

Most scenes look straight down on the ship, bow up, so screen-left is always port and screen-right starboard.
"""

from kit import *

RED = (0.90, 0.18, 0.16)
GREEN = (0.16, 0.70, 0.30)
WOOD = (0.72, 0.50, 0.28)
WOOD_D = (0.45, 0.28, 0.14)
WATER = ((0.20, 0.52, 0.74), (0.12, 0.38, 0.62))
NIGHT_WATER = ((0.04, 0.08, 0.20), (0.02, 0.04, 0.12))
CX, CY = W / 2, H * 0.54            # where the ship sits in the top-down shots


# ------------------------------------------------------------------ helpers

def water_top(c, st, night=False, speed=70):
    top, bot = NIGHT_WATER if night else WATER
    sky(c, top, bot)
    rng = random.Random(5)
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    for i in range(46):
        x0 = rng.random() * W
        y0 = rng.random() * (H + 200)
        y = (y0 + st.T * speed * (0.7 + 0.6 * rng.random())) % (H + 200) - 100
        x = x0 + 14 * math.sin(st.T * 1.3 + i)
        c.set_source_rgba(1, 1, 1, 0.10 if night else 0.28)
        c.set_line_width(5)
        c.arc(x, y, 26 + 10 * (i % 3), math.pi * 1.15, math.pi * 1.85)
        c.stroke()


def wake(c, x, y, w, t, alpha=0.6):
    """Foam trail behind the stern (ship moving up the screen)."""
    for j in range(7):
        k = ((t * 0.9 + j / 7) % 1)
        yy = y + k * 520
        a = alpha * (1 - k)
        c.set_source_rgba(1, 1, 1, a)
        c.set_line_width(8 - 5 * k)
        for side in (-1, 1):
            c.move_to(x + side * w * 0.45, y)
            c.line_to(x + side * (w * 0.45 + k * 260), yy)
        c.stroke()


def hull_path(c, x, y, w, h):
    top, bot = y - h / 2, y + h / 2
    c.move_to(x, top)
    c.curve_to(x + w * 0.42, top + h * 0.10, x + w / 2, top + h * 0.30, x + w / 2, top + h * 0.45)
    c.line_to(x + w / 2, bot - w * 0.22)
    c.curve_to(x + w / 2, bot, x + w * 0.30, bot, x, bot)
    c.curve_to(x - w * 0.30, bot, x - w / 2, bot, x - w / 2, bot - w * 0.22)
    c.line_to(x - w / 2, top + h * 0.45)
    c.curve_to(x - w / 2, top + h * 0.30, x - w * 0.42, top + h * 0.10, x, top)
    c.close_path()


def ship_top(c, x, y, w=330, h=900, old=False, lights=(0.0, 0.0), night=False):
    """A ship seen from straight above, bow pointing up. lights = (red port, green starboard) 0..1."""
    c.save()
    c.set_source_rgba(0, 0, 0, 0.22)                 # shadow on the water
    hull_path(c, x + 18, y + 22, w, h)
    c.fill()
    hull_path(c, x, y, w, h)
    c.set_source_rgb(*(shade(WOOD_D, 0.55) if night else WOOD_D))
    c.fill()
    hull_path(c, x, y, w - 34, h - 34)
    c.set_source_rgb(*(shade(WOOD, 0.5) if night else WOOD))
    c.fill_preserve()
    c.save()
    c.clip()
    c.set_source_rgba(0, 0, 0, 0.16)
    c.set_line_width(3)
    for i in range(-3, 4):                           # deck planks
        c.move_to(x + i * w / 8, y - h / 2)
        c.line_to(x + i * w / 8, y + h / 2)
    c.stroke()
    if old:                                          # rowing benches
        for j in range(3):
            yy = y - h * 0.18 + j * h * 0.2
            c.set_source_rgb(*shade(WOOD_D, 0.9 if not night else 0.5))
            c.rectangle(x - w / 2, yy - 14, w, 28)
            c.fill()
    c.restore()
    hull_path(c, x, y, w, h)
    c.set_source_rgb(*INK)
    c.set_line_width(7)
    c.stroke()
    if not old:                                      # cabin and mast
        c.set_source_rgb(*((0.35, 0.35, 0.42) if night else (0.93, 0.92, 0.88)))
        rrect(c, x - w * 0.30, y + h * 0.16, w * 0.6, h * 0.20, 20)
        c.fill_preserve()
        c.set_source_rgb(*INK)
        c.set_line_width(6)
        c.stroke()
        circle(c, x, y - h * 0.16, 22, WOOD_D, stroke=INK, lw=5)
    for side, col, k in ((-1, RED, lights[0]), (1, GREEN, lights[1])):
        if k > 0:
            lx, ly = x + side * (w / 2 - 6), y - h * 0.06
            glow(c, lx, ly, 260 * k, col, 0.75 * k)
            circle(c, lx, ly, 20 * min(1, k * 1.3), shade(col, 1.3), stroke=INK, lw=4)
    c.restore()


def sailor_top(c, x, y, ang, s=1.0, arm=None, facing=False):
    """Gus seen from above: shoulders and his captain's hat; ang is the way he faces (0 = up the screen).
    arm = (side, length): one arm reaching out sideways (side -1 left, 1 right of the way he faces)."""
    c.save()
    c.translate(x, y)
    c.rotate(ang)
    c.scale(s, s)
    if arm:
        side, ln = arm
        c.set_source_rgb(*INK)
        c.set_line_width(16)
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        c.move_to(side * 60, 8)
        c.line_to(side * (60 + ln), 0)
        c.stroke()
        circle(c, side * (60 + ln), 0, 17, PAPER, stroke=INK, lw=5)
    c.save()
    c.scale(1, 0.55)
    circle(c, 0, 22, 82, NAVY, stroke=INK, lw=7)
    c.restore()
    c.set_source_rgb(*INK)                           # hat brim (peak) shows which way he faces
    c.move_to(-46, -40)
    c.curve_to(-40, -96, 40, -96, 46, -40)
    c.close_path()
    c.fill()
    circle(c, 0, -6, 56, NAVY, stroke=INK, lw=6)
    circle(c, 0, -6, 15, GOLD)
    if facing:                                       # a big white arrow out in front: the way he faces
        poly(c, [(-26, -112), (26, -112), (26, -150), (52, -150), (0, -205), (-52, -150), (-26, -150)],
             (1, 1, 1), stroke=INK, lw=6)
    c.restore()


def tag(c, x, y, s, col, k=1.0, size=46):
    if k > 0:
        c.save()
        c.translate(x, y)
        c.scale(k, k)
        pill(c, 0, 0, s, size=size, bg=col, fg=(1, 1, 1))
        c.restore()


def oar(c, x0, y0, ang, length, blade=1.0):
    """A steering oar from the hand (x0, y0) pointing at angle ang (radians, 0 = right)."""
    c.save()
    c.translate(x0, y0)
    c.rotate(ang)
    c.set_source_rgb(*INK)
    rrect(c, -8, -14, length + 16, 28, 12)
    c.fill()
    c.set_source_rgb(0.86, 0.66, 0.38)
    rrect(c, -2, -8, length, 16, 8)
    c.fill()
    bw, bh = 170 * blade, 70 * blade
    c.set_source_rgb(*INK)
    rrect(c, length - 10, -bh / 2 - 6, bw + 12, bh + 12, 26 * blade)
    c.fill()
    c.set_source_rgb(0.86, 0.66, 0.38)
    rrect(c, length - 4, -bh / 2, bw, bh, 22 * blade)
    c.fill()
    c.restore()


def dock_top(c, x, y, w, h):
    c.set_source_rgba(0, 0, 0, 0.25)
    c.rectangle(x + 14, y + 16, w, h)
    c.fill()
    c.set_source_rgb(0.62, 0.44, 0.26)
    c.rectangle(x, y, w, h)
    c.fill()
    c.set_source_rgba(0, 0, 0, 0.22)
    c.set_line_width(4)
    for i in range(int(h / 50) + 1):
        c.move_to(x, y + i * 50)
        c.line_to(x + w, y + i * 50)
    c.stroke()
    c.set_source_rgb(*INK)
    c.set_line_width(6)
    c.rectangle(x, y, w, h)
    c.stroke()
    for yy in (y + 30, y + h - 30):
        for xx in (x + 26, x + w - 26):
            circle(c, xx, yy, 18, (0.40, 0.26, 0.14), stroke=INK, lw=4)


def crate(c, x, y, s=60):
    c.set_source_rgb(0.80, 0.58, 0.30)
    rrect(c, x - s / 2, y - s / 2, s, s, 6)
    c.fill_preserve()
    c.set_source_rgb(*INK)
    c.set_line_width(5)
    c.stroke()
    c.move_to(x - s / 2, y - s / 2)
    c.line_to(x + s / 2, y + s / 2)
    c.stroke()


def spin_gus(c, x, y, s, st, rate=9.0, phase=0.0):
    """A dizzy mini Gus spinning on the spot (squash the width by cos to fake a turn)."""
    cs = math.cos(st.T * rate + phase)
    c.save()
    c.translate(x, y)
    c.scale(max(0.08, abs(cs)), 1)
    gus(c, 0, 0, s, t=st.T + phase, mood="flat", arm="up", wave=st.t, brow=-0.8)
    c.restore()


# ------------------------------------------------------------------ 1. hook

def s002_hook(c, st):
    c.save()
    camera(c, st, push=0.08, cy=H * 0.45)
    sky(c, DAY_TOP, DAY_BOT, 0, H * 0.47)
    clouds(c, st.T, H * 0.20, n=4, alpha=0.85, seed=3, scale=0.8)
    sea(c, H * 0.47, st.T, night=False)
    c.restore()
    ship_deck(c, st, night=False)
    gx, gy = W * 0.5, H * 0.55
    k = back_out((st.t - 0.15) / 0.45)
    if k > 0:
        gus(c, gx, gy + (1 - k) * 420, 1.1, talk=st.talk, t=st.T, arm="shrug", brow=0.8, mood="smile")
    cue(st, 0.15, "whoosh")
    # Gus faces the camera here, so nothing in this shot points left or right: the words stack in the middle
    tag(c, W / 2, H * 0.245, "PORT", RED, pop_in(st, st.sstart[0] + 1.0), size=56)
    tag(c, W / 2, H * 0.305, "STARBOARD", GREEN, pop_in(st, st.sstart[0] + 1.6), size=56)
    cue(st, st.sstart[0] + 1.0, "pop")
    cue(st, st.sstart[0] + 1.6, "pop")
    q = pop_in(st, st.sstart[0] + 2.7)                # "...left and right?" the plain words, with a question mark
    if q > 0 and st.since(1) < 0.15:
        tag(c, W / 2, H * 0.37, "not just left and right?", INK, q, size=42)
    cue(st, st.sstart[0] + 2.7, "pop")
    s1 = st.since(1)                                 # "Blame a giant oar." it swings in over Gus's head
    if s1 > 0:
        kk = back_out(s1 / 0.5)
        c.save()
        c.translate(W * 1.05, H * 0.435)
        c.rotate(-0.30 * (1 - min(1, kk)))
        c.scale(kk, kk)
        oar(c, 0, 0, math.pi * 1.005, 400, blade=1.4)
        c.restore()
    cue(st, st.sstart[1] + 0.25, "slap")


# ------------------------------------------------------------------ 3. turn around: left moves, port doesn't

def s002_turn(c, st):
    s1, s2, s3 = st.since(1), st.since(2), st.since(3)
    c.save()
    camera(c, st, push=0.06, cy=CY)
    water_top(c, st)
    wake(c, CX, CY + 450, 330, st.T)
    ship_top(c, CX, CY)
    ang = 0.0                                        # Gus faces the bow, turns round, spins, faces the bow again
    if s1 > 0:
        ang = math.pi * ease(s1 / 0.8)
    if s2 > 0:
        ang = math.pi + 2 * math.pi * ease(s2 / 1.6)
    if s3 > 0:
        ang = 3 * math.pi + math.pi * ease(s3 / 0.6)
    gy = CY + 60
    sailor_top(c, CX, gy, ang, 1.0, facing=True)
    if s2 < 0 or s3 > 0:                             # his own LEFT, which travels with him
        lx = CX + math.cos(ang + math.pi) * 130
        ly = gy + math.sin(ang + math.pi) * 130
        tag(c, lx, ly, "LEFT", INK, pop_in(st, 0.3), size=40)
    c.restore()
    tag(c, W * 0.16, CY - 150, "PORT", RED, pop_in(st, st.sstart[2] + 0.4), size=48)
    tag(c, W * 0.80, CY - 150, "STARBOARD", GREEN, pop_in(st, st.sstart[2] + 0.8), size=48)
    cue(st, st.sstart[1], "whoosh")
    cue(st, st.sstart[2] + 0.4, "pop")
    cue(st, st.sstart[2] + 0.8, "pop")
    if s1 > 0.5 and s2 < 0:                          # say which way he faces, so the LEFT tag's move makes sense
        tag(c, CX, gy + 230, "FACING BACK", INK, pop_in(st, st.sstart[1] + 0.5), size=40)
    if s3 > 0.4:
        tag(c, CX, gy + 230, "FACING FRONT", INK, pop_in(st, st.sstart[3] + 0.4), size=40)
    cue(st, st.sstart[1] + 0.5, "pop")
    if s3 > 0.3:                                     # it all depends on facing the front
        tag(c, CX, H * 0.255, "FRONT (THE BOW)", YELLOW, pop_in(st, st.sstart[3] + 0.3), size=38)
    cue(st, st.sstart[3] + 0.3, "bell1")


# ------------------------------------------------------------------ 4. the steering oar on the right

def s002_oar(c, st):
    c.save()
    camera(c, st, push=0.06, cy=CY)
    water_top(c, st, speed=45)
    bx, by, bw, bh = W * 0.44, H * 0.47, 300, 720
    wake(c, bx, by + bh / 2 - 10, bw, st.T * 0.7, alpha=0.45)
    ship_top(c, bx, by, bw, bh, old=True)
    sway = 0.10 * math.sin(st.T * 1.6)
    hx, hy = bx + 70, by + bh * 0.36                  # sailor at the stern, oar over the right side
    oar(c, hx, hy, 0.18 + sway, 220)
    sailor_top(c, bx + 10, hy, 0.0, 0.9, arm=(1, 40))
    c.restore()
    tag(c, W * 0.76, H * 0.30, "RIGHT-HANDED", INK, pop_in(st, st.sstart[1] + 0.2), size=40)
    cue(st, st.sstart[1] + 0.2, "pop")
    tag(c, W * 0.76, H * 0.30 + 95, "STEERING SIDE", GREEN, pop_in(st, st.sstart[2]), size=44)
    cue(st, st.sstart[2], "pop")
    s3 = st.since(3)
    if s3 > 0:                                       # Old English: stéor + bord -> starboard
        y = H * 0.30
        tag(c, W * 0.24, y, "stéor = steer", INK, pop_in(st, st.sstart[3] + 0.2), size=40)
        tag(c, W * 0.24, y + 95, "bord = side", INK, pop_in(st, st.sstart[3] + 0.6), size=40)
        k3 = back_out((s3 - 1.4) / 0.4)
        if k3 > 0:
            c.save()
            c.translate(W / 2, H * 0.50)
            c.rotate(-0.05)
            c.scale(k3, k3)
            text(c, "STARBOARD", 0, 0, 130, fill=GREEN, sw=18)
            c.restore()
    cue(st, st.sstart[3] + 0.2, "pop")
    cue(st, st.sstart[3] + 0.6, "pop")
    cue(st, st.sstart[3] + 1.4, "slap")
    gus(c, W * 0.14, H * 0.66, 0.72, talk=st.talk, t=st.T, look=0.8, arm="point", brow=0.5)


# ------------------------------------------------------------------ 5. bigger oar: tie up on the other side

def s002_dock(c, st):
    s1, s2, s3 = st.since(1), st.since(2), st.since(3)
    c.save()
    camera(c, st, push=0.05, cy=H * 0.45)
    water_top(c, st, speed=20)
    grow = ease(st.since(0) / 1.6)
    bw, bh = 260 + 80 * grow, 640 + 200 * grow
    olen = 200 + 140 * grow
    bx0 = W * 0.31
    bx = bx0
    jolt = 0.0
    if s1 > 0.7 and s2 < 0:                          # a dock slides in on the right: the oar hits it
        jolt = 14 * math.sin(s1 * 40) * max(0, 1 - (s1 - 0.7) / 0.5)
    if s2 > 0:                                       # tie up on the left instead
        bx = bx0 - 40 * ease(s2 / 1.0)
    by = H * 0.45
    dr = 0.0
    if s1 > 0:
        dr = ease_out(s1 / 0.6) * (1 - ease(s2 / 0.5) if s2 > 0 else 1)
    dock_top(c, W - 300 * dr, by - 340, 200, 420)
    dl = ease_out(s2 / 0.7) if s2 > 0 else 0
    dock_top(c, -240 + 240 * dl, by - 300, 200, 560)
    if dl > 0.9:
        for j in range(3):                           # crates hop aboard, one by one
            p = ease((s2 - 1.0 - j * 0.35) / 0.5)
            if p > 0:
                crate(c, lerp(90, bx - bw * 0.22, p), by - 190 + j * 120 - 60 * math.sin(p * math.pi))
            else:
                crate(c, 90, by - 190 + j * 120)
            cue(st, st.sstart[2] + 1.0 + j * 0.35, "pop")
    ship_top(c, bx + jolt, by, bw, bh, old=True)
    hx, hy = bx + jolt + bw * 0.22, by + bh * 0.36
    oar(c, hx, hy, -0.80 + 0.04 * math.sin(st.T * 1.5), olen, blade=1 + 0.45 * grow)
    sailor_top(c, bx + jolt + 10, hy, 0.0, 0.9, arm=(1, 40))
    c.restore()
    cue(st, 0.3, "whoosh")
    if s1 > 0.7 and s2 < 0:
        q = pop_in(st, st.sstart[1] + 0.7)
        text(c, "BONK!", W * 0.70, H * 0.32, 110 * q, fill=YELLOW, sw=16)
    cue(st, st.sstart[1] + 0.7, "slap")
    if s2 > 1.0:
        tag(c, W * 0.25, H * 0.27, "LOADING SIDE", INK, pop_in(st, st.sstart[2] + 1.0), size=44)
    if s3 > 0:
        stamp(c, W * 0.40, H * 0.755, "LARBOARD", min(1, s3 / 0.25), col=RED, size=88)
    cue(st, st.sstart[3], "slap")


# ------------------------------------------------------------------ 6. gag: shout it in a storm

def s002_gag(c, st):
    s1, s2, s3 = st.since(1), st.since(2), st.since(3)
    c.save()
    c.translate(W / 2, H / 2)
    c.rotate(0.035 * math.sin(st.T * 2.1))           # the whole world rolls in the storm
    c.scale(1.08, 1.08)
    c.translate(-W / 2, -H / 2)
    sky(c, (0.12, 0.13, 0.18), (0.30, 0.33, 0.40), 0, H * 0.5)
    clouds(c, st.T, H * 0.05, n=6, alpha=0.9, speed=40, seed=8, scale=1.3, col=(0.22, 0.23, 0.28))
    sea(c, H * 0.50, st.T * 1.8, night=True)
    c.restore()
    fl = max(0.0, 1 - abs(st.t - 0.35) / 0.12) + max(0.0, 1 - abs(st.t - 0.62) / 0.08) * 0.7
    if fl > 0:
        c.set_source_rgba(1, 1, 1, 0.55 * fl)
        c.paint()
    cue(st, 0.3, "slap")
    c.set_source_rgba(0.8, 0.85, 1, 0.35)            # rain
    c.set_line_width(3)
    rng = random.Random(4)
    for i in range(90):
        x = (rng.random() * (W + 300) + st.T * 260) % (W + 300) - 150
        y = (rng.random() * H + st.T * 1500 * (0.8 + 0.4 * rng.random())) % H
        c.move_to(x, y)
        c.line_to(x - 20, y + 60)
    c.stroke()
    ship_deck(c, st, night=True)
    spinning = s1 > 0 and s2 < 0.6                   # the crew spins while the orders fly
    for x, ph in ((W * 0.55, 0.0), (W * 0.74, 1.3)):
        if spinning:
            spin_gus(c, x, H * 0.64, 0.5, st, rate=11, phase=ph)
        else:
            gus(c, x, H * 0.64, 0.5, t=st.T + ph, look=-0.8, mood="flat", brow=-0.6 if s1 > 0 else 0.3)
    gus(c, W * 0.22, H * 0.60, 1.0, talk=st.talk, t=st.T, look=0.6,
        arm="point" if 0 < s1 and s2 < 0 else ("shrug" if s2 > 0 and s3 < 0 else "down"),
        mood="flat" if s2 > 0 else "neutral", brow=0.9 if s1 > 0 and s2 < 0 else -0.3)
    d = st.sstart[2] - st.sstart[1]
    if s1 > 0 and s2 < 0.3:                          # LARBOARD! / STARBOARD! shouted words
        for j, (word, col, x) in enumerate((("LARBOARD!", RED, W * 0.42), ("STARBOARD!", GREEN, W * 0.58))):
            p = back_out((s1 - j * d * 0.45) / 0.3)
            if p > 0:
                c.save()
                c.translate(x, H * 0.33 + j * 150)
                c.rotate(-0.08 + 0.16 * j)
                c.scale(p, p)
                text(c, word, 0, 0, 104, fill=col, sw=16)
                c.restore()
    for j in range(2):
        cue(st, st.sstart[1] + j * d * 0.45, "pop")
    if s3 > 0:                                       # the sign flips from LARBOARD to PORT
        f = s3 / 0.5
        y = H * 0.36
        c.save()
        c.translate(W * 0.5, y)
        c.scale(1, max(0.04, abs(math.cos(min(1, f) * math.pi))))
        c.set_source_rgb(*PAPER)
        rrect(c, -330, -110, 660, 200, 26)
        c.fill_preserve()
        c.set_source_rgb(*INK)
        c.set_line_width(10)
        c.stroke()
        if f < 0.5:
            text(c, "LARBOARD", 0, 40, 100, fill=(0.55, 0.55, 0.55), stroke=None, sw=0)
        else:
            text(c, "PORT", 0, 40, 130, fill=RED, stroke=None, sw=0)
        c.restore()
        if s3 > 1.3:
            tag(c, W * 0.5, y + 165, "the side facing the port", INK, pop_in(st, st.sstart[3] + 1.3), size=38)
    cue(st, st.sstart[3] + 0.25, "bell0")


# ------------------------------------------------------------------ 7. payoff: red port light, green starboard light

def s002_lights(c, st):
    s1, s2 = st.since(1), st.since(2)
    c.save()
    camera(c, st, push=0.07, cy=CY)
    water_top(c, st, night=True)
    wake(c, CX, CY + 450, 330, st.T, alpha=0.3)
    r = ease_out((st.since(0) - 1.4) / 0.4) * (0.85 + 0.15 * math.sin(st.T * 5))
    g = ease_out((s1 - 0.6) / 0.4) * (0.85 + 0.15 * math.sin(st.T * 5 + 1)) if s1 > 0 else 0
    ship_top(c, CX, CY, lights=(r, g), night=True)
    ang = 2 * math.pi * ease(s2 / 1.2) if s2 > 0 else 0.0
    gy = CY + 60
    sailor_top(c, CX, gy, ang, 1.0, facing=True)
    if s2 > 0:                                       # callback: his LEFT spins round, PORT stays put
        lx = CX + math.cos(ang + math.pi) * 130
        ly = gy + math.sin(ang + math.pi) * 130
        tag(c, lx, ly, "LEFT", INK, pop_in(st, st.sstart[2]), size=40)
    c.restore()
    tag(c, W * 0.16, CY - 150, "PORT", RED, pop_in(st, 1.4), size=48)
    tag(c, W * 0.80, CY - 150, "STARBOARD", GREEN, pop_in(st, st.sstart[1] + 0.6), size=48)
    cue(st, 1.4, "bell2")
    cue(st, st.sstart[1] + 0.6, "bell1")


PAINTERS = {"s002_hook": s002_hook, "s002_turn": s002_turn, "s002_oar": s002_oar, "s002_dock": s002_dock,
            "s002_gag": s002_gag, "s002_lights": s002_lights}

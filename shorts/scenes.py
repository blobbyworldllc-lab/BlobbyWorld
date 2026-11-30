"""Scene painters for the pilot Short (s001: how lighthouses say their own names).

Each painter draws one frame: fn(c, st) where st is a SceneTime with
  t      seconds since the scene started      dur   scene length
  sent   index of the sentence being spoken   sp    0..1 progress through that sentence
  sstart list of sentence start times (scene-local)
  talk   0..1 voice loudness right now (drives Gus's mouth)
  T      seconds since the video started (for waves/twinkle so motion never jumps)
Painters may append sound cues to st.cues as (scene_time, name).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import cairo

from draw import (GOLD, H, INK, NAVY, PAPER, RED_BRICK, W, YELLOW, back_out, badge, coast, ease, ease_out, glow,
                  gus, lerp, lighthouse, moon, pill, rrect, sea, sky, stars, text)

NIGHT_TOP, NIGHT_BOT = (0.02, 0.03, 0.10), (0.10, 0.16, 0.34)
DAY_TOP, DAY_BOT = (0.36, 0.62, 0.92), (0.80, 0.90, 0.98)

# Light characteristics, from the National Park Service pages listed in the script's sources.
HATTERAS = [(0.0, 0.5)]                 # 1 flash, repeats every 7.5 s
LOOKOUT = [(0.0, 0.5)]                  # 1 flash, repeats every 15 s
BODIE = [(0.0, 2.5), (5.0, 7.5)]        # on 2.5, off 2.5, on 2.5, off 22.5 (30 s cycle)
CODES = {"hatteras": (7.5, HATTERAS), "lookout": (15.0, LOOKOUT), "bodie": (30.0, BODIE)}


def light_on(name: str, tt: float) -> float:
    period, ons = CODES[name]
    p = tt % period
    for a, b in ons:
        if a <= p < b:
            # soft attack/decay so a flash reads as a flash, not a hard cut
            return min(1.0, (p - a) / 0.12, (b - p) / 0.18 + 0.2)
    return 0.0


@dataclass
class SceneTime:
    t: float
    dur: float
    sent: int
    sp: float
    sstart: list
    talk: float
    T: float
    cues: list = field(default_factory=list)

    def since(self, i: int) -> float:
        """Seconds since sentence i started (negative before it)."""
        return self.t - self.sstart[i] if i < len(self.sstart) else -1.0


def camera(c, st, push=0.05, cx=W / 2, cy=H / 2):
    """Slow push-in for the whole scene plus a small zoom 'punch' on the cut."""
    k = 1 + push * ease(st.t / max(st.dur, 0.1)) + 0.035 * (1 - ease_out(st.t / 0.35))
    c.translate(cx, cy)
    c.scale(k, k)
    c.translate(-cx, -cy)


# ------------------------------------------------------------------ 1. hook

def hook(c, st):
    c.save()
    camera(c, st, push=0.09, cy=H * 0.5)
    sky(c, NIGHT_TOP, NIGHT_BOT, 0, H * 0.62)
    stars(c, st.T)
    moon(c, W * 0.8, H * 0.13, 46)
    hy = H * 0.60
    coast(c, hy + 6, st.T)
    # three towers at different distances along the coast; each blinks its own code (real timing, offset)
    towers = [("bodie", W * 0.18, 230, 4.6), ("hatteras", W * 0.53, 330, 7.45), ("lookout", W * 0.85, 190, 12.6)]
    glints = []
    for name, x, h, off in towers:
        on = light_on(name, st.T + off)
        lighthouse(c, x, hy + 4, h, "plain", lamp=on, night=True, glow_r=h * 1.1)
        glints.append((x, on * h / 330))
    sea(c, hy + 14, st.T, night=True, glints=glints)
    c.restore()


# ------------------------------------------------------------------ 2. map

# Outer Banks, simplified from real coordinates (lat, lon). Equirectangular, north up.
OB = [(36.55, -75.87), (36.30, -75.80), (36.05, -75.68), (35.85, -75.57), (35.60, -75.47), (35.40, -75.49),
      (35.25, -75.52), (35.21, -75.70), (35.12, -75.95), (35.03, -76.10), (34.85, -76.30), (34.70, -76.45),
      (34.60, -76.53), (34.66, -76.70)]
MAINLAND = [(36.55, -76.05), (36.25, -75.98), (35.95, -75.85), (35.70, -75.85), (35.45, -76.05), (35.30, -76.35),
            (35.15, -76.55), (35.00, -76.65), (34.85, -76.75), (34.72, -76.95)]
PINS = {"Currituck Beach": (36.377, -75.830), "Bodie Island": (35.818, -75.563),
        "Cape Hatteras": (35.251, -75.529), "Cape Lookout": (34.623, -76.524)}


def _proj(lat, lon):
    x = W * 0.5 + (lon + 76.0) * 480
    y = H * 0.55 - (lat - 35.55) * 560
    return x, y


def map_scene(c, st):
    c.save()
    camera(c, st, push=0.06)
    sky(c, (0.05, 0.16, 0.30), (0.02, 0.07, 0.16))
    # sea texture: soft wave lines
    c.set_line_width(2)
    for j in range(26):
        y = 120 + j * 70
        c.set_source_rgba(1, 1, 1, 0.05)
        c.move_to(0, y)
        for x in range(0, W + 40, 40):
            c.line_to(x, y + 8 * math.sin(x / 90 + st.T * 0.8 + j))
        c.stroke()
    # mainland (left side)
    c.move_to(-20, -20)
    for lat, lon in MAINLAND:
        c.line_to(*_proj(lat, lon))
    c.line_to(-20, H + 20)
    c.close_path()
    c.set_source_rgb(0.20, 0.36, 0.25)
    c.fill()
    # barrier islands: a thin sandy strip
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    for wdt, col in ((30, (0.95, 0.85, 0.6)), (14, (0.99, 0.93, 0.75))):
        c.move_to(*_proj(*OB[0]))
        for p in OB[1:]:
            c.line_to(*_proj(*p))
        c.set_line_width(wdt)
        c.set_source_rgb(*col)
        c.stroke()
    # shipwrecks offshore (little tipped masts), popping in during sentence 1
    wrecks = [(35.15, -75.25), (35.35, -75.20), (34.95, -75.55), (35.65, -75.15), (36.0, -75.35), (34.75, -76.05),
              (35.05, -75.05), (35.50, -75.30)]
    for i, (lat, lon) in enumerate(wrecks):
        k = back_out((st.t - 0.9 - i * 0.18) / 0.35)
        if k <= 0:
            continue
        x, y = _proj(lat, lon)
        c.save()
        c.translate(x, y)
        c.scale(k, k)
        c.rotate(-0.4 + 0.1 * math.sin(st.T + i))
        c.set_source_rgb(0.85, 0.85, 0.85)
        c.move_to(-26, 0)
        c.line_to(26, 0)
        c.line_to(16, 14)
        c.line_to(-16, 14)
        c.close_path()
        c.fill()
        c.set_line_width(4)
        c.move_to(0, 0)
        c.line_to(0, -34)
        c.stroke()
        c.move_to(0, -32)
        c.line_to(18, -12)
        c.line_to(0, -12)
        c.close_path()
        c.fill()
        c.restore()
        if abs(st.t - (0.9 + i * 0.18)) < 1 / 30:
            st.cues.append((st.t, "pop"))
    # lighthouse pins
    for i, (name, (lat, lon)) in enumerate(PINS.items()):
        k = back_out((st.t - 0.2 - i * 0.12) / 0.4)
        if k <= 0:
            continue
        x, y = _proj(lat, lon)
        glow(c, x, y, 50, (1, 0.9, 0.5), 0.6 * k)
        c.set_source_rgb(*YELLOW)
        c.arc(x, y, 12 * k, 0, 2 * math.pi)
        c.fill_preserve()
        c.set_source_rgb(*INK)
        c.set_line_width(4)
        c.stroke()
    # nickname title
    k = ease_out(st.since(1) / 0.45) if len(st.sstart) > 1 else 0
    if k > 0:
        c.save()
        c.translate(W / 2, H * 0.17)
        c.scale(0.9 + 0.1 * k, 0.9 + 0.1 * k)
        text(c, "GRAVEYARD", 0, 0, 120, fill=(1, 1, 1), sw=18, alpha=k)
        text(c, "OF THE ATLANTIC", 0, 104, 78, fill=YELLOW, sw=14, alpha=k)
        c.restore()
    c.restore()


# ------------------------------------------------------------------ 3. captain on deck

def deck(c, st):
    c.save()
    camera(c, st, push=0.05)
    sky(c, NIGHT_TOP, NIGHT_BOT, 0, H * 0.5)
    stars(c, st.T, 0.8)
    hy = H * 0.44
    coast(c, hy + 4, st.T, seed=9)
    on = light_on("hatteras", st.t + 6.3)
    lighthouse(c, W * 0.72, hy + 2, 150, "plain", lamp=on, glow_r=200)
    sea(c, hy + 10, st.T, night=True, glints=[(W * 0.72, on * 0.6)])
    # ship's bow / deck in the foreground, rocking
    roll = 0.025 * math.sin(st.T * 1.1)
    c.save()
    c.translate(W / 2, H)
    c.rotate(roll)
    c.translate(-W / 2, -H)
    c.move_to(-60, H * 0.78)
    c.line_to(W + 60, H * 0.74)
    c.line_to(W + 60, H + 60)
    c.line_to(-60, H + 60)
    c.close_path()
    g = cairo.LinearGradient(0, H * 0.74, 0, H)
    g.add_color_stop_rgb(0, 0.36, 0.22, 0.12)
    g.add_color_stop_rgb(1, 0.16, 0.09, 0.05)
    c.set_source(g)
    c.fill()
    c.set_source_rgba(0, 0, 0, 0.35)
    c.set_line_width(3)
    for i in range(1, 7):
        y = H * 0.78 + i * 70
        c.move_to(-60, y)
        c.line_to(W + 60, y - 40)
    c.stroke()
    # railing
    c.set_source_rgb(0.28, 0.16, 0.08)
    c.set_line_width(14)
    c.move_to(-60, H * 0.70)
    c.line_to(W + 60, H * 0.66)
    c.stroke()
    for i in range(9):
        x = -20 + i * 140
        c.move_to(x, H * 0.70 - i * 4.3)
        c.line_to(x, H * 0.78 - i * 4.4)
    c.set_line_width(9)
    c.stroke()
    c.restore()
    # Gus with his spyglass, scanning
    gl = 0.6 if st.sent < 2 else 1.0
    gus(c, W * 0.34, H * 0.56, 1.25, talk=st.talk, t=st.T, look=gl, brow=-0.6 if st.sent >= 3 else 0.2,
        arm="glass" if st.sent < 3 else "shrug", prop="spyglass" if st.sent < 3 else None)
    # "...which one?" question marks
    s = st.since(3) if len(st.sstart) > 3 else -1
    if s > 0:
        for i, (dx, dy) in enumerate(((-80, -270), (0, -320), (80, -270))):
            k = back_out((s - i * 0.12) / 0.3)
            if k > 0:
                text(c, "?", W * 0.34 + dx * 1.25, H * 0.56 + dy * 1.25, 120 * k, fill=YELLOW, sw=14)
    c.restore()


# ------------------------------------------------------------------ 4. the codes

ROW = [("hatteras", "CAPE HATTERAS", "every 7.5 s"), ("lookout", "CAPE LOOKOUT", "every 15 s"),
       ("bodie", "BODIE ISLAND", "on, off, on, wait")]
SPEED = 4.0          # the timeline below the towers runs 4x real time (said on screen)


def codes(c, st):
    c.save()
    camera(c, st, push=0.03)
    sky(c, NIGHT_TOP, NIGHT_BOT, 0, H * 0.48)
    stars(c, st.T, 0.7)
    hy = H * 0.46
    coast(c, hy + 4, st.T, seed=5)
    focus = {2: 0, 3: 1, 4: 2}.get(st.sent, -1)
    tt = st.t * SPEED                       # playhead time, in real seconds of the light's cycle
    xs = [W * 0.2, W * 0.5, W * 0.8]
    glints = []
    for i, (name, label, _) in enumerate(ROW):
        on = light_on(name, tt)
        dim = 1.0 if focus in (-1, i) else 0.45
        lighthouse(c, xs[i], hy + 2, 300, "plain", lamp=on * dim, glow_r=240)
        glints.append((xs[i], on * dim))
        # sound: a soft bell on each new flash of the focused (or all, before focus) tower
        prev = light_on(name, (st.t - 1 / 30) * SPEED)
        if on > 0.5 >= prev and (focus in (-1, i)):
            st.cues.append((st.t, f"bell{i}"))
    sea(c, hy + 10, st.T, night=True, glints=glints)
    # code strips: a 30-second window of each light, with a moving playhead
    top = H * 0.585
    sw_, sh = 860, 54
    x0 = (W - sw_) / 2
    c.set_source_rgba(0, 0, 0, 0.55)
    rrect(c, x0 - 34, top - 70, sw_ + 68, 3 * 150 + 62, 30)
    c.fill()
    win = 30.0
    for i, (name, label, note) in enumerate(ROW):
        y = top + i * 150
        dim = 1.0 if focus in (-1, i) else 0.35
        text(c, label, x0, y - 12, 38, fill=(1, 1, 1), stroke=None, sw=0, weight="ExtraBold", align="left",
             alpha=dim)
        text(c, note, x0 + sw_, y - 12, 34, fill=YELLOW, stroke=None, sw=0, weight="SemiBold", align="right",
             alpha=dim)
        c.set_source_rgba(1, 1, 1, 0.10 * dim + 0.04)
        rrect(c, x0, y + 6, sw_, sh, 12)
        c.fill()
        period, ons = CODES[name]
        k = 0
        while k * period < win:
            for a, b in ons:
                aa, bb = k * period + a, min(win, k * period + b)
                if aa < win:
                    c.set_source_rgba(1, 0.86, 0.3, dim)
                    rrect(c, x0 + sw_ * aa / win, y + 10, max(10, sw_ * (bb - aa) / win), sh - 8, 6)
                    c.fill()
            k += 1
        # playhead
        px = x0 + sw_ * ((tt % win) / win)
        c.set_source_rgba(1, 1, 1, 0.9 * dim + 0.1)
        rrect(c, px - 3, y, 6, sh + 12, 3)
        c.fill()
    # corner note (rule 19: small, fixed corner, never touching other text)
    pill(c, W - 170, 120, "sped up 4x", size=30, alpha=0.9)
    c.restore()


# ------------------------------------------------------------------ 5. stopwatch + chart

def chart(c, st):
    c.save()
    camera(c, st, push=0.04)
    sky(c, (0.10, 0.12, 0.22), (0.05, 0.06, 0.12))
    # chart card (paper) with the three codes
    cx, cy, cw, ch = W * 0.5, H * 0.33, 900, 620
    tilt = -0.03
    c.save()
    c.translate(cx, cy)
    c.rotate(tilt)
    c.set_source_rgb(0.93, 0.88, 0.74)
    rrect(c, -cw / 2, -ch / 2, cw, ch, 26)
    c.fill_preserve()
    c.set_source_rgb(*INK)
    c.set_line_width(6)
    c.stroke()
    text(c, "LIGHT LIST", 0, -ch / 2 + 92, 60, fill=INK, stroke=None, sw=0)
    rows = [("Cape Hatteras", "1 flash / 7.5 s"), ("Cape Lookout", "1 flash / 15 s"),
            ("Bodie Island", "on-off-on, 30 s")]
    for i, (a, b) in enumerate(rows):
        y = -ch / 2 + 210 + i * 120
        hit = i == 0 and st.since(1) > 0.2
        if hit:
            k = ease_out((st.since(1) - 0.2) / 0.4)
            c.set_source_rgba(1, 0.85, 0.2, 0.75 * k)
            rrect(c, -cw / 2 + 36, y - 66, (cw - 72) * k, 92, 16)
            c.fill()
        text(c, a, -cw / 2 + 60, y, 46, fill=INK, stroke=None, sw=0, weight="ExtraBold", align="left")
        text(c, b, cw / 2 - 60, y, 42, fill=(0.35, 0.25, 0.15), stroke=None, sw=0, weight="SemiBold",
             align="right")
    c.restore()
    if st.since(1) > 0.2 and st.since(1) < 0.25:
        st.cues.append((st.t, "pop"))
    # mini map pin drop: "you are here" on Cape Hatteras
    s2 = st.since(2) if len(st.sstart) > 2 else -1
    gus(c, W * 0.30, H * 0.72, 1.05, talk=st.talk, t=st.T, look=0.8,
        arm="up" if s2 > 0 else "down", prop="stopwatch", mood="smile", brow=0.6 if s2 > 0 else 0)
    if s2 > 0:
        k = back_out(s2 / 0.45)
        px, py = W * 0.72, H * 0.70
        c.save()
        c.translate(px, py - 60 * (1 - min(1, s2 / 0.3)))
        c.scale(k, k)
        c.set_source_rgb(0.9, 0.18, 0.15)
        c.move_to(0, 60)
        c.curve_to(-70, -20, -50, -100, 0, -100)
        c.curve_to(50, -100, 70, -20, 0, 60)
        c.fill_preserve()
        c.set_source_rgb(*INK)
        c.set_line_width(6)
        c.stroke()
        c.set_source_rgb(1, 1, 1)
        c.arc(0, -45, 22, 0, 2 * math.pi)
        c.fill()
        c.restore()
        if k > 0:
            text(c, "YOU ARE HERE", px, py + 130, 52, fill=YELLOW, sw=10)
            text(c, "near Cape Hatteras", px, py + 190, 36, fill=(1, 1, 1), sw=8, weight="ExtraBold")
        if s2 < 1 / 30 + 0.001:
            st.cues.append((st.t, "pop"))
    c.restore()


# ------------------------------------------------------------------ 6. daytime: lights off

def daytime(c, st):
    c.save()
    camera(c, st, push=0.04)
    k = ease(st.t / 1.4)                     # night fades into day
    sky(c, lerp(NIGHT_TOP, DAY_TOP, k), lerp(NIGHT_BOT, DAY_BOT, k), 0, H * 0.6)
    stars(c, st.T, 1 - k)
    if k > 0.2:
        glow(c, W * 0.2, H * 0.12, 260, (1, 0.95, 0.7), 0.5 * k)
        c.set_source_rgba(1, 0.97, 0.8, k)
        c.arc(W * 0.2, H * 0.12, 60, 0, 2 * math.pi)
        c.fill()
    hy = H * 0.58
    coast(c, hy + 4, st.T, night=k < 0.5, seed=2)
    xs = [W * 0.14, W * 0.38, W * 0.62, W * 0.86]
    for i, x in enumerate(xs):
        lamp = (1 - k) * light_on(("bodie", "hatteras", "lookout", "bodie")[i], st.T + i)
        lighthouse(c, x, hy + 2, 330, "plain", lamp=lamp, night=k < 0.5, glow_r=200)
    sea(c, hy + 10, st.T, night=k < 0.5)
    # identical towers -> question marks
    s = st.since(1) if len(st.sstart) > 1 else -1
    for i, x in enumerate(xs):
        q = back_out((s - i * 0.1) / 0.3)
        if q > 0:
            text(c, "?", x, hy - 390, 110 * q, fill=YELLOW, sw=14)
    c.restore()


# ------------------------------------------------------------------ 7. paint jobs

PAINT = [("hatteras", "spiral", "CAPE HATTERAS", 1), ("lookout", "diamonds", "CAPE LOOKOUT", 2),
         ("bodie", "bands", "BODIE ISLAND", 3), ("currituck", "brick", "CURRITUCK BEACH", 5)]


def paint(c, st):
    c.save()
    camera(c, st, push=0.05)
    sky(c, DAY_TOP, DAY_BOT, 0, H * 0.6)
    glow(c, W * 0.2, H * 0.12, 260, (1, 0.95, 0.7), 0.45)
    hy = H * 0.57
    coast(c, hy + 4, st.T, night=False, seed=2)
    xs = [W * 0.14, W * 0.38, W * 0.62, W * 0.86]
    order = [3, 2, 0, 1]                  # draw positions: Currituck (north) ... Lookout (south)
    pos = {"currituck": 0, "bodie": 1, "hatteras": 2, "lookout": 3}
    for name, pat, label, sent in PAINT:
        x = xs[pos[name]]
        s = st.since(sent) if sent < len(st.sstart) else -1
        rv = ease_out(s / 0.9) if s > 0 else 0.0
        bounce = 1 + 0.06 * math.sin(min(1, s / 0.5) * math.pi) if 0 < s < 0.5 else 1
        c.save()
        c.translate(x, hy)
        c.scale(bounce, bounce)
        c.translate(-x, -hy)
        lighthouse(c, x, hy + 2, 360, pat if rv > 0 else "plain", lamp=0, night=False, reveal=rv)
        c.restore()
        if 0 < s < 1 / 30 + 0.001:
            st.cues.append((st.t, "paint"))
        if rv > 0:
            pill(c, x, hy + 70, label.split()[-1] if len(label) > 12 else label, size=30, alpha=min(1, rv * 2))
    sea(c, hy + 10, st.T, night=False)
    c.restore()


# ------------------------------------------------------------------ 8. gag

def gag(c, st):
    c.save()
    camera(c, st, push=0.06, cy=H * 0.45)
    sky(c, DAY_TOP, DAY_BOT, 0, H * 0.62)
    hy = H * 0.62
    coast(c, hy + 4, st.T, night=False, seed=4)
    lighthouse(c, W * 0.72, hy + 2, 620, "brick", lamp=0, night=False)
    sea(c, hy + 10, st.T, night=False)
    gus(c, W * 0.30, H * 0.50, 1.35, talk=st.talk, t=st.T, look=0.9, mood="flat", arm="shrug", brow=0.7)
    c.restore()


# ------------------------------------------------------------------ 9. wrap: day paint + night blink = name tag

def wrap(c, st):
    c.save()
    camera(c, st, push=0.04)
    # left half: day, painted; right half: night, blinking
    c.save()
    c.rectangle(0, 0, W / 2, H)
    c.clip()
    sky(c, DAY_TOP, DAY_BOT, 0, H * 0.6)
    hy = H * 0.6
    coast(c, hy + 4, st.T, night=False)
    lighthouse(c, W * 0.25, hy + 2, 520, "spiral", lamp=0, night=False)
    sea(c, hy + 10, st.T, night=False)
    c.restore()
    c.save()
    c.rectangle(W / 2, 0, W / 2, H)
    c.clip()
    sky(c, NIGHT_TOP, NIGHT_BOT, 0, H * 0.6)
    stars(c, st.T)
    coast(c, hy + 4, st.T)
    on = light_on("hatteras", st.t * 2.0 + 7.0)
    lighthouse(c, W * 0.75, hy + 2, 520, "spiral", lamp=on, night=True, glow_r=330)
    sea(c, hy + 10, st.T, night=True, glints=[(W * 0.75, on)])
    c.restore()
    c.set_source_rgb(*INK)
    c.rectangle(W / 2 - 4, 0, 8, H)
    c.fill()
    text(c, "DAY: PAINT", W * 0.25, 190, 58, fill=YELLOW, sw=12)
    text(c, "NIGHT: BLINK", W * 0.75, 190, 58, fill=YELLOW, sw=12)
    # name tags slap onto both towers on sentence 1
    s = st.since(1) if len(st.sstart) > 1 else -1
    if s > 0:
        k = back_out(s / 0.35)
        for x in (W * 0.25, W * 0.75):
            c.save()
            c.translate(x, hy - 300)
            c.rotate(-0.08)
            c.scale(k, k)
            c.set_source_rgb(0.86, 0.15, 0.15)
            rrect(c, -150, -95, 300, 190, 20)
            c.fill()
            c.set_source_rgb(1, 1, 1)
            rrect(c, -136, -22, 272, 104, 10)
            c.fill()
            text(c, "HELLO", 0, -40, 44, fill=(1, 1, 1), stroke=None, sw=0)
            text(c, "my name is", 0, -2, 22, fill=(1, 1, 1), stroke=None, sw=0, weight="SemiBold")
            text(c, "HATTERAS", 0, 52, 40, fill=INK, stroke=None, sw=0, weight="ExtraBold")
            c.restore()
        if s < 1 / 30 + 0.001:
            st.cues.append((st.t, "slap"))
    c.restore()


# ------------------------------------------------------------------ 10. end card

def endcard(c, st):
    c.save()
    camera(c, st, push=0.03)
    sky(c, (1.0, 0.86, 0.18), (1.0, 0.70, 0.12))
    # rotating light rays behind Gus
    c.save()
    c.translate(W / 2, H * 0.42)
    c.rotate(st.T * 0.15)
    for i in range(12):
        c.set_source_rgba(1, 1, 1, 0.16)
        c.move_to(0, 0)
        c.arc(0, 0, 1400, i * math.pi / 6, i * math.pi / 6 + math.pi / 12)
        c.close_path()
        c.fill()
    c.restore()
    gus(c, W / 2, H * 0.36, 1.6, talk=st.talk, t=st.T, mood="smile", arm="up", wave=st.t, brow=0.6)
    k = back_out(st.t / 0.4)
    c.save()
    c.translate(W / 2, H * 0.64)
    c.scale(k, k)
    text(c, "WHY THOUGH?", 0, 0, 130, fill=(1, 1, 1), sw=20)
    c.restore()
    c.restore()


PAINTERS = {"hook": hook, "map": map_scene, "deck": deck, "codes": codes, "chart": chart, "day": daytime,
            "paint": paint, "gag": gag, "wrap": wrap, "end": endcard}

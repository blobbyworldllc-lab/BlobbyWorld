"""s006: Why does the Pentagon in Virginia have five sides?

Facts (NPS National Historic Landmark nomination, pentagontours.osd.mil, war.gov "10 things"): the first site,
Arlington Farms, was bounded by five roads, so the plan had five sides (a square with a corner cut off, a skewed
pentagon); the basic layout was drawn over one weekend (asked Thursday July 17, 1941, done by Monday); built for
40,000 workers; Roosevelt moved the site about three-quarters of a mile south in August 1941 so it would not
block the view between Arlington Cemetery and Washington, and kept the five sides; ground broken Sept 11, 1941;
finished in 16 months (Jan 15, 1943); 17.5 miles of corridors; about 7 minutes between the farthest points.
"""

from __future__ import annotations

import geo
from kit import *

LAWN_TOP, LAWN_BOT = (0.42, 0.62, 0.34), (0.32, 0.52, 0.28)
ROOF = (0.78, 0.77, 0.74)
WELL = (0.52, 0.52, 0.50)
ROAD = (0.36, 0.37, 0.40)
COURT = (0.47, 0.72, 0.40)
BLUEPRINT = ((0.10, 0.25, 0.50), (0.06, 0.16, 0.36))


def pent_pts(cx, cy, r, rot=-math.pi / 2):
    return [(cx + r * math.cos(rot + 2 * math.pi * i / 5), cy + r * math.sin(rot + 2 * math.pi * i / 5)) for i in range(5)]


def _poly_path(c, pts):
    c.move_to(*pts[0])
    for p in pts[1:]:
        c.line_to(*p)
    c.close_path()


def building(c, pts, k=1.0, glow_k=0.0, alpha=1.0):
    """The building from above, given its outer outline (any polygon): rings of offices with light wells,
    spoke corridors and the green courtyard. k: 0..1 grow-in. glow_k lights the corridors up."""
    if k <= 0:
        return
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    c.save()
    c.translate(cx, cy)
    c.scale(k, k)
    c.translate(-cx, -cy)

    def scaled(f):
        return [(cx + (x - cx) * f, cy + (y - cy) * f) for x, y in pts]

    c.save()                                            # shadow
    c.translate(10, 14)
    _poly_path(c, pts)
    c.set_source_rgba(0, 0, 0, 0.28 * alpha)
    c.fill()
    c.restore()
    _poly_path(c, pts)
    c.set_source_rgba(*ROOF, alpha)
    c.fill()
    for i in range(1, 5):                               # light wells between the five rings
        _poly_path(c, scaled(1 - i * 0.105))
        c.set_source_rgba(*WELL, alpha)
        c.set_line_width(5)
        c.stroke()
    inner = scaled(0.46)
    for p, q in zip(pts, pts[1:] + pts[:1]):            # ten spoke corridors
        for a, b in ((p, None), ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)):
            if b is None:
                ex, ey = p
            else:
                ex, ey = a, b
            sx, sy = cx + (ex - cx) * 0.46, cy + (ey - cy) * 0.46
            c.move_to(sx, sy)
            c.line_to(cx + (ex - cx) * 0.96, cy + (ey - cy) * 0.96)
    c.set_source_rgba(*WELL, alpha)
    c.set_line_width(7)
    c.stroke()
    if glow_k > 0:                                      # corridors lit up
        c.set_source_rgba(1.0, 0.86, 0.18, glow_k * alpha)
        for i in range(1, 5):
            _poly_path(c, scaled(1 - i * 0.105 + 0.05))
        c.set_line_width(9)
        c.stroke()
        for p, q in zip(pts, pts[1:] + pts[:1]):
            for ex, ey in (p, ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)):
                c.move_to(cx + (ex - cx) * 0.46, cy + (ey - cy) * 0.46)
                c.line_to(cx + (ex - cx) * 0.96, cy + (ey - cy) * 0.96)
        c.stroke()
    _poly_path(c, inner)
    c.set_source_rgba(*COURT, alpha)
    c.fill_preserve()
    c.set_source_rgba(*WELL, alpha)
    c.set_line_width(5)
    c.stroke()
    _poly_path(c, scaled(0.09))                        # little building in the courtyard
    c.set_source_rgba(0.85, 0.80, 0.70, alpha)
    c.fill()
    _poly_path(c, pts)
    c.set_source_rgba(*INK, alpha)
    c.set_line_width(7)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    c.stroke()
    c.restore()


def road(c, pts, k=1.0, w=46, closed=False):
    """A road through pts, drawn in up to fraction k of its length."""
    if k <= 0:
        return
    seg = list(zip(pts, pts[1:] + (pts[:1] if closed else [])))
    lens = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in seg]
    total = sum(lens) * min(1, k)
    path = [pts[0]]
    for (a, b), L in zip(seg, lens):
        if total <= 0:
            break
        f = min(1, total / L)
        path.append((a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f))
        total -= L
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    for col, lw, dash in ((INK, w + 10, None), (ROAD, w, None), ((1, 1, 1), 4, [18, 16])):
        c.move_to(*path[0])
        for p in path[1:]:
            c.line_to(*p)
        c.set_source_rgb(*col)
        c.set_line_width(lw)
        if dash:
            c.set_dash(dash)
        c.stroke()
        c.set_dash([])


def lawn(c, st):
    sky(c, LAWN_TOP, LAWN_BOT)
    rng = random.Random(5)
    for i in range(60):                                  # tufts and trees
        x, y = rng.uniform(0, W), rng.uniform(0, H)
        circle(c, x, y, rng.uniform(14, 30), (0.26, 0.46, 0.24), 0.6)


def parking(c, x, y, w, h):
    c.rectangle(x, y, w, h)
    c.set_source_rgb(0.55, 0.56, 0.58)
    c.fill()
    c.set_source_rgba(1, 1, 1, 0.6)
    c.set_line_width(3)
    for xx in range(int(x + 12), int(x + w), 24):
        c.move_to(xx, y + 6)
        c.line_to(xx, y + h * 0.42)
        c.move_to(xx, y + h * 0.58)
        c.line_to(xx, y + h - 6)
    c.stroke()


def number_badge(c, x, y, n, k):
    if k > 0:
        c.save()
        c.translate(x, y)
        c.scale(k, k)
        circle(c, 0, 0, 38, YELLOW, stroke=INK, lw=6)
        text(c, str(n), 0, 17, 50, fill=INK, stroke=None, sw=0)
        c.restore()


# ------------------------------------------------------------------ scenes

PX, PY, PR = W * 0.55, H * 0.43, 330


def s006_hook(c, st):
    c.save()
    camera(c, st, push=0.10, cx=PX, cy=PY)
    lawn(c, st)
    road(c, [(-60, H * 0.12), (W + 60, H * 0.20)], w=50)
    road(c, [(W * 0.10, -60), (W * 0.18, H + 60)], w=50)
    parking(c, W * 0.62, H * 0.66, 330, 150)
    parking(c, W * 0.25, H * 0.16, 300, 120)
    rot = -math.pi / 2 + 0.06 * math.sin(st.T * 0.4)
    building(c, pent_pts(PX, PY, PR, rot))
    c.restore()
    pts = pent_pts(PX, PY, PR + 110, rot)
    for i, (x, y) in enumerate(pts):                     # a "?" at each of the five corners
        q = back_out((st.since(0) - 1.0 - i * 0.18) / 0.3)
        number_badge(c, x, y, i + 1, q)
        if st.at_sent(0, 1.0 + i * 0.18):
            st.cues.append((st.t, "pop"))
    if st.sent >= 1:                                     # the square everyone expected
        k = ease_out((st.since(1) - 0.3) / 0.5)
        if k > 0:
            c.save()
            c.translate(PX, PY)
            c.rotate(0.15 * (1 - k))
            c.set_source_rgba(1, 1, 1, 0.9 * k)
            c.set_line_width(10)
            c.set_dash([30, 18])
            c.rectangle(-PR * 0.85, -PR * 0.85, PR * 1.7, PR * 1.7)
            c.stroke()
            c.set_dash([])
            c.restore()
            label_tag(c, PX, PY - PR * 0.85 - 70, "SQUARE?", k, size=50)
        if st.at_sent(1, 0.3):
            st.cues.append((st.t, "whoosh"))
    k = back_out((st.t - 0.25) / 0.45)
    if k > 0:
        gus(c, GUSX - 20, GUSY + 140 + (1 - k) * 400, 0.95, talk=st.talk, t=st.T, look=0.6, arm="glass",
            prop="spyglass", brow=0.6 if st.sent == 0 else -0.5)
    cue(st, 0.25, "whoosh")


def _view(st):
    """The same view geo.locator draws this frame (so extra marks line up with its map)."""
    m = st.sc["map"]
    views = [tuple(x) for x in m["views"]]
    pin_at = m.get("pin_at", 0.7)
    zoom0 = pin_at + 0.9
    zoom1 = max(zoom0 + 1.6, st.dur - 0.5)
    x = (st.t - zoom0) / (zoom1 - zoom0)
    seg = min(len(views) - 2, max(0, int(x * (len(views) - 1)))) if x > 0 else 0
    local = x * (len(views) - 1) - seg if x > 0 else 0
    vw = geo.lerp_view(views[seg], views[seg + 1], min(1, max(0, local)))
    cy = H * m.get("cy", 0.40)
    v = geo.View(*vw, cy=cy)
    a, b = geo.View(*views[0], cy=cy).xy(*m["pin"]), geo.View(*views[-1], cy=cy).xy(*m["pin"])
    e = ease(min(1, max(0, x)))
    sx, sy = a[0] + (b[0] - a[0]) * e, a[1] + (b[1] - a[1]) * e
    lat_c = m["pin"][0] + (sy - cy) / v.k
    v2 = geo.View(lat_c, vw[1], vw[2], cy=cy)
    lon_c = m["pin"][1] - (sx - W / 2) / (v2.cl * v2.k)
    return geo.View(lat_c, lon_c, vw[2], cy=cy), zoom1


DC = (38.8977, -77.0365)


def s006_locator(c, st):
    """geo.locator plus Washington, D.C. (shaded and labelled) once the map is close in."""
    geo.locator(c, st)
    m = st.sc["map"]
    v, zoom1 = _view(st)
    a = ease_out((st.t - (zoom1 - 1.0)) / 0.5)
    if a > 0:
        for ring, _ in geo.data()["us_states"]["District of Columbia"]:
            geo._ring_path(c, v, ring)
            c.set_source_rgba(1, 1, 1, 0.45 * a)
            c.fill_preserve()
            c.set_source_rgba(1, 1, 1, 0.9 * a)
            c.set_line_width(4)
            c.stroke()
        px, py = v.xy(*m["pin"])                         # pin back on top
        geo.pin(c, px, py, (st.t - m.get("pin_at", 0.7)) / 0.6, m.get("label"), m.get("sub"), t=st.T,
                label_side=m.get("label_side"))
        x, y = v.xy(38.92, -77.00)
        lx, ly = px + 90, py - 250
        c.set_source_rgba(1, 1, 1, a)
        c.set_line_width(5)
        c.move_to(x, y)
        c.line_to(lx - 40, ly + 30)
        c.stroke()
        pill(c, lx + 60, ly, "WASHINGTON, D.C.", size=44, alpha=a)
    if st.at(zoom1 - 1.0):
        st.cues.append((st.t, "pop"))


def s006_rush(c, st):
    """July 1941: one giant office, 40,000 workers, plan due Monday."""
    c.save()
    camera(c, st, push=0.05, cy=H * 0.45)
    sky(c, *BLUEPRINT)
    c.set_source_rgba(1, 1, 1, 0.10)
    c.set_line_width(2)
    for x in range(0, W, 60):
        c.move_to(x, 0)
        c.line_to(x, H)
    for y in range(0, H, 60):
        c.move_to(0, y)
        c.line_to(W, y)
    c.stroke()
    c.restore()
    # calendar page
    k = back_out((st.t - 0.15) / 0.45)
    monday = st.sent >= 2 and st.since(2) > 0.4
    c.save()
    c.translate(W * 0.66, H * 0.31)
    c.rotate(0.05)
    c.scale(k, k)
    c.set_source_rgba(0, 0, 0, 0.3)
    rrect(c, -200, -190, 420, 400, 24)
    c.fill()
    c.set_source_rgb(*PAPER)
    rrect(c, -210, -200, 420, 400, 24)
    c.fill_preserve()
    c.set_source_rgb(*INK)
    c.set_line_width(6)
    c.stroke()
    c.set_source_rgb(0.80, 0.18, 0.15)
    rrect(c, -210, -200, 420, 110, 24)
    c.fill()
    text(c, "JULY 1941", 0, -125, 60, fill=(1, 1, 1), stroke=None, sw=0)
    text(c, "21" if monday else "17", 0, 110, 190, fill=INK, stroke=None, sw=0)
    text(c, "MONDAY" if monday else "THURSDAY", 0, 170, 44, fill=(0.80, 0.18, 0.15), stroke=None, sw=0,
         weight="ExtraBold")
    c.restore()
    cue(st, 0.15, "pop")
    if st.sent >= 2 and st.at_sent(2, 0.4):
        st.cues.append((st.t, "whoosh"))
    if st.sent >= 1:                                     # 40,000 workers
        kk = back_out((st.since(1) - 0.1) / 0.4)
        stat_card(c, W * 0.62, H * 0.605, "40,000", "WORKERS", kk, big_size=110)
        if st.at_sent(1, 0.1):
            st.cues.append((st.t, "pop"))
    if st.sent >= 2:
        kk = back_out((st.since(2) - 0.9) / 0.4)
        stamp(c, W * 0.55, H * 0.475, "DUE MONDAY!", kk, size=80)
        if st.at_sent(2, 0.9):
            st.cues.append((st.t, "slap"))
    gus(c, GUSX - 20, GUSY + 140, 0.95, talk=st.talk, t=st.T, look=0.5, arm="point",
        brow=-0.8 if st.sent >= 2 else 0.3)
    if st.sent >= 2:                                     # sweat drops
        for i in range(2):
            ph = (st.T * 1.5 + i * 0.5) % 1
            circle(c, GUSX - 20 + 95 + i * 20, GUSY + 40 + ph * 60, 10, (0.6, 0.85, 1.0), 1 - ph)


# the first site: a square with one corner cut off, boxed in by five roads
SQ = 300
SITE = [(-SQ, -SQ), (SQ * 0.15, -SQ), (SQ, -SQ * 0.15), (SQ, SQ), (-SQ, SQ)]
LX, LY = W * 0.52, H * 0.42


def _site(f=1.0, dx=0.0, dy=0.0):
    return [(LX + dx + x * f, LY + dy + y * f) for x, y in SITE]


def s006_land(c, st):
    c.save()
    camera(c, st, push=0.06, cx=LX, cy=LY)
    lawn(c, st)
    roads = _site(1.32)
    for i in range(5):                                   # the five roads, one after another
        a, b = roads[i], roads[(i + 1) % 5]
        ext = 0.35
        p0 = (a[0] - (b[0] - a[0]) * ext, a[1] - (b[1] - a[1]) * ext)
        p1 = (b[0] + (b[0] - a[0]) * ext, b[1] + (b[1] - a[1]) * ext)
        k = ease((st.since(0) - 0.9 - i * 0.3) / 0.5)
        road(c, [p0, p1], k, w=40)
        if st.at_sent(0, 0.9 + i * 0.3):
            st.cues.append((st.t, "pop"))
    if st.sent >= 1:
        t1 = st.since(1)
        sq = [(LX - SQ, LY - SQ), (LX + SQ, LY - SQ), (LX + SQ, LY + SQ), (LX - SQ, LY + SQ)]
        snip = ease((t1 - 1.2) / 0.4)
        if snip < 1:                                     # the square, then the snip
            k = back_out(t1 / 0.4)
            c.save()
            c.translate(LX, LY)
            c.scale(k, k)
            c.translate(-LX, -LY)
            building(c, sq, 1.0, alpha=1.0)
            c.restore()
            if 0 < t1 - 0.8 < 0.8:                        # scissors line across the corner
                f = ease((t1 - 0.8) / 0.4)
                a, b = (LX + SQ * 0.15, LY - SQ - 30), (LX + SQ + 30, LY - SQ * 0.15)
                c.set_source_rgb(0.9, 0.15, 0.15)
                c.set_line_width(10)
                c.set_dash([20, 12])
                c.move_to(*a)
                c.line_to(a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f)
                c.stroke()
                c.set_dash([])
        else:
            building(c, _site(), 1.0)
            # the snipped-off corner flies away
            fly = ease((t1 - 1.6) / 0.8)
            if fly < 1:
                cx, cy = LX + SQ * 0.75 + fly * 400, LY - SQ * 0.75 - fly * 500
                c.save()
                c.translate(cx, cy)
                c.rotate(fly * 3)
                poly(c, [(-60, -40), (40, -40), (40, 60)], ROOF, alpha=1 - fly, stroke=INK, lw=5)
                c.restore()
        if st.at_sent(1, 1.2):
            st.cues.append((st.t, "slap"))
    c.restore()
    k = back_out((st.since(0) - 0.2) / 0.4)
    label_tag(c, LX - 60, LY + SQ * 1.32 + 110, "ARLINGTON FARMS", k, size=46)
    cue(st, st.sstart[0] + 0.2, "pop")
    if st.sent >= 2:
        kk = back_out((st.since(2) - 0.1) / 0.4)
        stamp(c, W * 0.5, H * 0.12 + 150, "5 SIDES!", kk, col=(0.95, 0.25, 0.15), size=100)
        if st.at_sent(2, 0.1):
            st.cues.append((st.t, "slap"))


def s006_move(c, st):
    """The view between Arlington Cemetery and Washington, and Roosevelt sliding the building south."""
    oy = H * 0.20                                       # the map sits below the captions
    c.save()
    camera(c, st, push=0.05, cy=H * 0.5)
    lawn(c, st)
    c.translate(0, oy)
    # the river and Washington across it (top right)
    c.move_to(W * 0.50, -oy - 20)
    c.curve_to(W * 0.62, H * 0.12, W * 0.90, H * 0.24, W + 40, H * 0.28)
    c.line_to(W + 40, H * 0.17)
    c.curve_to(W * 0.95, H * 0.13, W * 0.80, H * 0.04, W * 0.70, -oy - 20)
    c.close_path()
    c.set_source_rgb(0.25, 0.50, 0.78)
    c.fill()
    c.move_to(W * 0.70, -oy - 20)
    c.curve_to(W * 0.80, H * 0.04, W * 0.95, H * 0.13, W + 40, H * 0.17)
    c.line_to(W + 40, -oy - 20)
    c.close_path()
    c.set_source_rgb(0.80, 0.78, 0.72)
    c.fill()
    rng = random.Random(8)
    for i in range(30):                                  # city blocks
        x, y = rng.uniform(W * 0.80, W * 1.0), rng.uniform(-oy, H * 0.10)
        c.rectangle(x, y, 40, 30)
        c.set_source_rgb(0.95, 0.93, 0.88)
        c.fill()
    # Arlington Cemetery (left): rows of tiny white headstones
    c.rectangle(-20, H * 0.12, W * 0.32, H * 0.30)
    c.set_source_rgb(0.30, 0.52, 0.28)
    c.fill()
    c.set_source_rgb(0.97, 0.97, 0.95)
    for gx in range(30, int(W * 0.30), 22):
        for gy in range(int(H * 0.14), int(H * 0.41), 26):
            c.rectangle(gx, gy, 8, 12)
    c.fill()
    eye = (W * 0.22, H * 0.25)
    city = (W * 0.90, H * 0.03)
    move = ease((st.since(1) - 0.6) / 1.6) if st.sent >= 1 else 0.0
    bx0, by0 = W * 0.62, H * 0.145
    bx, by = bx0, by0 + move * H * 0.26
    blocked = move < 0.35
    c.set_source_rgba(*((1, 0.3, 0.25) if blocked else (1, 1, 1)), 0.9)
    c.set_line_width(8)
    c.set_dash([24, 16], -st.T * 60)
    c.move_to(*eye)
    c.line_to(*city)
    c.stroke()
    c.set_dash([])
    if move > 0:                                         # the trail of the move
        c.set_source_rgba(1, 1, 1, 0.5)
        c.set_line_width(6)
        c.set_dash([10, 10])
        c.move_to(bx0, by0)
        c.line_to(bx, by)
        c.stroke()
        c.set_dash([])
    skew = [(bx + x * 0.52, by + y * 0.52) for x, y in SITE]
    reg = pent_pts(bx, by, 185, -math.pi / 2)
    f = ease((st.since(2) - 0.1) / 0.6) if st.sent >= 2 else 0.0
    pts = [(a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f) for a, b in zip(skew, reg)]
    building(c, pts, 1.0)
    c.restore()
    label_tag(c, W * 0.23, oy + H * 0.445, "ARLINGTON CEMETERY", 1.0, size=40)
    label_tag(c, W * 0.68, H * 0.19, "WASHINGTON", 1.0, size=40)
    if st.sent == 0:
        k = back_out((st.since(0) - 1.6) / 0.4)
        stamp(c, W * 0.62, oy + H * 0.33, "VIEW BLOCKED", k, size=70, rot=0.06)
        if st.at_sent(0, 1.6):
            st.cues.append((st.t, "slap"))
    if st.sent >= 1:
        k = back_out((st.since(1) - 2.1) / 0.4)
        label_tag(c, W * 0.80, oy + H * 0.275, "3/4 MILE SOUTH", k, size=40)
        label_tag(c, W * 0.30, H * 0.25, "PRESIDENT ROOSEVELT", back_out((st.since(1) - 0.2) / 0.4), size=40,
                  bg=(0.15, 0.25, 0.55))
        if st.at_sent(1, 0.6):
            st.cues.append((st.t, "whoosh"))
    if st.sent >= 2:
        k = back_out((st.since(2) - 0.8) / 0.4)
        stamp(c, W * 0.50, oy + H * 0.20, "STILL 5 SIDES", k, col=(0.95, 0.25, 0.15), size=80)
        if st.at_sent(2, 0.8):
            st.cues.append((st.t, "slap"))


def s006_stats(c, st):
    c.save()
    camera(c, st, push=0.06, cy=H * 0.35)
    lawn(c, st)
    rot = -math.pi / 2 + st.T * 0.05
    pts = pent_pts(W * 0.5, H * 0.37, 270, rot)
    glow_k = ease((st.since(1) - 0.2) / 0.6) if st.sent >= 1 else 0.0
    building(c, pts, 1.0, glow_k=glow_k * (0.75 + 0.25 * math.sin(st.T * 5)))
    if st.sent >= 2:                                     # a walker crossing between the farthest points
        a = pent_pts(W * 0.5, H * 0.37, 250, rot)[0]
        q = pent_pts(W * 0.5, H * 0.37, 250, rot)
        b = ((q[2][0] + q[3][0]) / 2, (q[2][1] + q[3][1]) / 2)
        f = ease((st.since(2) - 0.2) / 2.4)
        x, y = a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f
        circle(c, x, y, 20, (0.95, 0.30, 0.20), stroke=INK, lw=5)
    c.restore()
    cards = [("16 MONTHS", "TO BUILD IT", 0), ("17.5 MILES", "OF CORRIDORS", 1), ("~7 MINUTES", "FARTHEST WALK", 2)]
    for big, small, sent in cards:
        if st.sent == sent:
            k = pop_in(st, st.sstart[sent] + 0.15)
            stat_card(c, W * 0.50, H * 0.58, big, small, k, big_size=96)
            if st.at_sent(sent, 0.15):
                st.cues.append((st.t, "pop"))
    if st.sent >= 2:
        gus(c, GUSX - 40, GUSY + 200, 0.85, talk=st.talk, t=st.T, look=0.6, arm="point", prop="stopwatch",
            mood="smile", brow=0.6)


def s006_wrap(c, st):
    sky(c, (1.0, 0.86, 0.18), (1.0, 0.70, 0.12))
    rays(c, st, H * 0.36)
    rot = -math.pi / 2 + st.T * 0.25
    building(c, pent_pts(W * 0.5, H * 0.36, 210, rot), back_out(st.t / 0.4))
    words = [("5 ROADS", 0.0), ("1 WEEKEND", 0.0), ("5 SIDES", 0.0)]
    starts = [0.1, 0.9, 1.9]
    if len(st.sstart):
        base = st.sstart[0]
        starts = [base + 0.1, base + 0.9, base + 1.8]
    for i, (w, _) in enumerate(words):
        k = back_out((st.t - starts[i]) / 0.35)
        label_tag(c, W * 0.5, H * (0.56 + i * 0.065), w, k, size=56)
        cue(st, starts[i], "pop")
    gus(c, W * 0.18, H * 0.72, 0.8, talk=st.talk, t=st.T, mood="smile", arm="up", wave=st.t, brow=0.6)


PAINTERS = {"s006_hook": s006_hook, "s006_locator": s006_locator, "s006_rush": s006_rush, "s006_land": s006_land,
            "s006_move": s006_move, "s006_stats": s006_stats, "s006_wrap": s006_wrap}

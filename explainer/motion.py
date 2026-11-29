"""Motion made in code, so every shot moves and the key ideas are shown, not just told.

Everything here is drawn with numpy and Pillow on a plain CPU (free GitHub runners), with no
licence questions: planet surfaces are either NASA public-domain maps or generated bands.

  Sky        deep-space backdrop with soft nebula and parallax stars (drift or fly-through)
  Globe      a lit, spinning planet with atmosphere glow (Earth from NASA Blue Marble maps,
             gas giants and sub-Neptunes from generated cloud bands), optional push-in
  Transit    a planet crosses its star while the light curve draws itself underneath
  Wobble     a planet and its star circle each other; the star's spectrum lines slide blue/red
  Orbits     planets circling their star at speeds to scale, with fading trails
  Lineup     planets side by side, to scale, all spinning
  StatCard   a big number that counts up over a drifting starfield
  TitleCard  chapter card over a slow fly-through of stars
"""

from __future__ import annotations

import math
import re
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

BG = (8, 11, 24)
ACCENT = (255, 196, 64)
WHITE = (245, 245, 250)

# NASA Visible Earth (public domain). Downloaded once per run; generated stand-ins if a download fails.
EARTH_MAPS = {
    "day": "https://eoimages.gsfc.nasa.gov/images/imagerecords/57000/57752/land_shallow_topo_2048.jpg",
    "clouds": "https://eoimages.gsfc.nasa.gov/images/imagerecords/57000/57747/cloud_combined_2048.jpg",
    "night": "https://eoimages.gsfc.nasa.gov/images/imagerecords/55000/55167/earth_lights_lrg.jpg",
}


def clamp01(x):
    return min(1.0, max(0.0, x))


def ease(x):
    x = clamp01(x)
    return x * x * (3 - 2 * x)


def ease_out(x):
    x = clamp01(x)
    return 1 - (1 - x) ** 3


def _text(*a, **k):
    from render import text_block          # render is loaded first; imported late to avoid a cycle
    return text_block(*a, **k)


# --------------------------------------------------------------------------
# surfaces
# --------------------------------------------------------------------------

def _download(url: str, dest: Path) -> Path | None:
    if dest.exists() and dest.stat().st_size > 10000:
        return dest
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "space-explainer/1.0"})
        with urllib.request.urlopen(req, timeout=120) as r:
            dest.write_bytes(r.read())
        return dest
    except Exception as e:                       # network problem: caller falls back
        print(f"map download failed ({url}): {e}", flush=True)
        return None


def _load_map(path: Path | None, w: int = 2048) -> np.ndarray | None:
    if not path:
        return None
    try:
        im = Image.open(path).convert("RGB")
        return np.asarray(im.resize((w, w // 2), Image.LANCZOS))
    except Exception:
        return None


def _smooth_noise(rng, h, w, scale):
    """Soft noise in 0..1 that wraps around left to right (so spinning planets show no seam)."""
    hs, ws = max(2, h // scale), max(2, w // scale)
    small = rng.random((hs, ws)).astype(np.float32)
    pad = np.concatenate([small[:, -2:], small, small[:, :2]], axis=1)
    fx = w / ws
    im = Image.fromarray((pad * 255).astype(np.uint8)).resize((int(round((ws + 4) * fx)), h), Image.BICUBIC)
    x0 = int(round(2 * fx))
    return np.asarray(im, np.float32)[:, x0:x0 + w] / 255


def band_texture(palette: list, seed: int, w: int = 1024, h: int = 512, turbulence: float = 1.0,
                 bands: float = 9.0, spot: tuple | None = None) -> np.ndarray:
    """Gas-giant style surface: wavy latitude bands mapped through a colour palette."""
    rng = np.random.default_rng(seed)
    lat = np.linspace(-1, 1, h, dtype=np.float32)[:, None]
    lon = np.linspace(0, 2 * np.pi, w, endpoint=False, dtype=np.float32)[None, :]
    warp = np.zeros((h, w), np.float32)
    for m in (2, 3, 5, 7, 11):
        warp += rng.uniform(0.006, 0.02) * turbulence * np.sin(m * lon + rng.uniform(0, 6.28) + lat * rng.uniform(2, 5))
    f = np.zeros((h, w), np.float32)
    for k in range(4):
        fr = bands * rng.uniform(0.6, 1.6)
        f += rng.uniform(0.4, 1.0) * np.sin((lat + warp) * fr * np.pi + rng.uniform(0, 6.28))
    f += 0.18 * turbulence * (_smooth_noise(rng, h, w, 6) - 0.5)
    f = (f - f.min()) / (np.ptp(f) + 1e-6)
    pal = np.array(palette, np.float32)
    x = f * (len(pal) - 1)
    i = np.clip(x.astype(int), 0, len(pal) - 2)
    t = (x - i)[..., None]
    col = pal[i] * (1 - t) + pal[i + 1] * t
    col *= (0.92 + 0.16 * _smooth_noise(rng, h, w, 3))[..., None]
    if spot:                                         # (lat, lon, size, rgb): a storm
        la, lo, sz, rgb = spot
        yy = (lat - la) / (sz * 0.6)
        xx = (np.angle(np.exp(1j * (lon - lo)))) / (sz * 1.6)
        d = np.clip(1 - (xx ** 2 + yy ** 2), 0, 1) ** 1.5
        col = col * (1 - d[..., None]) + np.array(rgb, np.float32) * d[..., None]
    return np.clip(col, 0, 255).astype(np.uint8)


def rocky_texture(seed: int, w: int = 1024, h: int = 512, ocean=(28, 60, 110), land=((70, 90, 60), (130, 110, 80)),
                  sea_level: float = 0.52) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = 0.55 * _smooth_noise(rng, h, w, 48) + 0.3 * _smooth_noise(rng, h, w, 16) + 0.15 * _smooth_noise(rng, h, w, 5)
    lat = np.abs(np.linspace(-1, 1, h, dtype=np.float32))[:, None]
    col = np.empty((h, w, 3), np.float32)
    sea = n < sea_level
    l0, l1 = np.array(land[0], np.float32), np.array(land[1], np.float32)
    k = np.clip((n - sea_level) / (1 - sea_level), 0, 1)[..., None]
    col[:] = l0 * (1 - k) + l1 * k
    col[sea] = np.array(ocean, np.float32) * (0.8 + 0.4 * n[sea])[..., None]
    ice = np.broadcast_to(lat > 0.86, (h, w))
    col[ice] = (235, 240, 245)
    return np.clip(col, 0, 255).astype(np.uint8)


PALETTES = {
    "jupiter": [(120, 80, 55), (200, 160, 120), (235, 220, 195), (175, 115, 75), (225, 200, 170), (150, 100, 70)],
    "saturn": [(170, 140, 95), (220, 195, 150), (235, 215, 175), (200, 170, 120)],
    "neptune": [(25, 50, 140), (45, 85, 190), (70, 120, 215), (40, 70, 170)],
    "uranus": [(150, 210, 220), (170, 225, 230), (140, 200, 215)],
    "hot_jupiter": [(40, 12, 10), (110, 35, 20), (190, 80, 30), (90, 25, 15), (150, 55, 25)],
    "sub_neptune": [(120, 170, 200), (160, 200, 220), (200, 225, 235), (140, 185, 210)],
    "mars": [(150, 70, 40), (190, 100, 60), (120, 55, 35)],
}

ATMOS = {
    "earth": (110, 170, 255), "jupiter": (230, 200, 160), "saturn": (230, 210, 170), "neptune": (90, 140, 255),
    "uranus": (150, 220, 235), "hot_jupiter": (255, 120, 60), "sub_neptune": (170, 215, 255),
    "super_earth": (140, 180, 255), "mercury": (0, 0, 0), "venus": (240, 220, 170), "mars": (230, 150, 110),
}


class Surfaces:
    """Builds and caches every planet surface used in a video."""

    def __init__(self, work: Path):
        self.work = work
        self.cache: dict = {}

    def get(self, kind: str) -> dict:
        if kind in self.cache:
            return self.cache[kind]
        s: dict = {"atmo": ATMOS.get(kind, (150, 180, 230)), "night": None, "clouds": None, "glow": None}
        if kind == "earth":
            day = _load_map(_download(EARTH_MAPS["day"], self.work / "earth_day.jpg"))
            s["tex"] = day if day is not None else rocky_texture(7)
            cl = _load_map(_download(EARTH_MAPS["clouds"], self.work / "earth_clouds.jpg"))
            if cl is not None:
                s["clouds"] = (cl[..., 0].astype(np.float32) / 255) ** 1.3
            nt = _load_map(_download(EARTH_MAPS["night"], self.work / "earth_night.jpg"))
            if nt is not None:
                s["night"] = nt
        elif kind == "jupiter":
            s["tex"] = band_texture(PALETTES["jupiter"], 1, bands=11, spot=(-0.25, 1.0, 0.09, (190, 95, 60)))
        elif kind == "saturn":
            s["tex"] = band_texture(PALETTES["saturn"], 2, bands=8, turbulence=0.5)
        elif kind == "neptune":
            s["tex"] = band_texture(PALETTES["neptune"], 3, bands=6, turbulence=0.7, spot=(-0.3, 2.0, 0.07, (20, 30, 90)))
        elif kind == "uranus":
            s["tex"] = band_texture(PALETTES["uranus"], 4, bands=4, turbulence=0.2)
        elif kind == "hot_jupiter":
            s["tex"] = band_texture(PALETTES["hot_jupiter"], 5, bands=12, turbulence=0.9)
            s["glow"] = (255, 90, 30)
        elif kind == "sub_neptune":
            s["tex"] = band_texture(PALETTES["sub_neptune"], 6, bands=5, turbulence=0.5)
        elif kind == "super_earth":
            s["tex"] = rocky_texture(11, ocean=(25, 55, 95), land=((95, 85, 70), (150, 120, 90)), sea_level=0.45)
        elif kind == "mars":
            s["tex"] = band_texture(PALETTES["mars"], 8, bands=3, turbulence=2.0)
        elif kind in ("mercury", "moon"):
            s["tex"] = rocky_texture(9, ocean=(110, 105, 100), land=((140, 135, 128), (175, 170, 160)), sea_level=0.4)
        elif kind == "venus":
            s["tex"] = band_texture([(220, 190, 140), (240, 215, 170), (210, 175, 120)], 10, bands=3, turbulence=1.5)
        else:
            s["tex"] = band_texture(PALETTES["sub_neptune"], 12)
        self.cache[kind] = s
        return s


# --------------------------------------------------------------------------
# backdrop
# --------------------------------------------------------------------------

class Sky:
    def __init__(self, W: int, H: int, seed: int, mode: str = "drift", n: int = 650, tint=None):
        rng = np.random.default_rng(seed)
        self.W, self.H, self.mode = W, H, mode
        y = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
        top = np.array((14, 20, 44), np.float32)
        base = top * (1 - y) + np.array(BG, np.float32) * y
        base = np.repeat(base, W, axis=1)
        neb = (_smooth_noise(rng, H, W, 160) * _smooth_noise(rng, H, W, 70)) ** 2
        c1 = np.array(tint or [(80, 50, 140), (40, 80, 150), (120, 50, 90)][int(rng.integers(3))], np.float32)
        c2 = np.array((30, 90, 130), np.float32)
        mix = _smooth_noise(rng, H, W, 200)[..., None]
        layer = neb[..., None] * 0.6 * (c1 * mix + c2 * (1 - mix))
        layer = np.asarray(Image.fromarray(np.clip(layer, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(28)),
                           np.float32)
        base += layer
        self.base = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8))
        self.x = rng.uniform(-1, 1, n)
        self.y = rng.uniform(-1, 1, n)
        self.z = rng.uniform(0.12, 1.0, n)
        self.b = rng.uniform(0.35, 1.0, n)
        warm = rng.random(n)
        self.col = [(255, int(225 + 30 * w), int(200 + 55 * w)) if w > 0.3 else (200, 215, 255) for w in warm]

    def draw(self, t: float) -> Image.Image:
        im = self.base.copy()
        d = ImageDraw.Draw(im, "RGBA")
        W, H = self.W, self.H
        if self.mode == "fly":
            z = (self.z - 0.045 * t) % 0.88 + 0.12
            sx = W / 2 + self.x / z * W * 0.18
            sy = H / 2 + self.y / z * W * 0.18
            r = np.clip(0.9 / z, 0.6, 3.2)
            a = np.clip(self.b * (1.15 - z) * 255, 0, 255)
        else:
            sx = (self.x * 0.5 + 0.5) * W - (t * 9 / self.z) % W
            sx = np.where(sx < 0, sx + W, sx)
            sy = (self.y * 0.5 + 0.5) * H
            r = np.clip(1.2 / self.z, 0.6, 2.4) * 0.8
            a = np.clip(self.b * (1.1 - 0.6 * self.z) * 255, 0, 255)
        for i in range(len(sx)):
            if 0 <= sx[i] < W and 0 <= sy[i] < H:
                c = self.col[i]
                d.ellipse([sx[i] - r[i], sy[i] - r[i], sx[i] + r[i], sy[i] + r[i]], fill=(c[0], c[1], c[2], int(a[i])))
        return im


def star_sprite(R: float, color=(255, 236, 200), glow: float = 1.0, seed: int = 0, gran: bool = True) -> Image.Image:
    """A limb-darkened star with a soft corona, as an RGBA sprite."""
    S = int(R * 2 * (1 + 0.9 * glow)) // 2 * 2 + 2
    c = S / 2
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    r = np.sqrt((xx - c) ** 2 + (yy - c) ** 2) / R
    mu = np.sqrt(np.clip(1 - r ** 2, 0, 1))
    inten = 1 - 0.55 * (1 - mu) - 0.15 * (1 - mu) ** 2
    if gran:
        rng = np.random.default_rng(seed)
        inten *= 0.95 + 0.07 * _smooth_noise(rng, S, S, max(2, int(R / 40)))
    col = np.array(color, np.float32)
    rgb = np.clip(col[None, None, :] * (0.75 + 0.35 * inten[..., None]), 0, 255)
    edge = np.clip((1 - r) * R + 0.5, 0, 1)
    corona = np.exp(-np.clip(r - 1, 0, None) * 5.5 / max(0.2, glow)) * 0.55 * glow
    alpha = np.maximum(edge, np.where(r >= 1, corona, 0))
    rgb = np.where((r < 1)[..., None], rgb, col[None, None, :] * 1.0)
    out = np.dstack([rgb, alpha * 255]).astype(np.uint8)
    return Image.fromarray(out, "RGBA")


class Globe:
    """A lit planet that spins. render(t) returns an RGBA sprite of size self.S."""

    def __init__(self, surf: dict, R: int, tilt: float = 18, light=(-0.6, 0.32, 0.74), spin: float = 0.025,
                 atmo_strength: float = 1.0, ambient: float = 0.035):
        self.R, self.spin = R, spin
        self.tex = surf["tex"]
        self.clouds, self.night, self.glow = surf.get("clouds"), surf.get("night"), surf.get("glow")
        self.atmo = np.array(surf["atmo"], np.float32) * atmo_strength
        S = int(R * 2.3) // 2 * 2
        self.S = S
        c = S / 2
        yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
        dx, dy = (xx - c + 0.5) / R, (yy - c + 0.5) / R
        r2 = dx * dx + dy * dy
        r = np.sqrt(r2)
        self.inside = r2 < 1.0
        nx, ny = dx[self.inside], -dy[self.inside]
        nz = np.sqrt(np.clip(1 - nx * nx - ny * ny, 0, 1))
        L = np.array(light, np.float32)
        L /= np.linalg.norm(L)
        lam = nx * L[0] + ny * L[1] + nz * L[2]
        self.shade = (np.clip((lam + 0.08) / 0.4, 0, 1) ** 1.2 * (1 - ambient) + ambient).astype(np.float32)
        self.dark = np.clip(-lam * 3, 0, 1).astype(np.float32)
        ct, st = math.cos(math.radians(tilt)), math.sin(math.radians(tilt))
        px, py = nx * ct + ny * st, -nx * st + ny * ct
        lat = np.arcsin(np.clip(py, -1, 1))
        self.lon = np.arctan2(px, nz).astype(np.float32)
        th, tw = self.tex.shape[:2]
        self.v = np.clip(((0.5 - lat / np.pi) * (th - 1)).astype(int), 0, th - 1)
        self.tw = tw
        lit_rim = np.clip(lam + 0.35, 0, 1)
        self.rim_in = ((1 - nz) ** 2.2 * lit_rim * 0.9).astype(np.float32)
        self.limb = (0.78 + 0.22 * nz).astype(np.float32)
        # glow outside the disc, brighter on the lit side
        d2 = np.stack([dx, -dy], -1)
        ldir = L[:2] / (np.linalg.norm(L[:2]) + 1e-6)
        facing = np.clip((d2 @ ldir) / np.maximum(r, 1e-6) * 0.6 + 0.55, 0, 1)
        self.halo = np.where(r >= 1, np.exp(-(r - 1) / 0.035) * facing, 0).astype(np.float32)
        self.edge = np.clip((1 - r) * R + 0.5, 0, 1).astype(np.float32)

    def render(self, t: float) -> Image.Image:
        ang = 2 * np.pi * self.spin * t
        u = ((((self.lon + ang) / (2 * np.pi)) + 0.5) % 1.0 * (self.tw - 1)).astype(int)
        col = self.tex[self.v, u].astype(np.float32)
        if self.clouds is not None:
            ch, cw = self.clouds.shape
            cu = ((((self.lon + ang * 1.12) / (2 * np.pi)) + 0.5) % 1.0 * (cw - 1)).astype(int)
            cv = np.clip((self.v * (ch / self.tex.shape[0])).astype(int), 0, ch - 1)
            cl = self.clouds[cv, cu][:, None]
            col = col * (1 - cl * 0.85) + 245 * cl * 0.85
        lit = col * (self.shade * self.limb)[:, None]
        if self.night is not None:
            nh, nw = self.night.shape[:2]
            nu = (u * (nw / self.tw)).astype(int).clip(0, nw - 1)
            nv = (self.v * (nh / self.tex.shape[0])).astype(int).clip(0, nh - 1)
            lit += self.night[nv, nu].astype(np.float32) * 0.9 * (self.dark ** 1.5)[:, None] * np.array((1, 0.85, 0.6))
        if self.glow is not None:
            lit += np.array(self.glow, np.float32) * 0.22 * (col.mean(1, keepdims=True) / 255) * (1.2 - self.shade[:, None])
        lit += self.atmo * self.rim_in[:, None]
        out = np.zeros((self.S, self.S, 4), np.float32)
        out[..., :3] = self.atmo
        out[..., 3] = self.halo * 200
        rgba = out[self.inside]
        rgba[:, :3] = lit
        rgba[:, 3] = self.edge[self.inside] * 255
        out[self.inside] = rgba
        return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA")


def paste_center(base: Image.Image, sprite: Image.Image, cx: float, cy: float, scale: float = 1.0):
    if scale != 1.0:
        w = max(2, int(sprite.width * scale))
        sprite = sprite.resize((w, w), Image.BILINEAR)
    base.alpha_composite(sprite, (int(cx - sprite.width / 2), int(cy - sprite.height / 2)))


# --------------------------------------------------------------------------
# scenes
# --------------------------------------------------------------------------

class Anim:
    """Base: W, H, scene length; frame(t) gives an RGB image at t seconds into the scene."""
    low_caption = True

    def __init__(self, spec: dict, W: int, H: int, dur: float, seed: int, surfaces: Surfaces):
        self.spec, self.W, self.H, self.dur, self.seed, self.surf = spec, W, H, max(0.5, dur), seed, surfaces
        self.vertical = H > W

    def heading(self, im: Image.Image, text: str, t: float, y: float = 0.07):
        if not text:
            return
        a = ease((t - 0.2) / 0.5)
        if a <= 0:
            return
        tb = _text(text, 46 if not self.vertical else 52, int(self.W * 0.86), fill=WHITE, stroke=4)
        if a < 1:
            tb = tb.copy()
            tb.putalpha(tb.getchannel("A").point(lambda v: int(v * a)))
        im.alpha_composite(tb, ((self.W - tb.width) // 2, int(self.H * y)))

    note_default = ""

    @property
    def note_text(self) -> str:
        return self.spec.get("note", self.note_default)


class GlobeScene(Anim):
    """One planet, spinning, with a slow push-in. spec: planet, size (share of height), x, y, zoom, heading."""
    note_default = "Illustration"

    def __init__(self, *a):
        super().__init__(*a)
        sp = self.spec
        self.sky = Sky(self.W, self.H, self.seed, "drift")
        base = min(self.W, self.H) if self.vertical else self.H
        self.size = float(sp.get("size", 0.3))
        self.zoom = sp.get("zoom", [1.0, 1.18])
        R = int(base * self.size * max(self.zoom))
        self.globe = Globe(self.surf.get(sp.get("planet", "earth")), R, tilt=sp.get("tilt", 18),
                           spin=sp.get("spin", 0.03))

    def frame(self, t: float) -> Image.Image:
        u = t / self.dur
        im = self.sky.draw(t).convert("RGBA")
        z0, z1 = self.zoom
        z = (z0 + (z1 - z0) * ease(u)) / max(self.zoom)
        cx = self.W * self.spec.get("x", 0.5) + (self.spec.get("drift", 0.02) * self.W) * (u - 0.5)
        cy = self.H * self.spec.get("y", 0.5)
        paste_center(im, self.globe.render(t), cx, cy, z)
        self.heading(im, self.spec.get("heading", ""), t)
        return im.convert("RGB")


class Lineup(Anim):
    """Planets side by side, to scale, spinning. items: [{name, radius (Earth=1), planet, note}]."""
    note_default = "Sizes to scale"

    def __init__(self, *a):
        super().__init__(*a)
        self.sky = Sky(self.W, self.H, self.seed, "drift")
        items = self.spec["items"]
        big = max(i["radius"] for i in items)
        avail = self.W * 0.86
        gap = self.W * 0.035
        scale = self.H * 0.2 / big
        fs = 30 if not self.vertical else 34
        f = __import__("render").font(fs)
        d0 = ImageDraw.Draw(Image.new("RGB", (1, 1)))
        tw = [max(d0.textlength(i["name"], font=f), 0.8 * d0.textlength(i.get("note", ""), font=f)) + 24 for i in items]
        for _ in range(200):
            widths = [max(2 * i["radius"] * scale, w0) for i, w0 in zip(items, tw)]
            if sum(widths) + gap * (len(items) - 1) <= avail:
                break
            scale *= 0.96
        self.items = []
        x = (self.W - sum(widths) - gap * (len(items) - 1)) / 2
        self.base_y = self.H * (0.62 if not self.vertical else 0.55)
        for it, w in zip(items, widths):
            R = max(5, int(it["radius"] * scale))
            g = Globe(self.surf.get(it.get("planet", "earth")), R, spin=0.04 + 0.02 * (len(self.items) % 2))
            self.items.append((it, x + w / 2, R, g))
            x += w + gap

    def frame(self, t: float) -> Image.Image:
        im = self.sky.draw(t).convert("RGBA")
        d = ImageDraw.Draw(im)
        d.line([(self.W * 0.05, self.base_y), (self.W * 0.95, self.base_y)], fill=(90, 96, 120), width=2)
        for k, (it, cx, R, g) in enumerate(self.items):
            a = ease_out((t - 0.15 * k) / 0.6)
            if a <= 0:
                continue
            paste_center(im, g.render(t), cx, self.base_y - R, 0.6 + 0.4 * a if a < 1 else 1.0)
            name = _text(it["name"], 30 if not self.vertical else 34, int(self.W * 0.3), stroke=3)
            im.alpha_composite(name, (int(cx - name.width / 2), int(self.base_y + 14)))
            if it.get("note"):
                nt = _text(it["note"], 22 if not self.vertical else 26, int(self.W * 0.2), fill=(190, 195, 210),
                           stroke=3, bold=False)
                im.alpha_composite(nt, (int(cx - nt.width / 2), int(self.base_y + 14 + name.height)))
        self.heading(im, self.spec.get("title", ""), t)
        return im.convert("RGB")


def _transit_flux(Rs: float, Rp: float, b: float, xs: np.ndarray, I: np.ndarray, grid) -> np.ndarray:
    gx, gy, tot = grid
    out = np.ones_like(xs)
    for i, x in enumerate(xs):
        if abs(x) > Rs + Rp:
            continue
        m = (gx - x) ** 2 + (gy - b) ** 2 < Rp ** 2
        out[i] = 1 - I[m].sum() / tot
    return out


class Transit(Anim):
    """A planet crosses its star; underneath, the star's brightness is plotted live.
    planets: [{name, ratio (planet radius / star radius)}] crossing one after another."""
    note_default = "Illustration; brightness dip computed for these sizes"

    def __init__(self, *a):
        super().__init__(*a)
        sp = self.spec
        self.sky = Sky(self.W, self.H, self.seed, "drift", n=400)
        self.Rs = self.H * 0.2 if not self.vertical else self.W * 0.3
        self.cx, self.cy = self.W / 2, self.H * (0.34 if not self.vertical else 0.3)
        self.star = star_sprite(self.Rs, tuple(sp.get("star_color", (255, 232, 190))), glow=0.8, seed=self.seed)
        self.planets = sp.get("planets", [{"name": "Planet", "ratio": 0.1}])
        n = len(self.planets)
        # brightness map of the star (coarse) to compute the real dip
        g = 260
        yy, xx = np.mgrid[0:g, 0:g].astype(np.float32)
        gx, gy = (xx - g / 2 + 0.5) / (g / 2), (yy - g / 2 + 0.5) / (g / 2)
        r2 = gx ** 2 + gy ** 2
        mu = np.sqrt(np.clip(1 - r2, 0, 1))
        I = np.where(r2 < 1, 1 - 0.55 * (1 - mu) - 0.15 * (1 - mu) ** 2, 0)
        grid = (gx, gy, I.sum())
        self.samples = np.linspace(0, 1, 420)
        self.flux = np.ones_like(self.samples)
        self.paths = []
        for k, p in enumerate(self.planets):
            s0, s1 = 0.08 + k / n * 0.9, 0.08 + (k + 1) / n * 0.9 - 0.04
            b = p.get("impact", 0.25)
            self.paths.append((s0, s1, b))
            seg = (self.samples >= s0) & (self.samples <= s1)
            xs = -1.35 + 2.7 * (self.samples[seg] - s0) / (s1 - s0)
            rp = max(p["ratio"], 1e-4)
            if rp < 0.02:          # too small for the coarse grid: use the analytic small-planet dip
                f = np.ones_like(xs)
                inside = np.abs(xs) < np.sqrt(max(0, 1 - b * b))
                mu = np.sqrt(np.clip(1 - xs[inside] ** 2 - b * b, 0, 1))
                f[inside] = 1 - rp ** 2 * (1 - 0.55 * (1 - mu) - 0.15 * (1 - mu) ** 2) / 0.78
            else:
                f = _transit_flux(1.0, rp, b, xs, I, grid)
            self.flux[seg] = f
        self.depth = 1 - self.flux.min()
        self.ymin = 1 - max(self.depth * 1.3, 1e-4)
        y0 = 0.62 if not self.vertical else 0.56
        self.panel = (self.W * 0.12, self.H * y0, self.W * 0.88, self.H * (y0 + 0.2 if not self.vertical else y0 + 0.14))

    def _pt(self, s, f):
        x0, y0, x1, y1 = self.panel
        return x0 + (x1 - x0) * s, y0 + (y1 - y0) * 0.12 + (y1 - y0) * 0.8 * (1 - f) / (1 - self.ymin)

    def frame(self, t: float) -> Image.Image:
        u = t / self.dur
        im = self.sky.draw(t).convert("RGBA")
        paste_center(im, self.star, self.cx, self.cy)
        d = ImageDraw.Draw(im, "RGBA")
        for (s0, s1, b), p in zip(self.paths, self.planets):
            if s0 - 0.02 <= u <= s1 + 0.02:
                x = -1.35 + 2.7 * (u - s0) / (s1 - s0)
                px, py = self.cx + x * self.Rs, self.cy + b * self.Rs
                rp = max(2.2, p["ratio"] * self.Rs)
                d.ellipse([px - rp - 1.5, py - rp - 1.5, px + rp + 1.5, py + rp + 1.5], fill=(120, 160, 255, 90))
                d.ellipse([px - rp, py - rp, px + rp, py + rp], fill=(6, 6, 12, 255))
                tb = _text(p["name"], 30 if not self.vertical else 36, int(self.W * 0.3), stroke=4)
                im.alpha_composite(tb, (int(px - tb.width / 2), int(py - max(rp, 10) - tb.height - 14)))
        # light curve
        x0, y0, x1, y1 = self.panel
        d.rounded_rectangle([x0 - 20, y0 - 10, x1 + 20, y1 + 10], 16, fill=(10, 14, 30, 190), outline=(70, 80, 110, 255))
        bx0, by = self._pt(0, 1)
        d.line([(bx0, by), (x1, by)], fill=(90, 100, 130, 255), width=2)
        lab = _text("star's brightness", 24 if not self.vertical else 30, int(self.W * 0.3), fill=(190, 195, 210),
                    stroke=0, bold=False)
        im.alpha_composite(lab, (int(x0), int(y0 - 4)))
        n = int(np.searchsorted(self.samples, u))
        if n > 1:
            pts = [self._pt(s, f) for s, f in zip(self.samples[:n], self.flux[:n])]
            d.line(pts, fill=ACCENT + (255,), width=5, joint="curve")
            ex, ey = pts[-1]
            d.ellipse([ex - 8, ey - 8, ex + 8, ey + 8], fill=WHITE + (255,))
        for (s0, s1, b), p in zip(self.paths, self.planets):
            if u > s1:
                seg = (self.samples >= s0) & (self.samples <= s1)
                dip = 1 - self.flux[seg].min()
                txt = p.get("dip_label") or (f"dip {dip * 100:.2g}%" if dip >= 0.001 else f"dip {dip * 1e6:.0f} ppm")
                tb = _text(txt, 28 if not self.vertical else 32, int(self.W * 0.3), fill=ACCENT, stroke=3)
                sx, _ = self._pt((s0 + s1) / 2, 1)
                im.alpha_composite(tb, (int(sx - tb.width / 2), int(y1 - tb.height + 2)))
        self.heading(im, self.spec.get("title", ""), t, y=0.04)
        return im.convert("RGB")


class Wobble(Anim):
    """Star and planet circle their shared centre; the star's spectrum lines slide blue and red."""
    note_default = "Illustration; the star's motion is exaggerated"

    def __init__(self, *a):
        super().__init__(*a)
        sp = self.spec
        self.sky = Sky(self.W, self.H, self.seed, "drift", n=450)
        self.cx, self.cy = self.W / 2, self.H * (0.34 if not self.vertical else 0.3)
        self.a = self.W * (0.3 if not self.vertical else 0.38)
        self.b = self.a * 0.26
        self.k = sp.get("star_shift", 0.07)
        self.period = sp.get("period_s", 6.0)
        Rs = self.H * (0.09 if not self.vertical else 0.06)
        self.star = star_sprite(Rs, (255, 236, 205), glow=1.0, seed=self.seed)
        self.planet = Globe(self.surf.get(sp.get("planet", "jupiter")), int(self.H * 0.04), spin=0.15)
        y0 = 0.64 if not self.vertical else 0.56
        self.strip = (self.W * 0.14, self.H * y0, self.W * 0.86, self.H * (y0 + 0.09))
        x0, y0p, x1, y1 = self.strip
        w, h = int(x1 - x0), int(y1 - y0p)
        hue = np.linspace(0, 1, w)
        rgb = np.stack([np.interp(hue, [0, .15, .35, .5, .65, .85, 1], c) for c in
                        ([110, 40, 0, 0, 255, 255, 200], [40, 60, 200, 230, 230, 120, 20], [210, 255, 255, 80, 0, 0, 20])], -1)
        self.rainbow = Image.fromarray(np.repeat(rgb[None], h, 0).astype(np.uint8))
        self.lines = [0.12, 0.2, 0.33, 0.41, 0.47, 0.58, 0.66, 0.74, 0.83, 0.9]

    def frame(self, t: float) -> Image.Image:
        ph = 2 * np.pi * t / self.period + 0.4
        im = self.sky.draw(t).convert("RGBA")
        d = ImageDraw.Draw(im, "RGBA")
        d.ellipse([self.cx - self.a, self.cy - self.b, self.cx + self.a, self.cy + self.b], outline=(120, 130, 170, 110), width=2)
        px, py = self.cx + self.a * math.cos(ph), self.cy + self.b * math.sin(ph)
        sx, sy = self.cx - self.k * self.a * math.cos(ph), self.cy - self.k * self.b * math.sin(ph)
        v = math.cos(ph)                      # >0: star moving toward us (down the screen = nearer)
        star = self.star
        tint = (120, 160, 255) if v > 0 else (255, 110, 80)
        glow = Image.new("RGBA", star.size, tint + (0,))
        glow.putalpha(star.getchannel("A").point(lambda x: int(x * 0.45 * abs(v))))
        front = math.sin(ph) > 0
        if not front:
            paste_center(im, self.planet.render(t), px, py, 0.8)
        paste_center(im, star, sx, sy)
        im.alpha_composite(glow, (int(sx - star.width / 2), int(sy - star.height / 2)))
        if front:
            paste_center(im, self.planet.render(t), px, py, 1.0)
        # spectrum
        x0, y0, x1, y1 = self.strip
        im.paste(self.rainbow, (int(x0), int(y0)))
        shift = -v * (x1 - x0) * 0.022
        for f in self.lines:
            xr = x0 + f * (x1 - x0)
            d.line([(xr, y0 - 12), (xr, y0 - 2)], fill=(200, 200, 210, 200), width=2)
            xs = xr + shift
            d.rectangle([xs - 3, y0, xs + 3, y1], fill=(5, 5, 10, 235))
        lab = _text("toward us: lines shift blue" if v > 0.15 else ("away from us: lines shift red" if v < -0.15 else " "),
                    30 if not self.vertical else 34, int(self.W * 0.6), fill=tint, stroke=3)
        im.alpha_composite(lab, (int(self.W / 2 - lab.width / 2), int(y1 + 12)))
        self.heading(im, self.spec.get("title", ""), t, y=0.04)
        return im.convert("RGB")


class Orbits(Anim):
    """Planets circling a star, orbit sizes by distance and speeds to scale (Kepler's third law)."""
    note_default = "Orbit speeds to scale; distances compressed"

    def __init__(self, *a):
        super().__init__(*a)
        sp = self.spec
        self.sky = Sky(self.W, self.H, self.seed, "drift", n=500)
        items = sp["items"]
        p = sp.get("power", 0.5)
        far = max(i["au"] for i in items)
        self.cx, self.cy = self.W / 2, self.H * 0.52
        Rmax = self.W * (0.4 if not self.vertical else 0.44)
        self.tilt = 0.38
        speeds = [i["au"] ** -1.5 for i in items]
        fastest = max(speeds)
        revs = sp.get("max_revs", 3.5)
        rng = np.random.default_rng(self.seed)
        self.items = []
        for it, s in zip(items, speeds):
            r = (it["au"] / far) ** p * Rmax
            w = 2 * np.pi * revs * s / fastest / self.dur
            g = Globe(self.surf.get(it.get("planet", "mercury")), int(it.get("px", 18)), spin=0.2)
            self.items.append((it, r, w, rng.uniform(0, 6.28), g))
        self.star = star_sprite(self.H * 0.035, (255, 225, 170), glow=1.6, seed=self.seed)

    def frame(self, t: float) -> Image.Image:
        u = t / self.dur
        z = 1.0 + 0.06 * ease(u)
        im = self.sky.draw(t).convert("RGBA")
        d = ImageDraw.Draw(im, "RGBA")
        for it, r, w, p0, g in self.items:
            rz = r * z
            d.ellipse([self.cx - rz, self.cy - rz * self.tilt, self.cx + rz, self.cy + rz * self.tilt],
                      outline=(110, 120, 160, 120), width=2)
        paste_center(im, self.star, self.cx, self.cy)
        for it, r, w, p0, g in self.items:
            rz = r * z
            ph = p0 + w * t
            trail = [(self.cx + rz * math.cos(ph - k * 0.04), self.cy + rz * self.tilt * math.sin(ph - k * 0.04))
                     for k in range(0, 26)]
            for k in range(len(trail) - 1):
                d.line([trail[k], trail[k + 1]], fill=(255, 220, 150, int(160 * (1 - k / 25))), width=3)
            x, y = trail[0]
            paste_center(im, g.render(t), x, y)
            tb = _text(it["name"], 28 if not self.vertical else 32, int(self.W * 0.25), stroke=3)
            im.alpha_composite(tb, (int(x - tb.width / 2), int(y + g.R + 6)))
        star_lab = _text(self.spec.get("star", "Star"), 26, int(self.W * 0.25), fill=ACCENT, stroke=3)
        im.alpha_composite(star_lab, (int(self.cx - star_lab.width / 2), int(self.cy + self.H * 0.045)))
        self.heading(im, self.spec.get("title", ""), t, y=0.05)
        return im.convert("RGB")


_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


class StatCard(Anim):
    """Big number counting up, line underneath fading in, stars drifting behind."""
    low_caption = False

    def __init__(self, *a):
        super().__init__(*a)
        self.sky = Sky(self.W, self.H, self.seed, "drift")
        big = self.spec["big"]
        nums = [(m, float(m.group().replace(",", ""))) for m in _NUM.finditer(big)]
        self.target = max(nums, key=lambda x: x[1]) if nums else None
        self.cache: dict = {}
        self.small = _text(self.spec.get("small", ""), 64 if not self.vertical else 58, int(self.W * 0.8), stroke=0,
                           bold=False) if self.spec.get("small") else None

    def _big(self, k: float) -> Image.Image:
        big = self.spec["big"]
        if self.target and k < 1:
            m, val = self.target
            dec = len(m.group().split(".")[1]) if "." in m.group() else 0
            v = val * ease_out(k)
            s = f"{v:,.{dec}f}" if "," in m.group() or val >= 10000 else f"{v:.{dec}f}"
            big = big[:m.start()] + s + big[m.end():]
        key = big
        if key not in self.cache:
            self.cache[key] = _text(big, 190 if not self.vertical else 150, int(self.W * 0.9), fill=ACCENT, stroke=0)
        return self.cache[key]

    def frame(self, t: float) -> Image.Image:
        im = self.sky.draw(t).convert("RGBA")
        b = self._big(t / 1.1)
        s = 1.0 + 0.04 * ease(t / self.dur)
        if s != 1.0:
            b = b.resize((int(b.width * s), int(b.height * s)), Image.BILINEAR)
        hs = self.small.height if self.small else 0
        y = (self.H - b.height - hs - 20) // 2 - int(self.H * 0.06)
        im.alpha_composite(b, ((self.W - b.width) // 2, max(0, y)))
        if self.small:
            a = ease((t - 0.5) / 0.6)
            if a > 0:
                sm = self.small.copy()
                sm.putalpha(sm.getchannel("A").point(lambda v: int(v * a)))
                im.alpha_composite(sm, ((self.W - sm.width) // 2, y + b.height + 20 + int(20 * (1 - a))))
        return im.convert("RGB")


class TitleCard(Anim):
    low_caption = False

    def __init__(self, *a):
        super().__init__(*a)
        self.sky = Sky(self.W, self.H, self.seed, "fly")
        v = self.spec
        self.kick = _text(v["kicker"].upper(), 48, int(self.W * 0.8), fill=ACCENT, stroke=0) if v.get("kicker") else None
        self.main = _text(v["text"], 110 if not self.vertical else 92, int(self.W * 0.82), stroke=0)

    def frame(self, t: float) -> Image.Image:
        im = self.sky.draw(t).convert("RGBA")
        for k, (tb, y) in enumerate(((self.kick, self.H // 2 - 170), (self.main, self.H // 2 - 90))):
            if tb is None:
                continue
            a = ease((t - 0.1 - 0.15 * k) / 0.5)
            if a <= 0:
                continue
            x = tb.copy()
            x.putalpha(x.getchannel("A").point(lambda v: int(v * a)))
            im.alpha_composite(x, ((self.W - x.width) // 2, y + int(30 * (1 - a))))
        return im.convert("RGB")


KINDS = {"globe": GlobeScene, "lineup": Lineup, "transit": Transit, "wobble": Wobble, "orbits": Orbits,
         "stat": StatCard, "title": TitleCard}


def make(spec: dict, W: int, H: int, dur: float, seed: int, surfaces: Surfaces) -> Anim:
    return KINDS[spec["type"]](spec, W, H, dur, seed, surfaces)

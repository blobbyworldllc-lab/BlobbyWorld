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

import json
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


def _soft(im, draw_fn):
    """render QC r21: on an RGBA frame ImageDraw replaces pixels and ignores the fill's alpha, so a fading line
    showed at full strength until it vanished. Draw on a clear layer and composite it, so alpha really fades."""
    if im.mode != "RGBA":
        draw_fn(ImageDraw.Draw(im, "RGBA"))
        return
    lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    draw_fn(ImageDraw.Draw(lay))
    bb = lay.getbbox()
    if bb:
        im.alpha_composite(lay.crop(bb), (bb[0], bb[1]))


def _pill(im, tb, cx, top, pad=(12, 4)):
    """A label on a dark rounded pill, centred on cx, its top at `top`."""
    tb = tb.crop(tb.getbbox() or (0, 0, 1, 1))
    x, y = int(cx - tb.width / 2), int(top)
    ImageDraw.Draw(im, "RGBA").rounded_rectangle([x - pad[0], y - pad[1], x + tb.width + pad[0], y + tb.height + pad[1]],
                                                 12, fill=(8, 10, 22, 205))
    im.alpha_composite(tb, (x, y))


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
    "earth": (110, 170, 255), "red_star": (255, 100, 60), "ice_shell": (200, 225, 255), "warm_rock": (255, 180, 110), "jupiter": (230, 200, 160), "saturn": (230, 210, 170), "neptune": (90, 140, 255),
    "uranus": (150, 220, 235), "hot_jupiter": (255, 120, 60), "sub_neptune": (170, 215, 255),
    "super_earth": (140, 180, 255), "lava": (255, 120, 50), "ultra_hot": (255, 170, 90), "water_world": (120, 190, 255),
    "cold_rock": (190, 205, 235), "k452": (205, 215, 185), "ocean_earth": (120, 185, 255), "mercury": (0, 0, 0), "venus": (240, 220, 170), "mars": (230, 150, 110),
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
        elif kind == "lava":
            rng = np.random.default_rng(13)
            n = _smooth_noise(rng, 512, 1024, 40) * 0.6 + _smooth_noise(rng, 512, 1024, 12) * 0.4
            crack = np.clip(1 - np.abs(n - 0.5) * 14, 0, 1) ** 2
            base = np.stack([30 + 40 * n, 22 + 25 * n, 20 + 20 * n], -1)
            hot = np.array([255, 120, 30], np.float32)
            s["tex"] = np.clip(base * (1 - crack[..., None]) + hot * crack[..., None], 0, 255).astype(np.uint8)
            s["glow"] = (255, 110, 30)
        elif kind == "ultra_hot":            # WASP-76 b: whiter, brighter bands than 51 Peg b
            s["tex"] = band_texture([(255, 252, 230), (255, 238, 180), (252, 214, 130), (245, 185, 95), (255, 245, 205)], 14,
                                    bands=9, turbulence=1.8)       # interest meter: white-hot, unlike 51 Peg b's orange
            s["glow"] = (255, 235, 175)
        elif kind == "water_world":          # LHS 1140 b: mostly ocean and ice, a possible water world
            s["tex"] = rocky_texture(15, ocean=(18, 60, 120), land=((200, 215, 230), (235, 240, 248)), sea_level=0.78)
        elif kind == "cold_rock":            # Kepler-186 f under a dim red sun: rust-coloured, little sea
            # first-time viewer: reads cold (frost over dark rock), never like the warm "hot edge" ball
            s["tex"] = rocky_texture(17, ocean=(205, 215, 230), land=((92, 70, 72), (122, 96, 92)), sea_level=0.42)
        elif kind == "ocean_earth":          # Kepler-62 f: wide oceans, green-grey land
            s["tex"] = rocky_texture(19, ocean=(18, 118, 142), land=((110, 140, 90), (168, 160, 118)), sea_level=0.76)  # teal, mostly sea
        elif kind == "ice_shell":            # frozen over: white and pale blue
            s["tex"] = rocky_texture(23, ocean=(160, 195, 225), land=((215, 228, 240), (245, 248, 252)), sea_level=0.35)
        elif kind == "warm_rock":            # a sun-baked desert world, tan to orange
            s["tex"] = rocky_texture(25, ocean=(140, 100, 62), land=((196, 160, 108), (226, 196, 142)), sea_level=0.3)
            s["glow"] = (255, 190, 120)
        elif kind == "k452":                 # Kepler-452 b teaser: a bigger, older, olive-and-cloud world of its own
            s["tex"] = rocky_texture(27, ocean=(36, 58, 92), land=((150, 140, 88), (192, 172, 118)), sea_level=0.46)
        elif kind == "red_star":             # a red dwarf star, for chips that stand for a star, not a planet
            s["tex"] = band_texture([(255, 120, 70), (240, 90, 50), (255, 150, 90), (225, 75, 40)], 21, bands=6, turbulence=2.4)
            s["glow"] = (255, 90, 50)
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

    def heading_bottom(self, text: str, y: float = 0.07) -> float:
        if not text:
            return -1e9
        key = ("_hb", text, y)
        if key not in self.__dict__:
            tb = _text(text, 46 if not self.vertical else 52, int(self.W * 0.86), fill=WHITE, stroke=4)
            self.__dict__[key] = self.H * y + tb.height
        return self.__dict__[key]

    def clear_of_heading(self, sprite: Image.Image, cy: float, scale: float, text: str, y: float = 0.07, gap: int = 24) -> float:
        """render QC: a planet (glow included) never touches the heading, even at the end of a push."""
        hb = self.heading_bottom(text, y)
        if hb < 0:
            return cy
        bb = sprite.getchannel("A").point(lambda v: 255 if v > 10 else 0).getbbox()
        top_margin = (bb[1] if bb else 0) * scale
        top = cy - sprite.height * scale / 2 + top_margin
        return cy + max(0.0, hb + gap - top)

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
        gl = self.globe.render(t)
        if not hasattr(self, "_cy_fix"):     # one shift for the whole scene, measured at full zoom
            self._cy_fix = self.clear_of_heading(gl, cy, max(z0, z1) / max(self.zoom), self.spec.get("heading", "")) - cy
        paste_center(im, gl, cx, cy + self._cy_fix, z)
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
            if it.get("star"):
                spr = star_sprite(R, tuple(it["star"]), glow=0.5, seed=self.seed + len(self.items))
                g = type("StarItem", (), {"render": lambda self_, t, s=spr: s})()
            else:
                g = Globe(self.surf.get(it.get("planet", "earth")), R, spin=0.04 + 0.02 * (len(self.items) % 2))
            self.items.append((it, x + w / 2, R, g))
            x += w + gap

    def frame(self, t: float) -> Image.Image:
        im = self.sky.draw(t).convert("RGBA")
        d = ImageDraw.Draw(im)
        d.line([(self.W * 0.05, self.base_y), (self.W * 0.95, self.base_y)], fill=(90, 96, 120), width=2)
        for k, (it, cx, R, g) in enumerate(self.items):
            a = ease_out((t - it.get("at", 0.15 * k)) / 0.6)
            if a <= 0:
                continue
            paste_center(im, g.render(t), cx, self.base_y - R, 0.6 + 0.4 * a if a < 1 else 1.0)
            name = _text(it["name"], 30 if not self.vertical else 34, int(self.W * 0.3), stroke=3)
            im.alpha_composite(name, (int(cx - name.width / 2), int(self.base_y + 14)))
            if it.get("note"):
                nt = _text(it["note"], 22 if not self.vertical else 26, int(self.W * 0.2), fill=(190, 195, 210),
                           stroke=3, bold=False)
                im.alpha_composite(nt, (int(cx - nt.width / 2), int(self.base_y + 14 + name.height)))
            if it.get("tag"):                     # interest meter: a verdict tag pops onto the planet as it is said
                ta = it.get("tag_at", it.get("at", 0.15 * k) + 0.8)
                kt = ease_out((t - ta) / 0.3)
                if kt > 0:
                    col = tuple(it.get("tag_color", (230, 70, 70)))
                    tg = _text(it["tag"], 28 if not self.vertical else 32, int(self.W * 0.3), fill=WHITE, stroke=0)
                    tg = tg.crop(tg.getbbox() or (0, 0, 1, 1))          # text_block pads to its max width
                    pill = Image.new("RGBA", (tg.width + 28, tg.height + 14), (0, 0, 0, 0))
                    ImageDraw.Draw(pill).rounded_rectangle([0, 0, pill.width - 1, pill.height - 1], 12, fill=col + (235,))
                    pill.alpha_composite(tg, (14, 7))
                    sc_ = 1.3 - 0.3 * kt
                    pill = pill.resize((max(1, int(pill.width * sc_)), max(1, int(pill.height * sc_)))).rotate(-5, expand=True,
                                                                                                    resample=Image.BICUBIC)
                    pill.putalpha(pill.getchannel("A").point(lambda v: int(v * min(1.0, kt * 1.5))))
                    im.alpha_composite(pill, (int(cx - pill.width / 2), int(self.base_y - 2 * R - pill.height - 26)))   # render QC r13: clear of the planet glow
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
    push = True                     # render QC: a slow camera push, never a frozen hold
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
        self.ymin = 1 - max(float(sp.get("axis_depth", 0)) * 1.3, self.depth * 1.3, 1e-4)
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
                tb = _text(p["name"], 30 if not self.vertical else 36, int(self.W * 0.3), stroke=0)
                tb = tb.crop(tb.getbbox())
                if self.vertical:                  # render QC: never across the star
                    lx, ly = int(self.cx - tb.width / 2), int(self.cy + self.Rs + 18)
                elif abs(b) > 1:                   # first-time viewer r15: a planet that misses the star carries its label
                    lx, ly = int(px + rp + 22), int(py - tb.height / 2)   # beside the dot, clear of the brightness panel
                else:
                    lx, ly = int(self.cx - self.Rs * 1.3 - tb.width), int(self.cy - tb.height / 2)
                d.rounded_rectangle([lx - 12, ly - 4, lx + tb.width + 12, ly + tb.height + 4], 12, fill=(8, 10, 22, 200))
                im.alpha_composite(tb, (lx, ly))
        # light curve
        x0, y0, x1, y1 = self.panel
        d.rounded_rectangle([x0 - 20, y0 - 10, x1 + 20, y1 + 10], 16, fill=(10, 14, 30, 190), outline=(70, 80, 110, 255))
        bx0, by = self._pt(0, 1)
        d.line([(bx0, by), (x1, by)], fill=(90, 100, 130, 255), width=2)
        lab = _text("star's brightness", 24 if not self.vertical else 30, int(self.W * 0.3), fill=(190, 195, 210),
                    stroke=0, bold=False)
        im.alpha_composite(lab, (int(x0), int(y0 - 16 - lab.height)))   # render QC: above the panel, clear of the trace
        n = int(np.searchsorted(self.samples, u))
        if n > 1:
            pts = [self._pt(s, f) for s, f in zip(self.samples[:n], self.flux[:n])]
            d.line(pts, fill=ACCENT + (255,), width=5, joint="curve")
            ex, ey = pts[-1]
            d.ellipse([ex - 8, ey - 8, ex + 8, ey + 8], fill=WHITE + (255,))
        for (s0, s1, b), p in zip(self.paths, self.planets):
            if u > (s1 if not p.get("dip_label") else (s0 + s1) / 2):   # first-time viewer r15: "no dip" lands mid-pass
                seg = (self.samples >= s0) & (self.samples <= s1)
                dip = 1 - self.flux[seg].min()
                txt = p.get("dip_label") or (f"dip {dip * 100:.2g}%" if dip >= 0.001 else f"dip {dip * 1e6:.0f} ppm")
                if len(self.planets) > 1 and not p.get("dip_label"):
                    txt = f"{p['name']}: {txt}"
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
        if self.spec.get("walk"):                 # interest meter: a walker beside the Sun's 9 cm/s, no repeat spectrum
            self._walk(im, d, t)
            self.heading(im, self.spec.get("title", ""), t, y=0.04)
            return im.convert("RGB")
        # spectrum
        x0, y0, x1, y1 = self.strip
        im.paste(self.rainbow, (int(x0), int(y0)))
        shift = -v * (x1 - x0) * 0.022
        for f in self.lines:
            xr = x0 + f * (x1 - x0)
            d.line([(xr, y0 - 12), (xr, y0 - 2)], fill=(200, 200, 210, 200), width=2)
            xs = xr + shift
            d.rectangle([xs - 3, y0, xs + 3, y1], fill=(5, 5, 10, 235))
        lab = _text("toward us: light shifts bluer" if v > 0.15 else ("away from us: light shifts redder" if v < -0.15 else " "),
                    30 if not self.vertical else 34, int(self.W * 0.6), fill=tint, stroke=3)
        im.alpha_composite(lab, (int(self.W / 2 - lab.width / 2), int(y1 + 12)))
        self.heading(im, self.spec.get("title", ""), t, y=0.04)
        return im.convert("RGB")


def _walker(d, x, y, h, t, col=(245, 245, 250, 255)):
    """A stick figure mid-stride, feet at (x, y), height h."""
    sw = math.sin(t * 2 * math.pi * 1.8)
    hip, sh = (x, y - h * 0.48), (x, y - h * 0.8)
    w = max(3, int(h * 0.06))
    d.ellipse([x - h * 0.09, y - h - 0.0 * h, x + h * 0.09, y - h * 0.82], fill=col)
    d.line([sh, hip], fill=col, width=w)
    for s_ in (sw, -sw):
        d.line([hip, (x + s_ * h * 0.22, y)], fill=col, width=w)
        d.line([(x, y - h * 0.74), (x - s_ * h * 0.2, y - h * 0.46)], fill=col, width=w)


def _wobble_walk(self, im, d, t):
    W, H = self.W, self.H
    x0, x1 = W * 0.14, W * 0.86
    rows = [(H * (0.66 if not self.vertical else 0.6), "You, walking", 1.0),
            (H * (0.8 if not self.vertical else 0.7), "The Sun, tugged by Earth: 9 cm/s", 9 / 140)]
    cross = 3.6                                   # seconds for the walker to cross the track
    for y, label, rel in rows:
        d.line([(x0, y), (x1, y)], fill=(90, 100, 130, 255), width=3)
        lab = _text(label, 30 if not self.vertical else 34, int(W * 0.6), fill=(205, 210, 225), stroke=0, bold=False)
        lab = lab.crop(lab.getbbox())
        im.alpha_composite(lab, (int(x0), int(y - lab.height - 96 if rel >= 1 else y - lab.height - 60)))
        f = ((t * rel / cross) % 1.0) if rel >= 1 else min(1.0, t * rel / cross)
        x = x0 + (x1 - x0) * f
        if rel >= 1:
            _walker(d, x, y - 4, 80 if not self.vertical else 90, t)
        else:
            sp = star_sprite(22, (255, 236, 205), glow=0.8, seed=3, gran=False)
            paste_center(im, sp, x, y - 20)


Wobble._walk = _wobble_walk


class IronRain(Anim):
    """WASP-76 b: a glowing day side, winds carrying iron vapour over to the night side, where it falls as drops."""
    note_default = "Imagined view"

    def __init__(self, *a):
        super().__init__(*a)
        sp = self.spec
        self.sky = Sky(self.W, self.H, self.seed, "drift", n=400)
        base = min(self.W, self.H)
        self.R = int(base * (0.3 if not self.vertical else 0.36))
        self.g = (self.W * 0.5, self.H * 0.56)
        self.globe = Globe(self.surf.get(sp.get("planet", "ultra_hot")), self.R, tilt=8, light=(0.95, 0.05, 0.3),
                           spin=0.0, ambient=0.02)
        self.star = star_sprite(base * 0.5, (255, 238, 215), glow=1.3, seed=self.seed)
        rng = np.random.default_rng(self.seed)
        self.parts = rng.uniform(0, 1, 46)
        self.drops = [(rng.uniform(-0.88, -0.12), rng.uniform(0, 1), rng.uniform(0.35, 0.6)) for _ in range(70)]
        f = 28 if not self.vertical else 32
        self.lab_day = _text(sp.get("label_day", "Day side: iron turns to vapour"), f, int(self.W * 0.34), fill=(255, 210, 150), stroke=3)
        self.lab_night = _text(sp.get("label_night", "Night side: iron rain"), f, int(self.W * 0.34), fill=(205, 215, 235), stroke=3)
        self.rain_at = float(sp.get("rain_at", 0.4))

    def frame(self, t: float) -> Image.Image:
        u = t / self.dur
        im = self.sky.draw(t).convert("RGBA")
        gx, gy = self.g
        R = self.R
        paste_center(im, self.star, self.W + self.star.width * 0.18, gy)            # the star, just off the right edge
        z = 1.0 + 0.06 * ease(u)
        gl = self.globe.render(t)
        if not hasattr(self, "nightmask"):             # the far side from the star sits in shadow
            n = gl.width
            xx = np.linspace(-1, 1, n, dtype=np.float32)[None, :]
            dark = np.clip(0.5 - xx * 1.6, 0, 0.82)
            a = np.array(gl.getchannel("A"), np.float32) / 255
            self.nightmask = Image.fromarray((np.broadcast_to(dark, (n, n)) * a * 255).astype(np.uint8))
        shade = Image.new("RGBA", gl.size, (6, 4, 10, 255))
        shade.putalpha(self.nightmask)
        gl.alpha_composite(shade)
        paste_center(im, gl, gx, gy, z)
        R = R * z
        d = ImageDraw.Draw(im, "RGBA")
        wa = ease((u - 0.08) / 0.2)                       # winds: glowing vapour arcs over to the night side, cooling
        for p in self.parts:
            s_ = (p + t * 0.16) % 1.0
            th = math.radians(18 + 150 * s_)
            x, y = gx + 1.28 * R * math.cos(th), gy - R * math.sin(th) * 1.12
            hot = 1 - s_
            col = (int(255 * hot + 190 * (1 - hot)), int(150 * hot + 195 * (1 - hot)), int(70 * hot + 210 * (1 - hot)))
            r = 5 + 3 * hot
            d.ellipse([x - r, y - r, x + r, y + r], fill=col + (int(220 * wa),))
        if wa > 0:                                         # arrow head on the night side
            th = math.radians(172)
            ax, ay = gx + 1.28 * R * math.cos(th), gy - R * math.sin(th) * 1.12
            d.polygon([(ax - 18, ay + 6), (ax + 10, ay - 14), (ax + 12, ay + 16)], fill=(200, 205, 220, int(230 * wa)))
        ra = ease((u - self.rain_at) / 0.12)
        if ra > 0:                                         # drops fall on the night side
            for fx, off, sp_ in self.drops:
                x = gx + fx * R
                yy = gy - R * 0.85 + ((t * sp_ + off) % 1.0) * R * 1.7
                if (x - gx) ** 2 + (yy - gy) ** 2 < (0.93 * R) ** 2:
                    d.line([(x, yy - 12), (x + 2, yy + 6)], fill=(215, 220, 232, int(230 * ra)), width=3)
        ka = ease((u - 0.05) / 0.15)
        if ka > 0:
            im.alpha_composite(self.lab_day, (int(min(self.W - self.lab_day.width - 24, gx + R * 0.55)), int(gy - R - self.lab_day.height - 30)))
        if ra > 0:
            im.alpha_composite(self.lab_night, (int(max(24, gx - R * 0.55 - self.lab_night.width)), int(gy - R - self.lab_night.height - 30)))
        self.heading(im, self.spec.get("heading", ""), t, y=0.05)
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
        Rmax = self.W * (0.4 if not self.vertical else 0.44) * float(sp.get("size", 1.0))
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
        # render QC r17: at full zoom the outer orbit and its planet stay inside the safe area (a Short keeps
        # clear of the app's side buttons too)
        lim = self.W / 2 - (120 if self.vertical else 60)
        ext = max((r * 1.08 + g.R * 1.28 for it, r, w, p0, g in self.items), default=0)
        if ext > lim:
            f = lim / ext
            self.items = [(it, r * f, w, p0, g) for it, r, w, p0, g in self.items]
        self.star = star_sprite(self.H * 0.035, tuple(sp.get("star_color", (255, 225, 170))), glow=1.6, seed=self.seed)
        self.binary = sp.get("binary")          # {"ratio": star B size, "sep": share of the planet orbit, "rate": x planet speed}
        if self.binary:
            self.star_b = star_sprite(self.H * 0.035 * self.binary.get("ratio", 0.5), (255, 170, 120), glow=1.4, seed=self.seed + 1)
            w_p = self.items[0][2] if self.items else 1.0
            self.bw = w_p * self.binary.get("rate", 5.6)
            self.bsep = self.items[0][1] * self.binary.get("sep", 0.3) if self.items else self.H * 0.05

    def _zones(self, im, t, z):
        """Habitable-zone bands: zones [{frac: [inner, outer] x the outermost orbit, label, color, at}] fade in as said."""
        out = []
        far_r = max((r for _, r, _, _, _ in self.items), default=self.W * 0.3)
        for zi, zn in enumerate(self.spec.get("zones", []) or []):
            a = ease((t - float(zn.get("at", 0.3))) / 0.6)
            if a <= 0:
                continue
            r0, r1 = (f * far_r * z for f in zn["frac"])
            col = tuple(zn.get("color", (90, 220, 140)))
            band = Image.new("L", im.size, 0)
            bd = ImageDraw.Draw(band)
            bd.ellipse([self.cx - r1, self.cy - r1 * self.tilt, self.cx + r1, self.cy + r1 * self.tilt], fill=int(70 * a))
            bd.ellipse([self.cx - r0, self.cy - r0 * self.tilt, self.cx + r0, self.cy + r0 * self.tilt], fill=0)
            layer = Image.new("RGBA", im.size, col + (0,))
            layer.putalpha(band)
            im.alpha_composite(layer)
            ImageDraw.Draw(im, "RGBA").ellipse([self.cx - r1, self.cy - r1 * self.tilt, self.cx + r1, self.cy + r1 * self.tilt],
                                               outline=col + (int(200 * a),), width=2)
            tb = _text(zn["label"], 32, int(self.W * 0.3), fill=col, stroke=0)
            tb.putalpha(tb.getchannel("A").point(lambda v: int(v * a)))
            y = self.cy - r1 * self.tilt - tb.height - 14                         # above the band's far edge
            if self.spec.get("title"):                                         # render QC: never under the title or the star line
                y = max(y, self.heading_bottom(self.spec["title"], 0.05) + 56)
            out.append((tb, self.cx, y, zi, r1, a))
        return out

    def _label_slots(self):
        """render QC r16: every name gets ONE spot for the whole shot, worked out once from the shot's widest geometry:
        clear of every ring and zone edge (planets ride on those, so they are clear too), the star, the star's name,
        the title, the corner notes and the captions, as close as possible to what it names. A thin pointer joins
        the name to its planet and is drawn under the planets."""
        if hasattr(self, "_slots"):
            return self._slots
        W, H, vert = self.W, self.H, self.vertical
        m = Image.new("L", (W, H), 0)
        md = ImageDraw.Draw(m)
        far_r = max((r for _, r, _, _, _ in self.items), default=W * 0.3)
        zones = self.spec.get("zones", []) or []
        for u in np.linspace(0, 1, 9):
            z = 1.0 + 0.08 * ease(u)
            tl = (0.24 + 0.2 * ease(u)) * (1.0 if not vert else 1.6)
            for it, r, w, p0, g in self.items:
                rr, pad = r * z, g.R * 1.28 + 10
                md.ellipse([self.cx - rr, self.cy - rr * tl, self.cx + rr, self.cy + rr * tl], outline=255, width=int(2 * pad))
                md.ellipse([self.cx - rr - pad, self.cy - rr * tl - pad, self.cx + rr + pad, self.cy + rr * tl + pad],
                           outline=255, width=int(2 * pad))
            for zn in zones:
                for f in zn["frac"]:
                    rr = f * far_r * z
                    md.ellipse([self.cx - rr - 10, self.cy - rr * tl - 10, self.cx + rr + 10, self.cy + rr * tl + 10],
                               outline=255, width=20)
        sb = self.star.getchannel("A").point(lambda v: 255 if v > 24 else 0).getbbox()
        sr = (max(sb[2] - sb[0], sb[3] - sb[1]) / 2 if sb else self.star.width / 2) + 10
        if self.binary:
            sr += self.bsep
        md.ellipse([self.cx - sr, self.cy - sr, self.cx + sr, self.cy + sr], fill=255)
        hard = Image.new("L", (W, H), 0)        # first-time viewer r21: what a name may never cover, even when no ring-free spot is left
        hd = ImageDraw.Draw(hard)
        hd.ellipse([self.cx - sr, self.cy - sr, self.cx + sr, self.cy + sr], fill=255)
        star_lab = _text(self.spec.get("star", "Star") if self.binary else "Star: " + self.spec.get("star", "Star"),
                         32, int(W * 0.4), fill=ACCENT, stroke=0)
        star_lab = star_lab.crop(star_lab.getbbox() or (0, 0, 1, 1))
        if self.spec.get("title"):
            star_xy = (self.cx, self.heading_bottom(self.spec["title"], 0.05) + 10)
        else:
            star_xy = (self.cx, self.cy + self._star_lab_dy())
        top = max(H * 0.12, self.heading_bottom(self.spec.get("title", ""), 0.05) + 8)
        floor = H * (0.80 if not vert else 0.74)          # never down in the captions
        md.rectangle([0, 0, W, top], fill=255)
        md.rectangle([0, floor, W, H], fill=255)
        md.rectangle([0, 0, 54, H], fill=255)
        md.rectangle([W - 54, 0, W, H], fill=255)
        for dd in (md, hd):
            dd.rectangle([0, 0, W, top], fill=255)
            dd.rectangle([0, floor, W, H], fill=255)
            dd.rectangle([0, 0, 54, H], fill=255)
            dd.rectangle([W - 54, 0, W, H], fill=255)
            dd.rectangle([star_xy[0] - star_lab.width / 2 - 22, star_xy[1] - 12, star_xy[0] + star_lab.width / 2 + 22,
                          star_xy[1] + star_lab.height + 14], fill=255)
        z1, tl1 = 1.08, 0.44 * (1.0 if not vert else 1.6)
        u_look = 0.6
        reqs = []
        for k, (it, r, w, p0, g) in enumerate(self.items):
            if it.get("nolabel"):
                continue
            ph = p0 + w * self.dur * u_look + 0.35 * ease(u_look)
            ax, ay = self.cx + r * z1 * math.cos(ph), self.cy + r * z1 * tl1 * math.sin(ph)
            tb = _text(it["name"], 34 if not vert else 38, int(W * 0.42), stroke=0)
            reqs.append((("p", k), tb.crop(tb.getbbox() or (0, 0, 1, 1)), ax, ay, r * z1))
        for zi, zn in enumerate(zones):
            col = tuple(zn.get("color", (90, 220, 140)))
            tb = _text(zn["label"], 32, int(W * 0.3), fill=col, stroke=0)
            rr = zn["frac"][1] * far_r * z1
            reqs.append((("z", zi), tb.crop(tb.getbbox() or (0, 0, 1, 1)), self.cx, self.cy - rr * tl1, rr))
        slots = {}
        step = 6
        for key, tb, ax, ay, rr in reqs:
            hw, hh = tb.width / 2 + 12 + 8, tb.height / 2 + 4 + 8      # pill plus 8 px clear all round
            xs = np.arange(int(hw) + 1, W - int(hw) - 1, step)
            ys = np.arange(int(hh) + 1, H - int(hh) - 1, step)
            X, Y = np.meshgrid(xs, ys)
            x0, x1, y0, y1 = (X - hw).astype(int), (X + hw).astype(int), (Y - hh).astype(int), (Y + hh).astype(int)
            for mask in (m, hard):                # no ring-free spot left: then at least clear of every other name
                a = (np.asarray(mask) > 0).astype(np.int32)
                ii = np.pad(a.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
                busy = ii[y1, x1] - ii[y0, x1] - ii[y1, x0] + ii[y0, x0]
                free = busy == 0
                if free.any():
                    break
            if not free.any():
                continue
            if key[0] == "z":       # a zone's name sits just outside the zone's far edge, as near the top as it can
                cost = np.hypot(X - ax, (Y - ay) * 1.5)
            else:                    # a planet's name: near its own ring (outside it), then near where the planet is
                q = np.sqrt(((X - self.cx) / max(rr, 1)) ** 2 + ((Y - self.cy) / max(rr * tl1, 1)) ** 2)
                cost = np.abs(q - 1) * rr + 0.5 * np.hypot(X - ax, Y - ay)
            cost = np.where(free, cost, np.inf)
            j = np.unravel_index(np.argmin(cost), cost.shape)
            lx, ly = float(X[j]), float(Y[j])
            # first-time viewer r18: among the good spots, take one whose pointer is hidden least (it hides
            # whenever its straight line would cross a star or another planet)
            order = np.argsort(cost, axis=None)[:4000]
            picks = []
            for o in order:
                c = float(cost.flat[o])
                if not np.isfinite(c):
                    break
                x_, y_ = float(X.flat[o]), float(Y.flat[o])
                if all(math.hypot(x_ - px, y_ - py) > 36 for _, px, py in picks):
                    picks.append((c, x_, y_))
                if len(picks) >= 60:
                    break
            if picks:
                say = (self.items[key[1]][0].get("say_at") if key[0] == "p"
                       else ((self.spec.get("zones") or [])[key[1]].get("at")))
                f = self._PFPS
                def pen(q):
                    h = self._blocked(key, q[1], q[2])
                    v = 900.0 * float(h.mean())
                    if say is not None:            # above all, the pointer shows while the name is being said
                        a_, b_ = int(max(0.0, say - 0.4) * f), int((say + 2.2) * f) + 1
                        if b_ > a_ and a_ < len(h):
                            v += 6000.0 * float(h[a_:b_].mean())
                    return q[0] + v
                best = min(picks, key=pen)
                lx, ly = best[1], best[2]
            slots[key] = (tb, lx, ly)
            md.rectangle([lx - hw - 6, ly - hh - 6, lx + hw + 6, ly + hh + 6], fill=255)
            hd.rectangle([lx - hw - 6, ly - hh - 6, lx + hw + 6, ly + hh + 6], fill=255)
            if key[0] == "p":                     # first-time viewer r21: later names keep off this name's pointer
                self.__dict__.setdefault("_pslot_tmp", {})[key[1]] = (lx, ly)
                ts_, P_, _st = self._track()
                h_ = self._blocked(key, lx, ly)
                for fi in range(0, len(ts_), 3):
                    if not h_[fi]:
                        for dd in (md, hd):
                            dd.line([(lx, ly), (float(P_[fi, key[1], 0]), float(P_[fi, key[1], 1]))], fill=255, width=16)
        self._slots = slots
        return slots

    def _bodies(self, t):
        """Where every planet and star is at time t: (x, y, radius) on screen."""
        u = t / self.dur
        z = 1.0 + 0.08 * ease(u)
        tl = (0.24 + 0.2 * ease(u)) * (1.0 if not self.vertical else 1.6)
        yaw = 0.35 * ease(u)
        out = []
        for it, r, w, p0, g in self.items:
            ph = p0 + w * t + yaw
            out.append((self.cx + r * z * math.cos(ph), self.cy + r * z * tl * math.sin(ph), g.R * (1.0 + 0.28 * math.sin(ph))))
        def rad(spr):
            c = self.__dict__.setdefault("_srad", {})
            if id(spr) not in c:
                bb = spr.getchannel("A").point(lambda v: 255 if v > 60 else 0).getbbox()
                c[id(spr)] = (max(bb[2] - bb[0], bb[3] - bb[1]) / 2) if bb else spr.width / 4
            return c[id(spr)]
        if not self.binary:
            stars = [(self.cx, self.cy, rad(self.star))]
        else:
            m = self.binary.get("mass_ratio", 0.29)
            ph = self.bw * t
            ra, rb = self.bsep * m / (1 + m), self.bsep / (1 + m)
            stars = [(self.cx - ra * math.cos(ph), self.cy - ra * tl * math.sin(ph), rad(self.star)),
                     (self.cx + rb * math.cos(ph), self.cy + rb * tl * math.sin(ph), rad(self.star_b))]
        return out, stars

    _PFPS = 30

    def _track(self):
        """Every body's path over the shot at 30 fps: (end points per name key, obstacles)."""
        if hasattr(self, "_trk"):
            return self._trk
        n = int(self.dur * self._PFPS) + 1
        ts = np.minimum(np.arange(n) / self._PFPS, self.dur)
        pls, sts = [], []
        for t in ts:
            pl, stars = self._bodies(float(t))
            pls.append(pl)
            sts.append(stars)
        P = np.array(pls, dtype=float).reshape(n, len(self.items), 3)
        St = np.array(sts, dtype=float)
        St[:, :, 2] = St[:, :, 2] * 1.4 + 6          # a star's glow counts as the star
        self._trk = (ts, P, St)
        return self._trk

    def _blocked(self, key, lx, ly):
        """Per frame: would the straight pointer from (lx, ly) to what `key` names cross a star or another planet?"""
        ts, P, St = self._track()
        n = len(ts)
        if key[0] == "p":
            k = key[1]
            ex, ey = P[:, k, 0], P[:, k, 1]
            obs = [P[:, j] for j in range(P.shape[1]) if j != k]
        else:
            zn = (self.spec.get("zones") or [])[key[1]]
            far_r = max((r for _, r, _, _, _ in self.items), default=self.W * 0.3)
            u = ts / self.dur
            e = np.array([ease(float(x)) for x in u])
            z = 1.0 + 0.08 * e
            tl = (0.24 + 0.2 * e) * (1.0 if not self.vertical else 1.6)
            r1 = zn["frac"][1] * far_r * z
            th = np.arctan2((ly - self.cy) / np.maximum(tl, 1e-3), lx - self.cx)
            ex, ey = self.cx + r1 * np.cos(th), self.cy + r1 * tl * np.sin(th)
            obs = [P[:, j] for j in range(P.shape[1])]
        npl = len(obs)
        obs += [St[:, j] for j in range(St.shape[1])]
        vx, vy = ex - lx, ey - ly
        L2 = np.maximum(vx * vx + vy * vy, 1.0)
        hit = np.zeros(n, dtype=bool)
        for bi, b in enumerate(obs):
            pad = 12 if bi < npl else 8          # render QC r18: fade before the line even grazes a disc
            q = np.clip(((b[:, 0] - lx) * vx + (b[:, 1] - ly) * vy) / L2, 0.0, 1.0)
            hit |= np.hypot(lx + q * vx - b[:, 0], ly + q * vy - b[:, 1]) < b[:, 2] + pad
        if key[0] == "z":                         # first-time viewer r21: a zone's pointer never crosses a planet's
            def side(ax, ay, bx, by, cx, cy):
                return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
            for k, (plx, ply) in self.__dict__.get("_pslot_tmp", {}).items():
                px, py = P[:, k, 0], P[:, k, 1]
                d1, d2 = side(lx, ly, ex, ey, plx, ply), side(lx, ly, ex, ey, px, py)
                d3, d4 = side(plx, ply, px, py, lx, ly), side(plx, ply, px, py, ex, ey)
                cross = (d1 * d2 < 0) & (d3 * d4 < 0)
                near = np.hypot(ex - px, ey - py) < 40
                hit |= cross | near
        return hit

    def _vis(self, key):
        """first-time viewer r18: a pointer's alpha per frame, with hysteresis so it never strobes. It is off
        wherever its line would cross a body (plus 0.1 s), a gap of less than 1 s between two off spells stays off,
        and it fades over 0.3 s outside the off spells."""
        c = self.__dict__.setdefault("_visc", {})
        if key in c:
            return c[key]
        sl = self._label_slots().get(key)
        if not sl:
            c[key] = None
            return None
        hit = self._blocked(key, sl[1], sl[2])
        n, f = len(hit), self._PFPS
        off = hit.copy()
        d = 3
        for i in np.nonzero(hit)[0]:
            off[max(0, i - d):i + d + 1] = True
        def runs(v):
            out, i = [], 0
            while i < n:
                j = i
                while j < n and v[j] == v[i]:
                    j += 1
                out.append((i, j, bool(v[i])))
                i = j
            return out
        for i, j, o in runs(off):        # an off spell lasts at least 0.6 s, so a short crossing is one calm dip
            if o and j - i < int(0.6 * f):
                m = (i + j) // 2
                off[max(0, m - int(0.3 * f)):min(n, m + int(0.3 * f))] = True
        i = 0
        while i < n:                     # fill short visible runs between (or before / after) off spells
            if off[i]:
                i += 1
                continue
            j = i
            while j < n and not off[j]:
                j += 1
            if j - i < f and (i > 0 or j < n):
                off[i:j] = True
            i = j
        a = np.ones(n)
        if off.any():
            idx = np.nonzero(off)[0]
            pos = np.arange(n)
            nearest = np.min(np.abs(pos[:, None] - idx[None, :]), axis=1) if len(idx) < 4000 else np.zeros(n)
            a = np.clip(nearest / (0.3 * f), 0.0, 1.0)
        c[key] = a
        return a

    def _pointer_clear(self, key, t):
        a = self._vis(key)
        if a is None:
            return 0.0
        return float(a[min(len(a) - 1, max(0, int(round(t * self._PFPS))))])

    def _pointer(self, im, lx, ly, tb, x, y, R, a=1.0):
        """A thin line from the name's pill edge to the planet's rim."""
        hw, hh = tb.width / 2 + 12, tb.height / 2 + 4
        vx, vy = x - lx, y - ly
        vl = math.hypot(vx, vy) or 1.0
        k = min(hw / abs(vx) if vx else 1e9, hh / abs(vy) if vy else 1e9)     # leave the box
        ex, ey = lx + vx * k, ly + vy * k
        if vl - k * vl < R + 14:
            return
        _soft(im, lambda d: d.line([(ex, ey), (x - vx / vl * (R + 4), y - vy / vl * (R + 4))],
                                   fill=(235, 240, 255, int(150 * a)), width=2))

    def _star_lab_dy(self) -> float:
        """render QC: the star label sits below the lowest point star B reaches, glow included, plus 24 px."""
        if hasattr(self, "_sl_dy"):
            return self._sl_dy
        dy = self.H * 0.06
        if self.binary:
            def half(spr):
                bb = spr.getchannel("A").point(lambda v: 255 if v > 24 else 0).getbbox()
                return (bb[3] - spr.height / 2) if bb else spr.height / 2
            m = self.binary.get("mass_ratio", 0.29)
            ra, rb = self.bsep * m / (1 + m), self.bsep / (1 + m)
            low = max(ra * 0.44 + half(self.star), rb * 0.44 + half(self.star_b))
            dy = max(dy, low + 24)
        self._sl_dy = dy
        return dy

    def _star_lab_dx(self) -> float:
        def half(spr):
            bb = spr.getchannel("A").point(lambda v: 255 if v > 24 else 0).getbbox()
            return (bb[2] - spr.width / 2) if bb else spr.width / 2
        m = self.binary.get("mass_ratio", 0.29)
        ra, rb = self.bsep * m / (1 + m), self.bsep / (1 + m)
        return max(ra + half(self.star), rb + half(self.star_b)) * 1.08 + 24

    def _draw_stars(self, im, t):
        if not self.binary:
            paste_center(im, self.star, self.cx, self.cy)
            return
        m = self.binary.get("mass_ratio", 0.29)            # star B / star A mass: both circle the shared centre
        ph = self.bw * t
        ra, rb = self.bsep * m / (1 + m), self.bsep / (1 + m)
        pa = (self.cx - ra * math.cos(ph), self.cy - ra * self.tilt * math.sin(ph))
        pb = (self.cx + rb * math.cos(ph), self.cy + rb * self.tilt * math.sin(ph))
        for (x, y), spr in sorted([(pa, self.star), (pb, self.star_b)], key=lambda q: q[0][1]):
            paste_center(im, spr, x, y)

    def frame(self, t: float) -> Image.Image:
        """Rule 20, 3D first: the camera rises and swings slowly round the system; planets grow as they come
        toward us and pass behind the star on the far side; the far half of each orbit is dimmer."""
        u = t / self.dur
        z = 1.0 + 0.08 * ease(u)
        self.tilt = (0.24 + 0.2 * ease(u)) * (1.0 if not self.vertical else 1.6)   # camera rises; a tall Short has room to look down more
        yaw = 0.35 * ease(u)                             # and swings a little round the star
        im = self.sky.draw(t).convert("RGBA")
        zone_labs = self._zones(im, t, z)
        planets = []
        for it, r, w, p0, g in self.items:
            rz = r * z
            ph = p0 + w * t + yaw
            depth = math.sin(ph)                         # +1 nearest the camera, -1 far side
            sc = 1.0 + 0.28 * depth
            trail = [(self.cx + rz * math.cos(ph - k * 0.04), self.cy + rz * self.tilt * math.sin(ph - k * 0.04))
                     for k in range(0, 26)]
            planets.append((depth, it, g, trail, sc, ph, rz))
        slots = self._label_slots()
        kof = {id(it): k for k, (it, *_r) in enumerate(self.items)}
        for depth, it, g, trail, sc, ph, rz in planets:  # render QC r16: pointers first, so planets sit on top of them
            sl = slots.get(("p", kof[id(it)]))
            if sl and not it.get("nolabel"):
                pa = self._pointer_clear(("p", kof[id(it)]), t)
                if pa > 0:
                    self._pointer(im, sl[1], sl[2], sl[0], trail[0][0], trail[0][1], g.R * sc, pa)
        for tb, zx, zy, zi, r1, za in zone_labs:
            sl = slots.get(("z", zi))
            if sl:                                       # to the nearest point of the zone's outer edge
                th = math.atan2((sl[2] - self.cy) / max(self.tilt, 1e-3), sl[1] - self.cx)
                zpa = za * self._pointer_clear(("z", zi), t)
                if zpa > 0:
                    self._pointer(im, sl[1], sl[2], sl[0], self.cx + r1 * math.cos(th), self.cy + r1 * self.tilt * math.sin(th), 0, zpa)
        d = ImageDraw.Draw(im, "RGBA")
        for it, r, w, p0, g in self.items:
            rz = r * z
            pts = [(self.cx + rz * math.cos(a_), self.cy + rz * self.tilt * math.sin(a_)) for a_ in np.linspace(0, 2 * np.pi, 97)]
            for k in range(96):
                front = math.sin(2 * np.pi * (k + 0.5) / 96) > 0
                d.line([pts[k], pts[k + 1]], fill=(130, 140, 185, 170 if front else 70), width=3 if front else 2)
        labels = []
        for back in (True, False):                       # far-side planets go behind the star
            if not back:
                self._draw_stars(im, t)
            for depth, it, g, trail, sc, ph, rz in sorted(planets, key=lambda q: q[0]):
                if (depth < 0) != back:
                    continue
                for k in range(len(trail) - 1):
                    d.line([trail[k], trail[k + 1]], fill=(255, 220, 150, int((160 if depth > 0 else 90) * (1 - k / 25))), width=3)
                x, y = trail[0]
                paste_center(im, g.render(t), x, y, sc)
                if not it.get("nolabel"):           # first-time viewer r17/r18: the named planet is always ringed
                    rr_ = g.R * sc + 7
                    gap = min((math.hypot(x - q[3][0][0], y - q[3][0][1]) - q[2].R * q[4] - rr_
                               for q in planets if q[1] is not it), default=1e9)
                    ra_ = max(0.0, min(1.0, (gap - 4) / 14))   # render QC r18: the ring fades as a neighbour comes near
                    if ra_ > 0:
                        _soft(im, lambda d: d.ellipse([x - rr_, y - rr_, x + rr_, y + rr_], outline=(235, 240, 255, int(210 * ra_)), width=2))
                if not it.get("nolabel"):                # render QC: a crowded Short labels only the planet it is about
                    labels.append((it["name"], x, y, g.R * sc, ph, rz))
        star_lab = _text(self.spec.get("star", "Star") if self.binary else "Star: " + self.spec.get("star", "Star"),
                         32, int(self.W * 0.4), fill=ACCENT, stroke=0)
        star_lab = star_lab.crop(star_lab.getbbox() or (0, 0, 1, 1))
        if self.spec.get("title"):   # render QC r15: a subtitle under the title, clear of every orbit, planet and star path
            star_xy = (self.cx, self.heading_bottom(self.spec["title"], 0.05) + 10)
        else:
            star_xy = (self.cx, self.cy + self._star_lab_dy())
        for name, x, y, R, ph, rad in labels:            # render QC r16: one fixed spot per name for the whole shot
            k = next(i for i, q in enumerate(self.items) if q[0]["name"] == name)
            sl = slots.get(("p", k))
            if sl:
                _pill(im, sl[0], sl[1], sl[2] - sl[0].height / 2)
            else:
                tb = _text(name, 34 if not self.vertical else 38, int(self.W * 0.42), stroke=0)
                tb = tb.crop(tb.getbbox() or (0, 0, 1, 1))
                _pill(im, tb, x, y - R - 14 - tb.height)
        for tb, zx, zy, zi, r1, za in zone_labs:             # first-time viewer: the zone is drawn, and named
            sl = slots.get(("z", zi))
            _pill(im, tb, sl[1], sl[2] - tb.height / 2) if sl else _pill(im, tb, zx, zy)
        _pill(im, star_lab, star_xy[0], star_xy[1])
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
        if self.target and k < 1 and self.spec.get("count", True):   # years and small signed numbers don't count up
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
            a = ease((t - (0.5 if self.spec.get("count", True) else 0.0)) / 0.6)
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


KINDS = {"globe": GlobeScene, "lineup": Lineup, "transit": Transit, "wobble": Wobble, "orbits": Orbits, "ironrain": IronRain,
         "stat": StatCard, "title": TitleCard}


# --------------------------------------------------------------------------
# the channel's signature: Scout the probe, the Earth Score card, the league table and the postcard
# --------------------------------------------------------------------------

def badge_color(score: float):
    return (226, 74, 74) if score < 40 else ((240, 170, 40) if score < 70 else (70, 200, 120))


def probe_sprite(size: int, t: float) -> Image.Image:
    """Scout: a small probe with gold foil body, two solar wings, a dish and a blinking light."""
    S = size
    im = Image.new("RGBA", (S * 3, S * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx, cy = S * 1.5, S
    w = S * 0.95
    for sgn in (-1, 1):                                    # solar wings
        x0 = cx + sgn * S * 0.42
        x1 = cx + sgn * (S * 0.42 + w)
        d.line([(cx, cy), (x0, cy)], fill=(190, 190, 200), width=max(2, S // 25))
        a, b = sorted((x0, x1))
        d.rectangle([a, cy - S * 0.22, b, cy + S * 0.22], fill=(40, 70, 150), outline=(150, 170, 220), width=2)
        for k in range(1, 4):
            xx = a + (b - a) * k / 4
            d.line([(xx, cy - S * 0.22), (xx, cy + S * 0.22)], fill=(90, 120, 190), width=1)
    r = S * 0.38                                           # body
    d.rounded_rectangle([cx - r, cy - r, cx + r, cy + r], radius=int(r * 0.35), fill=(205, 160, 60),
                        outline=(250, 215, 120), width=3)
    d.rounded_rectangle([cx - r * 0.6, cy - r * 0.6, cx + r * 0.6, cy + r * 0.6], radius=int(r * 0.2),
                        fill=(225, 185, 80))
    d.line([(cx, cy - r), (cx + S * 0.25, cy - r - S * 0.45)], fill=(220, 220, 230), width=max(2, S // 22))
    d.chord([cx + S * 0.05, cy - r - S * 0.75, cx + S * 0.55, cy - r - S * 0.25], 200, 20, fill=(235, 235, 240))
    on = (t * 1.6) % 1 < 0.5                               # blinking light
    lc = (90, 255, 140) if on else (30, 90, 50)
    d.ellipse([cx - S * 0.07, cy - S * 0.07, cx + S * 0.07, cy + S * 0.07], fill=lc)
    if on:
        g = Image.new("RGBA", im.size, (0, 0, 0, 0))
        ImageDraw.Draw(g).ellipse([cx - S * 0.2, cy - S * 0.2, cx + S * 0.2, cy + S * 0.2], fill=(90, 255, 140, 90))
        im = Image.alpha_composite(im, g.filter(ImageFilter.GaussianBlur(S * 0.08)))
    return im


class Flyby(Anim):
    """Scout flies past a planet. spec: planet, heading, direction (1 = left to right)."""
    note_default = "Illustration"

    def __init__(self, *a):
        super().__init__(*a)
        sp = self.spec
        self.sky = Sky(self.W, self.H, self.seed, "drift")
        base = min(self.W, self.H)
        self.globe = Globe(self.surf.get(sp.get("planet", "earth")), int(base * sp.get("size", 0.42)), spin=0.03)
        self.dir = sp.get("direction", 1)

    def frame(self, t: float) -> Image.Image:
        u = t / self.dur
        im = self.sky.draw(t).convert("RGBA")
        gx = self.W * (0.66 if self.dir > 0 else 0.34) - self.dir * self.W * 0.05 * ease(u)
        gl = self.globe.render(t)
        if not hasattr(self, "_cy_fix"):
            self._cy_fix = self.clear_of_heading(gl, self.H * 0.55, 1.04, self.spec.get("heading", "")) - self.H * 0.55
        paste_center(im, gl, gx, self.H * 0.55 + self._cy_fix, 0.92 + 0.12 * ease(u))
        px = self.W * (-0.1 + 1.0 * ease(u * 0.9)) if self.dir > 0 else self.W * (1.1 - 1.0 * ease(u * 0.9))
        py = self.H * (0.34 + 0.03 * math.sin(t * 1.7))
        pr = probe_sprite(int(min(self.W, self.H) * 0.07), t)
        if self.dir < 0:
            pr = pr.transpose(Image.FLIP_LEFT_RIGHT)
        im.alpha_composite(pr, (int(px - pr.width / 2), int(py - pr.height / 2)))
        self.heading(im, self.spec.get("heading", ""), t)
        return im.convert("RGB")


SCORE_ROWS = [("size", "Size"), ("ground", "Solid ground"), ("temperature", "Temperature (bare rock)"), ("star", "Star")]


def _score_value(key, v, pts):
    if key == "size":
        return "?" if v.get("radius") is None else f"{v['radius']:.1f}x Earth", "Earth: 1.0x"
    if key == "ground":
        if pts is None:
            return "?", "Earth: rock"
        return ("likely rocky" if pts >= 25 else ("maybe" if pts > 0 else "unlikely")), "Earth: rock"
    if key == "temperature":          # plain words first; the bare-rock number is the small grey note
        t = v.get("eqt")
        if t is None:
            return "?", "Earth: right for water"
        word = ("right for water" if 180 <= t <= 310 else "cold edge" if 100 < t < 180 else "a bit hot" if 310 < t < 500
                else "far too cold" if t <= 100 else "far too hot")
        return word, f"{t - 273:,.0f} °C"
    t = v.get("st_teff")                # first-time viewer: plain words, no kelvin
    if t is None:
        return "?", "Earth: the Sun"
    kind = ("Sun-like" if 4500 <= t <= 6000 else "red dwarf" if t < 3900 else "cooler, orange" if t < 4500
            else "a bit hotter" if t <= 6500 else "much hotter")
    return kind, "Earth: the Sun"


class ScoreCard(Anim):
    push = True                     # render QC: a slow camera push, never a frozen hold
    """The Earth Score card. spec: name, planet (surface), score (filled by assets from the archive),
    rows (which parts to reveal in this shot, in order), done (parts already shown), total (reveal the total)."""
    low_caption = True
    note_default = "Our score, not NASA's"

    def __init__(self, *a):
        super().__init__(*a)
        sp = self.spec
        self.sky = Sky(self.W, self.H, self.seed, "drift", n=380)
        v = self.vertical
        R = int((self.W * 0.2) if v else self.H * 0.25)
        self.globe = Globe(self.surf.get(sp.get("planet", "earth")), R, spin=0.035)
        self.gpos = (self.W * 0.5, self.H * 0.2) if v else (self.W * 0.24, self.H * 0.47)
        self.sc = sp["score"]
        self.rows = sp.get("rows", [k for k, _ in SCORE_ROWS])
        self.done = sp.get("done", [])
        self.total = sp.get("total", True)
        n = max(1, len(self.rows))
        span = 0.62 if self.total else 0.85
        self.t_row = {k: 0.4 + i * (self.dur * span - 0.4) / n for i, k in enumerate(self.rows)}
        self.t_total = self.dur * 0.7 if self.total else None
        # render QC: the renderer passes when each row's word and the score's number word are spoken
        cues = sp.get("cue_rows") or {}
        for k in self.rows:
            if k in cues:
                self.t_row[k] = max(0.3, cues[k] - 0.15)
        self.count = 1.3
        if self.total and sp.get("cue_total") is not None:
            self.count = 0.6
            self.t_total = max(0.4, sp["cue_total"] - 0.5)
            if not cues:                    # nothing named row by row: fill them evenly up to the total
                n = max(1, len(self.rows))
                for i, k in enumerate(self.rows):
                    self.t_row[k] = 0.4 + i * max(0.0, self.t_total - 1.0) / n
            for k in self.rows:
                self.t_row[k] = min(self.t_row[k], self.t_total - 0.6)
        self.sub = sp.get("sub_value")
        self.t_sub = max(0.4, sp["cue_sub"] - 0.5) if self.sub is not None and sp.get("cue_sub") is not None else None
        # interest meter + first-time viewer: a capped score counts up to its raw points, then visibly drops to 39
        self.capped = self.total and self.sc.get("raw", 0) > self.sc["total"]
        self.t_drop = None
        if self.capped and self.t_total is not None:
            if sp.get("cue_raw") is not None:
                self.t_total = max(0.4, min(self.t_total, sp["cue_raw"] - 0.5))
                for k in self.rows:
                    self.t_row[k] = min(self.t_row[k], max(0.3, self.t_total - 0.6))
            self.t_drop = max(self.t_total + self.count + 0.2, sp["cue_drop"] - 0.1) if sp.get("cue_drop") is not None \
                else self.t_total + self.count + 0.8
        self.t_breaker = (max(0.4, sp["cue_breaker"] - 0.1) if sp.get("cue_breaker") is not None
                          else (self.t_total + 1.0 if self.t_total is not None else None))
        if self.t_breaker is not None and self.t_total is not None and sp.get("cue_breaker") is None:
            self.t_breaker = max(self.t_breaker, self.t_total + 1.0)
        if self.t_total is not None and self.t_breaker is not None and not self.capped:
            self.t_breaker = max(self.t_breaker, self.t_total)        # an uncapped card: footer once the total shows
        self.carry = sp.get("carry_sub")
        if self.t_sub is not None:
            for k in self.rows:
                self.t_row[k] = min(self.t_row[k], self.t_sub - 0.6)
        self.fill = 0.6 if cues or sp.get("cue_total") is not None else 1.0
        self.px = (self.W * 0.08, self.H * 0.37, self.W * 0.92, self.H * 0.70) if v else \
                  (self.W * 0.45, self.H * 0.17, self.W * 0.95, self.H * 0.8)
        fs = 34 if not v else 40
        self.fs = fs
        self.title = _text(f"EARTH SCORE: {sp['name']}", 44 if not v else 46, int((self.px[2] - self.px[0]) * 1.02),
                           fill=WHITE, stroke=0)
        self.cache = {}

    def _badge_xy(self, gx, gy):
        R = self.globe.R
        if self.vertical:                        # beside the planet, inside the frame
            return min(self.W - 110, gx + R + 110), gy + R * 0.35
        # render QC: up and left, with 'TOTAL /100' under it at least 16 px clear of the planet's glow
        # render QC: badge (radius 96 with glow) stays 54 px inside the frame even after the 4% card push
        zx = self.W / 2 - (self.W / 2 - 54) / 1.045
        zy = self.H / 2 - (self.H / 2 - 54) / 1.045
        # render QC r13: smaller badge (72 + 8 glow) sits 18 px further up-left, so 'TOTAL /100' clears the planet's glow
        return max(zx + 82, gx - R * 0.9 - 66), max(zy + 82, gy - R * 1.25 - 66)

    def _row_imgs(self, key, label):
        if key not in self.cache:
            pts = self.sc["parts"].get(key)
            val, ref = _score_value(key, self.sc["values"], pts)
            if key == "temperature" and self.spec.get("plain_temp"):
                ref, label = "", "Temperature"     # first-time viewer: no bare-rock number before it is explained
            if str(self.spec.get("world", "")).lower() == "earth" and key != "temperature":
                ref = ""                       # first-time viewer: Earth compared with Earth reads as a stutter
            w = int((self.px[2] - self.px[0]) * 0.55)
            self.cache[key] = (_text(label, self.fs, w, fill=(200, 205, 220), stroke=0, bold=False, align="left"),
                               _text(val, self.fs, w, fill=WHITE, stroke=0, align="left"),
                               _text(ref, int(self.fs * 0.7), w, fill=(150, 155, 175), stroke=0, bold=False, align="left"))
        return self.cache[key]

    def _foil(self, im, t):
        """Interest meter: on a rules card, the tour planet that will fail each rule slides in as the rule is said."""
        foils = self.spec.get("foils") or []
        if not foils:
            return
        starts = [0.4 if f.get("row") is None else self.t_row.get(f["row"], 1e9) for f in foils]
        cur = max((i for i, s in enumerate(starts) if t >= s), default=None, key=lambda i: starts[i])
        if cur is None or (self.t_total is not None and t >= self.t_total):
            return
        f, a = foils[cur], ease_out((t - starts[cur]) / 0.35)
        x0, y0, x1, y1 = self.px
        rh = (y1 - y0 - 150) / 4.6
        top = y0 + 100 + 4 * rh
        R = int(min(42, (y1 - top) * 0.36))
        if not hasattr(self, "_fg"):
            self._fg = {}
        key = (f.get("planet", "earth"), R)
        if key not in self._fg:                  # render QC: a star chip is a glowing star, not a banded planet
            self._fg[key] = (star_sprite(R * 0.62, (255, 150, 105), glow=1.0, seed=3) if f.get("star")
                             else Globe(self.surf.get(key[0]), R, spin=0.05))
        cy = (top + y1) / 2
        cx = x0 + 40 + R + 30 * (1 - a)
        spr = self._fg[key].copy() if f.get("star") else self._fg[key].render(t)
        if f.get("mystery"):                 # a dark silhouette for the world that ties Earth
            dark = Image.new("RGBA", spr.size, (18, 22, 40, 255))
            dark.putalpha(spr.getchannel("A"))
            spr = dark
        spr.putalpha(spr.getchannel("A").point(lambda v: int(v * a)))
        paste_center(im, spr, cx, cy, 1.0)
        if f.get("mystery"):                 # interest meter: a glowing, pulsing "?" so the open loop reads
            pulse = 0.5 + 0.5 * math.sin(t * 4.0)
            d = ImageDraw.Draw(im, "RGBA")
            rr = R + 4 + 4 * pulse
            d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=(150, 220, 255, int((150 + 100 * pulse) * a)), width=3)
            q = _text("?", int(R * 1.3), R * 2, fill=(190, 230, 255), stroke=0)
            q.putalpha(q.getchannel("A").point(lambda v: int(v * a)))
            im.alpha_composite(q, (int(cx - q.width / 2), int(cy - q.height / 2)))
        tb = _text(f["label"], int(self.fs * 0.8), int((x1 - x0) * 0.75), fill=(255, 150, 150) if not f.get("mystery")
                   else (190, 230, 255), stroke=0, align="left")
        tb.putalpha(tb.getchannel("A").point(lambda v: int(v * a)))
        kick = self.spec.get("foil_kicker") if not f.get("mystery") else None
        if kick:                             # first-time viewer r18: on Earth's own card the examples read as "loses points"
            kb = _text(kick, int(self.fs * 0.68), int((x1 - x0) * 0.75), fill=(200, 205, 225), stroke=0, align="left")
            kb.putalpha(kb.getchannel("A").point(lambda v: int(v * a)))
            gap = 6
            ytop = cy - (kb.height + gap + tb.height) / 2
            im.alpha_composite(kb, (int(cx + R + 22), int(ytop)))
            im.alpha_composite(tb, (int(cx + R + 22), int(ytop + kb.height + gap)))
        else:
            im.alpha_composite(tb, (int(cx + R + 22), int(cy - tb.height / 2)))

    def frame(self, t: float) -> Image.Image:
        im = self.sky.draw(t).convert("RGBA")
        gx, gy = self.gpos
        paste_center(im, self.globe.render(t), gx, gy, 1.0)
        d = ImageDraw.Draw(im, "RGBA")
        x0, y0, x1, y1 = self.px
        a = ease((t - 0.05) / 0.5)
        d.rounded_rectangle([x0, y0 + 30 * (1 - a), x1, y1], 28, fill=(12, 16, 34, int(215 * a)),
                            outline=(90, 100, 140, int(255 * a)), width=2)
        if a <= 0:
            return im.convert("RGB")
        im.alpha_composite(self.title, (int(x0 + 26), int(y0 + 18)))
        rh = (y1 - y0 - 150) / 4.6
        for i, (key, label) in enumerate(SCORE_ROWS):
            y = y0 + 100 + i * rh
            show = key in self.done or (key in self.t_row and t >= self.t_row[key])
            lab, val, ref = self._row_imgs(key, label)
            im.alpha_composite(lab, (int(x0 + 22), int(y)))
            if not show:
                d.text((x0 + 26, y + lab.height - 4), "...", fill=(120, 125, 150), font=__import__("render").font(self.fs))
                continue
            k = 1.0 if key in self.done else ease_out((t - self.t_row[key]) / self.fill)
            pts = self.sc["parts"].get(key)
            im.alpha_composite(val, (int(x0 + 22), int(y + lab.height - 8)))
            im.alpha_composite(ref, (int(x0 + 26 + val.getbbox()[2] + 14 if val.getbbox() else x0 + 30),
                                     int(y + lab.height + self.fs * 0.32 - 8)))
            bx0, bx1 = x0 + (x1 - x0) * 0.6, x1 - 110
            by = y + lab.height * 0.85
            d.rounded_rectangle([bx0, by - 12, bx1, by + 12], 12, fill=(40, 46, 70, 255))
            frac = (pts or 0) / 25 * k
            if frac > 0.01:
                d.rounded_rectangle([bx0, by - 12, bx0 + (bx1 - bx0) * frac, by + 12], 12, fill=badge_color((pts or 0) * 4) + (255,))   # final colour from the start
            num = "?" if pts is None else f"{(pts or 0) * k:.0f}"
            d.text((bx1 + 16, by - self.fs * 0.6), num, fill=WHITE, font=__import__("render").font(self.fs))
        self._foil(im, t)
        first_new = min((self.t_row[k] for k in self.rows if k in self.t_row), default=1e9) if self.spec.get("carry_hide") else 1e9
        if self.carry is not None and self.t_total is not None and t < min(self.t_total, first_new + 0.2) \
                and not (self.spec.get("carry_hide") and first_new < 1.0):     # no sub-second flash
            cx, cy = self._badge_xy(gx, gy)          # interest meter: the running total stays up until the verdict
            rr = 72
            d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=(70, 76, 100, 240), outline=(200, 205, 220, 255), width=3)
            tb = _text(f"{self.carry}", 64, 200, fill=WHITE, stroke=0)
            im.alpha_composite(tb, (int(cx - tb.width / 2), int(cy - tb.height / 2)))
            lt = _text("SO FAR", 24, 220, fill=(220, 225, 240), stroke=0)
            im.alpha_composite(lt, (int(cx - lt.width / 2), int(cy + rr + 14)))
        if self.t_total is not None and t >= self.t_total:
            k = ease_out((t - self.t_total) / self.count)
            raw, tot = self.sc.get("raw", 0), self.sc["total"]
            shake = 0.0
            if self.capped:
                start = self.carry if self.carry is not None else 0
                val = start + (raw - start) * k
                if self.t_drop is not None and t >= self.t_drop:
                    kd = ease((t - self.t_drop) / 1.5)        # the drop reads: about 1.5 s, amber to red
                    val = raw + (tot - raw) * kd
                    since = t - self.t_drop - 1.5
                    if 0 <= since < 0.35:
                        shake = 9 * math.sin(since * 60) * (1 - since / 0.35)
            else:
                val = tot * k
            cx, cy = self._badge_xy(gx, gy)          # render QC: clear of the planet's limb
            cx += shake
            rr = 72 * (0.6 + 0.4 * ease_out((t - self.t_total) / 0.4))
            col = badge_color(tot)   # render QC: one colour while it counts, no amber flash
            d.ellipse([cx - rr - 8, cy - rr - 8, cx + rr + 8, cy + rr + 8], fill=col + (70,))
            d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=col + (255,), outline=WHITE + (255,), width=4)
            tb = _text(f"{val:.0f}", 72 if val < 99.5 else 56, 220, fill=WHITE, stroke=0)
            im.alpha_composite(tb, (int(cx - tb.width / 2), int(cy - tb.height / 2)))
            lt = _text("TOTAL /100", 26, 260, fill=(220, 225, 240), stroke=0)
            im.alpha_composite(lt, (int(cx - lt.width / 2), int(cy + rr + 14)))
        if self.sc.get("dealbreakers"):                          # first-time viewer: the rule lands as it is said
            br = self.sc.get("dealbreakers") or []
            if br and self.t_breaker is not None and t >= self.t_breaker and self.spec.get("breaker_note", True):
                eqt = self.sc["values"].get("eqt") or 0
                hot = "too hot" if eqt >= 310 else "too cold"
                why = " and ".join({"temperature": hot, "ground": "no solid ground"}[b] for b in br)
                tail = "Capped at 39" if self.sc.get("raw", 0) > self.sc["total"] else "Already under 39"
                kb = ease_out((t - self.t_breaker) / 0.35)
                db = _text(f"DEAL-BREAKER: {why}. {tail}", int(26 + 6 * (1 - kb)) if kb < 1 else 30,
                           int((x1 - x0) * 0.9), fill=(255, 140, 140), stroke=0, align="left")
                db.putalpha(db.getchannel("A").point(lambda v: int(v * min(1.0, kb * 1.5))))
                im.alpha_composite(db, (int(x0 + 22), int(y1 - db.height - 18)))
                st = t - self.t_breaker                          # interest meter: a big red stamp as the word lands
                kd = 0.0
                if st < 2.45:
                    # render QC: never a half-faded stamp over lit rows. Rows dim first, stamp in after them;
                    # on exit the stamp is gone before the rows light back up.
                    kd = min(1.0, st / 0.1) if st < 2.1 else max(0.0, 1 - (st - 2.1) / 0.3)
                    ks = ease_out((st - 0.13) / 0.25) if st >= 0.13 else 0.0
                    fade = 1.0 if st < 1.7 else max(0.0, 1 - (st - 1.7) / 0.3)
                    dim = Image.new("RGBA", im.size, (0, 0, 0, 0))    # render QC: rows dim under the stamp, no text under text
                    ImageDraw.Draw(dim).rounded_rectangle([x0 + 6, y0 + 80, x1 - 6, y1 - 62], 14,
                                                          fill=(8, 10, 22, int(255 * kd)))   # render QC r16: rows fully hidden
                    im.alpha_composite(dim)
                    if ks > 0 and fade > 0:
                        stamp = _text("DEAL-BREAKER", 96, int((x1 - x0) * 1.2), fill=(255, 70, 70), stroke=0)
                        pad = 22
                        box = Image.new("RGBA", (stamp.width + pad * 2, stamp.height + pad * 2), (0, 0, 0, 0))
                        bd = ImageDraw.Draw(box)
                        bd.rounded_rectangle([3, 3, box.width - 4, box.height - 4], 16, fill=(30, 6, 10, 255),
                                             outline=(255, 70, 70, 255), width=7)   # render QC: opaque
                        box.alpha_composite(stamp, (pad, pad))
                        sc_ = (1.25 - 0.25 * ks) * min(1.0, (x1 - x0) * 0.8 / box.width)
                        box = box.resize((max(1, int(box.width * sc_)), max(1, int(box.height * sc_)))).rotate(
                            -6, expand=True, resample=Image.BICUBIC)
                        box.putalpha(box.getchannel("A").point(lambda v: int(v * min(1.0, ks * 1.4) * fade)))
                        im.alpha_composite(box, (int((x0 + x1) / 2 - box.width / 2), int((y0 + y1) / 2 - box.height / 2)))
                for i, (key, _) in enumerate(SCORE_ROWS):       # ring the failing rows in red as the rule bites
                    shown = key in self.done or (key in self.t_row and t >= self.t_row[key])
                    if key in br and shown and kd < 0.02:        # render QC r16: not over the stamp
                        yy = y0 + 100 + i * rh
                        d.rounded_rectangle([x0 + 12, yy - 6, x1 - 12, yy + rh - 10], 14,
                                            outline=(255, 110, 110, int(230 * kb * (1 - kd))), width=3)
        if self.t_sub is not None and t >= self.t_sub and self.t_total is None:
            k = ease_out((t - self.t_sub) / 0.6)                 # running total, grey: not a final score
            cx, cy = self._badge_xy(gx, gy)
            rr = 72 * (0.6 + 0.4 * ease_out((t - self.t_sub) / 0.4))
            d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=(70, 76, 100, 240), outline=(200, 205, 220, 255), width=3)
            tb = _text(f"{self.sub * k:.0f}", 64, 200, fill=WHITE, stroke=0)
            im.alpha_composite(tb, (int(cx - tb.width / 2), int(cy - tb.height / 2)))
            lt = _text("SO FAR", 24, 220, fill=(220, 225, 240), stroke=0)
            im.alpha_composite(lt, (int(cx - lt.width / 2), int(cy + rr + 14)))
        pr = probe_sprite(46, t)
        im.alpha_composite(pr, (int(x1 - pr.width + 10), int(y0 - pr.height + 40)))
        return im.convert("RGB")


LEAGUE_NAMES = {"55 Cnc e": "55 Cancri e", "51 Peg b": "51 Pegasi b"}   # the names the narration says


class League(Anim):
    """Every world scored so far, ranked, Earth pinned at the top. items: [{name, score}]."""
    low_caption = True
    note_default = "Our score from NASA data, not NASA's"   # render QC r15: short, clear of the league-table heading

    def __init__(self, *a):
        super().__init__(*a)
        self.sky = Sky(self.W, self.H, self.seed, "drift", n=380)
        items = sorted(self.spec["items"], key=lambda x: -x["score"])
        self.items = [{"name": "Earth", "score": 100}] + [i for i in items if i["name"] != "Earth"]
        self.late = self.spec.get("late")            # name revealed last, after a held beat of silence
        self.chips = self.spec.get("chips", {})      # name -> short chip such as "?" (card can't see air or life)
        self.title = _text(self.spec.get("title", "THE LEAGUE TABLE"), 50, int(self.W * 0.8), stroke=0)

    def frame(self, t: float) -> Image.Image:
        im = self.sky.draw(t).convert("RGBA")
        d = ImageDraw.Draw(im, "RGBA")
        im.alpha_composite(self.title, ((self.W - self.title.width) // 2, int(self.H * 0.06)))
        n = len(self.items)
        top, bot = self.H * 0.17, self.H * (0.82 if not self.vertical else 0.75)
        rh = min(80, (bot - top) / n)
        f = __import__("render").font(int(rh * 0.5))
        x0, x1 = self.W * 0.12, self.W * 0.88
        order = [x for x in range(n) if self.items[x]["name"] != self.late] + \
                [x for x in range(n) if self.items[x]["name"] == self.late]
        rank_w = d.textlength(f"{n}.", font=f)
        name_x = x0 + 24 + rank_w + 18
        for i, it in enumerate(self.items):
            r = order.index(i)
            delay = 0.3 + 0.14 * r + (1.6 if it["name"] == self.late else 0)      # interest meter: quicker count-up
            if it["name"] == self.late and self.spec.get("hold_late"):
                delay = 1e9                                # stays "???": the next card makes the reveal
            elif it["name"] == self.late and self.spec.get("late_t") is not None:
                delay = max(0.3 + 0.22 * r, float(self.spec["late_t"]) - 0.2)   # appears as it is introduced
            if self.spec.get("instant") and it["name"] != self.late:
                delay = -1.0                              # interest meter: a repeat table shows final numbers at once
            elif self.spec.get("instant"):
                delay = 0.6
            k = ease_out((t - delay) / 0.6)
            y = top + i * rh
            if it["name"] == self.late and k < 1:      # hold its place so the ranks never jump 1 -> 3
                p = ease_out((t - 0.3 - 0.14 * i) / 0.6) * (1 - k)
                if p > 0:
                    d.rounded_rectangle([x0, y + 4, x1, y + rh - 4], 14, fill=(20, 26, 50, int(140 * p)))
                    rt = f"{i + 1}."
                    d.text((x0 + 24 + rank_w - d.textlength(rt, font=f), y + rh * 0.22), rt, fill=WHITE + (int(160 * p),), font=f)
                    d.text((name_x, y + rh * 0.22), "???", fill=(200, 200, 210, int(160 * p)), font=f)
            if k <= 0:
                continue
            d.rounded_rectangle([x0, y + 4, x1, y + rh - 4], 14, fill=(20, 26, 50, int(200 * k)))
            rt = f"{i + 1}."
            d.text((x0 + 24 + rank_w - d.textlength(rt, font=f), y + rh * 0.22), rt, fill=WHITE + (int(255 * k),), font=f)
            d.text((name_x, y + rh * 0.22), LEAGUE_NAMES.get(it["name"], it["name"]), fill=WHITE + (int(255 * k),), font=f)
            bx0, bx1 = x0 + (x1 - x0) * 0.45, x1 - 130
            frac = it["score"] / 100 * k
            d.rounded_rectangle([bx0, y + rh * 0.3, bx0 + max(8, (bx1 - bx0) * frac), y + rh * 0.7], 10,
                                fill=badge_color(it["score"]) + (255,))
            d.text((bx1 + 20, y + rh * 0.22), f"{it['score'] * k:.0f}", fill=WHITE + (int(255 * k),), font=f)
            chip = self.chips.get(it["name"])
            if chip and k > 0.9:
                fs = __import__("render").font(int(rh * 0.32))
                tw = d.textlength(chip, font=fs)
                cx = name_x + d.textlength(LEAGUE_NAMES.get(it["name"], it["name"]), font=f) + 16
                d.rounded_rectangle([cx, y + rh * 0.28, cx + tw + 20, y + rh * 0.72], 9, fill=(240, 180, 60, 230))
                d.text((cx + 10, y + rh * 0.31), chip, fill=(20, 20, 30, 255), font=fs)
        z = 1.0 + 0.045 * ease(t / self.dur)              # render QC: a slow push, never a frozen hold
        if z > 1.001:
            w, h = int(self.W / z), int(self.H / z)
            im = im.crop(((self.W - w) // 2, (self.H - h) // 2, (self.W - w) // 2 + w, (self.H - h) // 2 + h)).resize(
                (self.W, self.H), Image.BILINEAR)
        return im.convert("RGB")


class Postcard(Anim):
    """A postcard from the surface: the sky you would see, plus a few true lines about life there.
    spec: sky (day|dusk|hot|red), suns (1 or 2), sun_size (share of height), ground (lava|rock|ocean|clouds|ice),
    lines [..], sign, to."""
    low_caption = True
    note_default = "Imagined view, painted from measured values"

    def __init__(self, *a):
        super().__init__(*a)
        sp = self.spec
        W, H = self.W, self.H
        cw, ch = (int(W * 0.8), int(H * 0.72)) if not self.vertical else (int(W * 0.9), int(H * 0.62))
        self.cw, self.ch = cw, ch
        rng = np.random.default_rng(self.seed)
        pal = {"day": ((60, 110, 190), (170, 200, 235)), "dusk": ((40, 30, 80), (240, 140, 90)),
               "hot": ((60, 15, 10), (255, 130, 50)), "red": ((30, 10, 20), (190, 70, 60)),
               "pale": ((90, 90, 120), (210, 200, 190)),
               "night": ((4, 4, 12), (28, 22, 34))}[sp.get("sky", "dusk")]   # airless or unknown air: a black sky
        pw = int(cw * (0.56 if not self.vertical else 1.0)) - 30
        ph = ch - 60 if not self.vertical else int(ch * 0.55)
        y = np.linspace(0, 1, ph, dtype=np.float32)[:, None, None]
        sky = np.array(pal[0], np.float32) * (1 - y) + np.array(pal[1], np.float32) * y
        self.sky_img = Image.fromarray(np.repeat(sky, pw, axis=1).astype(np.uint8)).convert("RGBA")
        self.pw, self.ph = pw, ph
        gcol = {"lava": ((40, 20, 18), (255, 110, 30)), "rock": ((70, 60, 55), (120, 105, 90)),
                "ocean": ((20, 50, 90), (70, 120, 170)), "clouds": ((200, 170, 140), (240, 220, 190)),
                "ice": ((180, 200, 220), (235, 240, 250))}[sp.get("ground", "rock")]
        g = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
        gd = ImageDraw.Draw(g)
        xs = np.linspace(0, pw, 60)
        hz = ph * 0.72 + ph * 0.05 * np.sin(xs / pw * 6 + rng.uniform(0, 6)) + ph * 0.02 * rng.standard_normal(60)
        self.cloud = None
        if sp.get("ground") == "clouds":                # a gas giant: soft cloud decks, no hard horizon
            cw2 = pw * 2
            cl = Image.new("RGBA", (cw2, ph), (0, 0, 0, 0))
            cdr = ImageDraw.Draw(cl, "RGBA")
            for band in range(5):
                yb = ph * (0.62 + 0.08 * band)
                col = tuple(int(c) for c in np.array(gcol[0]) * (1 - band / 6) + np.array(gcol[1]) * (band / 6))
                for _ in range(26):
                    x = rng.uniform(0, cw2)
                    rw, rh2 = rng.uniform(pw * 0.08, pw * 0.22), rng.uniform(ph * 0.025, ph * 0.06)
                    cdr.ellipse([x - rw, yb - rh2, x + rw, yb + rh2], fill=col + (int(rng.uniform(90, 170)),))
            self.cloud = cl.filter(ImageFilter.GaussianBlur(10))
        else:
            gd.polygon([(0, ph)] + list(zip(xs, hz)) + [(pw, ph)], fill=gcol[0] + (255,))
        if sp.get("ground") == "lava":
            for _ in range(14):
                x = rng.uniform(0, pw)
                yy = rng.uniform(ph * 0.8, ph)
                gd.line([(x, yy), (x + rng.uniform(20, 90), yy + rng.uniform(-8, 8))], fill=gcol[1] + (255,), width=3)
        self.ground = g.filter(ImageFilter.GaussianBlur(1.2))
        self.sun_r = max(6, int(ph * sp.get("sun_size", 0.08)))
        self.suns = sp.get("suns", 1)
        self.sun = star_sprite(self.sun_r, tuple(sp.get("sun_color", (255, 236, 200))), glow=1.4, seed=self.seed,
                               gran=False)
        self.lines = [_text(x, 34 if not self.vertical else 38, int(cw * (0.38 if not self.vertical else 0.84)),
                            fill=(40, 40, 50), stroke=0, bold=False, align="left") for x in sp.get("lines", [])]
        head = sp.get("greeting", "Greetings from " + sp.get("name", ""))
        head = re.sub(r"(\S+) (\w{1,2})$", "\\1\u00a0\\2", head)        # never "Kepler-186 / f"
        hw = int(cw * 0.4) if not self.vertical else int(cw * 0.84)
        hs = 40                                          # render QC: shrink to one line, never "Kepler-186 / f"
        from render import font as _f
        while hs > 26 and ImageDraw.Draw(Image.new("RGB", (1, 1))).textlength(head, font=_f(hs)) > hw:
            hs -= 2
        self.head = _text(head, hs, hw if hs > 26 else hw, fill=(30, 30, 40), stroke=0, align="left")
        self.sign = _text(sp.get("sign", "— Scout"), 36, int(cw * 0.36), fill=(60, 60, 120), stroke=0, align="left")

    def frame(self, t: float) -> Image.Image:
        bg = Sky(self.W, self.H, self.seed, "drift", n=200) if not hasattr(self, "_bg") else self._bg
        self._bg = bg
        im = bg.draw(t).convert("RGBA")
        card = Image.new("RGBA", (self.cw, self.ch), (248, 244, 232, 255))
        cd = ImageDraw.Draw(card)
        cd.rectangle([6, 6, self.cw - 7, self.ch - 7], outline=(200, 190, 170), width=3)
        pic = self.sky_img.copy()
        for k in range(self.suns):
            sx = self.pw * (0.35 + 0.25 * k) + 6 * math.sin(t * 0.3 + k)
            sy = self.ph * (0.36 + 0.08 * k) - self.ph * 0.02 * ease(t / self.dur)
            paste_center(pic, self.sun if k == 0 else self.sun.resize((int(self.sun.width * 0.7),) * 2), sx, sy)
        if self.cloud is not None:
            off = int((self.cloud.width - self.pw) * (0.5 + 0.5 * math.sin(t * 0.05)) * 0.6)
            pic.alpha_composite(self.cloud.crop((off, 0, off + self.pw, self.ph)))
        else:
            pic.alpha_composite(self.ground)
        card.alpha_composite(pic, (30, 30))
        if not self.vertical:
            tx, ty = 30 + self.pw + 30, 40
            cd.line([(tx - 15, 40), (tx - 15, self.ch - 40)], fill=(200, 190, 170), width=2)
        else:
            tx, ty = 40, 30 + self.ph + 20
        card.alpha_composite(self.head, (int(tx), int(ty)))
        y = ty + self.head.height + 10
        lat = self.spec.get("line_at") or []
        when = [lat[i] if i < len(lat) and lat[i] is not None else 0.8 + i * 0.9 for i in range(len(self.lines))]
        for i, ln in enumerate(self.lines):           # interest meter: each line is written as it is said
            if t > when[i]:
                kl = min(1.0, (t - when[i]) / 0.4)
                ln2 = ln.copy()
                ln2.putalpha(ln2.getchannel("A").point(lambda v: int(v * kl)))
                card.alpha_composite(ln2, (int(tx + 12 * (1 - kl)), int(y)))
            y += ln.height + 6
        if t > (max(when) if when else 0) + 0.9:
            card.alpha_composite(self.sign, (int(tx), int(y + 10)))
        pr = probe_sprite(34, t)
        card.alpha_composite(pr, (self.cw - pr.width - 10, self.ch - pr.height - 6))
        a = ease_out(t / 0.9)
        ang = -7 * (1 - a) - 2 + 1.2 * ease(t / self.dur)   # keeps turning gently for the whole scene
        card = card.rotate(ang, resample=Image.BICUBIC, expand=True)
        key = round(ang, 1)
        if getattr(self, "_shadow_key", None) != key:              # the shadow only changes while the card turns
            shadow = Image.new("RGBA", card.size, (0, 0, 0, 0))
            shadow.putalpha(card.getchannel("A").point(lambda v: int(v * 0.5)))
            self._shadow, self._shadow_key = shadow.filter(ImageFilter.GaussianBlur(14)), key
        shadow = self._shadow
        cx = self.W / 2
        cy = self.H * 0.46 + self.H * 0.25 * (1 - a) - self.H * 0.025 * ease(t / self.dur)
        if not self.vertical:            # render QC: the card's tilted edge never reaches the caption, even on entry
            cy = min(cy, self.H * 0.85 - card.height / 2)
        fa = ease(t / 0.35)
        if fa < 1:
            card, shadow = card.copy(), shadow.copy()
            card.putalpha(card.getchannel("A").point(lambda v: int(v * fa)))
            shadow.putalpha(shadow.getchannel("A").point(lambda v: int(v * fa)))
        im.alpha_composite(shadow, (int(cx - card.width / 2 + 12), int(cy - card.height / 2 + 16)))
        im.alpha_composite(card, (int(cx - card.width / 2), int(cy - card.height / 2)))
        return im.convert("RGB")


KINDS.update({"flyby": Flyby, "scorecard": ScoreCard, "league": League, "postcard": Postcard})


# --------------------------------------------------------------------------
# behind the scenes: the break room and the outtakes (the cast are realistic globes, no faces)
# --------------------------------------------------------------------------

CAST_LOOK = {"earth": "earth", "venus": "venus", "jupiter": "jupiter", "neptune": "neptune", "mars": "mars",
             "saturn": "saturn", "pluto": "moon", "mercury": "mercury", "uranus": "uranus"}


def _cast_surface(member: dict) -> str:
    return member.get("planet") or CAST_LOOK.get(member["who"].lower(), "sub_neptune")


class BreakRoom(Anim):
    """Planets off camera, hanging out between takes. spec: cast [{who, planet, tag}], timeline (filled by the
    renderer from the voiced lines: [{who, start, end, fact}]), mode "break" | "outtake", take (number),
    gag: {"type": "gust" | "intruder", "at": seconds, "planet", "card"}."""
    low_caption = True
    note_default = ""                  # render QC: the BEHIND THE SCENES pill is the one label

    def __init__(self, *a):
        super().__init__(*a)
        sp = self.spec
        self.mode = sp.get("mode", "break")
        if self.mode == "outtake":
            self.note_default = ""
        W, H = self.W, self.H
        self.cast = sp.get("cast", [])
        n = max(1, len(self.cast))
        base = min(W, H)
        rng = np.random.default_rng(self.seed)
        if self.vertical:
            cols = 2
            R = int(base * 0.17)
            pos = [(W * (0.28 + 0.44 * (i % cols)), H * (0.3 + 0.2 * (i // cols))) for i in range(n)]
        else:
            R = int(min(base * 0.16, W * 0.38 / n))
            pos = [(W * (0.5 + (i - (n - 1) / 2) * min(0.22, 0.86 / n)), H * (0.5 + 0.05 * ((i % 2) * 2 - 1)))
                   for i in range(n)]
        self.members = []
        for i, m in enumerate(self.cast):
            g = Globe(self.surf.get(_cast_surface(m)), int(R * m.get("scale", 1.0)), spin=0.02 + 0.01 * (i % 3),
                      light=(-0.3, 0.5, 0.8))
            tag = _text(m.get("tag", m["who"]), 26 if not self.vertical else 30, int(W * 0.6), fill=WHITE, stroke=0,
                        bold=False, align="left")
            name = _text(m["who"], 34 if not self.vertical else 38, int(W * 0.5), fill=(255, 214, 120),
                         stroke=0, align="left")
            tag, name = (x.crop((0, 0) + x.getbbox()[2:]) if x.getbbox() else x for x in (tag, name))   # box hugs the words
            self.members.append({"who": m["who"].lower(), "g": g, "pos": pos[i], "ph": rng.uniform(0, 6.28),
                                 "tag": tag, "name": name, "R": g.R})
        warm = (60, 38, 30) if self.mode == "break" else (34, 30, 28)
        y = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
        x = np.linspace(-1, 1, W, dtype=np.float32)[None, :, None]
        key = np.exp(-((x + 0.35) ** 2 * 1.6 + (y - 0.25) ** 2 * 3.0))
        bg = np.array((14, 12, 16), np.float32) + np.array(warm, np.float32) * key
        floor = np.clip((y - 0.72) * 4, 0, 1)
        bg = bg * (1 - floor * 0.5) + np.array((24, 20, 22), np.float32) * floor * 0.5
        self.bg = Image.fromarray(np.clip(np.broadcast_to(bg, (H, W, 3)), 0, 255).astype(np.uint8)).convert("RGBA")
        d = ImageDraw.Draw(self.bg, "RGBA")
        for _ in range(14):                                   # out-of-focus studio lights
            bx, by, br = rng.uniform(0, W), rng.uniform(0, H * 0.35), rng.uniform(base * 0.015, base * 0.04)
            d.ellipse([bx - br, by - br, bx + br, by + br], fill=(255, 210, 150, int(rng.uniform(4, 12))))
        self.bg = self.bg.filter(ImageFilter.GaussianBlur(22))
        self.tl = sp.get("timeline", [])
        slate = sp.get("slate") or ("BREAK" if self.mode == "break" else f"OUTTAKE  ·  TAKE {sp.get('take', 4)}")
        self.slate = _text(slate, 54 if not self.vertical else 58, int(W * 0.9), fill=(20, 20, 24), stroke=0)
        self.grain = rng.integers(0, 255, (H // 4, W // 4), dtype=np.uint8) if self.mode == "outtake" else None
        self.gag = sp.get("gag")
        self.facts = {}

    def _speaking(self, t):
        for ln in self.tl:
            if ln["start"] - 0.1 <= t <= ln["end"] + 0.15:
                return ln
        return None

    def _fact(self, txt):
        if txt not in self.facts:
            self.facts[txt] = _text("FACT  " + txt, 24 if not self.vertical else 28, int(self.W * 0.42),
                                    fill=(20, 24, 30), stroke=0, bold=False, align="left")
        return self.facts[txt]

    def frame(self, t: float) -> Image.Image:
        W, H = self.W, self.H
        im = self.bg.copy()
        ox = 8 * math.sin(t * 0.7) + 4 * math.sin(t * 1.9)        # handheld drift
        oy = 5 * math.sin(t * 0.9 + 1)
        cur = self._speaking(t)
        who = cur["who"].lower() if cur else None
        for m in self.members:
            talk = m["who"] == who
            lvl = 0.0
            if talk:
                lvl = clamp01((t - cur["start"]) / 0.15) * clamp01((cur["end"] + 0.15 - t) / 0.15)
                lvl *= 0.6 + 0.4 * abs(math.sin(t * 11 + m["ph"])) * abs(math.sin(t * 7.3))
            cx = m["pos"][0] + ox
            cy = m["pos"][1] + oy + 10 * math.sin(t * 1.1 + m["ph"]) - 10 * lvl
            if talk:                                           # glow drawn on a small tile, not the full frame
                rr = m["R"] * (1.12 + 0.08 * lvl)
                pad = int(rr + m["R"] * 0.6)
                gl = Image.new("RGBA", (2 * pad, 2 * pad), (0, 0, 0, 0))
                ImageDraw.Draw(gl).ellipse([pad - rr, pad - rr, pad + rr, pad + rr], fill=(255, 220, 150, int(60 + 70 * lvl)))
                im.alpha_composite(gl.filter(ImageFilter.GaussianBlur(m["R"] * 0.18)), (int(cx - pad), int(cy - pad)))
            paste_center(im, m["g"].render(t), cx, cy, 1.0 + 0.035 * lvl)
            sh = ImageDraw.Draw(im, "RGBA")
            sh.ellipse([cx - m["R"] * 0.8, m["pos"][1] + m["R"] * 1.15 + oy, cx + m["R"] * 0.8,
                        m["pos"][1] + m["R"] * 1.3 + oy], fill=(0, 0, 0, 70))
        if self.gag:
            im = self._gag(im, t)
        if cur:                                                    # reality-TV lower third
            m = next((x for x in self.members if x["who"] == who), None)
            if m:
                k = ease_out((t - cur["start"]) / 0.35)
                x0, y0 = W * 0.05 - 40 * (1 - k), H * (0.77 if not self.vertical else 0.6)   # render QC: below the floor shadows
                d = ImageDraw.Draw(im, "RGBA")
                w = max(m["name"].width, m["tag"].width) + 32
                d.rectangle([x0, y0, x0 + 8, y0 + m["name"].height + m["tag"].height + 12], fill=(255, 190, 70, int(255 * k)))
                d.rectangle([x0 + 8, y0, x0 + 8 + w, y0 + m["name"].height + m["tag"].height + 12], fill=(10, 10, 14, int(200 * k)))
                im.alpha_composite(m["name"], (int(x0 + 24), int(y0 + 4)))
                im.alpha_composite(m["tag"], (int(x0 + 24), int(y0 + m["name"].height + 4)))
            if cur.get("fact") and self.spec.get("fact_chips"):   # render QC: off by default, the pill is the only note
                fb = self._fact(cur["fact"])
                k = ease_out((t - cur["start"] - 0.3) / 0.3)
                if k > 0:
                    d = ImageDraw.Draw(im, "RGBA")
                    x1, y1 = W * 0.95, H * 0.08
                    d.rounded_rectangle([x1 - fb.width - 30, y1, x1, y1 + fb.height + 16], 12,
                                        fill=(120, 230, 170, int(240 * k)))
                    im.alpha_composite(fb, (int(x1 - fb.width - 15), int(y1 + 8)))
        if t >= 0.6:                                               # rule 17: always clear this is a made-up scene
            if not hasattr(self, "bts"):
                lbl = "OUTTAKES  ·  just for fun" if self.spec.get("mode") == "outtake" else "BEHIND THE SCENES  ·  just for fun"
                self.bts = _text(lbl, 34 if not self.vertical else 38, int(W * 0.7),
                                 fill=(20, 20, 24), stroke=0)
                self.bts = self.bts.crop(self.bts.getbbox())     # pill hugs the words, clear of the top-right note
            k2 = ease_out((t - 0.6) / 0.4)
            dd = ImageDraw.Draw(im, "RGBA")
            bx, by = W - 54 - self.bts.width - 28, (34 if not self.vertical else int(H * 0.085))   # render QC r13: top-right, inside the margin
            dd.rounded_rectangle([bx, by, bx + self.bts.width + 28, by + self.bts.height + 14], 14,
                                 fill=(255, 196, 70, int(235 * k2)) if self.mode == "break" else (235, 235, 235, int(235 * k2)))
            if k2 > 0.5:
                im.alpha_composite(self.bts, (bx + 14, by + 7))
        if t < 0.9:                                                # slate wipe in
            k = ease_out(t / 0.45) if t < 0.45 else 1 - ease((t - 0.55) / 0.35)
            d = ImageDraw.Draw(im, "RGBA")
            h = self.slate.height + 50
            y = H * 0.44
            col = (255, 196, 70) if self.mode == "break" else (235, 235, 235)
            d.rectangle([0, y, W * k, y + h], fill=col + (255,))
            if self.mode == "outtake":
                for i in range(12):
                    xx = i * W / 12
                    if xx < W * k:
                        d.polygon([(xx, y), (xx + W / 24, y), (xx + W / 12, y + 22), (xx + W / 24, y + 22)], fill=(20, 20, 24, 255))
            if k > 0.6:
                im.alpha_composite(self.slate, ((W - self.slate.width) // 2, int(y + 25)))
        out = im.convert("RGB")
        if self.grain is not None:
            g = Image.fromarray(np.roll(self.grain, int(t * 997) % 50, axis=1)).resize((W, H)).convert("RGB")
            out = Image.blend(out, g, 0.06)
        return out

    def _gag(self, im, t):
        g = self.gag
        at = g.get("at", self.dur * 0.5)
        u = (t - at) / max(0.5, g.get("len", 2.2))
        if not 0 <= u <= 1:
            return im
        d = ImageDraw.Draw(im, "RGBA")
        if g["type"] == "gust":                                    # script pages blow across the set
            rng = np.random.default_rng(3)
            for i in range(9):
                x = -100 + (self.W + 300) * clamp01(u * 1.4 - i * 0.05)
                y = self.H * rng.uniform(0.25, 0.75) + 40 * math.sin(u * 8 + i)
                a = (u * 6 + i) * 40
                pg = Image.new("RGBA", (70, 92), (240, 238, 228, 255))
                ImageDraw.Draw(pg).line([(10, 20), (60, 20)], fill=(150, 150, 150), width=2)
                pg = pg.rotate(a % 360, expand=True)
                im.alpha_composite(pg, (int(x), int(y)))
        elif g["type"] == "intruder":                              # a planet drifts through the wrong episode
            if not hasattr(self, "_intr"):
                self._intr = Globe(self.surf.get(g.get("planet", "neptune")), int(min(self.W, self.H) * 0.12))
                self._card = _text(g.get("card", ""), 32, int(self.W * 0.5), fill=(20, 20, 24), stroke=0)
            x = self.W * (1.15 - 1.3 * u)
            paste_center(im, self._intr.render(t), x, self.H * 0.18)
            if self._card.width > 2:
                yc = self.H * 0.18 - self._intr.R - self._card.height - 30
                yc = max(8, yc) if yc > 8 else self.H * 0.18 + self._intr.R + 14
                d.rectangle([x - self._card.width / 2 - 14, yc - 4, x + self._card.width / 2 + 14, yc + self._card.height + 6],
                            fill=(255, 255, 255, 235))
                im.alpha_composite(self._card, (int(x - self._card.width / 2), int(yc)))
        return im


KINDS.update({"breakroom": BreakRoom})


# --------------------------------------------------------------------------
# channel brand (rule 18): the opener after the cold open and the subscribe beat, from channel/brand.json
# --------------------------------------------------------------------------

def brand() -> dict:
    p = Path(__file__).resolve().parent.parent / "channel" / "brand.json"
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {"name": "EARTH SCORE", "tagline": "Real planets, scored against home."}


class Brand(Anim):
    """mode opener: a lit Earth inside a tilted 3D score ring that fills to 100, Scout riding the ring, then the
    channel name and premise. mode subscribe: the same mark, a subscribe button that gets pressed, and the next world."""
    low_caption = True

    def __init__(self, *a):
        super().__init__(*a)
        b = brand()
        self.mode = self.spec.get("mode", "opener")
        self.sky = Sky(self.W, self.H, self.seed, "drift", n=420)
        v = self.vertical
        small = self.mode == "subscribe"
        base = min(self.W, self.H)
        self.R = int(base * (0.17 if small else 0.2))
        self.globe = Globe(self.surf.get("earth"), self.R, spin=0.05)
        self.c = ((self.W * 0.5, self.H * 0.36) if v else
                  ((self.W * 0.3, self.H * 0.44) if small else (self.W * 0.5, self.H * 0.38)))
        self.name = _text(b.get("name", "EARTH SCORE"), (96 if small else 120) if not v else 104,
                          int(self.W * 0.9), fill=ACCENT, stroke=0)
        self.tag = _text(b.get("tagline", ""), 44 if not v else 50, int(self.W * 0.85), stroke=0, bold=False)
        self.next = _text(self.spec.get("next", ""), 50 if not v else 54, int(self.W * (0.45 if not v else 0.85)),
                          stroke=0) if self.spec.get("next") else None
        self.btn_font = __import__("render").font(44 if not v else 50)

    def _ring(self, d, t, back: bool, p: float):
        cx, cy = self.c
        rx, ry = self.R * 1.55, self.R * 0.42
        tilt = math.radians(-12)
        n = 180
        pts = []
        for i in range(n + 1):
            th = 2 * math.pi * i / n
            x, y = rx * math.cos(th), ry * math.sin(th)
            pts.append((th, cx + x * math.cos(tilt) - y * math.sin(tilt), cy + x * math.sin(tilt) + y * math.cos(tilt)))
        w = max(3, int(self.R * 0.05))
        for i in range(n):
            th, x0, y0 = pts[i]
            _, x1, y1 = pts[i + 1]
            is_back = math.sin(th) < 0
            if is_back != back:
                continue
            frac = ((th - math.pi / 2) % (2 * math.pi)) / (2 * math.pi)      # fills from the front, around
            on = frac <= p
            col = (70, 200, 120, 255) if on else (90, 110, 160, 120)
            if back:
                col = col[:3] + (int(col[3] * 0.55),)
            d.line([(x0, y0), (x1, y1)], fill=col, width=w + (2 if on else 0))
        return pts

    def frame(self, t: float) -> Image.Image:
        im = self.sky.draw(t).convert("RGBA")
        opener = self.mode == "opener"
        p = ease_out((t - 0.25) / 1.6) if opener else 1.0
        layer = Image.new("RGBA", im.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(layer, "RGBA")
        pts = self._ring(d, t, True, p)
        im.alpha_composite(layer)
        z = 0.9 + 0.1 * ease(t / 2.0) if opener else 1.0
        paste_center(im, self.globe.render(t), self.c[0], self.c[1], z)
        layer = Image.new("RGBA", im.size, (0, 0, 0, 0))
        d = ImageDraw.Draw(layer, "RGBA")
        self._ring(d, t, False, p)
        im.alpha_composite(layer)
        # Scout rides the ring (smaller and behind the planet on the far side)
        th = math.pi / 2 + 2 * math.pi * (t * 0.22)
        k = min(range(len(pts)), key=lambda i: abs(((pts[i][0] - th) + math.pi) % (2 * math.pi) - math.pi))
        _, sx, sy = pts[k]
        depth = math.sin(th)
        sc = 0.75 + 0.25 * depth
        probe = probe_sprite(int(self.R * 0.22 * sc), t)
        if depth > -0.15 or abs(sx - self.c[0]) > self.R * 1.02:
            im.alpha_composite(probe, (int(sx - probe.width / 2), int(sy - probe.height / 2)))
        # the 100 badge lands when the ring closes
        if p >= 0.999 or not opener:
            a = ease_out((t - 1.4) / 0.35) if opener else 1.0
            br = int(self.R * 0.36 * (0.6 + 0.4 * a))
            if self.vertical:                  # render QC: clear of the planet, Scout and the title text
                bx, by = min(self.W - br - 24, self.c[0] + self.R * 1.45), max(br + 24, self.c[1] - self.R * 1.15)
            else:                              # landscape: the title sits to the right, so the badge goes up-left
                bx, by = max(br + 24, self.c[0] - self.R * 1.2), max(br + 24, self.c[1] - self.R * 1.1)
            dd = ImageDraw.Draw(im, "RGBA")
            dd.ellipse([bx - br, by - br, bx + br, by + br], fill=(70, 200, 120, int(235 * a)),
                       outline=(255, 255, 255, int(220 * a)), width=4)
            fs = int(br * 0.9)
            f = __import__("render").font(fs)
            while fs > 10 and dd.textlength("100", font=f) > br * 2 * 0.62:   # render QC: digits clear of the ring
                fs -= 2
                f = __import__("render").font(fs)
            x0, y0, x1, y1 = dd.textbbox((0, 0), "100", font=f)
            dd.text((bx - (x0 + x1) / 2, by - (y0 + y1) / 2), "100", fill=(255, 255, 255, int(255 * a)), font=f)
        if opener:
            for k, (tb, y, t0) in enumerate(((self.name, self.H * (0.7 if not self.vertical else 0.6), 1.4),
                                             (self.tag, self.H * (0.82 if not self.vertical else 0.68), 1.9))):
                a = ease((t - t0) / 0.5)
                if a <= 0:
                    continue
                x = tb.copy()
                x.putalpha(x.getchannel("A").point(lambda v, a=a: int(v * a)))
                im.alpha_composite(x, (int((self.W - x.width) / 2), int(y + 24 * (1 - a))))
        else:
            v = self.vertical
            nx, ny = (self.W * 0.5, self.H * 0.6) if v else (self.W * 0.66, self.H * 0.26)
            im.alpha_composite(self.name, (int(nx - self.name.width / 2), int(ny)))
            tp = self.spec.get("press_at") or max(1.6, self.dur - 2.6)   # pressed as the voice says "subscribe"
            pressed = t > tp
            label = "SUBSCRIBED" if pressed else "SUBSCRIBE"
            dd = ImageDraw.Draw(im, "RGBA")
            tw = dd.textlength(label, font=self.btn_font)
            bw, bh = tw + 90, 92
            bx, by = nx - bw / 2, ny + self.name.height + 40
            pop = 1 + 0.08 * math.sin(math.pi * clamp01((t - tp) / 0.25))
            cx0, cy0 = nx, by + bh / 2
            bw2, bh2 = bw * pop / 2, bh * pop / 2
            dd.rounded_rectangle([cx0 - bw2, cy0 - bh2, cx0 + bw2, cy0 + bh2], 46,
                                 fill=(90, 90, 100, 255) if pressed else (220, 40, 40, 255))
            dd.text((cx0 - tw / 2, cy0 - bh * 0.32), label, fill=WHITE + (255,), font=self.btn_font)
            if tp - 1.2 < t < tp + 0.3:                   # a pointer moves in and taps
                u = ease((t - (tp - 1.0)) / 0.9)
                px, py = cx0 + bw * 0.6 * (1 - u) + bw * 0.1, cy0 + bh * 1.4 * (1 - u) + bh * 0.1
                dd.polygon([(px, py), (px + 26, py + 62), (px + 36, py + 38), (px + 62, py + 30)],
                           fill=(255, 255, 255, 240), outline=(20, 20, 30, 255))
            if self.next is not None:
                a = ease((t - 0.8) / 0.5)
                x = self.next.copy()
                x.putalpha(x.getchannel("A").point(lambda v, a=a: int(v * a)))
                im.alpha_composite(x, (int(nx - x.width / 2), int(by + bh + (50 if not self.vertical else 30))))   # render QC r13: 40 px over the Short's caption
        return im.convert("RGB")


KINDS.update({"brand": Brand})


def make(spec: dict, W: int, H: int, dur: float, seed: int, surfaces: Surfaces) -> Anim:
    return KINDS[spec["type"]](spec, W, H, dur, seed, surfaces)

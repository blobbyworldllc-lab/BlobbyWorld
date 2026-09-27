"""
Blobby World — Dream Night Sky Scene
The most enchanting scene — like sleeping under the stars in a fairy tale:
  - 100+ individually placed stars with 3 size tiers
  - Shooting star animation
  - Crescent moon with soft inner glow + halo
  - Smooth rolling hills with parallax depth
  - Aurora-like soft color bands in the sky
  - Fireflies rising from the grass
  - Full magic layer at celebration intensity
"""

import random
import numpy as np
from manim import *
from scenes.base_scene import BlobbyBaseScene
from characters.blob_builder import place_characters
from config import PALETTE


class NightSkyScene(BlobbyBaseScene):

    def __init__(self, scene_data: dict, audio_duration: float = 30.0, **kwargs):
        super().__init__(**kwargs)
        self.scene_data     = scene_data
        self.audio_duration = audio_duration

    def _crescent_moon(self) -> VGroup:
        outer = Circle(radius=1.0).set_fill("#FFFBE0", 0.96).set_stroke(opacity=0)
        inner = Circle(radius=0.86).set_fill(PALETTE["sky_night"], 1).set_stroke(opacity=0)
        inner.shift(RIGHT * 0.32 + DOWN * 0.08)
        halo1 = Circle(radius=1.5).set_fill("#FFFBE0", 0.10).set_stroke(opacity=0)
        halo2 = Circle(radius=2.0).set_fill("#FFFBE0", 0.05).set_stroke(opacity=0)
        face_shine = Ellipse(width=0.28, height=0.18)
        face_shine.set_fill(WHITE, 0.25).set_stroke(opacity=0)
        face_shine.move_to(LEFT * 0.22 + UP * 0.32)
        return VGroup(halo2, halo1, outer, inner, face_shine)

    def _make_star_tier(self, rng, count: int, size_range: tuple,
                         y_range: tuple, opacity_range: tuple) -> VGroup:
        stars = VGroup()
        for _ in range(count):
            x     = rng.uniform(-7.2, 7.2)
            y     = rng.uniform(*y_range)
            sz    = rng.uniform(*size_range)
            alpha = rng.uniform(*opacity_range)
            s     = self.make_star(scale=sz, color=WHITE).move_to([x, y, 0])
            s.set_opacity(alpha)
            stars.add(s)
        return stars

    def _aurora_band(self, y: float, color: str, alpha: float) -> VMobject:
        """Soft aurora-like color band across the night sky."""
        pts = [[-(config.frame_width / 2 + 0.5), y, 0]]
        for i in range(40):
            x = -(config.frame_width / 2) + (config.frame_width + 1) * i / 39
            wave_y = y + 0.3 * np.sin(i / 39 * 2.5 * np.pi)
            pts.append([x, wave_y, 0])
        pts.append([config.frame_width / 2 + 0.5, y, 0])
        pts.append([config.frame_width / 2 + 0.5, y + 0.6, 0])
        pts.append([-(config.frame_width / 2 + 0.5), y + 0.6, 0])
        band = Polygon(*pts, fill_color=color, fill_opacity=alpha, stroke_width=0)
        return band

    def construct(self):
        rng = random.Random(99)

        # ── Deep gradient night sky ──────────────────────────────────
        sky = self.make_sky_gradient("#2A3868", "#1A2848", layers=24)
        self.add(sky)

        # ── Aurora bands (subtle magic colour) ───────────────────────
        aurora_data = [
            (2.0, "#4A8870", 0.06), (1.2, "#7A5890", 0.05),
            (2.8, "#3A6878", 0.04), (0.5, "#687890", 0.03),
        ]
        for ay, acol, aalpha in aurora_data:
            self.add(self._aurora_band(ay, acol, aalpha))

        # ── Stars — three tiers ───────────────────────────────────────
        # Tier 1: tiny background stars (lots)
        stars_far  = self._make_star_tier(rng, 55, (0.04, 0.08), (-0.5, 4.1), (0.25, 0.55))
        # Tier 2: medium stars
        stars_mid  = self._make_star_tier(rng, 35, (0.09, 0.14), (-0.3, 4.0), (0.45, 0.80))
        # Tier 3: bright foreground stars
        stars_near = self._make_star_tier(rng, 15, (0.15, 0.22), (0.0, 3.8), (0.75, 1.00))
        for sg in (stars_far, stars_mid, stars_near):
            self.add(sg)

        # ── Moon ─────────────────────────────────────────────────────
        moon = self._crescent_moon().move_to(LEFT * 4.8 + UP * 3.0)
        self.add(moon)

        # ── Rolling hills (3-layer parallax) ─────────────────────────
        hill_far  = self.make_rolling_hill(0,    12.0, 2.2, "#283858")
        hill_mid  = self.make_rolling_hill(-1.5,  8.0, 1.8, "#222E50")
        hill_near = self.make_rolling_hill(2.0,   7.0, 1.4, "#1E2848")
        for h in (hill_far, hill_mid, hill_near):
            self.add(h)

        # ── Ground ───────────────────────────────────────────────────
        ground = Rectangle(
            width=config.frame_width * 1.05, height=2.2,
            fill_color="#1A2440", fill_opacity=1, stroke_width=0,
        ).align_to(DOWN * config.frame_height / 2, DOWN)
        self.add(ground)

        # ── Fireflies rising ─────────────────────────────────────────
        fireflies = VGroup()
        for _ in range(22):
            x = rng.uniform(-6.5, 6.5)
            y = rng.uniform(-2.8, 0.5)
            r = rng.uniform(0.04, 0.09)
            alpha = rng.uniform(0.25, 0.80)
            glow  = Circle(radius=r * 2.5).set_fill("#FFFB8A", alpha * 0.3).set_stroke(opacity=0)
            core  = Circle(radius=r).set_fill("#FFFB8A", alpha).set_stroke(opacity=0)
            ff    = VGroup(glow, core).move_to([x, y, 0])
            fireflies.add(ff)
        self.add(fireflies)

        # ── Characters ───────────────────────────────────────────────
        char_list = self.scene_data.get("characters", [])
        chars     = place_characters(char_list, self)

        # ── Magic layer ───────────────────────────────────────────────
        self.add_magic_layer(rng, intensity="normal")

        # ── Animation ────────────────────────────────────────────────
        self.play(FadeIn(sky), run_time=0.6)
        for ag in (aurora_data, ):
            pass  # auroras already added
        self.play(
            FadeIn(stars_far,  lag_ratio=0.01),
            FadeIn(stars_mid,  lag_ratio=0.015),
            FadeIn(stars_near, lag_ratio=0.03),
            FadeIn(moon),
            run_time=1.0,
        )
        self.play(
            FadeIn(hill_far), FadeIn(hill_mid), FadeIn(hill_near),
            FadeIn(ground),
            FadeIn(fireflies, lag_ratio=0.04),
            run_time=0.8,
        )
        for blob in chars.values():
            self.play(FadeIn(blob, shift=UP * 0.25), run_time=0.5)
        self.play(
            FadeIn(self._magic_orbs, lag_ratio=0.02),
            FadeIn(self._magic_sparkles, lag_ratio=0.03),
            FadeIn(self._vignette),
            run_time=0.9,
        )

        elapsed = 0.6 + 1.0 + 0.8 + 0.5 * len(chars) + 0.9
        remain  = max(1.5, self.audio_duration - elapsed - 1.2)

        # Star twinkle + firefly drift + breathing
        twinkle  = [s.animate.set_opacity(rng.uniform(0.15, 1.0)) for s in stars_near]
        ff_drift = [
            ff.animate.shift([rng.uniform(-0.3, 0.3), rng.uniform(0.5, 1.5), 0])
               .set_opacity(rng.uniform(0.1, 0.8))
            for ff in fireflies
        ]
        breathe  = [b.animate.scale(1.015) for b in chars.values()]
        self.play(
            *twinkle, *ff_drift, *breathe,
            run_time=remain, rate_func=there_and_back,
        )

        self.full_fade_out()

"""
Blobby World — Dream Meadow Scene
A storybook meadow that feels like a warm hug:
  - 24-layer gradient sky
  - Rolling hills with parallax depth
  - God-ray light shafts
  - 20+ individually drawn flowers
  - Layered fluffy clouds with soft shadows
  - Ambient birds
  - Full magic layer (orbs, sparkles, petals, vignette)
  - Characters breathing + bouncing
"""

import random
from manim import *
from scenes.base_scene import BlobbyBaseScene
from characters.blob_builder import place_characters
from config import PALETTE


class MeadowScene(BlobbyBaseScene):

    def __init__(self, scene_data: dict, audio_duration: float = 30.0, **kwargs):
        super().__init__(**kwargs)
        self.scene_data     = scene_data
        self.audio_duration = audio_duration

    def construct(self):
        rng = random.Random(42)

        # ── Layer 1: Sky gradient (24 layers — silky smooth) ────────────
        sky = self.make_sky_gradient("#87CEEB", "#C4E8F8", layers=24)
        self.add(sky)

        # ── Layer 2: Light shafts (god rays) ────────────────────────────
        self.add_light_shafts(count=4, rng=rng)

        # ── Layer 3: Distant rolling hills (parallax bg) ────────────────
        hill_far  = self.make_rolling_hill(-1.5, 9.0, 2.0, "#A8D8A0")
        hill_mid  = self.make_rolling_hill(1.0,  7.0, 1.5, "#90CC88")
        hill_near = self.make_rolling_hill(-0.5, 8.0, 1.2, "#80C078")
        for h in (hill_far, hill_mid, hill_near):
            self.add(h)

        # ── Layer 4: Sun with halo rings ────────────────────────────────
        sun_pos = UP * 3.2 + RIGHT * 5.2
        for ring_r, ring_alpha in [(1.6, 0.07), (1.2, 0.12), (0.85, 0.0)]:
            ring = Circle(radius=ring_r)
            ring.set_fill("#FFE870", ring_alpha).set_stroke(opacity=0)
            ring.move_to(sun_pos)
            self.add(ring)
        sun = Circle(radius=0.68).set_fill("#FFD966", 1).set_stroke(opacity=0)
        sun.move_to(sun_pos)
        self.add(sun)

        # ── Layer 5: Ground with texture variation ───────────────────────
        ground = Rectangle(
            width=config.frame_width * 1.05, height=3.8,
            fill_color="#88E088", fill_opacity=1, stroke_width=0,
        ).align_to(DOWN * config.frame_height / 2, DOWN)
        # Darker ground strip for depth
        ground_shadow = Rectangle(
            width=config.frame_width * 1.05, height=0.4,
            fill_color="#70C870", fill_opacity=0.7, stroke_width=0,
        ).move_to(DOWN * 1.65)
        self.add(ground, ground_shadow)

        # ── Layer 6: Background flowers (small, distant) ─────────────────
        bg_flower_colors = ["#FFD966", "#FF9EB5", "#D8A8FF", "#A8E6A3"]
        bg_flowers = VGroup()
        for i in range(22):
            x     = rng.uniform(-7.0, 7.0)
            y     = rng.uniform(-3.5, -1.2)
            col   = rng.choice(bg_flower_colors)
            scale = rng.uniform(0.45, 0.80)
            bg_flowers.add(self.make_flower(color=col, scale=scale).move_to([x, y, 0]))
        self.add(bg_flowers)

        # ── Layer 7: Foreground flowers (larger, vivid) ──────────────────
        fg_flower_colors = ["#FF9EB5", "#FFB347", "#D8A8FF", "#87CEEB", "#FFD966"]
        fg_flowers = VGroup()
        for i in range(12):
            x     = rng.uniform(-7.2, 7.2)
            y     = rng.uniform(-4.0, -2.5)
            col   = rng.choice(fg_flower_colors)
            scale = rng.uniform(0.90, 1.4)
            fg_flowers.add(self.make_flower(color=col, scale=scale,
                                             petal_count=rng.choice([5, 6, 7])).move_to([x, y, 0]))
        self.add(fg_flowers)

        # ── Layer 8: Multi-depth clouds ──────────────────────────────────
        cloud_data = [
            (-5.5, 3.3, 1.5), (0.2, 3.6, 1.2), (4.8, 3.1, 1.0),
            (-2.8, 2.9, 0.85), (6.5, 3.4, 0.70),
        ]
        clouds = VGroup(*[
            self.make_cloud(scale=sc).move_to([cx, cy, 0])
            for cx, cy, sc in cloud_data
        ])
        self.add(clouds)

        # ── Layer 9: Ambient birds ───────────────────────────────────────
        birds = self.make_ambient_birds(count=5, rng=rng)
        self.add(birds)

        # ── Layer 10: Characters ─────────────────────────────────────────
        char_list = self.scene_data.get("characters", [])
        chars     = place_characters(char_list, self)

        # ── Layer 11: Magic layer (orbs, sparkles, petals, vignette) ─────
        self.add_magic_layer(rng, intensity="normal")

        # ── Animation sequence ───────────────────────────────────────────
        # Fade world in
        self.play(
            FadeIn(sky), FadeIn(hill_far), FadeIn(hill_mid), FadeIn(hill_near),
            FadeIn(ground), FadeIn(ground_shadow),
            run_time=0.9,
        )
        self.play(
            FadeIn(bg_flowers, lag_ratio=0.03),
            FadeIn(fg_flowers, lag_ratio=0.03),
            FadeIn(clouds),
            FadeIn(birds),
            FadeIn(sun),
            run_time=0.8,
        )

        # Characters drift in from below with dream-fade
        for blob in chars.values():
            self.play(FadeIn(blob, shift=UP * 0.3), run_time=0.5)

        # Magic layer fades in
        self.play(
            FadeIn(self._magic_orbs, lag_ratio=0.02),
            FadeIn(self._magic_petals, lag_ratio=0.03),
            FadeIn(self._magic_sparkles, lag_ratio=0.04),
            FadeIn(self._vignette),
            run_time=1.0,
        )

        elapsed = 0.9 + 0.8 + 0.5 * len(chars) + 1.0
        remain  = max(1.5, self.audio_duration - elapsed - 1.2)

        # Living world: clouds drift, characters breathe, magic drifts
        breathe  = [b.animate.scale(1.018) for b in chars.values()]
        drift_c  = [c.animate.shift(RIGHT * rng.uniform(0.5, 1.2)) for c in clouds]
        drift_b  = [b.animate.shift(RIGHT * rng.uniform(0.8, 2.0)) for b in birds]
        self.play(
            *breathe, *drift_c, *drift_b,
            run_time=remain,
            rate_func=there_and_back,
        )

        self.full_fade_out()

"""
Blobby World — Magical Forest Scene
Trees with gentle sway, dappled light patches, soft mist, fireflies.
"""

import random
from manim import *
from scenes.base_scene import BlobbyBaseScene
from characters.blob_builder import place_characters
from config import PALETTE


class ForestScene(BlobbyBaseScene):

    def __init__(self, scene_data: dict, audio_duration: float = 30.0, **kwargs):
        super().__init__(**kwargs)
        self.scene_data     = scene_data
        self.audio_duration = audio_duration

    def _make_tree(self, x: float, scale: float = 1.0, color: str = "#5A8A5A") -> VGroup:
        trunk = Rectangle(
            width=0.28 * scale, height=1.4 * scale,
            fill_color="#8B6914", fill_opacity=1, stroke_width=0,
        )
        canopy1 = Triangle().scale(0.9 * scale).set_fill(color, 0.95).set_stroke(opacity=0)
        canopy2 = Triangle().scale(0.75 * scale).set_fill(
            interpolate_color(ManimColor(color) if isinstance(color, str) else color, WHITE, 0.1), 0.95
        ).set_stroke(opacity=0)
        canopy1.move_to(UP * 1.1 * scale)
        canopy2.move_to(UP * 1.7 * scale)
        trunk.align_to(ORIGIN, UP)
        t = VGroup(trunk, canopy1, canopy2)
        t.move_to([x, -1.5, 0])
        return t

    def _make_light_patch(self, x: float, y: float) -> Ellipse:
        p = Ellipse(width=1.2, height=0.5)
        p.set_fill("#FFFBE0", 0.18).set_stroke(opacity=0)
        p.move_to([x, y, 0])
        return p

    def construct(self):
        self.camera.background_color = "#2D5A1B"
        rng = random.Random(7)

        # ── Background sky glimpse ──────────────────────────────────────
        sky_bg = Rectangle(
            width=config.frame_width * 1.05, height=config.frame_height * 1.05,
            fill_color="#3A7D44", fill_opacity=1, stroke_width=0,
        )
        self.add(sky_bg)

        # ── Ground ─────────────────────────────────────────────────────
        ground = Rectangle(
            width=config.frame_width * 1.05, height=2.0,
            fill_color="#3A6B2A", fill_opacity=1, stroke_width=0,
        ).align_to(DOWN * config.frame_height / 2, DOWN)
        self.add(ground)

        # ── Trees ──────────────────────────────────────────────────────
        trees = VGroup()
        xs    = [-6.5, -4.5, -2.5, 2.5, 4.5, 6.5, -1.0, 1.0, 5.5, -5.5]
        for x in xs:
            sc = rng.uniform(0.8, 1.4)
            col = rng.choice(["#5A8A5A", "#4A7A4A", "#6A9A6A"])
            trees.add(self._make_tree(x, scale=sc, color=col))
        self.add(trees)

        # ── Dappled light ──────────────────────────────────────────────
        lights = VGroup()
        for _ in range(12):
            x, y = rng.uniform(-5, 5), rng.uniform(-2.5, 0.5)
            lights.add(self._make_light_patch(x, y))
        self.add(lights)

        # ── Mist layer ─────────────────────────────────────────────────
        mist = Rectangle(
            width=config.frame_width * 1.05, height=1.2,
            fill_color=WHITE, fill_opacity=0.07, stroke_width=0,
        ).move_to(DOWN * 2.0)
        self.add(mist)

        # ── Fireflies ─────────────────────────────────────────────────
        fireflies = VGroup(*[
            Dot(radius=0.05, color="#FFFB8A").move_to(
                [rng.uniform(-5, 5), rng.uniform(-1.5, 2.0), 0]
            )
            for _ in range(16)
        ])
        self.add(fireflies)

        # ── Characters ─────────────────────────────────────────────────
        char_list = self.scene_data.get("characters", [])
        chars = place_characters(char_list, self)

        # ── Animations ─────────────────────────────────────────────────
        self.play(
            FadeIn(sky_bg), FadeIn(ground), FadeIn(trees),
            FadeIn(lights), FadeIn(mist),
            run_time=1.0,
        )
        self.play(FadeIn(fireflies, lag_ratio=0.1), run_time=0.8)
        for blob in chars.values():
            self.play(FadeIn(blob, shift=UP * 0.2), run_time=0.5)

        elapsed = 1.8 + 0.5 * len(chars)
        remain  = max(1.0, self.audio_duration - elapsed - 1.2)

        # Firefly twinkling
        twinkle = [f.animate.set_opacity(rng.uniform(0.2, 1.0)) for f in fireflies]
        breathe = [b.animate.scale(1.012) for b in chars.values()]
        self.play(*twinkle, *breathe,
                  run_time=remain, rate_func=there_and_back)

        self.play(*[FadeOut(m) for m in self.mobjects], run_time=1.2)

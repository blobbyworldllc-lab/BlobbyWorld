"""
Blobby World — Colorful Playground Scene
Slide, swings, see-saw, sandbox, bright sunny day.
"""

import random
from manim import *
from scenes.base_scene import BlobbyBaseScene
from characters.blob_builder import place_characters
from config import PALETTE


class PlaygroundScene(BlobbyBaseScene):

    def __init__(self, scene_data: dict, audio_duration: float = 30.0, **kwargs):
        super().__init__(**kwargs)
        self.scene_data     = scene_data
        self.audio_duration = audio_duration

    def construct(self):
        rng = random.Random(17)

        sky = self.make_sky_gradient(PALETTE["sky_day"], "#C9E8F5")
        self.add(sky)

        sun = Circle(radius=0.65).set_fill("#FFD966", 1).set_stroke(opacity=0)
        sun.move_to(UP * 3.0 + RIGHT * 5.5)
        self.add(sun)

        # Grass
        ground = Rectangle(
            width=config.frame_width * 1.05, height=3.2,
            fill_color="#90EE90", fill_opacity=1, stroke_width=0,
        ).align_to(DOWN * config.frame_height / 2, DOWN)
        self.add(ground)

        # Rubber path / tarmac
        path = Rectangle(
            width=config.frame_width * 1.05, height=0.8,
            fill_color="#C8C8C8", fill_opacity=0.6, stroke_width=0,
        ).move_to(DOWN * 2.0)
        self.add(path)

        # ── Slide ──────────────────────────────────────────────────────
        slide_pole = Line([-3.5, -1.2, 0], [-3.5, 1.5, 0],
                          stroke_color="#A0A0FF", stroke_width=10)
        platform   = Rectangle(
            width=0.9, height=0.2,
            fill_color="#A0A0FF", fill_opacity=1, stroke_width=0,
        ).move_to([-3.5, 1.6, 0])
        slide_ramp = Line([-3.1, 1.5, 0], [-1.8, -1.0, 0],
                          stroke_color="#FF9EB5", stroke_width=12)
        self.add(slide_pole, platform, slide_ramp)

        # ── Swings ─────────────────────────────────────────────────────
        swing_bar = Line(RIGHT * 1.5 + UP * 2.0, RIGHT * 4.0 + UP * 2.0,
                         stroke_color="#8B6914", stroke_width=8)
        rope_l = Line([2.0, 2.0, 0], [2.0, 0.5, 0], stroke_color="#C8A882", stroke_width=4)
        rope_r = Line([3.5, 2.0, 0], [3.5, 0.5, 0], stroke_color="#C8A882", stroke_width=4)
        seat   = Line([1.85, 0.5, 0], [3.65, 0.5, 0],
                      stroke_color="#FFD966", stroke_width=10)
        self.add(swing_bar, rope_l, rope_r, seat)

        # ── Sandbox ────────────────────────────────────────────────────
        sandbox = Ellipse(
            width=2.5, height=0.7,
            fill_color=PALETTE["sand"], fill_opacity=0.85, stroke_color="#C8A882", stroke_width=5,
        ).move_to(LEFT * 5.5 + DOWN * 2.5)
        self.add(sandbox)

        # Clouds
        clouds = VGroup()
        for cx, cy in [(-5, 3.2), (1.5, 3.5), (6.0, 2.9)]:
            clouds.add(self.make_cloud(rng.uniform(0.8, 1.3)).move_to([cx, cy, 0]))
        self.add(clouds)

        # Characters
        char_list = self.scene_data.get("characters", [])
        chars = place_characters(char_list, self)

        # Animate
        self.play(FadeIn(sky), FadeIn(ground), FadeIn(path), FadeIn(sun), run_time=0.7)
        self.play(
            FadeIn(slide_pole), FadeIn(platform), FadeIn(slide_ramp),
            FadeIn(swing_bar), FadeIn(rope_l), FadeIn(rope_r), FadeIn(seat),
            FadeIn(sandbox), FadeIn(clouds), run_time=0.8,
        )
        for blob in chars.values():
            self.play(FadeIn(blob, shift=UP * 0.25), run_time=0.5)

        elapsed = 1.5 + 0.5 * len(chars)
        remain  = max(1.0, self.audio_duration - elapsed - 1.2)

        breathe = [b.animate.scale(1.012) for b in chars.values()]
        drift   = [c.animate.shift(RIGHT * 0.6) for c in clouds]
        self.play(*breathe, *drift, run_time=remain, rate_func=there_and_back)
        self.play(*[FadeOut(m) for m in self.mobjects], run_time=1.2)

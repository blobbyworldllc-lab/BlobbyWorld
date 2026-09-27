"""
Blobby World — Cozy Rainy Day Indoors Scene
Rain on the window, warm interior, steaming mug, candle glow.
"""

import random
from manim import *
from scenes.base_scene import BlobbyBaseScene
from characters.blob_builder import place_characters
from config import PALETTE


class RainyDayScene(BlobbyBaseScene):

    def __init__(self, scene_data: dict, audio_duration: float = 30.0, **kwargs):
        super().__init__(**kwargs)
        self.scene_data     = scene_data
        self.audio_duration = audio_duration

    def construct(self):
        rng = random.Random(66)

        # Warm wall
        wall = Rectangle(
            width=config.frame_width * 1.05, height=config.frame_height * 1.05,
            fill_color="#FFF4E8", fill_opacity=1, stroke_width=0,
        )
        self.add(wall)

        # Floor
        floor = Rectangle(
            width=config.frame_width * 1.05, height=2.5,
            fill_color="#D4A574", fill_opacity=1, stroke_width=0,
        ).align_to(DOWN * config.frame_height / 2, DOWN)
        self.add(floor)

        # ── Rainy window ───────────────────────────────────────────────
        win_bg = Rectangle(
            width=3.2, height=3.2,
            fill_color="#7A9EC0", fill_opacity=0.6,
            stroke_color="#C8A882", stroke_width=8,
        ).move_to(UP * 0.9 + RIGHT * 3.8)
        # Rain streaks
        rain = VGroup(*[
            Line(
                [rng.uniform(win_bg.get_x() - 1.4, win_bg.get_x() + 1.4),
                 rng.uniform(win_bg.get_y() - 1.4, win_bg.get_y() + 1.4), 0],
                [rng.uniform(win_bg.get_x() - 1.4, win_bg.get_x() + 1.4),
                 rng.uniform(win_bg.get_y() - 2.0, win_bg.get_y() - 0.5), 0],
                stroke_color=WHITE, stroke_width=1.5, stroke_opacity=0.5,
            )
            for _ in range(30)
        ])
        win_cross_h = Line(win_bg.get_left(), win_bg.get_right(),
                           stroke_color="#C8A882", stroke_width=6).move_to(win_bg)
        win_cross_v = Line(win_bg.get_top(), win_bg.get_bottom(),
                           stroke_color="#C8A882", stroke_width=6).move_to(win_bg)
        self.add(win_bg, rain, win_cross_h, win_cross_v)

        # Condensation drops
        drops = VGroup(*[
            Circle(radius=rng.uniform(0.02, 0.05))
            .set_fill(WHITE, 0.55).set_stroke(opacity=0)
            .move_to([rng.uniform(win_bg.get_x() - 1.3, win_bg.get_x() + 1.3),
                      rng.uniform(win_bg.get_y() - 1.3, win_bg.get_y() + 1.0), 0])
            for _ in range(20)
        ])
        self.add(drops)

        # ── Candle ─────────────────────────────────────────────────────
        candle_body = Rectangle(
            width=0.35, height=0.9,
            fill_color="#FFF8F0", fill_opacity=1, stroke_color="#E0D0C0", stroke_width=3,
        ).move_to(LEFT * 5.0 + DOWN * 1.5)
        flame_outer = Ellipse(width=0.28, height=0.48).set_fill("#FFB347", 0.9).set_stroke(opacity=0)
        flame_inner = Ellipse(width=0.14, height=0.30).set_fill("#FFD966", 1.0).set_stroke(opacity=0)
        flame_outer.move_to(candle_body.get_top() + UP * 0.22)
        flame_inner.move_to(flame_outer.get_center() + DOWN * 0.04)
        glow_c = Circle(radius=0.9).set_fill("#FFD966", 0.08).set_stroke(opacity=0)
        glow_c.move_to(flame_outer)
        self.add(glow_c, candle_body, flame_outer, flame_inner)

        # ── Mug ────────────────────────────────────────────────────────
        mug_body = Rectangle(
            width=0.7, height=0.8,
            fill_color="#FF9EB5", fill_opacity=0.9, stroke_width=4, stroke_color="#D07090",
        ).move_to(LEFT * 5.0 + DOWN * 2.5)
        mug_handle = Arc(radius=0.28, angle=-PI * 1.0).set_stroke("#D07090", width=5)
        mug_handle.move_to(mug_body.get_right() + RIGHT * 0.1)
        steam1 = CurvedArrow(
            mug_body.get_top() + LEFT * 0.15,
            mug_body.get_top() + LEFT * 0.15 + UP * 0.5 + RIGHT * 0.1,
            tip_length=0, color=WHITE, stroke_opacity=0.5, stroke_width=3,
        )
        self.add(mug_body, mug_handle, steam1)

        # Characters
        char_list = self.scene_data.get("characters", [])
        chars = place_characters(char_list, self)

        # Animate
        self.play(FadeIn(wall), FadeIn(floor), run_time=0.6)
        self.play(FadeIn(win_bg), FadeIn(rain), FadeIn(win_cross_h),
                  FadeIn(win_cross_v), FadeIn(drops), run_time=0.7)
        self.play(FadeIn(glow_c), FadeIn(candle_body),
                  FadeIn(flame_outer), FadeIn(flame_inner),
                  FadeIn(mug_body), FadeIn(mug_handle), FadeIn(steam1), run_time=0.6)
        for blob in chars.values():
            self.play(FadeIn(blob, shift=UP * 0.2), run_time=0.5)

        elapsed = 1.9 + 0.5 * len(chars)
        remain  = max(1.0, self.audio_duration - elapsed - 1.2)

        # Candle flicker + breathing
        breathe = [b.animate.scale(1.012) for b in chars.values()]
        flicker = flame_outer.animate.scale(1.05)
        self.play(*breathe, flicker, run_time=remain, rate_func=there_and_back)
        self.play(*[FadeOut(m) for m in self.mobjects], run_time=1.2)

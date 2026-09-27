"""
Blobby World — Ocean Beach Scene
Gentle rolling waves, soft sand, sparkles on water, seagulls.
"""

import random
from manim import *
from scenes.base_scene import BlobbyBaseScene
from characters.blob_builder import place_characters
from config import PALETTE


class OceanBeachScene(BlobbyBaseScene):

    def __init__(self, scene_data: dict, audio_duration: float = 30.0, **kwargs):
        super().__init__(**kwargs)
        self.scene_data     = scene_data
        self.audio_duration = audio_duration

    def _make_wave(self, y_base: float, amplitude: float = 0.25,
                   color: str = "#7EC8E3") -> VMobject:
        w = config.frame_width
        pts = [LEFT * w / 2 + UP * y_base]
        steps = 30
        for i in range(steps + 1):
            x = -w / 2 + w * i / steps
            y = y_base + amplitude * np.sin(i / steps * 2 * PI)
            pts.append([x, y, 0])
        pts.append(RIGHT * w / 2 + DOWN * 1.5)
        pts.append(LEFT  * w / 2 + DOWN * 1.5)
        wave = Polygon(*pts, fill_color=color, fill_opacity=0.70, stroke_width=0)
        return wave

    def construct(self):
        rng = random.Random(13)

        # Sky
        sky = self.make_sky_gradient(PALETTE["sky_day"], "#C9E8F5")
        self.add(sky)

        # Sun
        sun = Circle(radius=0.65).set_fill("#FFD966", 1).set_stroke(opacity=0)
        sun.move_to(UP * 3.0 + RIGHT * 5.0)
        self.add(sun)

        # Sand
        sand = Rectangle(
            width=config.frame_width * 1.05, height=2.5,
            fill_color=PALETTE["sand"], fill_opacity=1, stroke_width=0,
        ).align_to(DOWN * config.frame_height / 2, DOWN)
        self.add(sand)

        # Waves (three layers, depth effect)
        wave3 = self._make_wave(-0.8, 0.18, "#9AD8E8")
        wave2 = self._make_wave(-1.0, 0.22, "#7EC8E3")
        wave1 = self._make_wave(-1.3, 0.28, "#5BB8D4")
        self.add(wave3, wave2, wave1)

        # Sparkles on water
        sparkles = VGroup(*[
            self.make_star(scale=rng.uniform(0.5, 1.2))
            .move_to([rng.uniform(-6, 6), rng.uniform(-1.3, -0.5), 0])
            .set_opacity(rng.uniform(0.3, 0.9))
            for _ in range(20)
        ])
        self.add(sparkles)

        # Seagull (simple V shape)
        def seagull(x, y, size=0.3):
            left_wing  = Arc(radius=size, angle=PI * 0.4).rotate(PI).shift([x - size * 0.6, y, 0])
            right_wing = Arc(radius=size, angle=PI * 0.4).shift([x + size * 0.0, y, 0])
            return VGroup(left_wing, right_wing).set_stroke(WHITE, width=3)

        birds = VGroup(*[seagull(rng.uniform(-5, 5), rng.uniform(1.5, 3.5)) for _ in range(5)])
        self.add(birds)

        # Characters
        char_list = self.scene_data.get("characters", [])
        chars = place_characters(char_list, self)

        # Animate
        self.play(FadeIn(sky), FadeIn(sand), FadeIn(sun), run_time=0.8)
        self.play(FadeIn(wave3), FadeIn(wave2), FadeIn(wave1),
                  FadeIn(sparkles), FadeIn(birds), run_time=0.8)
        for blob in chars.values():
            self.play(FadeIn(blob, shift=UP * 0.25), run_time=0.5)

        elapsed = 1.6 + 0.5 * len(chars)
        remain  = max(1.0, self.audio_duration - elapsed - 1.2)

        # Waves roll in
        self.play(
            wave1.animate.shift(RIGHT * 0.5),
            wave2.animate.shift(LEFT  * 0.3),
            *[s.animate.set_opacity(rng.uniform(0.2, 1.0)) for s in sparkles],
            *[b.animate.scale(1.01) for b in chars.values()],
            run_time=remain, rate_func=there_and_back,
        )

        self.play(*[FadeOut(m) for m in self.mobjects], run_time=1.2)

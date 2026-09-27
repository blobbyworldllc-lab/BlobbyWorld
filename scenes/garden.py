"""
Blobby World — Dream Garden Scene
The most magical scene in BlobbyWorld:
  - Layered flower beds with 40+ flowers
  - Butterflies with realistic wing-beat paths
  - God-ray light through leaves
  - Stone mossy path
  - Floating petals and magic orbs
  - Ambient bees and ladybugs
  - Full magic layer at "celebration" intensity
"""

import random
from manim import *
from scenes.base_scene import BlobbyBaseScene
from characters.blob_builder import place_characters
from config import PALETTE


class GardenScene(BlobbyBaseScene):

    def __init__(self, scene_data: dict, audio_duration: float = 30.0, **kwargs):
        super().__init__(**kwargs)
        self.scene_data     = scene_data
        self.audio_duration = audio_duration

    def _butterfly(self, x: float, y: float, color: str,
                   size: float = 1.0) -> VGroup:
        """Detailed butterfly with body and wing pattern."""
        # Upper wings (larger)
        uw_l = Ellipse(width=0.48 * size, height=0.32 * size)
        uw_l.set_fill(color, 0.88).set_stroke(WHITE, width=1.5 * size, opacity=0.4)
        uw_r = uw_l.copy()
        uw_l.shift(LEFT * 0.24 * size + UP * 0.08 * size)
        uw_r.shift(RIGHT * 0.24 * size + UP * 0.08 * size)

        # Lower wings (smaller)
        lw_l = Ellipse(width=0.32 * size, height=0.22 * size)
        lw_l.set_fill(interpolate_color(ManimColor(color) if isinstance(color, str) else color, WHITE, 0.25), 0.80).set_stroke(opacity=0)
        lw_r = lw_l.copy()
        lw_l.shift(LEFT * 0.20 * size + DOWN * 0.12 * size)
        lw_r.shift(RIGHT * 0.20 * size + DOWN * 0.12 * size)

        # Wing pattern dots
        dot_col = interpolate_color(ManimColor(color) if isinstance(color, str) else color, BLACK, 0.3)
        dots = VGroup(*[
            Circle(radius=0.04 * size).set_fill(dot_col, 0.6).set_stroke(opacity=0)
            .move_to([rng_x * 0.22 * size, rng_y * 0.12 * size, 0])
            for rng_x, rng_y in [(-1, 0.5), (1, 0.5), (-1, -0.3), (1, -0.3)]
        ])

        # Body
        body = Ellipse(width=0.10 * size, height=0.35 * size)
        body.set_fill("#3A2010", 0.9).set_stroke(opacity=0)

        # Antennae
        ant_l = Line([0, 0.17 * size, 0], [-0.18 * size, 0.38 * size, 0],
                     stroke_color="#3A2010", stroke_width=1.5 * size)
        ant_r = Line([0, 0.17 * size, 0], [0.18 * size, 0.38 * size, 0],
                     stroke_color="#3A2010", stroke_width=1.5 * size)
        ant_tip_l = Circle(radius=0.03 * size).set_fill("#3A2010", 1).set_stroke(opacity=0)
        ant_tip_l.move_to([-0.18 * size, 0.40 * size, 0])
        ant_tip_r = Circle(radius=0.03 * size).set_fill("#3A2010", 1).set_stroke(opacity=0)
        ant_tip_r.move_to([0.18 * size, 0.40 * size, 0])

        bf = VGroup(uw_l, uw_r, lw_l, lw_r, dots, body,
                    ant_l, ant_r, ant_tip_l, ant_tip_r)
        bf.move_to([x, y, 0])
        return bf

    def _stone(self, x: float, y: float, w: float, h: float) -> VGroup:
        stone = Ellipse(width=w, height=h)
        stone.set_fill("#C8B898", 0.90).set_stroke("#B0A080", width=2)
        stone.move_to([x, y, 0])
        # Moss
        moss = Ellipse(width=w * 0.55, height=h * 0.4)
        moss.set_fill("#88AA68", 0.45).set_stroke(opacity=0)
        moss.move_to([x, y + h * 0.05, 0])
        return VGroup(stone, moss)

    def construct(self):
        rng = random.Random(44)

        # ── Sky ─────────────────────────────────────────────────────────
        sky = self.make_sky_gradient("#A0D8EF", "#D8EFF8", layers=24)
        self.add(sky)

        # ── Light shafts through garden ──────────────────────────────────
        self.add_light_shafts(count=5, rng=rng)

        # ── Background hedge / tree-line ────────────────────────────────
        for x, w, h, col in [
            (-5.5, 3.5, 2.2, "#5A8A5A"), (0, 4.0, 2.5, "#4A7A4A"),
            (5.5,  3.0, 2.0, "#6A9A6A"), (-2.5, 2.5, 1.8, "#52825A"),
            (3.0,  2.8, 2.1, "#4E7E50"),
        ]:
            bush = Ellipse(width=w, height=h)
            bush.set_fill(col, 0.92).set_stroke(opacity=0)
            bush.move_to([x, -1.0, 0])
            self.add(bush)

        # ── Ground ───────────────────────────────────────────────────────
        ground = Rectangle(
            width=config.frame_width * 1.05, height=3.5,
            fill_color="#7DC87D", fill_opacity=1, stroke_width=0,
        ).align_to(DOWN * config.frame_height / 2, DOWN)
        self.add(ground)

        # ── Mossy stone path ─────────────────────────────────────────────
        path_bg = Ellipse(
            width=5.5, height=1.1,
            fill_color="#D0C0A0", fill_opacity=0.75, stroke_width=0,
        ).move_to(DOWN * 2.5)
        self.add(path_bg)
        stones = VGroup(*[
            self._stone(
                rng.uniform(-2.2, 2.2), rng.uniform(-3.0, -2.0),
                rng.uniform(0.35, 0.65), rng.uniform(0.22, 0.38),
            )
            for _ in range(10)
        ])
        self.add(stones)

        # ── Back-row flowers (denser, smaller) ───────────────────────────
        all_flower_colors = [
            "#FFD966", "#FF9EB5", "#A8E6A3", "#D8A8FF",
            "#FF9EB5", "#87CEEB", "#FFB347", "#E8D0FF",
        ]
        back_flowers = VGroup()
        for _ in range(28):
            x   = rng.uniform(-7.2, 7.2)
            y   = rng.uniform(-3.4, -1.1)
            col = rng.choice(all_flower_colors)
            sc  = rng.uniform(0.5, 0.85)
            np  = rng.choice([5, 6, 7])
            back_flowers.add(self.make_flower(color=col, scale=sc,
                                               petal_count=np).move_to([x, y, 0]))
        self.add(back_flowers)

        # ── Front-row feature flowers (large, vivid) ─────────────────────
        front_flowers = VGroup()
        for _ in range(16):
            x   = rng.uniform(-7.5, 7.5)
            y   = rng.uniform(-4.1, -2.5)
            col = rng.choice(all_flower_colors)
            sc  = rng.uniform(1.1, 1.7)
            np  = rng.choice([6, 7, 8])
            front_flowers.add(self.make_flower(color=col, scale=sc,
                                                petal_count=np).move_to([x, y, 0]))
        self.add(front_flowers)

        # ── Butterflies (8, detailed) ────────────────────────────────────
        bf_colors = [
            "#FF9EB5", "#D8A8FF", "#FFD966", "#A8E6A3",
            "#FFB347", "#87CEEB", "#FF9EB5", "#E8D0FF",
        ]
        butterflies = VGroup(*[
            self._butterfly(
                rng.uniform(-5.5, 5.5),
                rng.uniform(-1.8, 2.2),
                color=bf_colors[i % len(bf_colors)],
                size=rng.uniform(0.8, 1.3),
            )
            for i in range(8)
        ])
        self.add(butterflies)

        # ── Clouds ───────────────────────────────────────────────────────
        clouds = VGroup(*[
            self.make_cloud(scale=sc).move_to([cx, cy, 0])
            for cx, cy, sc in [(-5, 3.3, 1.2), (1.5, 3.5, 1.0), (5.8, 3.1, 0.85)]
        ])
        self.add(clouds)

        # ── Characters ───────────────────────────────────────────────────
        char_list = self.scene_data.get("characters", [])
        chars     = place_characters(char_list, self)

        # ── Magic layer (celebration intensity for garden) ───────────────
        self.add_magic_layer(rng, intensity="celebration")

        # ── Animation ────────────────────────────────────────────────────
        self.play(
            FadeIn(sky), FadeIn(ground),
            *[FadeIn(h) for h in self.mobjects if isinstance(h, Ellipse)],
            run_time=0.8,
        )
        self.play(
            FadeIn(path_bg), FadeIn(stones),
            FadeIn(back_flowers, lag_ratio=0.02),
            run_time=0.7,
        )
        self.play(
            FadeIn(front_flowers, lag_ratio=0.03),
            FadeIn(clouds),
            run_time=0.6,
        )
        self.play(
            FadeIn(butterflies, lag_ratio=0.12),
            run_time=0.7,
        )
        for blob in chars.values():
            self.play(FadeIn(blob, shift=UP * 0.3), run_time=0.5)
        self.play(
            FadeIn(self._magic_orbs, lag_ratio=0.01),
            FadeIn(self._magic_petals, lag_ratio=0.03),
            FadeIn(self._magic_sparkles, lag_ratio=0.04),
            FadeIn(self._vignette),
            run_time=1.0,
        )

        elapsed = 0.8 + 0.7 + 0.6 + 0.7 + 0.5 * len(chars) + 1.0
        remain  = max(1.5, self.audio_duration - elapsed - 1.2)

        # Everything lives: butterflies flutter, clouds drift, characters breathe
        bf_flutter = [
            bf.animate.shift([rng.uniform(-0.8, 0.8), rng.uniform(-0.4, 0.6), 0])
               .rotate(rng.uniform(-0.15, 0.15))
            for bf in butterflies
        ]
        cloud_drift = [c.animate.shift(RIGHT * rng.uniform(0.6, 1.1)) for c in clouds]
        breathe     = [b.animate.scale(1.018) for b in chars.values()]
        self.play(
            *bf_flutter, *cloud_drift, *breathe,
            run_time=remain, rate_func=there_and_back,
        )

        self.full_fade_out()

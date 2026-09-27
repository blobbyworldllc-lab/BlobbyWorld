"""
Blobby World Magic Layer
The dream-world engine. Every scene uses this to add:
  - Floating glowing orbs (magic dust)
  - Drifting light shafts
  - Ambient sparkle bursts
  - Soft vignette warmth
  - Parallax depth layers
  - Ambient creatures (butterflies, fireflies, petals)

This is what separates BlobbyWorld from every other children's channel.
Every frame must feel like a warm, safe, beautiful dream.
"""

import random
import numpy as np
from manim import *
from config import PALETTE


class MagicLayer:
    """
    Mixin for BlobbyBaseScene subclasses.
    Call self.add_magic_layer(scene_rng) during construct() to bring a scene to life.
    """

    def add_magic_layer(self, rng: random.Random = None, intensity: str = "normal"):
        """
        Adds all dream-world elements to the current scene.
        intensity: "subtle" | "normal" | "celebration"
        """
        if rng is None:
            rng = random.Random(42)

        counts = {
            "subtle":      {"orbs": 18, "sparkles": 8,  "petals": 6},
            "normal":      {"orbs": 32, "sparkles": 16, "petals": 10},
            "celebration": {"orbs": 55, "sparkles": 28, "petals": 18},
        }.get(intensity, {"orbs": 32, "sparkles": 16, "petals": 10})

        self._magic_orbs     = self._make_magic_orbs(rng, counts["orbs"])
        self._magic_sparkles = self._make_sparkles(rng, counts["sparkles"])
        self._magic_petals   = self._make_petals(rng, counts["petals"])
        self._vignette       = self._make_vignette()

        # Add in depth order — vignette last (on top)
        self.add(self._magic_orbs, self._magic_petals,
                 self._magic_sparkles, self._vignette)

    def animate_magic_layer(self, duration: float, rng: random.Random = None):
        """
        Animates magic elements throughout the scene duration.
        Call AFTER add_magic_layer().
        """
        if rng is None:
            rng = random.Random(99)

        # Orbs drift in slow sine-wave paths
        orb_anims = [
            orb.animate.shift([
                rng.uniform(-0.8, 0.8),
                rng.uniform(-0.5, 0.8),
                0,
            ]).set_opacity(rng.uniform(0.15, 0.7))
            for orb in self._magic_orbs
        ]

        # Petals drift downward and sideways
        petal_anims = [
            p.animate.shift([rng.uniform(-1.0, 1.0), -rng.uniform(0.3, 1.2), 0])
             .rotate(rng.uniform(-0.5, 0.5))
            for p in self._magic_petals
        ]

        # Sparkles twinkle in and out
        sparkle_anims = [
            s.animate.set_opacity(rng.uniform(0.0, 1.0)).scale(rng.uniform(0.7, 1.4))
            for s in self._magic_sparkles
        ]

        self.play(
            *orb_anims, *petal_anims, *sparkle_anims,
            run_time=duration,
            rate_func=there_and_back,
        )

    # ── Element builders ────────────────────────────────────────────────

    def _make_magic_orbs(self, rng: random.Random, count: int) -> VGroup:
        """
        Soft glowing orbs — the signature dream-world element.
        Appear at random depths, sizes, opacities.
        """
        orb_colors = [
            "#FFE4FF",  # Soft lavender white
            "#FFFDE0",  # Warm cream glow
            "#E0F4FF",  # Ice blue glow
            "#FFE8E0",  # Peach glow
            "#E8FFE8",  # Mint glow
            "#FFF0A0",  # Warm yellow glow
        ]
        orbs = VGroup()
        for _ in range(count):
            color  = rng.choice(orb_colors)
            radius = rng.uniform(0.04, 0.22)
            x      = rng.uniform(-7.2, 7.2)
            y      = rng.uniform(-3.8, 4.0)
            alpha  = rng.uniform(0.12, 0.55)

            # Outer glow ring
            glow = Circle(radius=radius * 2.2)
            glow.set_fill(color, opacity=alpha * 0.3).set_stroke(opacity=0)

            # Inner bright core
            core = Circle(radius=radius)
            core.set_fill(color, opacity=alpha).set_stroke(opacity=0)

            orb = VGroup(glow, core).move_to([x, y, 0])
            orbs.add(orb)
        return orbs

    def _make_sparkles(self, rng: random.Random, count: int) -> VGroup:
        """4-point star sparkles — twinkle in and out."""
        sparkle_colors = [
            "#FFFFFF", "#FFD966", "#FF9EB5", "#A8E6A3", "#87CEEB", "#D8A8FF",
        ]
        sparkles = VGroup()
        for _ in range(count):
            color = rng.choice(sparkle_colors)
            size  = rng.uniform(0.06, 0.18)
            x     = rng.uniform(-7.0, 7.0)
            y     = rng.uniform(-3.5, 4.0)
            alpha = rng.uniform(0.3, 1.0)

            # 4-point cross sparkle
            h = Line(LEFT * size, RIGHT * size,
                     stroke_color=color, stroke_width=3, stroke_opacity=alpha)
            v = Line(DOWN * size, UP * size,
                     stroke_color=color, stroke_width=3, stroke_opacity=alpha)
            # Diagonal lines (smaller)
            d1 = Line(DL * size * 0.6, UR * size * 0.6,
                      stroke_color=color, stroke_width=1.5, stroke_opacity=alpha * 0.7)
            d2 = Line(DR * size * 0.6, UL * size * 0.6,
                      stroke_color=color, stroke_width=1.5, stroke_opacity=alpha * 0.7)

            sp = VGroup(h, v, d1, d2).move_to([x, y, 0])
            sparkles.add(sp)
        return sparkles

    def _make_petals(self, rng: random.Random, count: int) -> VGroup:
        """Drifting flower petals / leaves — adds organic life."""
        petal_colors = [
            "#FFD0E8", "#FFE4A0", "#D0F0D0", "#D0E8FF",
            "#F0D0FF", "#FFE0CC",
        ]
        petals = VGroup()
        for _ in range(count):
            color = rng.choice(petal_colors)
            w     = rng.uniform(0.12, 0.28)
            h     = rng.uniform(0.08, 0.18)
            x     = rng.uniform(-7.0, 7.0)
            y     = rng.uniform(-1.0, 4.2)
            angle = rng.uniform(0, TAU)
            alpha = rng.uniform(0.35, 0.75)

            p = Ellipse(width=w, height=h)
            p.set_fill(color, alpha).set_stroke(opacity=0)
            p.move_to([x, y, 0]).rotate(angle)
            petals.add(p)
        return petals

    def _make_vignette(self) -> VGroup:
        """
        Soft warm vignette around the frame edges.
        Makes the scene feel intimate and dream-like — like peering into a snow globe.
        """
        vg = VGroup()
        # Four gradient strips along the edges
        edge_color = "#FFF5E8"   # Warm white matching the BlobbyWorld palette
        w = config.frame_width
        h = config.frame_height

        strips = [
            # Left
            Rectangle(width=1.8, height=h * 1.05).align_to(LEFT * w / 2, LEFT),
            # Right
            Rectangle(width=1.8, height=h * 1.05).align_to(RIGHT * w / 2, RIGHT),
            # Top
            Rectangle(width=w * 1.05, height=1.4).align_to(UP * h / 2, UP),
            # Bottom
            Rectangle(width=w * 1.05, height=1.0).align_to(DOWN * h / 2, DOWN),
        ]
        for strip in strips:
            strip.set_fill(edge_color, opacity=0.22).set_stroke(opacity=0)
            vg.add(strip)

        return vg

    def _make_light_shaft(self, x: float = 0, angle: float = 0.15) -> VMobject:
        """A soft god-ray / light shaft for outdoor scenes."""
        shaft = Polygon(
            [x - 0.6, config.frame_height / 2, 0],
            [x + 0.6, config.frame_height / 2, 0],
            [x + 3.5, -config.frame_height / 2, 0],
            [x - 3.5, -config.frame_height / 2, 0],
        )
        shaft.set_fill("#FFFDE0", opacity=0.07).set_stroke(opacity=0)
        shaft.rotate(angle, about_point=ORIGIN)
        return shaft

    def add_light_shafts(self, count: int = 3, rng: random.Random = None):
        """Adds dreamy god-ray light shafts to outdoor scenes."""
        if rng is None:
            rng = random.Random(77)
        for _ in range(count):
            x     = rng.uniform(-5, 5)
            angle = rng.uniform(-0.2, 0.2)
            shaft = self._make_light_shaft(x, angle)
            self.add(shaft)

    def burst_sparkles_on(self, position, scene_obj, count: int = 12):
        """
        Plays a one-shot sparkle burst animation at a position.
        Use when something magical happens (a flower blooms, Blobby learns the lesson, etc.)
        """
        rng    = random.Random()
        colors = ["#FFD966", "#FF9EB5", "#A8E6A3", "#FFFFFF", "#D8A8FF"]
        sparks = VGroup(*[
            Dot(radius=rng.uniform(0.04, 0.10), color=rng.choice(colors))
            .move_to(position)
            .set_opacity(0)
            for _ in range(count)
        ])
        scene_obj.add(sparks)
        scene_obj.play(
            LaggedStart(*[
                Succession(
                    spark.animate.set_opacity(1).shift([
                        rng.uniform(-1.2, 1.2),
                        rng.uniform(-0.8, 1.2),
                        0,
                    ]),
                    spark.animate.set_opacity(0),
                )
                for spark in sparks
            ], lag_ratio=0.06),
            run_time=1.0,
        )
        scene_obj.remove(sparks)

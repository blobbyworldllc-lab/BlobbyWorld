"""
Blobby World Base Scene — Dream World Edition
All scene templates inherit from this.

Every scene must feel like a warm, safe, beautiful dream:
  - Kids are mesmerized
  - Parents trust and encourage it
  - YouTube recommends it (high retention, re-watches, shares)
"""

import random
from manim import *
from config import VIDEO_WIDTH, VIDEO_HEIGHT, VIDEO_FPS, PALETTE
from scenes.magic_layer import MagicLayer


def _icolor(c1, c2, alpha):
    """
    interpolate_color wrapper that accepts hex strings or ManimColor objects.
    Manim 0.20+ requires ManimColor; older code passed str literals.
    """
    if isinstance(c1, str):
        c1 = ManimColor(c1)
    if isinstance(c2, str):
        c2 = ManimColor(c2)
    return interpolate_color(c1, c2, alpha)


class BlobbyBaseScene(Scene, MagicLayer):
    """
    Base class for all Blobby World scenes.
    Includes: 4K config, palette helpers, cloud/flower/star builders,
    dream-world magic layer (orbs, sparkles, petals, vignette, light shafts).
    """

    def setup(self):
        self.camera.background_color = PALETTE["sky_day"]
        self.camera.pixel_width  = VIDEO_WIDTH
        self.camera.pixel_height = VIDEO_HEIGHT

    # ── Multi-layer gradient sky ─────────────────────────────────────────
    def make_sky_gradient(self, top_color: str, bottom_color: str,
                          layers: int = 24) -> VGroup:
        """Silky smooth gradient sky — more layers than standard for dream quality."""
        rects = VGroup()
        ch    = config.frame_height / layers
        for i in range(layers):
            t   = i / (layers - 1)
            col = _icolor(top_color, bottom_color, t)
            r   = Rectangle(
                width=config.frame_width * 1.05,
                height=ch * 1.05,
                fill_color=col, fill_opacity=1, stroke_width=0,
            )
            r.move_to(UP * (config.frame_height / 2 - ch * (i + 0.5)))
            rects.add(r)
        return rects

    def make_ground(self, color: str = None, y_top: float = -1.8,
                    height: float = 3.5) -> Rectangle:
        color = color or PALETTE["grass"]
        g = Rectangle(
            width=config.frame_width * 1.05, height=height,
            fill_color=color, fill_opacity=1, stroke_width=0,
        )
        g.align_to([0, y_top, 0], UP)
        return g

    def make_cloud(self, scale: float = 1.0) -> VGroup:
        """Fluffy 3D-looking cloud — multiple overlapping circles with depth."""
        circles = [
            (0,     0,    0.55),
            (0.5,   0.10, 0.42),
            (-0.5,  0.05, 0.38),
            (0.95,  0,    0.28),
            (-0.85, 0,    0.26),
            (0.2,   0.28, 0.32),
            (-0.18, 0.22, 0.28),
        ]
        c = VGroup()
        for x, y, r in circles:
            dot = Circle(radius=r * scale)
            dot.set_fill(WHITE, 1).set_stroke(opacity=0)
            dot.move_to([x * scale, y * scale, 0])
            c.add(dot)
        # Soft shadow underneath
        shadow = Ellipse(width=1.8 * scale, height=0.22 * scale)
        shadow.set_fill("#D0E8F8", 0.28).set_stroke(opacity=0)
        shadow.move_to(DOWN * 0.55 * scale)
        c.add(shadow)
        return c

    def make_flower(self, color: str = "#FFD966", scale: float = 1.0,
                    petal_count: int = 6) -> VGroup:
        """Full blooming flower with stem, petals, and center."""
        petals = VGroup()
        for i in range(petal_count):
            p = Ellipse(width=0.20 * scale, height=0.36 * scale)
            p.set_fill(color, 0.90).set_stroke(WHITE, width=1.5 * scale, opacity=0.5)
            angle = i * TAU / petal_count
            p.rotate(angle)
            p.shift(UP * 0.25 * scale)
            p.rotate(angle, about_point=ORIGIN)
            petals.add(p)

        # Center with depth
        center_outer = Circle(radius=0.15 * scale)
        center_outer.set_fill("#FFB347", 1).set_stroke(opacity=0)
        center_inner = Circle(radius=0.09 * scale)
        center_inner.set_fill("#FF8C00", 1).set_stroke(opacity=0)

        # Stem with slight curve
        stem = Line(DOWN * 0.55 * scale, DOWN * 0.05 * scale,
                    stroke_color="#5A9A5A", stroke_width=5 * scale)
        # Leaf
        leaf = Ellipse(width=0.28 * scale, height=0.14 * scale)
        leaf.set_fill("#7CBF7C", 0.85).set_stroke(opacity=0)
        leaf.move_to(DOWN * 0.35 * scale + RIGHT * 0.22 * scale)
        leaf.rotate(0.5)

        return VGroup(stem, leaf, petals, center_outer, center_inner)

    def make_star(self, scale: float = 1.0, color: str = WHITE) -> VGroup:
        """4-point sparkle star with inner glow."""
        outer = Star(5, outer_radius=0.20 * scale, inner_radius=0.09 * scale)
        outer.set_fill(color, 0.92).set_stroke(opacity=0)
        glow  = Circle(radius=0.18 * scale)
        glow.set_fill(color, 0.20).set_stroke(opacity=0)
        return VGroup(glow, outer)

    def make_rolling_hill(self, x_center: float, width: float,
                           height: float, color: str) -> Polygon:
        """Smooth Gaussian hill for backgrounds."""
        pts = [[-config.frame_width / 2 - 0.5, -config.frame_height / 2, 0]]
        for i in range(60):
            x  = -config.frame_width / 2 + (i / 59) * (config.frame_width + 1)
            gy = height * np.exp(-((x - x_center) ** 2) / (2 * (width * 0.28) ** 2))
            pts.append([x, -config.frame_height / 2 + 0.5 + gy, 0])
        pts.append([config.frame_width / 2 + 0.5, -config.frame_height / 2, 0])
        return Polygon(*pts, fill_color=color, fill_opacity=1, stroke_width=0)

    # ── Ambient life helpers ─────────────────────────────────────────────
    def make_ambient_birds(self, count: int = 4,
                            rng: random.Random = None) -> VGroup:
        """Small V-shaped silhouette birds drifting across the sky."""
        if rng is None:
            rng = random.Random(5)
        birds = VGroup()
        for _ in range(count):
            size = rng.uniform(0.12, 0.22)
            x    = rng.uniform(-7, 7)
            y    = rng.uniform(1.5, 3.8)
            lw   = Arc(radius=size, angle=PI * 0.35).rotate(PI)
            rw   = Arc(radius=size, angle=PI * 0.35)
            lw.shift(LEFT * size * 0.55)
            rw.shift(RIGHT * size * 0.05)
            b = VGroup(lw, rw).set_stroke(WHITE, width=2.5, opacity=0.7)
            b.move_to([x, y, 0])
            birds.add(b)
        return birds

    def make_floating_hearts(self, count: int = 6,
                              rng: random.Random = None) -> VGroup:
        """Soft floating hearts for loving/kindness scenes."""
        if rng is None:
            rng = random.Random(8)
        hearts = VGroup()
        colors = ["#FFB6C1", "#FFD0D0", "#FFE0E8", "#FFC0CB"]
        for _ in range(count):
            size  = rng.uniform(0.08, 0.20)
            color = rng.choice(colors)
            alpha = rng.uniform(0.4, 0.85)
            x     = rng.uniform(-6, 6)
            y     = rng.uniform(-1, 3.5)
            h     = Text("♥", font_size=int(size * 120), color=color)
            h.move_to([x, y, 0]).set_opacity(alpha)
            hearts.add(h)
        return hearts

    # ── Transition helpers ────────────────────────────────────────────────
    def dream_fade_in(self, *mobjects, run_time: float = 1.0):
        """Fades in with a gentle upward drift — feels like emerging from a dream."""
        self.play(
            *[FadeIn(m, shift=UP * 0.25) for m in mobjects],
            run_time=run_time,
        )

    def dream_fade_out(self, *mobjects, run_time: float = 1.0):
        """Fades out gently downward — sinking back into the dream."""
        self.play(
            *[FadeOut(m, shift=DOWN * 0.15) for m in mobjects],
            run_time=run_time,
        )

    def full_fade_out(self, run_time: float = 1.2):
        """Fades everything to warm white."""
        self.play(*[FadeOut(m) for m in self.mobjects], run_time=run_time)

    # ── Hook frame builder ────────────────────────────────────────────────
    def make_title_overlay(self, title: str, subtitle: str = "") -> VGroup:
        """
        The first-5-seconds hook frame.
        Bold, colourful, clearly readable — drives click-through rate.
        """
        title_txt = Text(
            title, font_size=90, font="Arial-Bold",
            gradient=(PALETTE["blobby_blue"], PALETTE["wobble_pink"]),
        ).move_to(UP * 0.4)
        title_outline = title_txt.copy().set_stroke(WHITE, width=8, opacity=0.6)

        grp = VGroup(title_outline, title_txt)

        if subtitle:
            sub = Text(subtitle, font_size=52, color=WHITE, font="Arial")
            sub.set_stroke(BLACK, width=3, opacity=0.5)
            sub.next_to(title_txt, DOWN, buff=0.3)
            grp.add(sub)

        return grp

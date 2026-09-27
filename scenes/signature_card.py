"""
Blobby World — Animated Signature Card Scene (CINEMATIC EDITION)

Beat-by-beat timeline (default 6 s):
  0.00–0.05  White screen flash (impact frame)
  0.05–0.70  Logo squish-bounces in with cartoon spring physics
  0.70–1.30  3 concentric shockwave rings + 72-particle starburst
  1.30–2.10  Confetti cascade falls from the top
  2.10–2.90  "✨ BLOBBY WORLD ✨" letter-by-letter text overlay
  2.90–3.70  Rainbow shimmer stripe sweeps left → right across logo
  3.70–5.20  Hearts / orbs float up  +  logo gentle bob
  5.20–6.00  Graceful fade out

Every addition respects the Dream World Standard:
  warm palette, magic particles, constant gentle motion.
"""

import random
import numpy as np
from manim import *
from pathlib import Path
from config import PALETTE, VIDEO_WIDTH, VIDEO_HEIGHT


# ── Easing helpers ────────────────────────────────────────────────────────────

def _elastic_overshoot(t: float) -> float:
    """Cartoon spring: overshoots to 1.12 then snaps back to 1.0."""
    if t < 0.65:
        return ease_out_expo(t / 0.65) * 1.12
    else:
        s = (t - 0.65) / 0.35
        return 1.12 - 0.12 * ease_out_quad(s)


def ease_out_quad(t: float) -> float:
    return 1 - (1 - t) ** 2


# ── Main scene ────────────────────────────────────────────────────────────────

class SignatureCardScene(Scene):

    def __init__(self, signature_path: str, duration: float = 6.0, **kwargs):
        super().__init__(**kwargs)
        self.signature_path = signature_path
        self.duration       = duration

    def construct(self):
        rng = random.Random(7)
        self.camera.background_color = "#FFF5E8"

        # ── Warm gradient background ──────────────────────────────────────
        for i in range(20):
            t   = i / 19
            col = interpolate_color(ManimColor("#FFF5E8"), ManimColor("#FFE8D0"), t)
            r   = Rectangle(
                width  = config.frame_width  * 1.05,
                height = config.frame_height / 20 * 1.05,
                fill_color=col, fill_opacity=1, stroke_width=0,
            )
            r.move_to(UP * (config.frame_height / 2
                            - config.frame_height / 20 * (i + 0.5)))
            self.add(r)

        # ── Logo ──────────────────────────────────────────────────────────
        if Path(self.signature_path).exists():
            logo = ImageMobject(self.signature_path)
            logo.set_width(config.frame_width * 0.88)
        else:
            logo = self._text_fallback_logo()

        logo.set_opacity(0).scale(0.55)   # start small for bigger pop
        self.add(logo)

        # ── White flash overlay ───────────────────────────────────────────
        flash = Rectangle(
            width  = config.frame_width  * 1.1,
            height = config.frame_height * 1.1,
        )
        flash.set_fill(WHITE, opacity=0).set_stroke(opacity=0)
        self.add(flash)

        # ── Shockwave rings (3 concentric) ────────────────────────────────
        ring_colors = ["#FFD966", "#FF9EB5", "#A8E6A3"]
        rings = VGroup(*[
            Circle(radius=0.5)
            .set_fill(opacity=0)
            .set_stroke(color=ring_colors[i], width=6 - i * 1.5, opacity=0)
            for i in range(3)
        ])
        self.add(rings)

        # ── Sparkle burst ring (72 particles) ────────────────────────────
        burst_colors = [
            "#FFD966", "#FF9EB5", "#A8E6A3", "#4A90E2", "#D8A8FF",
            "#FFB347", "#FFFFFF", "#87CEEB", "#FF6B6B", "#98E4FF",
        ]
        burst = VGroup(*[
            self._spark(rng.choice(burst_colors), rng.uniform(0.05, 0.18))
            .move_to(ORIGIN).set_opacity(0)
            for _ in range(72)
        ])
        self.add(burst)

        # ── Confetti (squares, circles, stars) ────────────────────────────
        confetti_colors = [
            "#FFD966", "#FF9EB5", "#A8E6A3", "#87CEEB",
            "#D8A8FF", "#FFB347", "#FF6B6B", "#FFFFFF",
        ]
        confetti = VGroup()
        for _ in range(55):
            color  = rng.choice(confetti_colors)
            shape_type = rng.randint(0, 2)
            if shape_type == 0:
                piece = Square(side_length=rng.uniform(0.07, 0.18))
            elif shape_type == 1:
                piece = Circle(radius=rng.uniform(0.04, 0.11))
            else:
                # 5-pointed star approximated as a small dot cluster
                piece = Dot(radius=rng.uniform(0.05, 0.12))
            piece.set_fill(color, rng.uniform(0.6, 1.0)).set_stroke(opacity=0)
            piece.move_to([
                rng.uniform(-config.frame_width / 2,  config.frame_width / 2),
                config.frame_height / 2 + rng.uniform(0.3, 2.0),  # start above frame
                0,
            ])
            piece.set_opacity(0)
            confetti.add(piece)
        self.add(confetti)

        # ── "✨ BLOBBY WORLD ✨" letter overlay ───────────────────────────
        title_str   = "✨ BLOBBY WORLD ✨"
        title_letters = VGroup(*[
            Text(ch, font_size=88, color=rng.choice([
                PALETTE["blobby_blue"], PALETTE["wobble_pink"],
                PALETTE["zap_yellow"],  PALETTE["tiny_green"],
            ]))
            for ch in title_str
        ])
        title_letters.arrange(RIGHT, buff=0.05)
        title_letters.move_to(DOWN * (config.frame_height * 0.30))
        for lt in title_letters:
            lt.set_opacity(0).shift(DOWN * 0.5)
        self.add(title_letters)

        # ── Rainbow shimmer stripe ────────────────────────────────────────
        shimmer = Rectangle(
            width  = config.frame_width  * 0.35,
            height = config.frame_height * 1.1,
        )
        shimmer.set_fill(WHITE, opacity=0).set_stroke(opacity=0)
        shimmer.move_to(LEFT * config.frame_width * 0.9)
        self.add(shimmer)

        # ── Floating hearts ───────────────────────────────────────────────
        hearts = VGroup(*[
            Text("♥", font_size=rng.randint(28, 60),
                 color=rng.choice(["#FF9EB5", "#FFD966", "#A8E6A3", "#D8A8FF"]))
            .move_to([rng.uniform(-5.5, 5.5), rng.uniform(-2.5, 2.8), 0])
            .set_opacity(0)
            for _ in range(16)
        ])
        self.add(hearts)

        # ── Rising orbs ───────────────────────────────────────────────────
        orbs = VGroup(*[
            Circle(radius=rng.uniform(0.06, 0.20))
            .set_fill(rng.choice(["#FFE8FF", "#FFFDE0", "#E0F8FF", "#FFE8E0"]),
                      rng.uniform(0.25, 0.65))
            .set_stroke(opacity=0)
            .move_to([rng.uniform(-6.2, 6.2), rng.uniform(-4.2, -2.0), 0])
            .set_opacity(0)
            for _ in range(28)
        ])
        self.add(orbs)

        # ═══════════════════════════════════════════════════════════════
        #  ANIMATION SEQUENCE
        # ═══════════════════════════════════════════════════════════════

        # ── Beat 0 (0.0–0.08 s): Impact flash ───────────────────────────
        self.play(
            flash.animate.set_fill(WHITE, opacity=0.85),
            run_time=0.04,
            rate_func=linear,
        )
        self.play(
            flash.animate.set_fill(WHITE, opacity=0),
            run_time=0.30,
            rate_func=ease_out_expo,
        )

        # ── Beat 1 (0.08–0.75 s): Logo squish-bounce in ──────────────────
        # Phase A — scale up with overshoot (to 1.12×)
        self.play(
            logo.animate.scale(1 / 0.55 * 1.12).set_opacity(1),
            run_time=0.42,
            rate_func=ease_out_expo,
        )
        # Phase B — snap back to 1.0× (squish down)
        self.play(
            logo.animate.scale(1 / 1.12),
            run_time=0.20,
            rate_func=ease_out_quad,
        )

        # ── Beat 2 (0.75–1.35 s): Shockwave rings + starburst ────────────
        burst_directions = [
            np.array([np.cos(i * TAU / 72), np.sin(i * TAU / 72), 0])
            * rng.uniform(2.8, 5.2)
            for i in range(72)
        ]
        ring_delays = [0.0, 0.12, 0.24]
        self.play(
            # Ring 0 — fast
            Succession(
                Wait(ring_delays[0]),
                AnimationGroup(
                    rings[0].animate.scale(9).set_stroke(opacity=0.0),
                    rings[0].animate.set_stroke(opacity=0.85),
                ),
            ),
            # Ring 1 — slightly delayed
            Succession(
                Wait(ring_delays[1]),
                AnimationGroup(
                    rings[1].animate.scale(8).set_stroke(opacity=0.0),
                    rings[1].animate.set_stroke(opacity=0.70),
                ),
            ),
            # Ring 2 — most delayed
            Succession(
                Wait(ring_delays[2]),
                AnimationGroup(
                    rings[2].animate.scale(7).set_stroke(opacity=0.0),
                    rings[2].animate.set_stroke(opacity=0.55),
                ),
            ),
            # Particle burst
            LaggedStart(*[
                Succession(
                    spark.animate.set_opacity(1).move_to(burst_directions[i]),
                    spark.animate.set_opacity(0),
                )
                for i, spark in enumerate(burst)
            ], lag_ratio=0.012),
            run_time=0.60,
        )

        # ── Beat 3 (1.35–2.15 s): Confetti cascade ───────────────────────
        drop_targets = [
            p.get_center() + DOWN * rng.uniform(3.5, 7.0)
            for p in confetti
        ]
        self.play(
            LaggedStart(*[
                piece.animate
                    .set_opacity(rng.uniform(0.7, 1.0))
                    .move_to(drop_targets[i])
                    .rotate(rng.uniform(-PI, PI))
                for i, piece in enumerate(confetti)
            ], lag_ratio=0.012),
            run_time=0.80,
            rate_func=ease_out_quad,
        )

        # ── Beat 4 (2.15–2.95 s): Letter-by-letter title ─────────────────
        self.play(
            LaggedStart(*[
                lt.animate.set_opacity(1).shift(UP * 0.5)
                for lt in title_letters
            ], lag_ratio=0.055),
            run_time=0.80,
        )

        # ── Beat 5 (2.95–3.75 s): Rainbow shimmer sweep ──────────────────
        self.play(
            shimmer.animate
                .set_fill(WHITE, opacity=0.28)
                .move_to(RIGHT * config.frame_width * 0.9),
            run_time=0.55,
            rate_func=ease_out_expo,
        )
        self.play(
            shimmer.animate.set_fill(WHITE, opacity=0),
            run_time=0.25,
            rate_func=linear,
        )

        # ── Beat 6 (3.75–5.10 s): Hearts + orbs float up + logo bob ─────
        settle_time = max(0.6, self.duration - 5.10 - 0.90)
        self.play(
            LaggedStart(*[
                h.animate.set_opacity(rng.uniform(0.5, 0.95))
                 .shift(UP * rng.uniform(0.3, 0.8))
                for h in hearts
            ], lag_ratio=0.055),
            LaggedStart(*[
                orb.animate.set_opacity(rng.uniform(0.3, 0.75))
                   .shift(UP * rng.uniform(1.8, 4.0))
                for orb in orbs
            ], lag_ratio=0.035),
            logo.animate.shift(UP * 0.10),
            run_time=settle_time + 0.4,
            rate_func=there_and_back,
        )

        # ── Beat 7: Graceful fade out ─────────────────────────────────────
        self.play(
            FadeOut(logo, run_time=0.55),
            FadeOut(title_letters, run_time=0.55),
            FadeOut(hearts, run_time=0.45),
            FadeOut(orbs, run_time=0.45),
            FadeOut(confetti, run_time=0.40),
        )

    # ── Helpers ──────────────────────────────────────────────────────────────

    def _spark(self, color: str, size: float) -> VMobject:
        """4-point cross sparkle with diagonal accents."""
        h  = Line(LEFT  * size,         RIGHT * size,
                  stroke_color=color, stroke_width=4)
        v  = Line(DOWN  * size,         UP    * size,
                  stroke_color=color, stroke_width=4)
        d1 = Line(DL * size * 0.65, UR * size * 0.65,
                  stroke_color=color, stroke_width=2)
        d2 = Line(DR * size * 0.65, UL * size * 0.65,
                  stroke_color=color, stroke_width=2)
        return VGroup(h, v, d1, d2)

    def _text_fallback_logo(self):
        t = Text(
            "BLOBBY WORLD", font_size=160, font="Arial",
            gradient=(PALETTE["blobby_blue"], PALETTE["wobble_pink"]),
        )
        s = Text("Hosting since 2026", font_size=70,
                 color=PALETTE["wobble_pink"])
        s.next_to(t, DOWN, buff=0.4)
        return VGroup(t, s)

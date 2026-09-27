"""
Blobby World — Animated Outro Card Scene (Manim)
Logo fades back in with subscribe text and warm farewell.
"""

from manim import *
from pathlib import Path
from config import PALETTE


class OutroCardScene(Scene):
    CONFIG = {
        "camera_config": {"pixel_width": 3840, "pixel_height": 2160},
    }

    def __init__(self, signature_path: str, duration: float = 8.0, **kwargs):
        super().__init__(**kwargs)
        self.signature_path = signature_path
        self.duration       = duration

    def construct(self):
        self.camera.background_color = "#FFF5E8"

        if not Path(self.signature_path).exists():
            title  = Text("BLOBBY WORLD", font_size=160,
                          color=PALETTE["blobby_blue"], font="Arial-Bold")
            cta    = Text("Like  •  Share  •  Subscribe!", font_size=80,
                          color=PALETTE["wobble_pink"])
            cta.next_to(title, DOWN, buff=0.7)
            self.play(FadeIn(title), FadeIn(cta), run_time=1.0)
            self.wait(self.duration - 2.0)
            self.play(FadeOut(title), FadeOut(cta), run_time=1.0)
            return

        logo = ImageMobject(self.signature_path)
        logo.set_width(config.frame_width * 0.88)
        logo.move_to(UP * 0.4)

        # Subscribe button
        btn_bg = RoundedRectangle(
            corner_radius=0.3, width=7.0, height=1.2,
            fill_color="#FF4444", fill_opacity=0.92, stroke_width=0,
        ).move_to(DOWN * 2.8)
        btn_txt = Text("👍  Like • Share • Subscribe! 🔔",
                       font_size=56, color=WHITE, font="Arial-Bold")
        btn_txt.move_to(btn_bg)
        btn_grp = VGroup(btn_bg, btn_txt)

        # Hearts floating
        hearts = VGroup(*[
            Text("♥", font_size=40, color=c)
            .move_to([x, y, 0])
            for (x, y), c in zip(
                [(-5.5, 3.2), (5.5, 3.2), (-6.0, -0.5), (6.0, -0.5),
                 (-4.0, 2.5), (4.0, 2.5)],
                ["#FF9EB5", "#FF9EB5", "#FFD966", "#FFD966", "#A8E6A3", "#A8E6A3"],
            )
        ])

        self.play(FadeIn(logo, shift=DOWN * 0.3), run_time=1.0)
        self.play(GrowFromCenter(btn_grp), run_time=0.8)
        self.play(LaggedStart(*[FadeIn(h, shift=UP * 0.4) for h in hearts],
                               lag_ratio=0.15), run_time=0.8)
        self.wait(max(0.5, self.duration - 3.5))
        self.play(
            FadeOut(logo), FadeOut(btn_grp), FadeOut(hearts),
            run_time=1.0,
        )

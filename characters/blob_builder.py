"""
Blobby World Blob Builder
Draws smooth, expressive blob characters using Manim.
Every blob is unique and beautiful — no sharp edges, no harsh colors.
"""

from manim import *
from characters.config import CHARACTERS, EMOTIONS, POSITIONS
import numpy as np


class BlobCharacter(VGroup):
    """
    A fully animated blob character with body, eyes, mouth, and breathing.
    size_scale: 1.0 = standard Blobby size
    """

    def __init__(self, name: str, emotion: str = "happy",
                 size_scale: float = 1.0, **kwargs):
        super().__init__(**kwargs)
        cfg   = CHARACTERS.get(name, CHARACTERS["Blobby"])
        emote = EMOTIONS.get(emotion, EMOTIONS["happy"])

        self.char_name  = name
        self.emotion    = emotion
        self.char_color = cfg["color"]
        self.size       = cfg["size"] * size_scale
        self._emote_cfg = emote

        self._build_body()
        self._build_eyes(emote)
        self._build_mouth(emote)
        if emotion in ("loving",):
            self._build_blush()

    # ── Body ──────────────────────────────────────────────────────────────
    def _build_body(self):
        r = self.size

        # Organic blob shape using bezier-like polygon
        angles = np.linspace(0, TAU, 12, endpoint=False)
        noise  = [0.05 * np.sin(3 * a + i) for i, a in enumerate(angles)]
        radii  = [r + noise[i] for i in range(12)]
        points = [
            radii[i] * np.array([np.cos(angles[i]), np.sin(angles[i]), 0])
            for i in range(12)
        ]

        self.body = VMobject()
        self.body.set_points_as_corners([*points, points[0]])
        self.body.make_smooth()
        self.body.set_fill(self.char_color, opacity=0.95)
        self.body.set_stroke(WHITE, width=4, opacity=0.6)

        # Subtle highlight (top-left sheen)
        self.highlight = Ellipse(
            width=r * 0.55, height=r * 0.30,
        ).set_fill(WHITE, opacity=0.25).set_stroke(opacity=0)
        self.highlight.shift(UP * r * 0.35 + LEFT * r * 0.20)

        self.add(self.body, self.highlight)

    # ── Eyes ──────────────────────────────────────────────────────────────
    def _build_eyes(self, emote: dict):
        r  = self.size
        ew = r * 0.22  # eye width
        eh = r * 0.28  # eye height

        eye_style = emote.get("eyes", "normal")

        if eye_style == "squint":
            eh *= 0.65
        elif eye_style == "wide":
            eh *= 1.25
            ew *= 1.15
        elif eye_style == "droop":
            eh *= 0.75
        elif eye_style == "soft":
            eh *= 0.80

        self.eye_l = Ellipse(width=ew, height=eh).set_fill(WHITE, opacity=1).set_stroke(opacity=0)
        self.eye_r = Ellipse(width=ew, height=eh).set_fill(WHITE, opacity=1).set_stroke(opacity=0)

        self.eye_l.shift(UP * r * 0.22 + LEFT  * r * 0.28)
        self.eye_r.shift(UP * r * 0.22 + RIGHT * r * 0.28)

        # Pupils
        pw = ew * 0.52
        ph = eh * 0.62
        self.pupil_l = Ellipse(width=pw, height=ph).set_fill("#2C3E50", opacity=1).set_stroke(opacity=0)
        self.pupil_r = Ellipse(width=pw, height=ph).set_fill("#2C3E50", opacity=1).set_stroke(opacity=0)
        self.pupil_l.move_to(self.eye_l).shift(UP * eh * 0.08)
        self.pupil_r.move_to(self.eye_r).shift(UP * eh * 0.08)

        # Sparkle
        spark_size = pw * 0.30
        self.spark_l = Dot(radius=spark_size, color=WHITE).move_to(self.pupil_l).shift(UP * ph * 0.22 + RIGHT * pw * 0.18)
        self.spark_r = Dot(radius=spark_size, color=WHITE).move_to(self.pupil_r).shift(UP * ph * 0.22 + RIGHT * pw * 0.18)

        # Asymmetric raised eyebrow for curious
        if eye_style == "asymmetric":
            self.brow = Arc(radius=ew * 0.70, angle=-PI * 0.45, stroke_color=self.char_color, stroke_width=5)
            self.brow.move_to(self.eye_l).shift(UP * eh * 0.78)
            self.add(self.brow)

        if eye_style == "droop":
            # Droopy eyelids
            for eye in (self.eye_l, self.eye_r):
                lid = Ellipse(width=ew * 1.05, height=eh * 0.45)
                lid.set_fill(self.char_color, opacity=1).set_stroke(opacity=0)
                lid.move_to(eye).shift(UP * eh * 0.30)
                self.add(lid)

        self.add(self.eye_l, self.eye_r, self.pupil_l, self.pupil_r, self.spark_l, self.spark_r)

    # ── Mouth ──────────────────────────────────────────────────────────────
    def _build_mouth(self, emote: dict):
        r     = self.size
        style = emote.get("mouth", "wide_smile")

        if style == "wide_smile":
            mouth = Arc(radius=r * 0.38, angle=-PI * 0.75, stroke_color="#2C3E50", stroke_width=7)
            mouth.rotate(PI * 0.125)
        elif style == "downturned":
            mouth = Arc(radius=r * 0.35, angle=PI * 0.70, stroke_color="#2C3E50", stroke_width=6)
            mouth.rotate(-PI * 0.15)
        elif style == "big_smile":
            mouth = Arc(radius=r * 0.42, angle=-PI * 0.85, stroke_color="#2C3E50", stroke_width=8)
            mouth.rotate(PI * 0.175)
        elif style == "small_o":
            mouth = Circle(radius=r * 0.09).set_stroke("#2C3E50", width=5).set_fill(opacity=0)
        elif style == "small_oval":
            mouth = Ellipse(width=r * 0.12, height=r * 0.18).set_stroke("#2C3E50", width=5).set_fill(opacity=0)
        elif style == "soft_smile":
            mouth = Arc(radius=r * 0.30, angle=-PI * 0.60, stroke_color="#2C3E50", stroke_width=6)
            mouth.rotate(PI * 0.10)
        else:
            mouth = Arc(radius=r * 0.32, angle=-PI * 0.65, stroke_color="#2C3E50", stroke_width=6)

        mouth.move_to(DOWN * r * 0.32)
        self.mouth = mouth
        self.add(self.mouth)

    # ── Blush ──────────────────────────────────────────────────────────────
    def _build_blush(self):
        r = self.size
        for side in (LEFT, RIGHT):
            blush = Ellipse(width=r * 0.28, height=r * 0.16)
            blush.set_fill("#FFB6C1", opacity=0.55).set_stroke(opacity=0)
            blush.move_to(side * r * 0.42 + DOWN * r * 0.05)
            self.add(blush)

    # ── Animations ────────────────────────────────────────────────────────
    def breathing_animation(self, scene: Scene, loops: int = 3):
        """Gentle scale oscillation simulating breathing."""
        for _ in range(loops):
            scene.play(
                self.animate.scale(1.02),
                run_time=1.5, rate_func=there_and_back
            )

    def bounce_animation(self, scene: Scene, loops: int = 2):
        """Happy bouncing up and down."""
        for _ in range(loops):
            scene.play(
                self.animate.shift(UP * 0.20),
                run_time=0.35, rate_func=there_and_back
            )

    def wave_animation(self, scene: Scene):
        """Friendly wave (whole body tilts side to side)."""
        scene.play(self.animate.rotate(0.12),  run_time=0.35)
        scene.play(self.animate.rotate(-0.24), run_time=0.35)
        scene.play(self.animate.rotate(0.12),  run_time=0.35)

    def tremble_animation(self, scene: Scene, loops: int = 3):
        """Scared trembling."""
        for _ in range(loops):
            scene.play(self.animate.shift(RIGHT * 0.08), run_time=0.08)
            scene.play(self.animate.shift(LEFT  * 0.08), run_time=0.08)


def place_characters(characters: list, scene_obj) -> dict:
    """
    Instantiate and place a list of character dicts from the storyboard.
    Returns {name: BlobCharacter} mapping.
    """
    placed = {}
    for char_data in characters:
        name    = char_data.get("name", "Blobby")
        emotion = char_data.get("emotion", "happy")
        pos_key = char_data.get("position", "center")
        pos     = POSITIONS.get(pos_key, POSITIONS["center"])

        blob = BlobCharacter(name=name, emotion=emotion)
        blob.move_to(np.array(pos))
        scene_obj.add(blob)
        placed[name] = blob

    return placed

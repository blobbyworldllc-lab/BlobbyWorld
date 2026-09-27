"""
Blobby World — Bright Classroom Scene
Chalkboard with letters/numbers, colourful desks, alphabet bunting.
"""

import random
from manim import *
from scenes.base_scene import BlobbyBaseScene
from characters.blob_builder import place_characters
from config import PALETTE


class ClassroomScene(BlobbyBaseScene):

    def __init__(self, scene_data: dict, audio_duration: float = 30.0, **kwargs):
        super().__init__(**kwargs)
        self.scene_data     = scene_data
        self.audio_duration = audio_duration

    def construct(self):
        rng = random.Random(3)

        # Background wall — warm cream
        wall = Rectangle(
            width=config.frame_width * 1.05, height=config.frame_height * 1.05,
            fill_color="#FFF9F0", fill_opacity=1, stroke_width=0,
        )
        self.add(wall)

        # Floor
        floor = Rectangle(
            width=config.frame_width * 1.05, height=2.2,
            fill_color="#E8D5B0", fill_opacity=1, stroke_width=0,
        ).align_to(DOWN * config.frame_height / 2, DOWN)
        self.add(floor)

        # Chalkboard
        board = Rectangle(
            width=7.0, height=3.0,
            fill_color="#2D5A3D", fill_opacity=0.95,
            stroke_color="#8B6914", stroke_width=8,
        ).move_to(UP * 1.3)
        # Board text: A B C  1 2 3
        board_text = VGroup(
            Text("A  B  C  D  E", font_size=52, color=WHITE).move_to(UP * 1.8),
            Text("1   2   3   4   5", font_size=52, color="#FFD966").move_to(UP * 1.0),
        )
        chalk_line = Line(
            board.get_left() + RIGHT * 0.3 + DOWN * 0.2,
            board.get_right() - RIGHT * 0.3 + DOWN * 0.2,
            stroke_color=WHITE, stroke_width=2, stroke_opacity=0.3,
        )
        chalk_tray = Rectangle(
            width=7.0, height=0.2,
            fill_color="#8B6914", fill_opacity=1, stroke_width=0,
        ).align_to(board, DOWN).align_to(board, LEFT)
        self.add(board, chalk_line, chalk_tray, board_text)

        # Alphabet bunting (triangular flags on a string)
        string = Line(LEFT * 6.5 + UP * 3.7, RIGHT * 6.5 + UP * 3.7,
                      stroke_color="#A07850", stroke_width=3)
        self.add(string)
        flag_colors = ["#4A90E2", "#FF9EB5", "#FFD966", "#A8E6A3", "#D8A8FF"] * 3
        flags = VGroup()
        letters = list("ABCDEFGHIJKLMNO")
        for i, (col, letter) in enumerate(zip(flag_colors[:13], letters)):
            x = -6.0 + i * 1.0
            tri = Triangle().scale(0.22).set_fill(col, 0.9).set_stroke(opacity=0)
            tri.move_to([x, 3.35, 0])
            lbl = Text(letter, font_size=22, color=WHITE, font="Arial-Bold")
            lbl.move_to(tri)
            flags.add(tri, lbl)
        self.add(flags)

        # Colourful desks
        desk_colors = ["#4A90E2", "#FF9EB5", "#FFD966", "#A8E6A3"]
        desks = VGroup()
        for i, col in enumerate(desk_colors):
            d = Rectangle(
                width=1.2, height=0.6,
                fill_color=col, fill_opacity=0.75, stroke_width=3, stroke_color=WHITE,
            ).move_to([(-4.5 + i * 3.0), -2.5, 0])
            desks.add(d)
        self.add(desks)

        # Characters
        char_list = self.scene_data.get("characters", [])
        chars = place_characters(char_list, self)

        # Animate
        self.play(FadeIn(wall), FadeIn(floor), run_time=0.6)
        self.play(FadeIn(board), Write(board_text), run_time=0.9)
        self.play(FadeIn(string), FadeIn(flags), FadeIn(desks), run_time=0.7)
        for blob in chars.values():
            self.play(FadeIn(blob, shift=UP * 0.2), run_time=0.5)

        elapsed = 2.2 + 0.5 * len(chars)
        remain  = max(1.0, self.audio_duration - elapsed - 1.2)

        breathe = [b.animate.scale(1.012) for b in chars.values()]
        self.play(*breathe, run_time=remain, rate_func=there_and_back)
        self.play(*[FadeOut(m) for m in self.mobjects], run_time=1.2)

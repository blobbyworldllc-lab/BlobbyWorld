"""
Blobby World — Cozy House Interior Scene
Warm wooden floor, curtained window with sunlight, bookshelves, rugs.
"""

import random
from manim import *
from scenes.base_scene import BlobbyBaseScene
from characters.blob_builder import place_characters
from config import PALETTE


class HouseInteriorScene(BlobbyBaseScene):

    def __init__(self, scene_data: dict, audio_duration: float = 30.0, **kwargs):
        super().__init__(**kwargs)
        self.scene_data     = scene_data
        self.audio_duration = audio_duration

    def construct(self):
        rng = random.Random(21)

        # ── Room background ────────────────────────────────────────────
        wall = Rectangle(
            width=config.frame_width * 1.05, height=config.frame_height * 1.05,
            fill_color="#FFF8EF", fill_opacity=1, stroke_width=0,
        )
        self.add(wall)

        # Floor
        floor = Rectangle(
            width=config.frame_width * 1.05, height=2.6,
            fill_color="#D4A574", fill_opacity=1, stroke_width=0,
        ).align_to(DOWN * config.frame_height / 2, DOWN)
        # Floor boards
        floor_grp = VGroup(floor)
        for i in range(8):
            x = -config.frame_width / 2 + i * config.frame_width / 7
            board_line = Line(
                [x, -config.frame_height / 2, 0],
                [x, -config.frame_height / 2 + 2.6, 0],
                stroke_color="#C49060", stroke_width=2, stroke_opacity=0.5,
            )
            floor_grp.add(board_line)
        self.add(floor_grp)

        # ── Rug ────────────────────────────────────────────────────────
        rug = Ellipse(
            width=5.0, height=1.4,
            fill_color="#FF9EB5", fill_opacity=0.65, stroke_width=0,
        ).move_to(DOWN * 2.0)
        rug_border = Ellipse(
            width=5.4, height=1.7,
            fill_color="#FFD966", fill_opacity=0.3, stroke_width=0,
        ).move_to(DOWN * 2.0)
        self.add(rug_border, rug)

        # ── Window ─────────────────────────────────────────────────────
        win_frame = Rectangle(
            width=2.0, height=2.5,
            fill_color="#87CEEB", fill_opacity=0.7,
            stroke_color="#C8A882", stroke_width=6,
        ).move_to(UP * 1.0 + LEFT * 4.5)
        # Window cross bars
        h_bar = Line(win_frame.get_left(), win_frame.get_right(),
                     stroke_color="#C8A882", stroke_width=5)
        h_bar.move_to(win_frame)
        v_bar = Line(win_frame.get_top(), win_frame.get_bottom(),
                     stroke_color="#C8A882", stroke_width=5)
        v_bar.move_to(win_frame)
        # Sunlight shaft
        shaft = Polygon(
            *[win_frame.get_bottom() + LEFT * 0.8,
              win_frame.get_bottom() + RIGHT * 0.8,
              [win_frame.get_x() + 2.5, -3.5, 0],
              [win_frame.get_x() - 2.5, -3.5, 0]],
            fill_color="#FFFBE0", fill_opacity=0.18, stroke_width=0,
        )
        curtain_l = Rectangle(
            width=0.5, height=2.8,
            fill_color="#FFB6C1", fill_opacity=0.8, stroke_width=0,
        ).align_to(win_frame, LEFT).align_to(win_frame, UP)
        curtain_r = Rectangle(
            width=0.5, height=2.8,
            fill_color="#FFB6C1", fill_opacity=0.8, stroke_width=0,
        ).align_to(win_frame, RIGHT).align_to(win_frame, UP)
        self.add(shaft, win_frame, h_bar, v_bar, curtain_l, curtain_r)

        # ── Bookshelf ─────────────────────────────────────────────────
        shelf = Rectangle(
            width=2.2, height=2.8,
            fill_color="#C8A882", fill_opacity=0.9,
            stroke_color="#A07850", stroke_width=5,
        ).move_to(UP * 0.8 + RIGHT * 4.8)
        shelf_line = Line(
            shelf.get_left() + UP * 0.2,
            shelf.get_right() + UP * 0.2,
            stroke_color="#A07850", stroke_width=4,
        ).move_to(shelf)
        book_colors = ["#4A90E2", "#FF9EB5", "#FFD966", "#A8E6A3", "#D8A8FF"]
        books = VGroup()
        for i, col in enumerate(book_colors):
            b = Rectangle(
                width=0.28, height=0.7,
                fill_color=col, fill_opacity=0.9, stroke_width=1, stroke_color=WHITE,
            ).move_to(shelf.get_bottom() + UP * 0.55 + LEFT * 0.75 + RIGHT * i * 0.35)
            books.add(b)
        self.add(shelf, shelf_line, books)

        # Characters
        char_list = self.scene_data.get("characters", [])
        chars = place_characters(char_list, self)

        # Animate
        self.play(FadeIn(wall), FadeIn(floor_grp), FadeIn(rug_border), FadeIn(rug),
                  run_time=0.8)
        self.play(FadeIn(shaft), FadeIn(win_frame), FadeIn(h_bar), FadeIn(v_bar),
                  FadeIn(curtain_l), FadeIn(curtain_r), FadeIn(shelf), FadeIn(shelf_line),
                  FadeIn(books), run_time=0.8)
        for blob in chars.values():
            self.play(FadeIn(blob, shift=UP * 0.2), run_time=0.5)

        elapsed = 1.6 + 0.5 * len(chars)
        remain  = max(1.0, self.audio_duration - elapsed - 1.2)

        breathe = [b.animate.scale(1.012) for b in chars.values()]
        self.play(*breathe, run_time=remain, rate_func=there_and_back)
        self.play(*[FadeOut(m) for m in self.mobjects], run_time=1.2)

"""make_lyrics.py: sung words become short, timed caption lines (no model needed)."""

import tempfile
import unittest
from pathlib import Path

import make_lyrics as ml


def w(word, start, end, prob=0.9):
    return {"word": word, "start": start, "end": end, "prob": prob}


class TestLines(unittest.TestCase):
    def test_new_line_after_pause_sentence_end_or_full_line(self):
        words = [w("My", 0, .3), w("turn,", .3, .6), w("your", .6, .9), w("turn!", .9, 1.2),
                 w("round", 1.3, 1.5), w("and", 1.5, 1.6), w("round", 1.6, 1.9),
                 w("we", 3.0, 3.2), w("go", 3.2, 3.5)]
        caps = ml.lines(words)
        self.assertEqual([c["text"] for c in caps], ["My turn, your turn!", "round and round", "we go"])
        self.assertLessEqual(caps[0]["end"], caps[1]["start"])
        long = [w(f"w{i}", i * .2, i * .2 + .1) for i in range(15)]
        self.assertTrue(all(len(c["text"].split()) <= ml.MAX_WORDS for c in ml.lines(long)))

    def test_srt_format(self):
        srt = ml.to_srt([{"start": 61.5, "end": 63.25, "text": "la la"}])
        self.assertEqual(srt, "1\n00:01:01,500 --> 00:01:03,250\nla la\n\n")

    def test_too_few_or_unsure_words_make_no_file(self):
        out = Path(tempfile.mkdtemp()) / "x.srt"
        with self.assertRaises(ml.LyricsProblem):
            ml.make(Path("song.mp4"), out, lambda p: [w("la", 0, 1)] * 5)
        with self.assertRaises(ml.LyricsProblem):
            ml.make(Path("song.mp4"), out, lambda p: [w("la", i, i + .5, .2) for i in range(30)])
        self.assertFalse(out.exists())
        ml.make(Path("song.mp4"), out, lambda p: [w("la", i, i + .5) for i in range(30)])
        self.assertTrue(out.read_text(encoding="utf-8").startswith("1\n00:00:00,000"))


if __name__ == "__main__":
    unittest.main()

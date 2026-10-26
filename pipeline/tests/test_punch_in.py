"""punch_in.py: planning, the gap gate and the zoom expression (no ffmpeg)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

import punch_in  # noqa: E402

S = {**punch_in.DEFAULTS}
INTRO = 5.0


def spans_for(durations, start=INTRO):
    spans, t = [], start
    for d in durations:
        spans.append((t, t + d))
        t += d
    return spans


class TestPlanEvents(unittest.TestCase):
    def test_short_shots_need_no_events(self):
        self.assertEqual(punch_in.plan_events(spans_for([4.0, 4.0, 4.0]), [], S), [])

    def test_long_opening_shot_gets_punched_on_a_beat(self):
        spans = spans_for([10.0, 4.0])  # 5-15s: gap 10s > 4.2s cap
        beats = [7.9, 9.1, 10.3, 11.5, 12.7]
        events = punch_in.plan_events(spans, beats, S)
        self.assertTrue(events, "a 10s opening shot must be punched")
        for e in events:
            self.assertIn(e["time"], beats, "events land on beats when there are beats")
            self.assertEqual(e["shot"], 1)
            self.assertGreaterEqual(e["time"], spans[0][0] + S["edge_margin_seconds"])
            self.assertLessEqual(e["time"], spans[0][1] - S["edge_margin_seconds"])

    def test_no_residual_gap_over_the_gate_limit(self):
        spans = spans_for([12.0, 9.0, 8.0])
        events = punch_in.plan_events(spans, [], S)
        self.assertEqual(punch_in.gap_problems(spans, events, S), [])

    def test_shots_outside_the_window_are_left_alone(self):
        spans = spans_for([4.0, 4.0, 4.0, 4.0, 4.0, 4.0, 4.0, 10.0])  # last starts at 33s
        self.assertEqual(punch_in.plan_events(spans, [], S), [])

    def test_caps_hold(self):
        spans = spans_for([20.0, 20.0])
        events = punch_in.plan_events(spans, [], S)
        self.assertLessEqual(len(events), S["max_events"])
        for shot in (1, 2):
            self.assertLessEqual(len([e for e in events if e["shot"] == shot]),
                                 S["max_events_per_shot"])

    def test_directions_alternate_and_anchor_follows_shot(self):
        spans = spans_for([12.0, 12.0])
        events = punch_in.plan_events(spans, [], S)
        self.assertGreaterEqual(len(events), 2)
        self.assertEqual([e["direction"] for e in events[:2]], ["in", "out"])
        self.assertEqual({e["anchor"] for e in events if e["shot"] == 1}, {"center"})
        self.assertEqual({e["anchor"] for e in events if e["shot"] == 2} or {"upper"}, {"upper"})


class TestGapGate(unittest.TestCase):
    def test_unpunched_long_gap_fails(self):
        spans = spans_for([12.0, 4.0])
        problems = punch_in.gap_problems(spans, [], S)
        self.assertTrue(problems)
        self.assertIn("no visual change", problems[0])

    def test_disabled_gate_is_silent(self):
        spans = spans_for([30.0])
        self.assertEqual(punch_in.gap_problems(spans, [], {**S, "enabled": False}), [])

    def test_visual_changes_include_start_intro_cuts_and_events(self):
        spans = spans_for([6.0, 6.0])
        events = [{"time": 8.0, "shot": 1}]
        self.assertEqual(punch_in.visual_changes(spans, events),
                         [0.0, 5.0, 8.0, 11.0, 17.0])


class TestZoomExpr(unittest.TestCase):
    def test_in_event_starts_wide(self):
        e = [{"shot_time": 2.0, "direction": "in", "anchor": "center"}]
        expr = punch_in._zoom_expr(e, 30.0, 1.15, 0.3)
        self.assertTrue(expr.startswith("if(lt(in,60.00),1.0000"))
        self.assertIn("1.1500", expr)

    def test_out_event_starts_punched(self):
        e = [{"shot_time": 2.0, "direction": "out", "anchor": "center"}]
        expr = punch_in._zoom_expr(e, 30.0, 1.15, 0.3)
        self.assertTrue(expr.startswith("if(lt(in,60.00),1.1500"))


if __name__ == "__main__":
    unittest.main()

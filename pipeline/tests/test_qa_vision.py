"""
Regression tests for pipeline/qa_vision.py.

Per 00_AUDIT/QA_FALSE_PASS_ROOT_CAUSE.md: no ANTHROPIC_API_KEY is configured
and the `anthropic` package is not installed in the environment these tests
were written in, so the vision-model API call is mocked by injecting a fake
`anthropic` module into sys.modules before each test that needs one. This is
a disclosed limitation, not a substitute for eventually running this suite
(and a real beat) against the live Fable 5 API once a key is configured.

Covers the 10 required Phase 8 regression cases plus the additional
fail-closed conditions from Phase 4 (unknown character, insufficient frame
samples), the presence/identity/trait separation from Phase 5/6, the Vroom
canon migration's alias handling from Phase 3, and the Phase 7 continuity
check.

Run with:
  python -m pytest pipeline/tests/test_qa_vision.py -v
"""

import json
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))


def _fake_response(json_payload, stop_reason="end_turn"):
    text_block = types.SimpleNamespace(type="text", text=json.dumps(json_payload))
    return types.SimpleNamespace(stop_reason=stop_reason, content=[text_block])


def _install_fake_anthropic(create_fn):
    fake_module = types.ModuleType("anthropic")

    class _FakeMessages:
        def create(self, **kwargs):
            return create_fn(**kwargs)

    class _FakeBeta:
        def __init__(self):
            self.messages = _FakeMessages()

    class _FakeAnthropic:
        def __init__(self, *a, **kw):
            self.beta = _FakeBeta()

    fake_module.Anthropic = _FakeAnthropic
    sys.modules["anthropic"] = fake_module
    return fake_module


TRAITS = ["face", "skin_tone", "eyes", "hair", "top", "bottom", "shoes",
          "relative_height", "body_proportions", "accessories"]


def _char_verdict(name, present=True, identity=True, traits=None, issues=None):
    t = {k: "match" for k in TRAITS}
    if traits:
        t.update(traits)
    return {"name": name, "present": present,
            "identity_correct": (identity if present else None),
            "traits": t, "issues": issues or []}


def _frame_verdict(index, present=True, identity=True, confidence="high",
                    traits=None, issues=None, names=("Vroom",), duplicate=False):
    return {
        "frame_index": index, "confidence": confidence,
        "duplicate_characters": duplicate,
        "characters": [_char_verdict(n, present, identity, traits, issues) for n in names],
        "issues": [],
    }


def _payload(frame_verdicts, dream_world_ok=True, prompt_rewrite=None,
             action_shown="yes", end_state_shown="yes", story_issues=None,
             anatomical_origin_ok=True, prop_autonomy_ok=True, pose_logic_ok=True,
             flows_for_age_4_5=None, flow_note=""):
    return {"frame_verdicts": frame_verdicts, "dream_world_ok": dream_world_ok,
            "anatomical_origin_ok": anatomical_origin_ok,
            "prop_autonomy_ok": prop_autonomy_ok,
            "pose_logic_ok": pose_logic_ok,
            "action_shown": action_shown, "end_state_shown": end_state_shown,
            "story_issues": story_issues or [], "prompt_rewrite": prompt_rewrite,
            **({"flows_for_age_4_5": flows_for_age_4_5, "flow_note": flow_note}
               if flows_for_age_4_5 else {})}


class QAVisionTestBase(unittest.TestCase):
    def setUp(self):
        sys.modules.pop("qa_vision", None)
        sys.modules.pop("anthropic", None)

        self.tmp = Path(tempfile.mkdtemp(prefix="qa_test_"))
        (self.tmp / "branding").mkdir()
        (self.tmp / "pipeline" / "queue" / "approved").mkdir(parents=True)
        (self.tmp / "pipeline" / "downloads").mkdir(parents=True)
        (self.tmp / "branding" / "title_characters.png").write_bytes(b"\x89PNG\r\n fake")

        config = {
            "models": {
                "qa_vision": "claude-fable-5", "fallback": "claude-opus-4-8",
                "fallback_beta": "server-side-fallback-2026-06-01",
                "max_tokens_vision": 2000,
            },
            "qa": {
                "keyframes_per_clip": 4, "max_regeneration_attempts": 2,
                "reference_image": "branding/title_characters.png",
            },
        }
        bible = {"characters": {
            "mom": {"name": "Mom", "visual": "adult woman, low ponytail, green tee"},
            "vroom": {"name": "Vroom", "aliases": ["Herpet"],
                      "visual": "6yo boy, swoopy chestnut hair, green tee"},
        }}
        (self.tmp / "pipeline" / "config.json").write_text(json.dumps(config))
        (self.tmp / "pipeline" / "character_bible.json").write_text(json.dumps(bible))

        import qa_vision
        self.qa_vision = qa_vision
        qa_vision.BASE = self.tmp / "pipeline"
        qa_vision.CONFIG = config
        qa_vision.BIBLE = bible
        qa_vision.APPROVED = self.tmp / "pipeline" / "queue" / "approved"
        qa_vision.RETRY = self.tmp / "pipeline" / "queue" / "retry"

        self.beat_id = "test_beat_01"
        self.beat = {
            "beat_id": self.beat_id, "characters": ["Vroom"],
            "kling_prompt": "Vroom smiles warmly", "attempts": 0,
            "status": "approved",
        }
        (qa_vision.APPROVED / f"{self.beat_id}.json").write_text(json.dumps(self.beat))

        self.video = self.tmp / "pipeline" / "downloads" / f"{self.beat_id}.mp4"
        self.video.write_bytes(b"fake mp4 bytes")

        # These tests exercise the vision logic on fake bytes; Level 1
        # technical QA is covered with real clips in test_clip_gate.py.
        tech = mock.patch.object(qa_vision, "technical_qa", return_value=("pass", []))
        tech.start()
        self.addCleanup(tech.stop)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
        sys.modules.pop("qa_vision", None)
        sys.modules.pop("anthropic", None)

    def _beat_file(self):
        return self.qa_vision.APPROVED / f"{self.beat_id}.json"

    def _read_beat(self):
        return json.loads(self._beat_file().read_text())

    def _fake_frames(self, n=4):
        frames = []
        for i in range(n):
            f = self.tmp / f"frame_{i}.jpg"
            f.write_bytes(b"fake jpeg")
            frames.append(f)
        return frames


# ---------------------------------------------------------------------------
# Phase 8 required regression cases 1-10
# ---------------------------------------------------------------------------

class TestCase1CorrectVroomPass(QAVisionTestBase):
    """1. Correct Vroom -> PASS."""

    def test_full_pass(self):
        payload = _payload([_frame_verdict(i) for i in range(4)])
        _install_fake_anthropic(lambda **kw: _fake_response(payload))
        verdict = self.qa_vision.vision_qa(self.beat, self._fake_frames())
        outcome, issues = self.qa_vision._rollup(verdict)
        self.assertEqual(outcome, "pass")
        self.assertEqual(issues, [])


class TestCase2WrongCharacter(QAVisionTestBase):
    """2. Obvious wrong character -> FAIL."""

    def test_wrong_character_fails(self):
        payload = _payload([_frame_verdict(i, identity=False,
                                            issues=["not the same character as reference"])
                             for i in range(4)])
        _install_fake_anthropic(lambda **kw: _fake_response(payload))
        verdict = self.qa_vision.vision_qa(self.beat, self._fake_frames())
        outcome, issues = self.qa_vision._rollup(verdict)
        self.assertEqual(outcome, "fail")
        self.assertTrue(len(issues) > 0)


class TestCase3MajorDrift(QAVisionTestBase):
    """3. Vroom with major visual drift -> FAIL/NEEDS_REVIEW (the real
    ep003 case: correct character, wrong proportions/hair)."""

    def test_major_drift_fails(self):
        payload = _payload([_frame_verdict(
            i, traits={"body_proportions": "mismatch", "hair": "mismatch"},
            issues=["age/proportions do not match reference"]) for i in range(4)])
        _install_fake_anthropic(lambda **kw: _fake_response(payload))
        verdict = self.qa_vision.vision_qa(self.beat, self._fake_frames())
        outcome, issues = self.qa_vision._rollup(verdict)
        self.assertEqual(outcome, "fail")


class TestCase4SubtleDrift(QAVisionTestBase):
    """4. Subtle drift -> NEEDS_REVIEW (model can't confidently call it a
    clean match OR a clear mismatch)."""

    def test_subtle_drift_needs_review(self):
        payload = _payload([
            _frame_verdict(0),
            _frame_verdict(1, traits={"face": "insufficient_evidence"},
                           confidence="low"),
            _frame_verdict(2), _frame_verdict(3),
        ])
        _install_fake_anthropic(lambda **kw: _fake_response(payload))
        verdict = self.qa_vision.vision_qa(self.beat, self._fake_frames())
        outcome, issues = self.qa_vision._rollup(verdict)
        self.assertEqual(outcome, "needs_manual_review")


class TestCase5WrongClothing(QAVisionTestBase):
    """5. Wrong clothing -> FAIL/NEEDS_REVIEW."""

    def test_wrong_clothing_fails(self):
        payload = _payload([_frame_verdict(i, traits={"top": "mismatch"},
                                            issues=["clothing differs from reference"])
                             for i in range(4)])
        _install_fake_anthropic(lambda **kw: _fake_response(payload))
        verdict = self.qa_vision.vision_qa(self.beat, self._fake_frames())
        outcome, issues = self.qa_vision._rollup(verdict)
        self.assertEqual(outcome, "fail")


class TestCase6WrongColors(QAVisionTestBase):
    """6. Wrong colors -> FAIL/NEEDS_REVIEW."""

    def test_wrong_colors_fails(self):
        payload = _payload([_frame_verdict(i, traits={"top": "mismatch"},
                                            issues=["clothing color differs from reference"])
                             for i in range(4)])
        _install_fake_anthropic(lambda **kw: _fake_response(payload))
        verdict = self.qa_vision.vision_qa(self.beat, self._fake_frames())
        outcome, issues = self.qa_vision._rollup(verdict)
        self.assertEqual(outcome, "fail")


class TestCase7MissingReference(QAVisionTestBase):
    """7. Missing reference -> NEEDS_REVIEW."""

    def test_missing_reference_image(self):
        (self.tmp / "branding" / "title_characters.png").unlink()
        called = []
        _install_fake_anthropic(lambda **kw: called.append(1) or _fake_response({}))
        with self.assertRaises(self.qa_vision.QANeedsManualReview):
            self.qa_vision.vision_qa(self.beat, self._fake_frames())
        self.assertEqual(called, [])

    def test_process_records_needs_manual_review(self):
        (self.tmp / "branding" / "title_characters.png").unlink()
        _install_fake_anthropic(lambda **kw: (_ for _ in ()).throw(
            AssertionError("vision API must not be called when reference image is missing")))
        with mock.patch.object(self.qa_vision, "extract_keyframes", return_value=self._fake_frames()):
            result = self.qa_vision.process(self.beat_id, self.video)
        self.assertEqual(result, "needs_manual_review")
        self.assertIn("reference image", self._read_beat()["qa_error"])


class TestCase8APIFailure(QAVisionTestBase):
    """8. Vision API failure -> NEEDS_REVIEW."""

    def test_api_exception_is_fail_closed(self):
        def _raise(**kw):
            raise ConnectionError("simulated network failure")
        _install_fake_anthropic(_raise)
        with self.assertRaises(self.qa_vision.QANeedsManualReview):
            self.qa_vision.vision_qa(self.beat, self._fake_frames())

    def test_process_records_needs_manual_review(self):
        def _raise(**kw):
            raise ConnectionError("simulated network failure")
        _install_fake_anthropic(_raise)
        with mock.patch.object(self.qa_vision, "extract_keyframes", return_value=self._fake_frames()):
            result = self.qa_vision.process(self.beat_id, self.video)
        self.assertEqual(result, "needs_manual_review")


class TestCase9MalformedResponse(QAVisionTestBase):
    """9. Malformed response -> NEEDS_REVIEW."""

    def test_missing_field_is_fail_closed(self):
        payload = {"dream_world_ok": True, "prompt_rewrite": None}
        _install_fake_anthropic(lambda **kw: _fake_response(payload))
        with self.assertRaises(self.qa_vision.QANeedsManualReview):
            self.qa_vision.vision_qa(self.beat, self._fake_frames())

    def test_frame_count_mismatch_is_fail_closed(self):
        payload = _payload([_frame_verdict(0)])  # only 1 of 4
        _install_fake_anthropic(lambda **kw: _fake_response(payload))
        with self.assertRaises(self.qa_vision.QANeedsManualReview):
            self.qa_vision.vision_qa(self.beat, self._fake_frames())

    def test_non_json_text_is_fail_closed(self):
        bad_response = _fake_response({})
        bad_response.content[0].text = "not valid json {{{"
        _install_fake_anthropic(lambda **kw: bad_response)
        with self.assertRaises(self.qa_vision.QANeedsManualReview):
            self.qa_vision.vision_qa(self.beat, self._fake_frames())

    def test_refusal_is_fail_closed(self):
        payload = _payload([])
        _install_fake_anthropic(lambda **kw: _fake_response(payload, stop_reason="refusal"))
        with self.assertRaises(self.qa_vision.QANeedsManualReview):
            self.qa_vision.vision_qa(self.beat, self._fake_frames())


class TestCase10SevereContinuityBreak(QAVisionTestBase):
    """10. Severe shot-to-shot inconsistency -> FAIL."""

    def test_continuity_break_fails(self):
        prev_video = self.tmp / "pipeline" / "downloads" / "prev_beat.mp4"
        prev_video.write_bytes(b"fake mp4 bytes")

        pass_payload = _payload([_frame_verdict(i) for i in range(4)])
        continuity_payload = {"consistent": False, "confidence": "high",
                               "issues": ["environment changed from beige room to pastel dome with no scene transition"]}

        def _create(**kwargs):
            schema = kwargs["output_config"]["format"]["schema"]
            if schema is self.qa_vision.CONTINUITY_SCHEMA:
                return _fake_response(continuity_payload)
            return _fake_response(pass_payload)

        _install_fake_anthropic(_create)
        with mock.patch.object(self.qa_vision, "extract_keyframes", return_value=self._fake_frames()), \
             mock.patch.object(self.qa_vision, "extract_last_frame_at", return_value=self._fake_frames(1)[0]), \
             mock.patch.object(self.qa_vision, "extract_first_frame_at", return_value=self._fake_frames(1)[0]):
            result = self.qa_vision.process(self.beat_id, self.video, previous_video=prev_video)
        self.assertEqual(result, "retry")  # first failure -> retry, not final
        beat = self._read_beat()
        self.assertEqual(beat["status"], "retry")
        self.assertTrue(any("continuity" in i for i in beat["qa_issues"]))


# ---------------------------------------------------------------------------
# Additional Phase 4 fail-closed conditions not in the numbered list
# ---------------------------------------------------------------------------

class TestUnknownCharacter(QAVisionTestBase):
    """Phase 4: a beat naming a character absent from the bible (neither by
    canonical name nor alias) must NOT silently evaluate an empty expected
    list - that would defeat the whole check."""

    def test_unknown_character_needs_review(self):
        bad_beat = {"beat_id": "bad_beat", "characters": ["TotallyUnknownCharacter"],
                    "kling_prompt": "...", "attempts": 0, "status": "approved"}
        with self.assertRaises(self.qa_vision.QANeedsManualReview):
            self.qa_vision.vision_qa(bad_beat, self._fake_frames())


class TestInsufficientFrameSamples(QAVisionTestBase):
    """Phase 4: too few keyframes to judge consistency -> NEEDS_REVIEW."""

    def test_below_minimum_keyframes_needs_review(self):
        with self.assertRaises(self.qa_vision.QANeedsManualReview):
            self.qa_vision.extract_keyframes(self.video, count=1)


class TestSubprocessTimeout(QAVisionTestBase):
    """Phase 4: ffprobe/ffmpeg hanging must not hang QA forever or crash
    uncaught - it must resolve to NEEDS_MANUAL_REVIEW."""

    def test_ffprobe_timeout_is_fail_closed(self):
        import subprocess as sp
        with mock.patch.object(sp, "run", side_effect=sp.TimeoutExpired(cmd="ffprobe", timeout=30)):
            with self.assertRaises(self.qa_vision.QANeedsManualReview):
                self.qa_vision.extract_keyframes(self.video, count=4)


# ---------------------------------------------------------------------------
# Phase 3: Vroom/Herpet alias resolution and display
# ---------------------------------------------------------------------------

class TestVroomCanonMigrationAliasMatching(QAVisionTestBase):
    """A legacy beat that still lists "Herpet" (historical files are not
    rewritten) must still resolve to the current "Vroom" bible entry, and
    the model-facing prompt must display only "Vroom", never "Herpet"."""

    def test_legacy_herpet_beat_matches_vroom_bible_entry_and_displays_vroom(self):
        legacy_beat = {
            "beat_id": "legacy_beat_01", "characters": ["Herpet", "Mom"],
            "kling_prompt": "Herpet and Mom smile", "attempts": 0, "status": "approved",
        }
        payload = _payload([_frame_verdict(i) for i in range(4)])
        captured = {}

        def _capture_and_respond(**kwargs):
            captured["messages"] = kwargs["messages"]
            return _fake_response(payload)

        _install_fake_anthropic(_capture_and_respond)
        self.qa_vision.vision_qa(legacy_beat, self._fake_frames())

        prompt_text = captured["messages"][0]["content"][-1]["text"]
        self.assertIn("Vroom", prompt_text)
        # The verbatim historical `kling_prompt` field IS allowed to contain
        # "Herpet" - it's quoted forensic context (what was actually sent to
        # Kling in 2026-07), not a canon assertion. What must never say
        # "Herpet" is the EXPECTED CHARACTERS block itself - the model's own
        # canonical-identity reference.
        expected_block = prompt_text.split("CHARACTER LOCKS")[1].split("GENERATION PROMPT USED")[0]
        self.assertNotIn("Herpet", expected_block,
                          "legacy alias must never appear in the canonical-identity block sent to the model")
        self.assertIn("Vroom:", expected_block)

    def test_new_vroom_beat_matches_directly(self):
        new_beat = {"beat_id": "new_beat_01", "characters": ["Vroom", "Mom"],
                    "kling_prompt": "Vroom and Mom smile", "attempts": 0, "status": "approved"}
        payload = _payload([_frame_verdict(i) for i in range(4)])
        _install_fake_anthropic(lambda **kw: _fake_response(payload))
        verdict = self.qa_vision.vision_qa(new_beat, self._fake_frames())
        outcome, _ = self.qa_vision._rollup(verdict)
        self.assertEqual(outcome, "pass")


# ---------------------------------------------------------------------------
# Phase 5: presence vs identity vs appearance are genuinely separate axes
# ---------------------------------------------------------------------------

class TestPresenceVsIdentityVsAppearance(QAVisionTestBase):

    def test_character_absent_fails_even_with_no_other_issues(self):
        payload = _payload([_frame_verdict(i, present=False) for i in range(4)])
        _install_fake_anthropic(lambda **kw: _fake_response(payload))
        verdict = self.qa_vision.vision_qa(self.beat, self._fake_frames())
        outcome, issues = self.qa_vision._rollup(verdict)
        self.assertEqual(outcome, "fail")
        self.assertTrue(any("not present" in i for i in issues))

    def test_present_and_identity_correct_but_one_trait_mismatch_fails(self):
        payload = _payload([_frame_verdict(0, traits={"top": "mismatch"})] +
                            [_frame_verdict(i) for i in range(1, 4)])
        _install_fake_anthropic(lambda **kw: _fake_response(payload))
        verdict = self.qa_vision.vision_qa(self.beat, self._fake_frames())
        outcome, issues = self.qa_vision._rollup(verdict)
        self.assertEqual(outcome, "fail", "a single mismatched trait on one frame must not be averaged away")


class TestStoryPacingCapabilityCheck(unittest.TestCase):
    """Phase 9: documents that a chorus/reuse-ratio check exists as a
    standalone function only - it is NOT wired into process() or any
    pipeline stage, and it says nothing about hook strength, escalation,
    dialogue repetition, or pacing beyond raw reuse ratio. See
    QA_FALSE_PASS_ROOT_CAUSE.md Phase 9 for the full capability gap."""

    @staticmethod
    def chorus_ratio_warning(beats, threshold=0.3):
        reused = sum(1 for b in beats if b.get("status") == "reuse")
        ratio = reused / len(beats) if beats else 0
        return "STORY_PACING_WARNING" if ratio >= threshold else "PASS"

    def test_high_reuse_ratio_warns(self):
        beats = [{"status": "reuse"}] * 5 + [{"status": "approved"}] * 5
        self.assertEqual(self.chorus_ratio_warning(beats), "STORY_PACING_WARNING")

    def test_low_reuse_ratio_passes(self):
        beats = [{"status": "reuse"}] * 1 + [{"status": "approved"}] * 9
        self.assertEqual(self.chorus_ratio_warning(beats), "PASS")


class TestTechnicalGateRunsFirst(QAVisionTestBase):
    """A broken clip (black/frozen/corrupt) is sent back for regeneration with
    the SAME prompt and never reaches the vision model."""

    def _no_api(self, **kw):
        raise AssertionError("vision model must not be called for a broken clip")

    def test_technical_fail_retries_without_api_call(self):
        _install_fake_anthropic(self._no_api)
        with mock.patch.object(self.qa_vision, "technical_qa",
                               return_value=("fail", ["100% of sampled frames are black"])):
            result = self.qa_vision.process(self.beat_id, self.video)
        self.assertEqual(result, "retry")
        beat = self._read_beat()
        self.assertEqual(beat["status"], "retry")
        self.assertEqual(beat["attempts"], 1)
        self.assertEqual(beat["kling_prompt"], self.beat["kling_prompt"])
        self.assertTrue((self.qa_vision.RETRY / f"{self.beat_id}.json").exists())

    def test_technical_fail_after_max_attempts_is_final(self):
        _install_fake_anthropic(self._no_api)
        beat = dict(self.beat, attempts=self.qa_vision.CONFIG["qa"]["max_regeneration_attempts"])
        self._beat_file().write_text(json.dumps(beat))
        with mock.patch.object(self.qa_vision, "technical_qa",
                               return_value=("fail", ["clip looks frozen"])):
            self.assertEqual(self.qa_vision.process(self.beat_id, self.video), "qa_failed_final")
        self.assertEqual(self._read_beat()["status"], "qa_failed_final")

    def test_technical_check_crash_needs_review(self):
        _install_fake_anthropic(self._no_api)
        with mock.patch.object(self.qa_vision, "technical_qa", side_effect=MemoryError("x")):
            self.assertEqual(self.qa_vision.process(self.beat_id, self.video),
                             "needs_manual_review")
        self.assertEqual(self._read_beat()["status"], "needs_manual_review")

    def test_technical_check_unavailable_needs_review(self):
        _install_fake_anthropic(self._no_api)
        with mock.patch.object(self.qa_vision, "technical_qa",
                               return_value=("needs_manual_review", ["ffprobe not installed"])):
            self.assertEqual(self.qa_vision.process(self.beat_id, self.video),
                             "needs_manual_review")
        self.assertNotEqual(self._read_beat()["status"], "qa_passed")


class TestPerCharacterRollup(unittest.TestCase):
    """Each character in each frame is judged on its own locked traits."""

    @classmethod
    def setUpClass(cls):
        sys.modules.pop("qa_vision", None)
        import qa_vision
        cls.qa = qa_vision

    def _v(self, frames):
        return {"frame_verdicts": frames, "dream_world_ok": True, "prompt_rewrite": None}

    def test_two_characters_clean_passes(self):
        v = self._v([_frame_verdict(i, names=("Mom", "Viv")) for i in range(4)])
        self.assertEqual(self.qa._rollup(v, ["Mom", "Viv"])[0], "pass")

    def test_one_characters_drift_is_not_hidden_by_the_other(self):
        frames = [_frame_verdict(i, names=("Mom", "Viv")) for i in range(4)]
        frames[2]["characters"][1]["traits"]["hair"] = "mismatch"  # Viv only, one frame
        outcome, issues = self.qa._rollup(self._v(frames), ["Mom", "Viv"])
        self.assertEqual(outcome, "fail")
        self.assertTrue(any("Viv: hair mismatch" in i for i in issues))

    def test_each_locked_trait_can_fail(self):
        for trait in ("skin_tone", "relative_height", "bottom", "shoes", "eyes", "face"):
            frames = [_frame_verdict(i, names=("Viv",)) for i in range(4)]
            frames[0]["characters"][0]["traits"][trait] = "mismatch"
            self.assertEqual(self.qa._rollup(self._v(frames), ["Viv"])[0], "fail", trait)

    def test_clone_fails(self):
        frames = [_frame_verdict(i, names=("Mom", "Viv")) for i in range(4)]
        frames[3]["duplicate_characters"] = True
        outcome, issues = self.qa._rollup(self._v(frames), ["Mom", "Viv"])
        self.assertEqual(outcome, "fail")
        self.assertTrue(any("duplicate" in i for i in issues))

    def test_character_missing_from_response_needs_review(self):
        v = self._v([_frame_verdict(i, names=("Mom",)) for i in range(4)])
        self.assertEqual(self.qa._rollup(v, ["Mom", "Viv"])[0], "needs_manual_review")

    def test_entering_character_may_be_absent_early(self):
        frames = [_frame_verdict(i, names=("Viv", "Mom")) for i in range(4)]
        for f in frames[:2]:
            f["characters"][1] = _char_verdict("Mom", present=False)
        self.assertEqual(self.qa._rollup(self._v(frames), ["Viv", "Mom"], {"Mom"})[0], "pass")
        self.assertEqual(self.qa._rollup(self._v(frames), ["Viv", "Mom"])[0], "fail")

    def test_entering_character_that_never_arrives_fails(self):
        frames = [_frame_verdict(i, names=("Viv",)) for i in range(4)]
        for f in frames:
            f["characters"].append(_char_verdict("Mom", present=False))
        outcome, issues = self.qa._rollup(self._v(frames), ["Viv", "Mom"], {"Mom"})
        self.assertEqual(outcome, "fail")
        self.assertTrue(any("never appears" in i for i in issues))

    def test_legs_out_of_frame_is_not_a_blocker(self):
        frames = [_frame_verdict(i, names=("Viv",),
                                 traits={"bottom": "insufficient_evidence",
                                         "shoes": "insufficient_evidence"}) for i in range(4)]
        self.assertEqual(self.qa._rollup(self._v(frames), ["Viv"])[0], "pass")

    def test_face_hidden_in_one_frame_still_passes(self):
        frames = [_frame_verdict(i, names=("Viv",)) for i in range(4)]
        frames[1]["characters"][0]["traits"]["face"] = "insufficient_evidence"  # turned away
        self.assertEqual(self.qa._rollup(self._v(frames), ["Viv"])[0], "pass")

    def test_face_never_visible_needs_review(self):
        frames = [_frame_verdict(i, names=("Viv",), traits={"face": "insufficient_evidence"})
                  for i in range(4)]
        self.assertEqual(self.qa._rollup(self._v(frames), ["Viv"])[0], "needs_manual_review")


class TestClaudeCodeBackendPath(QAVisionTestBase):
    """QA through the Claude subscription (Claude Code CLI) instead of the API."""

    def setUp(self):
        super().setUp()
        self.qa_vision.CONFIG["llm"] = {"backend": "claude_code"}
        self.addCleanup(self.qa_vision.CONFIG.pop, "llm", None)

    def test_sends_reference_then_frames_as_files(self):
        captured = {}

        def fake(prompt, schema, images, **kw):
            captured.update(prompt=prompt, schema=schema, images=images)
            return _payload([_frame_verdict(i) for i in range(4)])

        frames = self._fake_frames()
        with mock.patch.object(self.qa_vision.llm, "claude_code_json", side_effect=fake):
            verdict = self.qa_vision.vision_qa(self.beat, frames)
        self.assertEqual(len(verdict["frame_verdicts"]), 4)
        self.assertEqual(captured["images"][0].name, "title_characters.png")
        self.assertEqual(captured["images"][1:], frames)
        self.assertIs(captured["schema"], self.qa_vision.VERDICT_SCHEMA)
        self.assertIn("CHARACTER LOCKS", captured["prompt"])
        self.assertIn("CLIP FRAME 3", captured["prompt"])

    def test_per_character_screenshots_are_used_when_present(self):
        folder = self.tmp / "branding" / "characters" / "vroom"
        folder.mkdir(parents=True)
        (folder / "front.png").write_bytes(b"png")
        (folder / "side.jpg").write_bytes(b"jpg")
        captured = {}

        def fake(prompt, schema, images, **kw):
            captured.update(prompt=prompt, images=images)
            return _payload([_frame_verdict(i) for i in range(4)])

        with mock.patch.object(self.qa_vision.llm, "claude_code_json", side_effect=fake):
            self.qa_vision.vision_qa(self.beat, self._fake_frames())
        names = [p.name for p in captured["images"]]
        self.assertEqual(names[:3], ["title_characters.png", "front.png", "side.jpg"])
        self.assertIn("REFERENCE — Vroom (front)", captured["prompt"])

    def test_screenshot_folder_found_under_alias_spelling(self):
        folder = self.tmp / "branding" / "characters" / "herpet"  # alias of Vroom in test bible
        folder.mkdir(parents=True)
        (folder / "front.png").write_bytes(b"png")
        captured = {}

        def fake(prompt, schema, images, **kw):
            captured["images"] = images
            return _payload([_frame_verdict(i) for i in range(4)])

        with mock.patch.object(self.qa_vision.llm, "claude_code_json", side_effect=fake):
            self.qa_vision.vision_qa(self.beat, self._fake_frames())
        self.assertIn("front.png", [p.name for p in captured["images"]])

    def test_checker_down_is_recorded_as_unchecked_not_passed(self):
        err = self.qa_vision.llm.LLMUnavailable("Claude usage limit reached")
        with mock.patch.object(self.qa_vision.llm, "claude_code_json", side_effect=err), \
             mock.patch.object(self.qa_vision, "extract_keyframes", return_value=self._fake_frames()):
            self.assertEqual(self.qa_vision.process(self.beat_id, self.video), "needs_manual_review")
        beat = self._read_beat()
        self.assertTrue(beat["qa_unavailable"])
        self.assertIn("usage limit", beat["qa_error"])

    def test_real_judgement_clears_unavailable_flag(self):
        b = self._read_beat(); b["qa_unavailable"] = True
        self._beat_file().write_text(json.dumps(b))
        payload = _payload([_frame_verdict(i) for i in range(4)])
        with mock.patch.object(self.qa_vision.llm, "claude_code_json", return_value=payload), \
             mock.patch.object(self.qa_vision, "extract_keyframes", return_value=self._fake_frames()):
            self.assertEqual(self.qa_vision.process(self.beat_id, self.video), "qa_passed")
        self.assertNotIn("qa_unavailable", self._read_beat())


class TestActionFidelity(QAVisionTestBase):
    """A clip with perfect characters doing the wrong thing must not pass."""

    def setUp(self):
        super().setUp()
        b = self._read_beat()
        b.update(action="Viv flicks the switch off", end_state="Viv gives a thumbs up")
        self._beat_file().write_text(json.dumps(b))

    def _process(self, payload):
        _install_fake_anthropic(lambda **kw: _fake_response(payload))
        with mock.patch.object(self.qa_vision, "extract_keyframes", return_value=self._fake_frames()):
            return self.qa_vision.process(self.beat_id, self.video)

    def test_wrong_action_fails_and_says_what_happened(self):
        out = self._process(_payload([_frame_verdict(i) for i in range(4)], action_shown="no",
                                     story_issues=["Viv dances instead of flicking the switch"]))
        self.assertEqual(out, "retry")
        self.assertIn("action not shown: Viv dances instead of flicking the switch",
                      self._read_beat()["qa_issues"])

    def test_both_wrong_explains_once(self):
        self._process(_payload([_frame_verdict(i) for i in range(4)], action_shown="no",
                               end_state_shown="no", story_issues=["static pose, no waving"]))
        issues = self._read_beat()["qa_issues"]
        self.assertIn("action not shown: static pose, no waving", issues)
        self.assertIn("ending not as scripted", issues)

    def test_partly_shown_fails(self):
        out = self._process(_payload([_frame_verdict(i) for i in range(4)],
                                     end_state_shown="partly", story_issues=["ends mid-jump"]))
        self.assertEqual(out, "retry")

    def test_unclear_is_never_a_pass_and_never_waits_for_a_human(self):
        # Two looks, still unsure: the shot is regenerated automatically, not parked for a person.
        out = self._process(_payload([_frame_verdict(i) for i in range(4)], action_shown="unclear"))
        self.assertEqual(out, "retry")
        self.assertIn("could not be confirmed after two looks", "; ".join(self._read_beat()["qa_issues"]))

    def test_a_variation_a_four_year_old_can_follow_is_accepted(self):
        # Creative freedom: the clip differs from the script but flows, so it passes with a note.
        out = self._process(_payload([_frame_verdict(i) for i in range(4)], action_shown="partly",
                                     end_state_shown="no", flows_for_age_4_5="yes",
                                     story_issues=["the Blobbies giggle instead of pinching their noses"]))
        self.assertEqual(out, "qa_passed")
        self.assertIn(self._read_beat()["judged_by"], ("claude_code", "anthropic_api"))

    def test_a_clip_that_does_not_flow_still_fails(self):
        out = self._process(_payload([_frame_verdict(i) for i in range(4)], action_shown="yes",
                                     end_state_shown="yes", flows_for_age_4_5="no",
                                     flow_note="a puff appears with no visible cause"))
        self.assertEqual(out, "retry")
        self.assertIn("does not flow for a 4-5-year-old: a puff appears with no visible cause",
                      self._read_beat()["qa_issues"])

    def test_creative_freedom_never_excuses_a_hard_defect(self):
        # Flows for a child, but the dragon's puff comes from the wrong place: still a hard fail.
        out = self._process(_payload([_frame_verdict(i) for i in range(4)], flows_for_age_4_5="yes",
                                     anatomical_origin_ok=False))
        self.assertEqual(out, "retry")

    def test_the_second_look_can_settle_an_unsure_first_look(self):
        answers = iter([_payload([_frame_verdict(i) for i in range(4)], action_shown="unclear"),
                        _payload([_frame_verdict(i) for i in range(4)])])
        _install_fake_anthropic(lambda **kw: _fake_response(next(answers)))
        with mock.patch.object(self.qa_vision, "extract_keyframes", return_value=self._fake_frames()):
            self.assertEqual(self.qa_vision.process(self.beat_id, self.video), "qa_passed")

    def test_scripted_shot_shown_passes_and_prompt_carries_it(self):
        captured = {}

        def create(**kw):
            captured["text"] = kw["messages"][0]["content"][-1]["text"]
            return _fake_response(_payload([_frame_verdict(i) for i in range(4)]))
        _install_fake_anthropic(create)
        with mock.patch.object(self.qa_vision, "extract_keyframes", return_value=self._fake_frames()):
            self.assertEqual(self.qa_vision.process(self.beat_id, self.video), "qa_passed")
        self.assertIn("- action: Viv flicks the switch off", captured["text"])
        self.assertIn("- must end on: Viv gives a thumbs up", captured["text"])

    def test_legacy_beat_without_action_is_not_story_checked(self):
        b = self._read_beat()
        b.pop("action")
        self._beat_file().write_text(json.dumps(b))
        out = self._process(_payload([_frame_verdict(i) for i in range(4)], action_shown="no"))
        self.assertEqual(out, "qa_passed")


class TestProvisionalCanon(QAVisionTestBase):
    """Flamewelp's bible entry is a provisional text checklist with no reference picture ("Muse's saved
    screenshots are the real reference"). Enforcing it as hard canon failed 4 ep007 takes of a dragon that
    looked fine ("orange, not red"; "cream horns, not gold") while the cut reviewer's own checklist said cream."""

    def _verdict(self, traits):
        frames = [_frame_verdict(i, names=("Flamewelp",), traits=traits) for i in range(4)]
        return _payload(frames)

    def test_colour_and_shape_differences_from_a_provisional_canon_do_not_fail(self):
        v = self._verdict({"skin_tone": "mismatch", "accessories": "mismatch", "relative_height": "mismatch"})
        outcome, issues = self.qa_vision._rollup(v, ["Flamewelp"], provisional={"flamewelp"})
        self.assertEqual(outcome, "pass")
        self.assertTrue(any("provisional canon" in i for i in issues))

    def test_the_same_differences_still_fail_for_a_character_with_a_real_reference(self):
        v = self._verdict({"skin_tone": "mismatch"})
        outcome, _ = self.qa_vision._rollup(v, ["Flamewelp"], provisional=set())
        self.assertEqual(outcome, "fail")

    def test_a_provisional_character_is_still_a_duplicate_failure(self):
        frames = [_frame_verdict(i, names=("Flamewelp",), duplicate=(i == 1)) for i in range(4)]
        outcome, _ = self.qa_vision._rollup(_payload(frames), ["Flamewelp"], provisional={"flamewelp"})
        self.assertEqual(outcome, "fail")

    def test_a_provisional_entry_without_a_reference_picture_is_provisional(self):
        entry = next(iter(self.qa_vision.BIBLE["characters"].values()))
        provisional = {**entry, "provisional": "checklist only"}
        self.assertEqual(self.qa_vision.provisional_names([provisional]), {entry["name"].lower()})
        plain = {k: v for k, v in entry.items() if k != "provisional"}
        self.assertEqual(self.qa_vision.provisional_names([plain]), set())

    def test_an_ensemble_marked_qa_soft_never_fails_on_cosmetics_or_identity(self):
        # ep007: four takes failed on "two blue Blobbies and no peach one" and "big white eyes instead of
        # dot eyes" for a crowd of background friends the bible calls a mascot ensemble.
        frames = [_frame_verdict(i, names=("Blobbies",), identity=False,
                                 traits={"eyes": "mismatch", "skin_tone": "mismatch", "hair": "mismatch"})
                  for i in range(4)]
        outcome, issues = self.qa_vision._rollup(_payload(frames), ["Blobbies"], provisional={"blobbies"})
        self.assertEqual(outcome, "pass")
        self.assertTrue(any("not blocking" in i for i in issues))
        outcome, _ = self.qa_vision._rollup(_payload(frames), ["Blobbies"], provisional=set())
        self.assertEqual(outcome, "fail", "held strictly when the flag is removed")

    def test_qa_soft_makes_an_entry_soft_even_with_a_reference_picture(self):
        entry = {**next(iter(self.qa_vision.BIBLE["characters"].values())), "qa_soft": "ensemble"}
        self.assertEqual(self.qa_vision.provisional_names([entry]), {entry["name"].lower()})

    def test_the_real_bibles_blobbies_are_soft_and_viv_and_mom_are_not(self):
        bible = json.loads((BASE / "character_bible.json").read_text(encoding="utf-8-sig"))
        by_name = {v["name"]: v for v in bible["characters"].values()}
        self.assertTrue(by_name["Blobbies"].get("qa_soft"))
        self.assertFalse(by_name["Viv"].get("qa_soft") or by_name["Viv"].get("provisional"))
        self.assertFalse(by_name["Mom"].get("qa_soft") or by_name["Mom"].get("provisional"))

    def test_the_real_bibles_flamewelp_is_provisional(self):
        # The shipped bible marks Flamewelp provisional and branding/characters holds no picture of him.
        bible = json.loads((BASE / "character_bible.json").read_text(encoding="utf-8-sig"))
        flame = next(v for v in bible["characters"].values() if v["name"] == "Flamewelp")
        self.assertTrue(flame.get("provisional"))


class TestCheckerBlindness(QAVisionTestBase):
    """A checker that could not open the images is down, not a verdict (ep007 lost
    5 takes to it). These are the messages from the real Muse run."""

    BLIND = [
        "The supplied local file path could not be opened in this conversation; character presence and duplicates cannot be verified.",
        "The reference and frame image files are available only through local Windows paths that this session cannot access.",
        "Frame unavailable for visual inspection.",
        "Frame 0 could not be visually inspected.",
        "Frame image was not accessible for visual inspection.",
        "Unable to access the local image files using the available tools. The canonical reference image and clip frame 0 could not be visually inspected.",
    ]
    REAL_PROBLEMS = [
        "action not shown: unclear from the frames",
        "Flamewelp could not be seen at 5s; only Viv is in the frame",
        "BROKEN saved correction (named rule): Flamewelp-visibly-present",
        "duplicate/cloned character in frame",
        "ending not as scripted: Viv is standing, not holding the brush",
    ]

    def test_blind_messages_are_recognised(self):
        for msg in self.BLIND:
            with self.subTest(msg[:50]):
                v = _payload([{**_frame_verdict(0, present=False), "issues": [msg]}])
                self.assertTrue(self.qa_vision.checker_was_blind(v), msg)

    def test_real_problems_are_not_mistaken_for_blindness(self):
        for msg in self.REAL_PROBLEMS:
            with self.subTest(msg[:50]):
                v = _payload([{**_frame_verdict(0), "issues": [msg]}], story_issues=[msg])
                self.assertEqual(self.qa_vision.checker_was_blind(v), [], msg)

    def test_a_blind_checker_never_counts_as_a_failed_take(self):
        blind = _payload([{**_frame_verdict(i, present=False), "issues": [self.BLIND[1]]} for i in range(4)])
        _install_fake_anthropic(lambda **kw: _fake_response(blind))
        with mock.patch.object(self.qa_vision, "extract_keyframes", return_value=self._fake_frames()):
            result = self.qa_vision.process(self.beat_id, self.video)
        beat = self._read_beat()
        self.assertEqual(result, "needs_manual_review")
        self.assertTrue(beat["qa_unavailable"], "re-checked later, not regenerated")
        self.assertEqual(beat["attempts"], 0, "no regeneration attempt is spent")



class TestPreschoolAnatomicalAndLogicRollup(QAVisionTestBase):
    """Preschool physical, anatomical, and logic gate rollup tests."""

    def test_anatomical_origin_violation_fails(self):
        payload = _payload([_frame_verdict(i) for i in range(4)], anatomical_origin_ok=False)
        _install_fake_anthropic(lambda **kw: _fake_response(payload))
        with mock.patch.object(self.qa_vision, "extract_keyframes", return_value=self._fake_frames()):
            result = self.qa_vision.process(self.beat_id, self.video)
        self.assertEqual(result, "retry")
        beat = self._read_beat()
        self.assertTrue(any("anatomical origin violation" in i for i in beat["qa_issues"]))

    def test_prop_autonomy_violation_fails(self):
        payload = _payload([_frame_verdict(i) for i in range(4)], prop_autonomy_ok=False)
        _install_fake_anthropic(lambda **kw: _fake_response(payload))
        with mock.patch.object(self.qa_vision, "extract_keyframes", return_value=self._fake_frames()):
            result = self.qa_vision.process(self.beat_id, self.video)
        self.assertEqual(result, "retry")
        beat = self._read_beat()
        self.assertTrue(any("prop autonomy violation" in i for i in beat["qa_issues"]))

    def test_pose_logic_violation_fails(self):
        payload = _payload([_frame_verdict(i) for i in range(4)], pose_logic_ok=False)
        _install_fake_anthropic(lambda **kw: _fake_response(payload))
        with mock.patch.object(self.qa_vision, "extract_keyframes", return_value=self._fake_frames()):
            result = self.qa_vision.process(self.beat_id, self.video)
        self.assertEqual(result, "retry")
        beat = self._read_beat()
        self.assertTrue(any("pose logic violation" in i for i in beat["qa_issues"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)

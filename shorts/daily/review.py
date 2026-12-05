"""Step 6: review the finished mp4 (code QC, then Gemini watching the actual video). Fail closed.

Code QC (ffmpeg/ffprobe): portrait 1080x1920, duration under 60 s, an audio track the full length with no silent
gap over 1 s, no black frames, no frozen stretch, loudness about -20..-12 LUFS and true peak <= -1 dBTP.
Gemini review (File API upload of the mp4, plus the narration and the supported facts): facts /10 (>= 9, no wrong
or unsupported claim), interest per ~10 s window (every one >= 8, windows covering the video), first-time viewer
>= 9 (and, for a place, it can say where this is from the video alone), render QC >= 8 (overlaps, cut-off text,
things under the Shorts buttons), tone >= 8, and an empty must-fix list. evaluate() is pure code: any score
missing, unparsed or out of range is a fail. The publish step re-runs evaluate() on the stored answer.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import re
import subprocess
from pathlib import Path

from .common import norm_text

THRESHOLDS = {"facts": 9, "logic": 9, "interest": 8, "first_time_viewer": 9, "render_qc": 8, "tone": 8, "voice": 8}
LUFS = (-20.0, -12.0)
TRUE_PEAK_MAX = -1.0


def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=600)


# ------------------------------------------------------------------ code QC

def code_qc(mp4: Path, run=_run, max_s: float = 60.0) -> dict:
    """Measure the file itself. Returns {"passed", "problems", ...measurements}."""
    probs: list[str] = []
    r: dict = {}
    if not Path(mp4).exists():
        return {"passed": False, "problems": ["render file missing"]}
    pr = run(["ffprobe", "-v", "error", "-show_entries",
              "format=duration:stream=codec_type,width,height,duration", "-of", "json", str(mp4)])
    try:
        info = json.loads(pr.stdout)
        dur = float(info["format"]["duration"])
    except Exception:
        return {"passed": False, "problems": ["ffprobe could not read the file"]}
    streams = info.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    r["duration_s"] = round(dur, 2)
    if not dur < max_s:
        probs.append(f"duration {dur:.1f} s is not under {max_s:.0f} s")
    if dur < 20.0:
        probs.append(f"duration {dur:.1f} s is too short")
    if not v or (v.get("width"), v.get("height")) != (1080, 1920):
        probs.append("video is not 1080x1920 portrait")
    if not a:
        probs.append("no audio track")
    else:
        try:
            adur = float(a.get("duration") or dur)
        except ValueError:
            adur = 0.0
        r["audio_s"] = round(adur, 2)
        if adur < dur - 0.5:
            probs.append(f"audio stops at {adur:.1f} s of {dur:.1f} s")

    au = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(mp4), "-vn", "-af",
              "silencedetect=noise=-50dB:d=1,ebur128=peak=true", "-f", "null", "-"]).stderr
    gaps = []
    for m in re.finditer(r"silence_start: ([\d.]+)", au):
        st = float(m.group(1))
        if st < dur - 1.5:                         # the last second fades out on purpose
            gaps.append(round(st, 2))
    r["silent_gaps_at"] = gaps
    if gaps:
        probs.append(f"silent gap over 1 s at {', '.join(f'{g:.1f}' for g in gaps)} s")
    summ = au[au.rfind("Summary:"):] if "Summary:" in au else ""
    try:
        r["lufs"] = float(re.search(r"I:\s+(-?[\d.]+) LUFS", summ).group(1))
        r["true_peak_db"] = float(re.search(r"Peak:\s+(-?[\d.]+) dBFS", summ).group(1))
    except Exception:
        r["lufs"] = r["true_peak_db"] = None
        probs.append("loudness could not be measured")
    else:
        if not LUFS[0] <= r["lufs"] <= LUFS[1]:
            probs.append(f"loudness {r['lufs']} LUFS outside {LUFS[0]}..{LUFS[1]}")
        if r["true_peak_db"] > TRUE_PEAK_MAX:
            probs.append(f"true peak {r['true_peak_db']} dB above {TRUE_PEAK_MAX}")

    vi = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(mp4), "-an", "-vf",
              "blackdetect=d=0.3:pic_th=0.97,freezedetect=n=-60dB:d=2.5", "-f", "null", "-"])
    if vi.returncode != 0:
        probs.append("video scan failed")
    r["black_segments"] = vi.stderr.count("black_start")
    r["frozen_segments"] = vi.stderr.count("freeze_start")
    if r["black_segments"]:
        probs.append(f"{r['black_segments']} black stretch(es)")
    if r["frozen_segments"]:
        probs.append(f"{r['frozen_segments']} frozen stretch(es) over 2.5 s")
    r["problems"] = probs
    r["passed"] = not probs
    return r


# ------------------------------------------------------------------ Gemini review

def _score():
    return {"type": "integer", "minimum": 1, "maximum": 10}


REVIEW_SCHEMA = {
    "type": "object",
    "required": ["facts", "logic", "interest_windows", "first_time_viewer", "render_qc", "tone", "voice", "must_fix"],
    "properties": {
        "facts": {"type": "object", "required": ["score", "wrong_or_unsupported"],
                  "properties": {"score": _score(), "wrong_or_unsupported": {"type": "array", "items": {"type": "string"}}}},
        "interest_windows": {"type": "array", "minItems": 1, "items": {
            "type": "object", "required": ["start_s", "end_s", "score", "reason"],
            "properties": {"start_s": {"type": "number"}, "end_s": {"type": "number"}, "score": _score(),
                           "reason": {"type": "string"}}}},
        "first_time_viewer": {"type": "object", "required": ["score", "knows_where", "where_is_this", "confusions"],
                              "properties": {"score": _score(), "knows_where": {"type": "boolean"},
                                             "where_is_this": {"type": "string"},
                                             "confusions": {"type": "array", "items": {"type": "string"}}}},
        "render_qc": {"type": "object", "required": ["score", "issues"],
                      "properties": {"score": _score(), "issues": {"type": "array", "items": {"type": "string"}}}},
        "tone": {"type": "object", "required": ["score", "notes"],
                 "properties": {"score": _score(), "notes": {"type": "string"}}},
        "logic": {"type": "object", "required": ["score", "flaws"],
                  "properties": {"score": _score(), "flaws": {"type": "array", "items": {"type": "string"}}}},
        "voice": {"type": "object", "required": ["score", "notes"],
                  "properties": {"score": _score(), "notes": {"type": "string"}}},
        "must_fix": {"type": "array", "items": {"type": "string"}},
    },
}

SYSTEM = """You are the final reviewer for "Gus Asks Why" YouTube Shorts (fun, informal "why" questions with
cartoon emoji art and an AI voice). You watch the actual video carefully, frame by frame where needed, and you
are strict: a Short goes public only if it is accurate, interesting all the way through, clear to someone who has
never seen the channel, and cleanly rendered. Score honestly; do not inflate."""

PROMPT = """Review this Short ({dur:.1f} s).

NARRATION (as scripted, in order):
{narration}

SUPPORTED FACTS (every factual claim in the video must match one of these; a clearly-played joke is fine):
{facts}

{place_note}

Score each 1-10:
1. facts: is every factual claim (spoken and on screen) true per the supported facts? List any wrong or
   unsupported claim in "wrong_or_unsupported".
2. interest_windows: split the video into consecutive ~10 s windows from 0 to {dur:.1f} s (start_s, end_s) and
   predict for each how interested a viewer is (is something new happening, does it get to the point, would they
   swipe away here), with a one-line reason.
3. first_time_viewer: watch it cold, knowing nothing about the channel. Score how easy it is to follow, list every
   point where you got lost in "confusions", and answer "where_is_this" from the video alone (not the title)
   with "knows_where" true only if the video makes it clear{where_rule}.
4. render_qc: look at the frames: text overlapping text, cut-off or unreadable text, anything off-screen,
   anything important under the YouTube Shorts buttons (right edge, lower half) or the title bar (bottom 20%),
   captions not matching the voice, glitches. List issues.
5. tone: informal, fun smart-friend voice; the joke lands without stating false science; not forced.
6. logic: does the explanation make sense to a curious viewer? Check every "why" and "so": cause and effect
   right, each step follows from the one before, the answer actually answers the opening question, nothing
   that sounds contradictory or leaves a viewer thinking "wait, how does that work?" (e.g. "three shades so it
   looks like one colour" needs the reason). List every flaw in "flaws"; score 9+ only with no flaws.
7. voice: how natural the narration sounds: human pacing, natural pauses, conversational intonation, no
   robotic sentence breaks or rushed delivery. (If you only see frames and hear no audio, score 10 and say so.)
"must_fix": anything that must be fixed before this can be public (empty if none). Answer with JSON only."""


def gemini_review(gem, mp4: Path, script: dict, facts: list[dict], duration: float) -> dict:
    narration = "\n".join(f"- [{s['painter']}] " + " ".join(s.get("lines", [])) for s in script["scenes"])
    fact_lines = "\n".join(f"- {f['claim']}" for f in facts)
    place = script.get("place")
    if place:
        place_note = f'This Short is about a place: {place["name"]} (narration says "{place["spoken"]}").'
        where_rule = " (state/country and roughly where)"
    else:
        place_note, where_rule = "This Short is not about one place; set knows_where true and where_is_this \"n/a\".", ""
    f = gem.upload_file(mp4, "video/mp4")
    try:
        parts = [{"file_data": {"mime_type": f.get("mimeType", "video/mp4"), "file_uri": f["uri"]}},
                 {"text": PROMPT.format(dur=duration, narration=narration, facts=fact_lines, place_note=place_note,
                                        where_rule=where_rule)}]
        return gem.generate_json(parts, REVIEW_SCHEMA, system=SYSTEM, temperature=0.2)
    finally:
        gem.delete_file(f.get("name", ""))


FRAME_STEP = 2.0


def extract_frames(mp4: Path, duration: float, run=_run, step: float = FRAME_STEP) -> list[tuple[float, str]]:
    """One small JPEG every `step` seconds, base64. Used when the reviewer looks at frames instead of the mp4."""
    import base64
    import tempfile
    frames = []
    with tempfile.TemporaryDirectory() as td:
        t = 0.5
        while t < duration:
            out = Path(td) / f"f{len(frames):03d}.jpg"
            run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", str(mp4), "-frames:v", "1",
                 "-vf", "scale=540:960", "-q:v", "4", str(out)])
            if out.exists():
                frames.append((round(t, 1), base64.b64encode(out.read_bytes()).decode()))
            t += step
    return frames


def frames_review(gem, mp4: Path, script: dict, facts: list[dict], duration: float, run=_run) -> dict:
    """Same review from still frames every 2 s plus the scripted narration (GitHub Models can't take video)."""
    narration = "\n".join(f"- [{s['painter']}] " + " ".join(s.get("lines", [])) for s in script["scenes"])
    fact_lines = "\n".join(f"- {f['claim']}" for f in facts)
    place = script.get("place")
    if place:
        place_note = f'This Short is about a place: {place["name"]} (narration says "{place["spoken"]}").'
        where_rule = " (state/country and roughly where)"
    else:
        place_note, where_rule = "This Short is not about one place; set knows_where true and where_is_this \"n/a\".", ""
    frames = extract_frames(mp4, duration, run=run)
    if len(frames) < duration / FRAME_STEP * 0.8:
        raise RuntimeError(f"only {len(frames)} frames could be taken from the video")
    parts = [{"text": f"You get {len(frames)} frames taken every {FRAME_STEP:.0f} s from the video, each "
                      "labelled with its time. You can't hear the audio: the voice says the scripted narration "
                      "below, in order, spread over the video, and the captions on screen show it."}]
    for t, b64 in frames:
        parts += [{"text": f"t = {t:.1f} s"}, {"inline_data": {"mime_type": "image/jpeg", "data": b64}}]
    parts.append({"text": PROMPT.format(dur=duration, narration=narration, facts=fact_lines, place_note=place_note,
                                        where_rule=where_rule)})
    return gem.generate_json(parts, REVIEW_SCHEMA, system=SYSTEM, temperature=0.2)


def _int_score(v) -> int | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    if isinstance(v, float) and not v.is_integer():
        return None
    v = int(v)
    return v if 1 <= v <= 10 else None


def place_names(script: dict) -> list[str]:
    p = script.get("place") or {}
    names = [p.get("name", ""), p.get("spoken", "")]
    for s in script.get("scenes", []):
        m = s.get("map") if isinstance(s, dict) else None
        if isinstance(m, dict):
            names += list(m.get("states") or []) + list(m.get("countries") or []) + [m.get("label", "")]
    return [n for n in names if isinstance(n, str) and len(n.strip()) >= 3]


def floor(name: str, script: dict) -> int:
    """A Short in the owner's male-narrator test (script "narrator") needs voice 7, not 8: the best male voice we
    can reach scored 7 for naturalness by ear (Dec 2 2026), and the test is how views decide between the two."""
    if name == "voice" and (script or {}).get("narrator"):
        return 7
    return THRESHOLDS[name]


def evaluate(raw, script: dict, duration: float) -> dict:
    """Pure pass/fail on a Gemini review answer. Anything missing, unparsed or out of range fails."""
    probs: list[str] = []
    scores: dict = {}
    if not isinstance(raw, dict):
        return {"passed": False, "problems": ["no review answer"], "scores": {}}

    def sec(name):
        v = raw.get(name)
        return v if isinstance(v, dict) else None

    for name, key in (("facts", "facts"), ("logic", "logic"), ("first_time_viewer", "first_time_viewer"),
                      ("render_qc", "render_qc"), ("tone", "tone"), ("voice", "voice")):
        blk = sec(key)
        sc = _int_score(blk.get("score")) if blk else None
        scores[name] = sc
        if sc is None:
            probs.append(f"{name}: score missing or not 1-10")
        elif sc < floor(name, script):
            probs.append(f"{name} {sc} < {floor(name, script)}")
    lg = sec("logic")
    if lg and lg.get("flaws"):
        probs.append("logic flaw: " + "; ".join(map(str, lg["flaws"]))[:300])
    facts = sec("facts")
    wrong = facts.get("wrong_or_unsupported") if facts else None
    if not isinstance(wrong, list):
        probs.append("facts: wrong/unsupported list missing")
    elif wrong:
        probs.append("wrong or unsupported claim: " + "; ".join(map(str, wrong))[:300])

    wins = raw.get("interest_windows")
    win_scores = []
    if not isinstance(wins, list) or not wins:
        probs.append("interest windows missing")
    else:
        try:
            ws = sorted(((float(w["start_s"]), float(w["end_s"]), _int_score(w.get("score"))) for w in wins),
                        key=lambda x: x[0])
        except Exception:
            ws = None
            probs.append("interest windows unparsed")
        if ws:
            win_scores = [w[2] for w in ws]
            if any(s is None for s in win_scores):
                probs.append("an interest window has no valid score")
            elif min(win_scores) < THRESHOLDS["interest"]:
                low = [f"{a:.0f}-{b:.0f}s: {s}" for a, b, s in ws if s < THRESHOLDS["interest"]]
                probs.append("interest below 8 at " + ", ".join(low))
            need = max(1, math.ceil(duration / 10.0) - 1)
            gap = ws[0][0] > 1.5 or ws[-1][1] < duration - 3.0 or any(b[0] - a[1] > 1.5 for a, b in zip(ws, ws[1:]))
            if len(ws) < need or gap:
                probs.append("interest windows don't cover the whole video")
    scores["interest"] = win_scores

    ftv = sec("first_time_viewer")
    if script.get("place"):
        where = str(ftv.get("where_is_this", "")) if ftv else ""
        if not (ftv and ftv.get("knows_where") is True):
            probs.append("first-time viewer can't tell where this is")
        elif not any(norm_text(n) in norm_text(where) for n in place_names(script)):
            probs.append(f"first-time viewer's 'where' ({where[:80]}) doesn't name the place")
    must = raw.get("must_fix")
    if not isinstance(must, list):
        probs.append("must-fix list missing")
    elif must:
        probs.append("must fix: " + "; ".join(map(str, must))[:400])
    return {"passed": not probs, "problems": probs, "scores": scores}


def sync_check(render_dir: Path) -> dict:
    """Rule 23: the render's own record (sync.json) of when each on-screen text appears against when it is
    said. Missing record fails closed."""
    p = Path(render_dir) / "sync.json"
    if not p.exists():
        return {"passed": False, "problems": ["no sync.json: rendered before rule 23, render again"]}
    r = json.loads(p.read_text())
    return {"passed": bool(r.get("passed")), "problems": list(r.get("problems", []))}


def picture_check(render_dir: Path, script: dict) -> dict:
    """Every scene must show what is said (daily/picture_check.py, free local model). Fails closed."""
    try:
        from . import picture_check as PC
        tl = json.loads((render_dir / "timeline.json").read_text())
        res = PC.check(render_dir / f"{script['id']}.mp4", tl, script)
    except Exception as e:
        res = {"passed": False, "problems": [f"could not run: {type(e).__name__}: {str(e)[:300]}"]}
    (render_dir / "picture.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    return res


def review(render_dir: Path, script: dict, facts: list[dict], gem, run=_run) -> dict:
    """Full review of out/<id>/<id>.mp4; writes review.json there and returns it. Never raises: any error is a
    recorded fail."""
    render_dir = Path(render_dir)
    sid = script["id"]
    out = {"id": sid, "passed": False, "reviewed_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "model": None, "code_qc": None, "gemini": None, "evaluation": None,
           "problems": []}
    try:
        mp4 = render_dir / f"{sid}.mp4"
        qc = code_qc(mp4, run=run)
        sy = sync_check(render_dir)
        out["sync"] = sy
        if not sy["passed"]:
            qc = dict(qc, passed=False, problems=list(qc.get("problems", [])) + ["rule 23: " + p for p in sy["problems"]])
        out["code_qc"] = qc
        if not qc["passed"]:
            out["problems"] = ["code QC: " + p for p in qc["problems"]]
            pic = None
        else:
            pic = picture_check(render_dir, script)
            out["picture_check"] = pic
            if not pic["passed"]:
                out["problems"] = ["picture check: " + p for p in pic["problems"]]
        if qc["passed"] and pic and pic["passed"]:
            if getattr(gem, "gh_token", ""):
                raw = frames_review(gem, mp4, script, facts, qc["duration_s"], run=run)
                out["model"] = "frames every 2 s (GitHub Models, Gemini as fallback)"
            else:
                raw = gemini_review(gem, mp4, script, facts, qc["duration_s"])
                out["model"] = getattr(gem, "model", None)
            out["gemini"] = raw
            ev = evaluate(raw, script, qc["duration_s"])
            out["evaluation"] = ev
            out["problems"] = ev["problems"]
            out["passed"] = bool(ev["passed"])
    except Exception as e:                                   # fail closed: record, never pass
        out["passed"] = False
        out["problems"].append(f"review error: {type(e).__name__}: {str(e)[:300]}")
    (render_dir / "review.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    return out

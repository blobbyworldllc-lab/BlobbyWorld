"""
Episode review: does the finished cut make sense, shot after shot?

Clip QA judges one clip at a time against its own prompt, so ep007 passed with
two Vivs (one with a ponytail), a green cloud that read as a body noise,
teeth brushed in bed, a dragon's teeth brushed with Viv's brush and everyone
standing "asleep" with brushes in hand. This looks at the whole sequence:
for every scene it shows Claude frames from the real clip next to what the
screenplay says should happen and what the previous scene ended on, against a
checklist of exactly those mistakes.

Fails closed:
  * assemble_episode refuses to build a master without a passing
    episode_review.json for these exact clips (clips_sha);
  * a scene the reviewer did not answer counts as failed;
  * every problem fails the scene; failed scenes are flagged on their queue
    record with what to fix, so the shot is regenerated, not argued over.

Usage:
  python pipeline/episode_review.py --episode ep007          # review every clip
  python pipeline/episode_review.py --episode ep007 --scenes 4,9
"""

import argparse
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BASE = Path(__file__).parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import llm  # noqa: E402
from paths import EPISODES, QUEUE_APPROVED  # noqa: E402

BATCH = 3            # scenes judged per call (the reviewer sees their neighbours' frames)
FRAMES_PER_CLIP = 3  # start, middle, end
FAILED_STATUS = "episode_review_failed"

CHECKLIST = """Check EVERY scene against this list. Report each problem you can actually SEE in the frames.
1 identity: exactly one Viv (a 6-year-old BOY: short hair, green tee, khaki pants; never a ponytail,
  never a girl, never two Vivs), one Flamewelp (a cute baby dragon with wings and horns; his exact colours
  are not fixed, he only has to look the same in every scene), and only the scene's listed characters.
  Same faces, clothes and colours as the previous scene.
2 weird_effect: no effect that reads as a body noise or something rude (green gas, clouds or puffs coming
  from a character's bottom or lower body), no creepy, scary or distorted shapes.
3 location_logic: the place matches the scene's location. Teeth are brushed at the bathroom sink / mirror,
  never in bed or on the floor. Going to sleep happens lying in bed.
4 prop_logic: each character uses their OWN brush on their OWN teeth. Nobody brushes another character's
  teeth unless the scene says so. Props do not appear, vanish or swap between shots without a shown reason.
5 pose_logic: a character who is "asleep" or "going to sleep" is lying down with nothing in their hands.
  Nobody stands, dances or sits up holding a brush while asleep.
6 continuity: this scene starts where the previous one ended (place, pose, what is held, who is present).
7 action_not_shown: the scene's scripted action is clearly what happens on screen.
8 reaction_logic: when something unpleasant happens to a character (a bad smell, a fright, cold, a mess,
  a loud noise) the characters it happens to visibly react the way the REACTIONS rule below says, big and
  readable. Smiling, cheering or a blank face while it happens is wrong.
9 other_illogical: anything else a parent of a 4-year-old would stop and say "that makes no sense" about
  (cause without effect, an object doing something it cannot, a character acting against the scene).
  Use this only for a problem you can SEE and none of 1-8 fits; say exactly what and where.
Be strict: a parent watching with a toddler will notice each of these. If a frame is unclear, say so under
action_not_shown. Only report what you see; never invent problems. 'fix' is one sentence a video
prompt can follow (e.g. "Viv stands at the bathroom sink brushing his own teeth, no bed in frame")."""

PROBLEM_TYPES = ["identity", "weird_effect", "location_logic", "prop_logic", "pose_logic",
                 "continuity", "action_not_shown", "reaction_logic", "other_illogical"]
REVIEW_SCHEMA = {
    "type": "object",
    "properties": {"scenes": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "scene_id": {"type": "integer"},
            "problems": {"type": "array", "maxItems": 4, "items": {
                "type": "object",
                "properties": {"type": {"type": "string", "enum": PROBLEM_TYPES},
                               "what": {"type": "string"}, "fix": {"type": "string"}},
                "required": ["type", "what", "fix"]}}},
        "required": ["scene_id", "problems"]}}},
    "required": ["scenes"],
}


class EpisodeReviewBlocked(Exception):
    pass


def clips_sha(clips: list[Path]) -> str:
    """Identifies this exact set of clips (name + size), so a regenerated clip means a new review."""
    h = hashlib.sha256()
    for c in clips:
        h.update(f"{Path(c).name}:{Path(c).stat().st_size}\n".encode())
    return h.hexdigest()


def _frames(video: Path) -> list[Path]:
    import qa_vision
    return qa_vision.extract_keyframes(video, FRAMES_PER_CLIP)


def _scene_text(sc: dict, prev_end: str | None) -> str:
    cast = ", ".join(sc.get("characters") or [])
    return (f"SCENE {sc['id']} | place: {sc.get('location')} | characters: {cast}\n"
            f"  action: {sc.get('action')}\n  must end with: {sc.get('end_state')}\n"
            f"  previous scene ended with: {prev_end or '(first scene)'}")


def _review_batch(scenes: list[dict], prev_end: dict, frames: dict[int, list[Path]]) -> list[dict]:
    images, lines = [], []
    for sc in scenes:
        paths = frames[int(sc["id"])]
        lines.append(_scene_text(sc, prev_end.get(int(sc["id"]))))
        images += paths
        lines.append("  frames (start, middle, end): " + ", ".join(str(p) for p in paths))
    import world_model
    prompt = ("You are the continuity supervisor for a toddler cartoon (Blobby World). Look at the frames "
              "of each scene (open the image files) and judge them.\n\n" + CHECKLIST + "\n\n" + world_model.rules_text() + "\n\n"
              + "\n".join(lines) + "\n\nReturn one entry per scene, with an empty problems list when it is clean.")
    return llm.claude_code_json(prompt, REVIEW_SCHEMA, images)["scenes"]


def review(episode: str, approved_dir: Path | None = None, episodes_dir: Path | None = None,
           only: list[int] | None = None, frames_of=_frames, ask=_review_batch) -> dict:
    from clip_gate import require_qa_passed
    approved_dir = Path(approved_dir or QUEUE_APPROVED)
    ep_dir = Path(episodes_dir or EPISODES) / episode
    script = json.loads((ep_dir / "master_script.json").read_text(encoding="utf-8-sig"))
    scenes = script["scenes"]
    ids = [f"{episode}_beat_{int(sc['id']):02d}" for sc in scenes]
    clips = require_qa_passed(ids, approved_dir)
    prev_end = {int(b["id"]): a.get("end_state") for a, b in zip(scenes, scenes[1:])}
    todo = [sc for sc in scenes if not only or int(sc["id"]) in only]
    frames = {int(sc["id"]): frames_of(clips[scenes.index(sc)]) for sc in todo}
    batches = [todo[i:i + BATCH] for i in range(0, len(todo), BATCH)]
    answers = {}
    with ThreadPoolExecutor(max_workers=3) as pool:
        for got in pool.map(lambda b: ask(b, prev_end, frames), batches):
            for entry in got:
                answers[int(entry["scene_id"])] = entry["problems"]
    saved = {}
    old = ep_dir / "episode_review.json"
    if only and old.exists():  # re-reviewing a few scenes keeps the other answers
        saved = {int(k): v for k, v in json.loads(old.read_text()).get("scenes", {}).items()}
    results, answered = {}, []
    for sc in scenes:
        sid = int(sc["id"])
        if sid in answers or sid in saved:
            answered.append(sid)
        if sid in answers:
            problems = answers[sid]
        elif sid in saved:
            problems = saved[sid]
        else:
            problems = [{"type": "action_not_shown", "what": "the reviewer gave no answer for this scene",
                         "fix": "review it again"}]
        results[sid] = problems
    failed = {sid: p for sid, p in results.items() if p}
    judge = llm.last_answer_via() if answers else ((json.loads(old.read_text()).get("judged_by")
                                                    if old.exists() else None))
    report = {"episode": episode, "clips_sha": clips_sha(clips), "verdict": "fail" if failed else "pass",
              "judged_by": judge, "answered_scenes": answered,
              "scenes": {str(k): v for k, v in results.items()}, "failed_scenes": sorted(failed)}
    (ep_dir / "episode_review.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    flag_failed(episode, failed, approved_dir, ep_dir / "episode_review_findings.jsonl")
    return report


FINDINGS = BASE / "commonsense_findings.jsonl"


def flag_failed(episode: str, failed: dict[int, list[dict]], approved_dir: Path | None = None,
                findings: Path | None = None) -> None:
    """Put each failed shot's status and fixes on its queue record: it must be regenerated.
    Every finding is also logged, so recurring mistakes can become common-sense cards."""
    approved_dir = Path(approved_dir or QUEUE_APPROVED)
    with (findings or FINDINGS).open("a", encoding="utf-8") as log:
        for sid, problems in failed.items():
            for p in problems:
                log.write(json.dumps({"episode": episode, "scene": sid, **p}, ensure_ascii=False) + "\n")
    for sid, problems in failed.items():
        f = approved_dir / f"{episode}_beat_{sid:02d}.json"
        if not f.exists():
            continue
        rec = json.loads(f.read_text(encoding="utf-8-sig"))
        rec["status"] = FAILED_STATUS
        rec["episode_review_fixes"] = [p["fix"] for p in problems]
        rec["episode_review_problems"] = [f"{p['type']}: {p['what']}" for p in problems]
        f.write_text(json.dumps(rec, indent=2), encoding="utf-8")


def require_passed(episode: str, clips: list[Path], episodes_dir: Path | None = None) -> None:
    """The guard assemble_episode calls: a passing review of exactly these clips, or stop."""
    f = Path(episodes_dir or EPISODES) / episode / "episode_review.json"
    if not f.exists():
        raise EpisodeReviewBlocked(f"EPISODE REVIEW MISSING: run python pipeline/episode_review.py --episode {episode}")
    r = json.loads(f.read_text(encoding="utf-8-sig"))
    if r.get("clips_sha") != clips_sha(clips):
        raise EpisodeReviewBlocked("EPISODE REVIEW IS OUT OF DATE: the clips changed since it ran; review again.")
    # A "pass" is only proof if a vision-capable model really answered for every scene: ep007's master
    # was assembled on a review file that said "pass" with zero scenes reviewed, and shipped gas-looking
    # effects and brushing in bed.
    from clip_gate import VISION_JUDGES
    script_file = Path(episodes_dir or EPISODES) / episode / "master_script.json"
    scene_ids = sorted(int(sc["id"]) for sc in json.loads(script_file.read_text(encoding="utf-8-sig"))["scenes"])
    if r.get("judged_by") not in VISION_JUDGES or sorted(r.get("answered_scenes") or []) != scene_ids:
        raise EpisodeReviewBlocked(
            f"EPISODE REVIEW IS NOT PROOF (judged_by={r.get('judged_by')!r}, "
            f"{len(r.get('answered_scenes') or [])} of {len(scene_ids)} scenes answered): "
            f"run python pipeline/episode_review.py --episode {episode}")
    if r.get("verdict") != "pass":
        detail = "; ".join(f"scene {s}: " + " / ".join(p["what"] for p in r["scenes"][str(s)][:2])
                           for s in r.get("failed_scenes", []))
        raise EpisodeReviewBlocked(f"EPISODE REVIEW FAILED ({detail}). Regenerate those shots with the fixes "
                                   f"on their queue records, then review again.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", required=True)
    ap.add_argument("--scenes", help="comma list; review only these scenes (others keep their answers)")
    args = ap.parse_args()
    only = [int(x) for x in args.scenes.split(",")] if args.scenes else None
    r = review(args.episode, only=only)
    print(f"Episode review: {r['verdict'].upper()}")
    for sid in r["failed_scenes"]:
        for p in r["scenes"][str(sid)]:
            print(f"  scene {sid} [{p['type']}] {p['what']}\n      fix: {p['fix']}")
    sys.exit(0 if r["verdict"] == "pass" else 1)


if __name__ == "__main__":
    main()

"""
Blobby World Automated Content Pipeline - Orchestrator

Router-Worker flow:
  1. creative_director.py  (subscription AI)  master script (+ story_lint, story_review)
  2. timeline_parser.py    (local)            timestamped beats + clip prompts
  3. token_qa_gate.py      (local)            budget + complexity + originality gate
  4. muse_bridge.py        (Muse file queue)  one job per shot, chained by snapshot_id,
                                              takes land in pipeline/downloads/
  5. qa_vision.py          (subscription AI)  per-character identity + continuity QA
  6. assemble_episode.py   (local)            master: intro, shots, song, captions + cut review
  7. package_episode.py    (subscription AI)  title, chapters, thumbnail, 3 Shorts + checks
  8. publish_episode.py    (Telegram+YouTube) your approval tap -> upload, playlist, Shorts

Usage:
  python pipeline/run_pipeline.py --episode ep001 --idea "Blobby counts clouds"
  python pipeline/run_pipeline.py --episode ep001 --compile   (after clips pass QA)
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))
import headless_env  # noqa: F401
CONFIG = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))
APPROVED = BASE / "queue" / "approved"


def stage_plan(episode: str, idea: str):
    """Stage 1: the story outline, written and rated before any screenplay."""
    import outline
    try:  # resume: an outline already approved (and unchanged) is not re-planned
        o = outline.require_passed(BASE / "episodes" / episode)
        print(f"Story outline already APPROVED: {o['title']} ({len(o['beats'])} beats)")
        return
    except outline.OutlineNotPassed:
        pass
    try:
        o = outline.plan(episode, idea)
    except (outline.OutlineNotPassed, RuntimeError) as e:
        raise SystemExit(f"Story outline not approved: {e}")
    print(f"Story outline APPROVED: {o['title']} ({len(o['beats'])} beats)")


def stage_generate(episode: str, idea: str):
    """Stage 2: the screenplay, written only from the approved outline."""
    import outline
    from creative_director import generate_master_script, save_master_script
    try:
        approved = outline.require_passed(BASE / "episodes" / episode)
    except outline.OutlineNotPassed as e:
        raise SystemExit(str(e))
    script = generate_master_script(episode, idea, outline=approved)
    print(f"Saved: {save_master_script(script)}")


def stage_parse_and_gate(episode: str):
    """Muse prompts from the approved screenplay, then prompt QA (every prompt
    checked and rated for render risk) before anything is queued for Muse."""
    import prompt_qa
    from timeline_parser import parse_episode
    from token_qa_gate import run_gate
    parse_episode(episode)
    try:
        prompt_qa.run(episode)
    except prompt_qa.PromptQAFailed as e:
        raise SystemExit(f"Prompt QA FAILED; nothing sent to Muse: {e}")
    print("Prompt QA PASSED: every Muse prompt rated safe to generate")
    run_gate(episode)


def stage_story_review(episode: str):
    """Story flow gate: reject an illogical or hard-to-follow script before
    any prompt is built or any Muse token is spent."""
    import prompt_qa
    from story_lint import lint_episode

    def gate(ep):  # flow rules + what Muse can render, on the draft itself
        result = lint_episode(ep)
        draft = json.loads((BASE / "episodes" / ep / "master_script.json").read_text(encoding="utf-8-sig"))
        import world_model  # everyday logic: where, pose, props, ownership, magic (commonsense.json)
        try:
            logic = world_model.errors_for(ep)
        except Exception as e:  # fail closed: a gate that cannot run is not a pass
            raise SystemExit(f"Everyday-logic check could not run ({e}); re-run when it can.")
        return {**result, "errors": result["errors"] + prompt_qa.script_render_errors(draft) + logic}
    result = gate(episode)
    fixes = 0
    while result["errors"] and fixes < 2:
        # Send flow errors straight back to the writer instead of stopping.
        import writers_room
        from creative_director import revise_master_script
        fixes += 1
        print(f"  story gate: {len(result['errors'])} flow error(s); rewrite {fixes}...")
        ep_file = BASE / "episodes" / episode / "master_script.json"
        draft = json.loads(ep_file.read_text(encoding="utf-8-sig"))
        from story_lint import autofix
        draft, changed = autofix(draft)  # mechanical slips fixed in code, no AI round-trip
        if changed:
            print(f"  fixed in code: {'; '.join(changed)}")
            ep_file.write_text(json.dumps(draft, indent=2, ensure_ascii=False), encoding="utf-8")
            result = gate(episode)
            if not result["errors"]:
                break
        notes = ("Fix these flow errors from the story gate, changing nothing else:\n- "
                 + "\n- ".join(result["errors"]))
        try:
            fixed = writers_room.reviser(revise_master_script)(episode, draft, notes)
        except RuntimeError as e:
            raise SystemExit(f"Story gate fix could not run ({e}); re-run when usage resets.")
        # Fix only what the errors point at: an unconfined rewrite re-wrote scenes nobody flagged
        # (ep007, 2026-10-26: scenes 6-7 drifted while fixing a scene-1 note).
        fixed, strayed = writers_room.confine_to_scenes(
            draft, fixed, writers_room.scenes_to_fix(result["errors"], draft), keep_top_level=True)
        if strayed:
            print(f"  the writer also changed scene(s) {strayed} unasked; those were put back")
        ep_file.write_text(json.dumps(fixed, indent=2, ensure_ascii=False), encoding="utf-8")
        result = gate(episode)
    for w in result["warnings"]:
        print(f"WARNING {w}")
    if result["errors"]:
        raise SystemExit(
            f"Story gate FAILED ({len(result['errors'])} errors). Rewrite the script "
            f"(episodes/{episode}/story_review.json lists every problem):\n  - "
            + "\n  - ".join(result["errors"]))
    print("Story gate PASSED")

    # AI story editor: hook, clarity, logic, comedy, characters, stakes,
    # payoff, freshness. Rewrites the script with its notes until it passes.
    import story_review
    from creative_director import revise_master_script
    ep_dir = BASE / "episodes" / episode
    script = json.loads((ep_dir / "master_script.json").read_text(encoding="utf-8-sig"))

    # Writers' room: ChatGPT (your chatgpt-integration bridge) writes the
    # punched-up script and every later rewrite; Claude judges. Falls back to
    # Claude, not blocking, when the bridge isn't running.
    import writers_room
    room_file = ep_dir / "writers_room.json"
    if not room_already_ran(room_file):  # a re-run after the room ran doesn't repeat it
        script, room = writers_room.punch_up(episode, script, revise_master_script)
        room_file.write_text(json.dumps(room, indent=2, ensure_ascii=False), encoding="utf-8")
        (ep_dir / "master_script.json").write_text(
            json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    import outline
    from story_lint import lint as flow_lint
    try:
        approved = outline.require_passed(ep_dir)
    except outline.OutlineNotPassed as e:
        raise SystemExit(str(e))

    def flow(candidate):  # flow rules + the approved story + what Muse can render
        result = flow_lint(candidate, CONFIG.get("muse"))
        return {**result, "errors": result["errors"] + outline.follows(candidate, approved)
                + prompt_qa.script_render_errors(candidate)}
    try:
        from story_lint import autofix
        first = story_review.saved_review(ep_dir, script)  # re-run: start from its notes
        if first:
            print(f"  story review: resuming from the saved review ({first['verdict']})")
        from creative_director import PATCH_SCHEMA, apply_patch
        # One call per round: the editor scores and writes the fix. When the
        # ChatGPT bridge is up, ChatGPT writes the final version instead.
        own_fix = {} if writers_room.bridge_up() else {"fix_schema": PATCH_SCHEMA, "apply_fix": apply_patch}
        script, review, history = story_review.review_and_revise(
            episode, script, revise=writers_room.reviser(revise_master_script), check=flow,
            autofix=lambda s: prompt_qa.fix_camera(autofix(outline.restore_cast(s, approved))[0]), first=first, **own_fix)
    except story_review.ReviewUnavailable as e:
        raise SystemExit(f"AI story review could not run ({e}); re-run when your plan's "
                         "usage resets. The script is not passed until it's reviewed.")
    (ep_dir / "master_script.json").write_text(
        json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    story_review.save_review(ep_dir, script, review, history)
    scores = ", ".join(f"{k} {v}" for k, v in review["scores"].items())
    if review["verdict"] != "pass":
        raise SystemExit(f"AI story review FAILED after revisions ({scores}). Notes in "
                         f"episodes/{episode}/story_ai_review.json; try a stronger idea.")
    print(f"AI story review PASSED ({scores})")
    import queue_sync  # clips approved for the old scene text must not stand in for rewritten scenes
    stale = queue_sync.invalidate_changed(episode)
    if stale:
        print(f"  {len(stale)} earlier approved shot(s) no longer match the screenplay and need new clips: "
              + ", ".join(s.rsplit('_', 1)[-1] for s in stale))
    import song
    try:  # the song is made in the Gemini app from this brief
        print(f"Song request for Gemini: {song.brief(episode)}")
    except song.SongProblem as e:
        print(f"WARNING no song request: {e}")


def stage_compile(episode: str):
    """Build the episode master: intro + every QA-passed shot in story order,
    song, captions, fade, loudness, then the cut review (assemble_episode.py).
    Fails closed: any shot not qa_passed, or a failing cut review, stops it."""
    import assemble_episode
    try:
        return assemble_episode.assemble(episode, APPROVED, BASE / "episodes")
    except assemble_episode.CutReviewFailed as e:
        raise SystemExit(str(e))


def stage_package(episode: str):
    """Title, description with chapters, tags, thumbnail and 3 Shorts
    (package_episode.py); fails if the package breaks YouTube's limits."""
    import package_episode
    try:
        pkg = package_episode.package(episode, BASE / "episodes")
    except package_episode.PackagingFailed as e:
        raise SystemExit(str(e))
    print(f"Package: {pkg['title']} | {len(pkg['shorts'])} Shorts | "
          f"episodes/{episode}/package/")
    return pkg


def stage_review_and_publish(episode: str, state) -> None:
    """Telegram preview -> your tap -> YouTube. Nothing uploads unapproved."""
    import publish_episode as pub
    try:
        approval = (pub._read(pub._paths(episode)["approval"]) or {}).get("status")
        if approval not in ("approved", "pending"):
            pub.request_approval(episode)
            print("Preview sent to Telegram; waiting for Publish / Discard...")
        with state.stage("review"):
            decision = pub.wait_for_decision(episode)
        if decision != "approved":
            print(f"{episode} was discarded; nothing uploaded.")
            return
        with state.stage("publish"):
            done = pub.publish(episode)
        print(f"Published: https://youtu.be/{done['video_id']}")
    except pub.PublishBlocked as e:
        raise SystemExit(f"STOPPED: {e}")


def room_already_ran(room_file: Path) -> bool:
    """The writers' room punches up a screenplay ONCE. A round whose result was
    not adopted (applied None) still counts: re-running it on every later pass
    re-rewrote the whole script when the owner only wanted one scene changed
    (ep007, 2026-10-26: laughs 10 -> 4). The story editor still judges every
    script, so skipping the repeat weakens no gate."""
    if not room_file.exists():
        return False
    try:
        return bool(json.loads(room_file.read_text(encoding="utf-8")))
    except json.JSONDecodeError:
        return False


def apply_owner_note(episode: str, note: str, scenes: set[int]) -> None:
    """Owner feedback goes in as ONE targeted revision through the sanctioned
    writer (ChatGPT, Claude fallback), is logged, and the story editor then
    re-judges the whole script. No hand edit of master_script.json. Only the
    named scenes may change: anything the writer touches elsewhere is put back."""
    import datetime
    import time
    import writers_room
    from creative_director import revise_master_script, save_master_script
    ep_dir = BASE / "episodes" / episode
    script = json.loads((ep_dir / "master_script.json").read_text(encoding="utf-8-sig"))
    listed = ", ".join(str(i) for i in sorted(scenes))
    notes = ("OWNER NOTE (the channel owner's own words; fix exactly this, keep the scene count, ids and "
             f"order, change ONLY scene(s) {listed} and leave every other scene word for word): {note}")

    def fresh_session(prompt, session):  # a reused chat remembers old drafts and leaks them back in
        return writers_room.ask_chatgpt(prompt, f"{session}-note{int(time.time())}")
    revised = writers_room.reviser(revise_master_script, ask=fresh_session)(episode, script, notes)
    revised, strayed = writers_room.confine_to_scenes(script, revised, scenes)
    if strayed:
        print(f"  the writer also changed scene(s) {strayed} unasked; those were put back as they were")
    save_master_script(revised)
    with (ep_dir / "owner_notes.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
                            "scenes": sorted(scenes), "note": note}, ensure_ascii=False) + "\n")
    print(f"Owner note applied to {episode}; the story editor re-judges the script next.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", required=True)
    ap.add_argument("--idea", help='one-line idea, or "auto" for the next idea from analytics')
    ap.add_argument("--compile", action="store_true",
                    help="build the master, thumbnail and Shorts from QA-passed shots")
    ap.add_argument("--publish", action="store_true",
                    help="send the Telegram preview, wait for approval, upload")
    ap.add_argument("--force-idea", action="store_true",
                    help="skip the idea gate for a typed --idea (owner's decision only)")
    ap.add_argument("--skip-generate", action="store_true",
                    help="master_script.json already exists")
    ap.add_argument("--status", action="store_true",
                    help="print the episode's stage status and exit")
    ap.add_argument("--owner-note",
                    help="one targeted revision from the owner's feedback (implies --skip-generate); "
                         "the story editor re-judges the whole script afterwards")
    ap.add_argument("--owner-scenes",
                    help="scene ids the owner note may change, e.g. 1 or 3,4 (required with --owner-note)")
    args = ap.parse_args()
    owner_scenes: set[int] = set()
    if args.owner_note:
        try:
            owner_scenes = {int(x) for x in (args.owner_scenes or "").split(",") if x.strip()}
        except ValueError:
            owner_scenes = set()
        if not owner_scenes:
            ap.error("--owner-note needs --owner-scenes (e.g. --owner-scenes 1) so the change stays targeted")
        args.skip_generate = True

    sys.path.insert(0, str(BASE))
    import encoding
    from episode_state import EpisodeState
    encoding.lower_priority()  # keep the laptop usable while it renders
    state = EpisodeState(args.episode)

    if args.status:
        print(state.summary())
        return

    import episode_paths
    if args.compile:
        with state.stage("assemble"):
            master = stage_compile(args.episode)
        with state.stage("package"):
            stage_package(args.episode)
        pkg_dir = BASE / "episodes" / args.episode / "package"
        copied = episode_paths.deliver(args.episode, [master, *sorted(pkg_dir.glob("*"))])
        print(f"Delivered {len(copied)} file(s) to {episode_paths.output_dir(args.episode)}")
        print(f"Next: python pipeline/run_pipeline.py --episode {args.episode} --publish")
        return

    if args.publish:
        stage_review_and_publish(args.episode, state)
        return

    print(f"Episode folder: {episode_paths.output_dir(args.episode)}")
    if args.owner_note:
        apply_owner_note(args.episode, args.owner_note, owner_scenes)
    if not args.skip_generate:
        if not args.idea:
            ap.error("--idea is required unless --skip-generate")
        if args.idea == "auto":
            # Evidence-gated pick: hard rules + scores >= 7 on search demand,
            # one problem, playable song, hook and fit with real results.
            import idea_finder
            try:
                pick = idea_finder.find()
            except RuntimeError as e:
                raise SystemExit(str(e))
            idea_finder.record_pick(args.episode, pick)
            args.idea = f"{pick['title']}: {pick['idea']} Song move: {pick['playable_move']}. " \
                        f"First 3 seconds: {pick['first_3_seconds']}"
            print(f"Idea finder pick: {pick['title']} {pick['scores']}")
        elif args.force_idea:
            print("WARNING: --force-idea skips the idea gate (owner's call only)")
            (BASE / "episodes" / args.episode).mkdir(parents=True, exist_ok=True)
            (BASE / "episodes" / args.episode / "idea.json").write_text(
                json.dumps({"idea": args.idea, "forced": True}, indent=2), encoding="utf-8")
        else:
            import idea_finder
            try:
                checked = idea_finder.check_idea(args.idea)
            except RuntimeError as e:
                raise SystemExit(str(e))
            idea_finder.record_pick(args.episode, checked)
            print(f"Idea passed the idea gate: {checked['title']} {checked['scores']}")
        with state.stage("outline", note=args.idea):
            stage_plan(args.episode, args.idea)
        with state.stage("script", note=args.idea):
            stage_generate(args.episode, args.idea)

    with state.stage("script_review"):
        stage_story_review(args.episode)
    with state.stage("parse_gate"):
        stage_parse_and_gate(args.episode)
    print(f"\nNext: python pipeline/muse_bridge.py run --episode {args.episode}  "
          "(generates every shot through the Muse bridge with QA), then --compile.")
    print(state.summary())


if __name__ == "__main__":
    main()

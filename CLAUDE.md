# Rules for every AI agent working on Blobby World (same as AGENTS.md)

Claude Code, Antigravity/Gemini, Codex and any other agent: these hold in
every session. The pipeline enforces most of them in code (fail closed);
don't work around a gate, fix what it reports.

## Fix it in code first (owner's rule for every project)
- Every fix goes into code first: a check, test, gate or default that makes
  the mistake impossible, or catches it automatically. Context files
  (CLAUDE.md, AGENTS.md, GEMINI.md, notes, memory) are an add-on that can be
  lost between sessions; never rely on them alone for anything that matters.
- If a rule can be checked, write the check and a test for it. Only what code
  can't check goes in a context file, and that file names the code that
  enforces the rest.

## Facts, not guesses
- Never state a metric (views, retention, CTR, APV, drop-off %) that isn't in
  `pipeline/analytics/` data, `pipeline/episode_registry.json` or
  `pipeline/channel_learnings.json`. If there is no data, say so.
- The six published episodes and their real view counts are in
  `pipeline/episode_registry.json`. Don't invent episodes or titles.
- Lessons in `channel_learnings.json` must quote the number they rest on;
  `pipeline/tests/test_idea_finder.py` fails CI otherwise.

## Ideas
- Get the next idea with `python pipeline/run_pipeline.py --episode epNNN --idea auto`
  (idea_finder.py: code gate + evidence scores, every score >= 7).
- A typed `--idea "..."` goes through the same gate. `--force-idea` skips it:
  only when the channel owner explicitly says so, never on your own.
- Gate rules: lead is a bible character; no new characters, villains or brand
  names; a topic parents search for (behaviour, routine, feelings, first
  experience, seasonal); title names the lead; no theme from the last 3 episodes.
- The gate's title is the internal working title. The public upload title is
  built by packaging and must OPEN with the parent search phrase (benchmarks in
  `pipeline/benchmarks/`: no top result is character-first), never a character
  name — enforced by `package_episode.title_opener_problem`. Own view counts
  are not benchmarks (the 465-view video was friends-and-family shares; flagged
  via `views_note` in `episode_registry.json`).

## Order of work (enforced by locks in code)
1. Story outline (`pipeline/outline.py`): 10-13 one-line beats, code rules +
   story editor >= 7. No screenplay before it passes (`outline_review.json`).
2. Screenplay written from that outline only, one scene per beat
   (`outline.follows`), then flow rules + writers' room + story editor >= 7
   (`story_ai_review.json`).
3. Muse prompts, then prompt QA (`pipeline/prompt_qa.py`): render-risk code
   checks + shot-supervisor scores >= 8, weak prompts rewritten visually
   (`prompt_qa.json`). Muse never runs on prompts that didn't pass.
- What Muse renders well/badly lives in `pipeline/muse_capabilities.json`
  (Muse reports it; its rejections are counted). Plans and prompts must use
  it; never hand-edit it to remove a hard item.

## Scripts
- Never hand-edit `master_script.json` to get past a gate. Rewrites go through
  `run_pipeline.py --skip-generate` (ChatGPT writes, Claude's story editor judges).
  Owner feedback on a scene: `run_pipeline.py --episode epNNN --owner-note "..." --owner-scenes N` (one logged,
  targeted revision, then the editor re-judges; the writers' room punches up a script once).
- Hard limits (pipeline/story_lint.py): scene 1 opens mid-action (no waking up,
  greeting or asking the viewer), max 12 words of dialogue in scene 1 and 22
  elsewhere, spelling letter by letter only in the song, no villains/schemes,
  max 3 characters, one action per shot, continuous story.
- Muse prompts are only built, and Muse only runs, for a script the story
  editor passed in that exact form (`story_ai_review.json` script_sha). Editing
  the script afterwards means reviewing it again.

## Shots: creative freedom, no human approving takes
- Owner's rule (2026-10-26): silly and different-from-the-script is welcome, but it must flow for a
  4-5-year-old. `qa_vision._rollup` fails only HARD defects (wrong/duplicate character, rude effect,
  scary shape, upright sleeping, broken clip) and a clip that does not flow; a variation a child can
  follow passes with a note. An unsure checker looks again with more frames, then regenerates; nothing
  waits for a person to approve a take. Do not spend days polishing one scene: ship, then read the data.

## Files
- Finished files for each episode (master, thumbnail, Shorts, package.json)
  go to `output/Episode <N>/` (laptop: `C:\Users\movov\Videos\BlobbyWorld\output\Episode 7`),
  created by `pipeline/episode_paths.py`; working files stay in `pipeline/episodes/epNNN/`.

## Everyday logic (one engine for every episode)
- Don't write logic rules for one episode. `pipeline/world_model.py` reads the
  screenplay into a state table (place, pose, held items, activity, whose
  things, magic) and checks it against `pipeline/commonsense.json`. New kind of
  activity = a new card in that file (`ensure_routines` drafts it), not new code.
  Magic and fantasy are allowed when they have a visible cause and a safe source.
  The whole-cut reviewer (`episode_review.py`) uses the same knowledge on the real frames.

## Speed (enforced by `pipeline/speed_budget.py`)
- Every model call is classified and counted; a loop that calls the model too
  often, or a run over its time cap, stops with a message naming the cause.
  Caps are in `config.json` "speed". Fix the loop (cache, batch, cap); don't raise the cap.
  `python pipeline/speed_budget.py --since <time>` shows where model time went.

## Characters
- The canon is `pipeline/character_bible.json` (via pipeline/canon.py). Viv is a
  6-year-old boy (never "Vivaan"); spelling is "Flamewelp".

## Code
- Tests run in GitHub Actions on every push and pull request (and in cloud sessions with
  `python -m pytest -q pipeline/tests`). Do NOT run the suite on the Windows laptop: `conftest.py`
  refuses (it opened hundreds of console windows). Never skip, delete or weaken a test or a gate
  to get green.

<!-- universal-rules v2 -->
## Universal rules (every channel, every Short and long video; from the channel factory)
Read `rules/UNIVERSAL_RULES.md` before planning, scripting, storyboarding, rendering or reviewing any video. The
gate code in `rules/` (gates.py, flow.py, steady.py, frames.py, calibrate.py, scorer_check.py) is shared by every
channel: change it in the channel factory and re-run `install_rules.py`, so all channels stay in step. A fix found
on one channel goes to all of them. Nothing posts unless the script gate, the frame pass (section 7) and the video
gate all pass (`rules/gate_scores.json`) or the owner says so.

"""
Idea finder: picks the next episode idea from evidence, not guesses.

  1. Candidates: the queued ideas in channel_learnings.json plus fresh ones
     the AI proposes from the channel's real results (episode_registry.json,
     channel_learnings.json) and the cast.
  2. Hard gate (code, no AI): one named bible character as the lead, no new
     characters or villains, a parent-searched category, a title that names
     the lead, no brand names, and no theme from the last 3 episodes.
  3. Scoring (AI, one call): search demand, one simple problem, a move kids
     can do along with, a mid-action first 3 seconds, fit with what the real
     data shows. Every score must come with the evidence it rests on.
  4. The best idea passing the gate with every score >= 7 is used; all
     candidates and verdicts go to pipeline/idea_log.json.

  python pipeline/idea_finder.py            (prints the pick)
  run_pipeline.py --idea auto               (uses it)
"""

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import canon  # noqa: E402
import llm  # noqa: E402

CONFIG = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))
REGISTRY = BASE / "episode_registry.json"
LEARNINGS = BASE / "channel_learnings.json"
LOG = BASE / "idea_log.json"

CATEGORIES = ["behaviour lesson", "daily routine", "feelings", "first experience", "seasonal"]
CRITERIA = {
    "search_demand": "Parents already type this topic into YouTube (brush teeth, bedtime, sharing...).",
    "one_problem": "One character, one problem, one fix; no subplots; a 3-year-old can retell it.",
    "playable": "The song has a move kids can do along with in front of the TV.",
    "hook": "The first 3 seconds can show the problem already happening, mid-action.",
    "evidence_fit": "Matches what the channel's real numbers show works.",
}
MIN_SCORE = 7
RECENT = 3
BRANDS = re.compile(r"\b(roomba|lego|disney|pixar|paw patrol|cocomelon|peppa|bluey|pokemon|"
                    r"minecraft|barbie|marvel|hot wheels|baby shark)\b", re.I)
VILLAIN = re.compile(r"\b(villain|bad guy|evil|scheme|steal|stole|monster attack)\b", re.I)

CANDIDATE_SCHEMA = {
    "type": "object",
    "properties": {"candidates": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "idea": {"type": "string"},
            "lead": {"type": "string"},
            "category": {"type": "string", "enum": CATEGORIES + ["other"]},
            "themes": {"type": "array", "items": {"type": "string"}},
            "new_characters": {"type": "array", "items": {"type": "string"}},
            "playable_move": {"type": "string"},
            "first_3_seconds": {"type": "string"},
            "queued_index": {"type": "integer", "description": "index in QUEUED IDEAS, or -1 if new"},
        },
        "required": ["title", "idea", "lead", "category", "themes", "new_characters",
                     "playable_move", "first_3_seconds", "queued_index"],
        "additionalProperties": False}}},
    "required": ["candidates"], "additionalProperties": False,
}
SCORE_SCHEMA = {
    "type": "object",
    "properties": {"scores": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "index": {"type": "integer"},
            **{k: {"type": "integer", "minimum": 1, "maximum": 10} for k in CRITERIA},
            "evidence": {"type": "string"},
        },
        "required": ["index", *CRITERIA, "evidence"], "additionalProperties": False}}},
    "required": ["scores"], "additionalProperties": False,
}


def _read(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else default


def _cast() -> str:
    return ", ".join(e["name"] for e in canon.BIBLE["characters"].values())


def _ask(prompt: str, schema: dict, ask, model: str | None = None) -> dict:
    s = CONFIG.get("llm") or {}
    return ask(prompt, schema, model=model or s.get("model"), timeout=int(s.get("timeout_seconds", 900)))


def _evidence() -> str:
    reg = _read(REGISTRY, {"episodes": []})
    learn = _read(LEARNINGS, {})
    rows = [f"- {e['title']} ({e.get('kind')}, themes {', '.join(e.get('themes', []))}): "
            f"{e.get('views', '?')} views"
            + (f" ({e['views_note']})" if e.get("views_note") else "")
            for e in reg["episodes"]]
    lessons = [f"- {x}" for k in ("what_holds_viewers", "what_loses_viewers", "title_thumbnail_lessons")
               for x in learn.get(k, [])]
    return ("PUBLISHED EPISODES (real numbers):\n" + "\n".join(rows)
            + ("\n\nLESSONS FROM THE DATA:\n" + "\n".join(lessons) if lessons else ""))


def propose(n: int = 6, ask=llm.claude_code_json) -> list[dict]:
    queued = [{"title": "", "idea": i["idea"], "queued": True}
              for i in _read(LEARNINGS, {}).get("next_episode_ideas", [])]
    prompt = (
        "Propose next-episode ideas for Blobby World, a YouTube channel for kids aged 2-6. "
        f"Return {n} new candidates, and also restate each QUEUED idea below in the same "
        "fields (so every idea is judged the same way).\n"
        f"Cast (use only these; new_characters must be empty): {_cast()}.\n"
        "The title field is the internal working title and must name the lead; the public "
        "upload title is built later by packaging and must open with the parent search "
        "phrase, so don't optimise the working title for search.\n"
        "Base every idea on the real numbers below, not on general claims about the "
        "industry. Do not invent statistics.\n\n"
        f"{_evidence()}\n\nQUEUED IDEAS:\n"
        + "\n".join(f"{i}. {q['idea']}" for i, q in enumerate(queued)))
    try:
        cands = _ask(prompt, CANDIDATE_SCHEMA, ask)["candidates"]
    except llm.LLMUnavailable as e:
        raise RuntimeError(f"Idea finder could not run: {e}")
    for c in cands:
        q = c.get("queued_index", -1)
        if 0 <= q < len(queued):
            c["queued_idea"] = queued[q]["idea"]
    return cands


def gate(c: dict, recent_themes: set[str]) -> list[str]:
    """Hard rules, no AI. Returns the reasons it fails (empty = passes)."""
    problems = []
    try:
        lead = canon.canonical_name(c["lead"])
    except KeyError:
        return [f"lead {c['lead']!r} is not a bible character"]
    if c.get("new_characters"):
        problems.append(f"adds characters: {', '.join(c['new_characters'])}")
    if c.get("category") not in CATEGORIES:
        problems.append(f"category {c.get('category')!r} is not one parents search for")
    if lead.lower().split("-")[0] not in c["title"].lower():
        problems.append(f"title doesn't name the lead {lead}")
    if len(c["title"]) > 70:
        problems.append(f"title is {len(c['title'])} characters (max 70)")
    text = " ".join([c["title"], c["idea"]])
    if BRANDS.search(text):
        problems.append(f"brand name {BRANDS.search(text).group(0)!r}")
    if VILLAIN.search(text):
        problems.append(f"villain/scheme {VILLAIN.search(text).group(0)!r}")
    repeat = {t.lower() for t in c.get("themes", [])} & recent_themes
    if repeat:
        problems.append(f"repeats recent themes: {', '.join(sorted(repeat))}")
    return problems


def find(ask=llm.claude_code_json, n: int = 6, log: Path | None = None) -> dict:
    """The best idea that passes the gate and scores >= MIN_SCORE on all criteria."""
    reg = _read(REGISTRY, {"episodes": []})
    recent = {t.lower() for e in reg["episodes"][-RECENT:] for t in e.get("themes", [])}
    cands = propose(n, ask)
    _judge(cands, recent, ask)
    ok = [c for c in cands if not c["gate"] and c.get("scores")
          and min(c["scores"].values()) >= MIN_SCORE]
    ok.sort(key=lambda c: sum(c["scores"].values()), reverse=True)
    pick = ok[0] if ok else None
    _log(log, pick, cands)
    if not pick:
        raise RuntimeError("No idea passed the idea gate and scored >= 7 everywhere; see "
                           f"{(log or LOG).name} for why each was rejected")
    return pick


def check_idea(text: str, ask=llm.claude_code_json, log: Path | None = None) -> dict:
    """The same gate and scores for an idea a person or agent typed in
    (run_pipeline.py --idea "..."). Returns it structured, or raises with why."""
    prompt = ("Restate this ONE episode idea for Blobby World in the candidate fields, "
              "faithfully: don't improve it, don't swap the lead or the topic, list every "
              "character it needs that is not in the cast under new_characters. Return exactly "
              f"one candidate with queued_index -1.\nCast: {_cast()}.\n\nIDEA: {text}")
    try:
        # Restating one typed idea is mechanical: fast model. Scoring keeps the main one.
        cands = _ask(prompt, CANDIDATE_SCHEMA, ask, model=llm.fast_model(CONFIG))["candidates"][:1]
    except llm.LLMUnavailable as e:
        raise RuntimeError(f"Idea check could not run: {e}")
    if not cands:
        raise RuntimeError("Idea check returned nothing")
    reg = _read(REGISTRY, {"episodes": []})
    _judge(cands, {t.lower() for e in reg["episodes"][-RECENT:] for t in e.get("themes", [])}, ask)
    c = cands[0]
    passed = not c["gate"] and c.get("scores") and min(c["scores"].values()) >= MIN_SCORE
    _log(log, c if passed else None, cands)
    if not passed:
        why = c["gate"] or [f"{k} {v}/10" for k, v in (c.get("scores") or {}).items() if v < MIN_SCORE]
        raise RuntimeError(f"Idea rejected by the idea gate: {'; '.join(why)}. "
                           "Use --idea auto for an evidence-checked idea.")
    return c


def _log(log: Path | None, pick: dict | None, cands: list) -> None:
    log = log or LOG  # resolved at call time, so tests can redirect it
    entry = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "pick": pick["title"] if pick else None, "candidates": cands}
    history = _read(log, [])
    history.append(entry)
    log.write_text(json.dumps(history, indent=2, ensure_ascii=False), encoding="utf-8")


def _judge(cands: list, recent: set, ask) -> None:
    """Gate every candidate in code, then score the ones that pass (one AI call)."""
    for c in cands:
        c["gate"] = gate(c, recent)
    passing = [i for i, c in enumerate(cands) if not c["gate"]]
    if passing:
        listing = "\n".join(f"{i}. {cands[i]['title']}: {cands[i]['idea']} "
                            f"(move: {cands[i]['playable_move']}; first 3 s: {cands[i]['first_3_seconds']})"
                            for i in passing)
        rubric = "\n".join(f"- {k}: {v}" for k, v in CRITERIA.items())
        prompt = ("Score these episode ideas 1-10 on each criterion. 7 = good enough to make. "
                  "In `evidence`, cite the real numbers or lessons below that the scores rest "
                  "on; if there is no evidence for a criterion, score it no higher than 6.\n"
                  f"{rubric}\n\n{_evidence()}\n\nIDEAS:\n{listing}")
        try:
            scored = _ask(prompt, SCORE_SCHEMA, ask)["scores"]
        except llm.LLMUnavailable as e:
            raise RuntimeError(f"Idea scoring could not run: {e}")
        for sc in scored:
            if sc["index"] in passing:
                cands[sc["index"]]["scores"] = {k: sc[k] for k in CRITERIA}
                cands[sc["index"]]["evidence"] = sc["evidence"]


def record_pick(episode: str, pick: dict, episodes_dir: Path | None = None) -> None:
    """Save the pick with the episode and take it off the learnings queue."""
    ep_dir = Path(episodes_dir or BASE / "episodes") / episode
    ep_dir.mkdir(parents=True, exist_ok=True)
    (ep_dir / "idea.json").write_text(json.dumps(pick, indent=2, ensure_ascii=False), encoding="utf-8")
    learn = _read(LEARNINGS, None)
    if learn and pick.get("queued_idea"):
        learn["next_episode_ideas"] = [i for i in learn.get("next_episode_ideas", [])
                                       if i["idea"] != pick["queued_idea"]]
        learn["used_ideas"] = sorted(set(learn.get("used_ideas", [])) | {pick["queued_idea"]})
        LEARNINGS.write_text(json.dumps(learn, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def register_published(episode: str, title: str, video_id: str, registry: Path | None = None,
                       episodes_dir: Path | None = None) -> None:
    """Add a just-published episode (with its idea's themes) to the registry."""
    registry = registry or REGISTRY  # resolved at call time, so tests can redirect it
    reg = _read(registry, {"episodes": []})
    if any(e.get("video_id") == video_id for e in reg["episodes"]):
        return
    idea = _read(Path(episodes_dir or BASE / "episodes") / episode / "idea.json", {})
    reg["episodes"].append({"title": title, "video_id": video_id, "episode": episode,
                            "published": datetime.now(timezone.utc).date().isoformat(),
                            "views": None, "kind": idea.get("category"),
                            "themes": idea.get("themes", [])})
    registry.write_text(json.dumps(reg, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main():
    pick = find()
    print(f"Pick: {pick['title']}\n{pick['idea']}\nScores: {pick['scores']}\nEvidence: {pick['evidence']}")


if __name__ == "__main__":
    main()

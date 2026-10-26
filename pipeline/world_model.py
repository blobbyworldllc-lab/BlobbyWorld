"""
The reusable logic engine: a small world model checked against everyday common sense.

Not rules written for one episode. The screenplay is read once (Claude, with a
fixed schema) into a state table: for every scene, where each character is, their
pose, what they hold, what everyday activity they do, to whom, with whose
things, and any magic with its cause and source. Plain code then checks that
table against pipeline/commonsense.json (activities, places, poses, props,
magic rules, invariants). Both parts are general:

  * commonsense.json is DATA. A new kind of episode (a bath, a car ride, a
    picnic) needs a new card, not new code; ensure_routines() asks Claude to
    draft the card for any activity the table mentions that the file lacks, and
    the card is validated and saved for every future episode.
  * Imagination is allowed. Magic passes when it has a visible cause, a safe
    source, behaves the same each time, and everything else stays real.

The same table is the yardstick for the other gates: the whole-cut reviewer
(episode_review.py) is shown commonsense.rules_text() and judges the real
frames against it, and its findings are logged (commonsense_findings.jsonl) so
recurring mistakes become cards.

Usage:
  python pipeline/world_model.py --episode ep007
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

BASE = Path(__file__).parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import llm  # noqa: E402

KB_FILE = BASE / "commonsense.json"
EPISODES = BASE / "episodes"
MAX_NEW_CARDS = 3  # a screenplay introduces a routine or two, never a dozen
CARD_KEYS = {"label", "places", "props", "poses", "owner", "target", "after_holding"}


def kb(path: Path | None = None) -> dict:
    return json.loads((path or KB_FILE).read_text(encoding="utf-8"))


def rules_text(k: dict | None = None) -> str:
    """The knowledge as plain text for a reviewer prompt."""
    k = k or kb()
    lines = ["EVERYDAY RULES (fantasy is welcome, but only on top of these):"]
    lines += [f"- {i}" for i in k["invariants"]]
    for a in k["activities"].values():
        props = (" with " + ", ".join(a["props"])) if a["props"] else ""
        lines.append(f"- {a['label']}: in {'/'.join(a['places'])}, {'/'.join(a['poses'])}{props}"
                     + (", each uses their own" if a["owner"] == "own" else "")
                     + (", ends with empty hands" if a["after_holding"] == "empty" else ""))
    r = k["reactions"]
    lines.append(f"- Reactions: {r['_rule']} " + "; ".join(
        f"{c['label']} -> {'/'.join(c['expected'])}" for c in r["causes"].values()))
    m = k["magic"]
    lines.append(f"- Magic: {m['_rule']} Safe sources: {', '.join(m['safe_sources'])}. Never from: "
                 f"{', '.join(m['unsafe_sources'])}.")
    return "\n".join(lines)


def state_schema(k: dict) -> dict:
    char = {"type": "object", "properties": {
        "name": {"type": "string"},
        "pose": {"type": "string", "enum": k["poses"]},
        "holding": {"type": "array", "items": {"type": "string"}}},
        "required": ["name", "pose", "holding"]}
    state = {"type": "object", "properties": {
        "place": {"type": "string", "enum": k["place_types"]}, "characters": {"type": "array", "items": char}},
        "required": ["place", "characters"]}
    return {"type": "object", "properties": {"scenes": {"type": "array", "items": {
        "type": "object", "properties": {
            "scene_id": {"type": "integer"},
            "start": state, "end": state,
            "activities": {"type": "array", "items": {"type": "object", "properties": {
                "who": {"type": "string"},
                "activity": {"type": "string", "enum": [*k["activities"], "other"]},
                "label": {"type": "string"},
                "everyday_routine": {"type": "boolean", "description": "true ONLY for a real daily routine a child does (washing, eating, dressing, sleeping, brushing, bathing, reading); false for any movement, gesture, reaction, magic or play (walking, pointing, sneezing, floating, giggling, tucking in)"},
                "target": {"type": "string", "description": "whose body or thing it is done to; 'self' if their own"},
                "items_used": {"type": "array", "items": {"type": "object", "properties": {
                    "item": {"type": "string"}, "owner": {"type": "string"}}, "required": ["item", "owner"]}}},
                "required": ["who", "activity", "label", "everyday_routine", "target", "items_used"]}},
            "magic": {"type": "array", "items": {"type": "object", "properties": {
                "effect": {"type": "string"}, "cause": {"type": "string"}, "source": {"type": "string"}},
                "required": ["effect", "cause", "source"]}},
            "reactions": {"type": "array", "description": "every moment in the scene that would make a child react (a smell, a fright, cold, a mess, a loud noise), once per character it happens to",
                          "items": {"type": "object", "properties": {
                              "who": {"type": "string"},
                              "cause_type": {"type": "string", "enum": [*k["reactions"]["causes"], "none_of_these"],
                                             "description": "only for something UNPLEASANT to the character; a playful or pleasant thing (a foam hat, bubbles, sparkles, confetti, a tickle) is 'none_of_these'"},
                              "cause": {"type": "string"},
                              "shown": {"type": "string", "enum": k["reactions"]["reaction_types"],
                                        "description": "the reaction the SCREENPLAY TEXT says they show; 'not_shown' if it says nothing about how they react"}},
                              "required": ["who", "cause_type", "cause", "shown"]}}},
        "required": ["scene_id", "start", "end", "activities", "magic", "reactions"]}}}, "required": ["scenes"]}


def scene_key(sc: dict) -> str:
    # "v": bump when the state table gains a field, so cached scenes are re-read once.
    return hashlib.sha256(json.dumps({"v": 2, **{x: sc.get(x) for x in (
        "id", "location", "characters", "action", "end_state", "transition")}},
        sort_keys=True).encode()).hexdigest()[:16]


def extract_prompt(script: dict, k: dict) -> str:
    rows = [{"scene_id": sc["id"], "place": sc.get("location"), "characters": sc.get("characters"),
             "action": sc.get("action"), "end_state": sc.get("end_state"), "transition": sc.get("transition")}
            for sc in script["scenes"]]
    return ("Read this children's cartoon screenplay and write down, for every scene, exactly what the "
            "SCREENPLAY TEXT says (do not fix, improve or guess beyond it): where each character is at the "
            "start and at the end (place type, pose, what they hold), which everyday activities happen and to "
            "whom with whose items (activity id from the list, or 'other' with a label), and any magic or "
            "impossible event with its visible cause and its source (the body part or object it comes from), "
            "and every moment that would make a child react (a bad smell, a fright, cold, a mess, a loud noise) "
            "with the reaction the screenplay text actually shows for each character it happens to "
            "('not_shown' if the text says nothing about how they react; never assume a cheerful one). "
            "If the text does not say, give the most natural reading of it. Be literal about places: a bedroom "
            "is a bedroom.\n\nSCENES:\n" + json.dumps(rows, ensure_ascii=False, separators=(",", ":")))


def extract(script: dict, k: dict | None = None, ask=None, cache: dict | None = None) -> list[dict]:
    """The state table. `cache` ({scene_key: entry}, filled in place) means only scenes whose text changed
    since the last read go to the model: a rewrite that touches 3 scenes re-reads 3, not 13."""
    k = k or kb()
    ask = ask or (lambda prompt, schema: llm.claude_code_json(prompt, schema))
    cache = cache if cache is not None else {}
    todo = [sc for sc in script["scenes"] if scene_key(sc) not in cache]
    if todo:
        for entry in ask(extract_prompt({"scenes": todo}, k), state_schema(k))["scenes"]:
            sc = next((x for x in todo if int(x["id"]) == int(entry["scene_id"])), None)
            if sc is not None:
                cache[scene_key(sc)] = entry
    missing = [sc["id"] for sc in script["scenes"] if scene_key(sc) not in cache]
    if missing:
        raise ValueError(f"the reader gave no state for scene(s) {missing}")
    return [cache[scene_key(sc)] for sc in script["scenes"]]


def check(table: list[dict], k: dict | None = None) -> list[str]:
    """Deterministic: the state table against the common-sense knowledge."""
    k = k or kb()
    errors, prev, magic_cause = [], None, {}
    for sc in table:
        sid = f"scene {sc['scene_id']}"
        for a in sc["activities"]:
            card = k["activities"].get(a["activity"])
            if not card:
                continue
            s = sc["start"]
            e = sc["end"]
            places = {s["place"], e["place"]}
            if not places & set(card["places"]):
                errors.append(f"{sid}: {card['label']} happens in {'/'.join(sorted(places))}; it belongs in "
                              f"{'/'.join(card['places'])} (add a scene that goes there, and one that comes back)")
            holders = {c["name"]: c for c in sc["start"]["characters"] + sc["end"]["characters"]}
            who = holders.get(a["who"])
            for prop in card["props"]:
                if not any(prop in x.lower() for x in (who or {}).get("holding", []) + [i["item"] for i in a["items_used"]]):
                    errors.append(f"{sid}: {a['who']} {card['label']} without a {prop} in hand")
            poses = {c["pose"] for c in sc["start"]["characters"] + sc["end"]["characters"] if c["name"] == a["who"]}
            if poses and not poses & set(card["poses"]):
                errors.append(f"{sid}: {a['who']} is {'/'.join(sorted(poses))} while {card['label']}; "
                              f"it needs {'/'.join(card['poses'])}")
            if card["owner"] == "own":
                for it in a["items_used"]:
                    if it["owner"].lower() not in (a["who"].lower(), "self"):
                        errors.append(f"{sid}: {a['who']} uses {it['owner']}'s {it['item']}; each character "
                                      "uses their own")
                if a["target"].lower() not in ("self", a["who"].lower()):
                    errors.append(f"{sid}: {a['who']} does {card['label']} to {a['target']}; "
                                  "each character does it for themselves")
            if card["after_holding"] == "empty":
                held = [c for c in sc["end"]["characters"] if c["name"] == a["who"] and c["holding"]]
                if held:
                    errors.append(f"{sid}: {a['who']} ends {card['label']} still holding {', '.join(held[0]['holding'])}")
        for m in sc["magic"]:
            src = m["source"].lower()
            if any(bad in src for bad in k["magic"]["unsafe_sources"]):
                errors.append(f"{sid}: '{m['effect']}' comes from '{m['source']}', which reads as a body noise; "
                              f"magic comes from {', '.join(k['magic']['safe_sources'][:6])}...")
            if not m["cause"].strip():
                errors.append(f"{sid}: '{m['effect']}' happens for no visible reason; show what causes it")
            key = m["effect"].lower()
            if key in magic_cause and magic_cause[key] != m["cause"].lower().strip():
                errors.append(f"{sid}: '{m['effect']}' is caused by '{m['cause']}' here but by "
                              f"'{magic_cause[key]}' before; magic must behave the same each time")
            magic_cause.setdefault(key, m["cause"].lower().strip())
        for r in sc.get("reactions", []):
            card = k["reactions"]["causes"].get(r["cause_type"])
            if card and r["shown"] not in card["expected"]:
                shown = "no visible reaction" if r["shown"] == "not_shown" else f"'{r['shown']}'"
                errors.append(f"{sid}: {r['who']} gets {card['label']} ('{r['cause']}') but shows {shown}; "
                              f"a 4-year-old must read it at a glance: {' / '.join(card['expected'])}")
        if prev is not None:
            names = {c["name"] for c in sc["start"]["characters"]} & {c["name"] for c in prev["end"]["characters"]}
            before = {c["name"]: c for c in prev["end"]["characters"]}
            for c in sc["start"]["characters"]:
                if c["name"] in names and sorted(x.lower() for x in c["holding"]) != sorted(
                        x.lower() for x in before[c["name"]]["holding"]):
                    errors.append(f"{sid}: {c['name']} holds {c['holding'] or 'nothing'} but ended the previous "
                                  f"scene holding {before[c['name']]['holding'] or 'nothing'}; show it being "
                                  "put down or picked up")
        prev = sc
    return errors


def unknown_activities(table: list[dict]) -> dict[str, str]:
    return {a["label"].lower(): a["who"] for sc in table for a in sc["activities"]
            if a["activity"] == "other" and a.get("everyday_routine")}


def draft_card(label: str, k: dict, ask=None) -> dict:
    """Ask Claude for the card of an everyday activity the knowledge lacks; validated before use."""
    ask = ask or (lambda prompt, schema: llm.claude_code_json(prompt, schema))
    schema = {"type": "object", "properties": {
        "id": {"type": "string"}, "label": {"type": "string"},
        "places": {"type": "array", "items": {"type": "string", "enum": k["place_types"]}, "minItems": 1},
        "props": {"type": "array", "items": {"type": "string"}},
        "poses": {"type": "array", "items": {"type": "string", "enum": k["poses"]}, "minItems": 1},
        "owner": {"type": "string", "enum": ["own", "none"]},
        "target": {"type": "string", "enum": ["self"]},
        "after_holding": {"type": "string", "enum": ["empty", "none_required"]}},
        "required": ["id", "label", "places", "props", "poses", "owner", "target", "after_holding"]}
    card = ask(f"For a children's cartoon, describe the everyday activity '{label}' as a real child does it: "
               "the place types it happens in, props it needs in hand, poses, whether each person uses their "
               "own things, and whether hands are empty afterwards. Be strict and realistic.", schema)
    if not CARD_KEYS <= set(card) or not card["id"].replace("_", "").isalnum():
        raise ValueError(f"unusable activity card for {label!r}")
    return card


def ensure_routines(table: list[dict], k_path: Path | None = None, ask=None) -> list[str]:
    """Add cards for activities the knowledge lacks (saved for all future episodes); returns the new ids."""
    path = k_path or KB_FILE
    k = kb(path)
    added = []
    from concurrent.futures import ThreadPoolExecutor
    labels = list(unknown_activities(table))[:MAX_NEW_CARDS]
    with ThreadPoolExecutor(max_workers=3) as pool:
        cards = list(pool.map(lambda label: draft_card(label, k, ask), labels))
    for card in cards:
        cid = card.pop("id")
        if cid not in k["activities"]:
            k["activities"][cid] = card
            added.append(cid)
    if added:
        path.write_text(json.dumps(k, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return added


def check_script(script: dict, ask=None, k_path: Path | None = None, cache: dict | None = None) -> dict:
    """Extract, learn any new routine, re-extract only what that changes, check."""
    k = kb(k_path)
    cache = cache if cache is not None else {}
    table = extract(script, k, ask, cache)
    if unknown_activities(table):
        if ensure_routines(table, k_path, ask):
            k = kb(k_path)
            cache.clear()  # the activity list in the schema changed: read again
            table = extract(script, k, ask, cache)
    return {"table": table, "errors": check(table, k), "kb_sha": hashlib.sha256(
        json.dumps(k, sort_keys=True).encode()).hexdigest()[:12]}


def errors_for(episode: str, ask=None) -> list[str]:
    """What the screenplay gate calls. The extraction is saved per exact script + knowledge, so the
    gate's repeated passes do not repeat the model call."""
    ep_dir = EPISODES / episode
    script = json.loads((ep_dir / "master_script.json").read_text(encoding="utf-8-sig"))
    sha = hashlib.sha256(json.dumps(script, sort_keys=True).encode()).hexdigest()
    saved = ep_dir / "world_model.json"
    k_sha = hashlib.sha256(json.dumps(kb(), sort_keys=True).encode()).hexdigest()[:12]
    cache = {}
    if saved.exists():
        r = json.loads(saved.read_text(encoding="utf-8"))
        if r.get("kb_sha") == k_sha:
            if r.get("script_sha") == sha:
                return check(r["table"])
            cache = r.get("scenes") or {}  # same knowledge, edited script: re-read only the changed scenes
    r = check_script(script, ask, cache=cache)
    saved.write_text(json.dumps({"script_sha": sha, "kb_sha": r["kb_sha"], "table": r["table"],
                                 "scenes": cache, "errors": r["errors"]}, indent=2), encoding="utf-8")
    return r["errors"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", required=True)
    args = ap.parse_args()
    errors = errors_for(args.episode)
    print("World model: " + ("PASS" if not errors else f"{len(errors)} problem(s)"))
    for e in errors:
        print("  - " + e)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()

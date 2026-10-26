"""
What Muse renders well and badly, learned from Muse itself, kept as data.

Muse knows which shots it generates reliably. This module keeps that
knowledge in pipeline/muse_capabilities.json (tracked in git, so it never
depends on any session remembering it) and feeds it to every stage:

  - Muse reports it: when the file is missing or older than REFRESH_DAYS, the
    next Muse job carries `capability_request` (CAPABILITY_REQUEST below) and
    Muse answers in that job's result.json as
      "capabilities": {"easy": ["..."],
                       "hard": [{"what": "...", "avoid_phrases": ["..."], "instead": "..."}]}
    Every result is ingested (ingest()), whether asked for or volunteered.
  - Muse's own rejections count too: each `needs_fix` reason Muse gives for a
    clip is recorded as a hard item with a running count (record_issues()).
  - Planning and prompts use it: the outline and screenplay writers get
    text_block(); outline_lint and prompt_qa reject any phrase Muse said to
    avoid (matches()).
"""

import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).parent
FILE = BASE / "muse_capabilities.json"
REFRESH_DAYS = 14

CAPABILITY_REQUEST = (
    "Before (or after) generating, tell us what you can and can't render reliably so we only "
    "plan shots you do well. In this job's result.json add a top-level \"capabilities\" object: "
    "{\"easy\": [short descriptions of shots you render cleanly and on-model], "
    "\"hard\": [{\"what\": what tends to fail, \"avoid_phrases\": [exact words in a prompt that "
    "trigger it], \"instead\": what to ask for instead}]}. Base it on your real results with "
    "these characters (Mom, Viv, Flamewelp, Astrid, Turbo, Bolt, Zoom-Bot, the Blobbies).")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def load(path: Path | None = None) -> dict:
    path = path or FILE
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"updated": None, "reported_by_muse": None, "easy": [], "hard": []}


def save(data: dict, path: Path | None = None) -> None:
    data["updated"] = _now().isoformat(timespec="seconds")
    (path or FILE).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def due(path: Path | None = None, now: datetime | None = None) -> bool:
    """Ask Muse again? (never reported, or the report is older than REFRESH_DAYS)"""
    last = load(path).get("reported_by_muse")
    if not last:
        return True
    return (now or _now()) - datetime.fromisoformat(last) > timedelta(days=REFRESH_DAYS)


def _key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def _add_hard(data: dict, what: str, phrases: list[str], instead: str, source: str) -> None:
    for item in data["hard"]:
        if _key(item["what"]) == _key(what):
            item["seen"] = item.get("seen", 1) + 1
            item["avoid_phrases"] = sorted(set(item.get("avoid_phrases", [])) | set(phrases))
            if instead and not item.get("instead"):
                item["instead"] = instead
            if source not in item.get("sources", []):
                item.setdefault("sources", []).append(source)
            return
    data["hard"].append({"what": what, "avoid_phrases": sorted(set(phrases)), "instead": instead,
                         "seen": 1, "sources": [source]})


def ingest(result: dict, path: Path | None = None) -> bool:
    """Merge a `capabilities` report from a Muse result.json. True if any."""
    caps = (result or {}).get("capabilities")
    if not isinstance(caps, dict):
        return False
    data = load(path)
    for e in caps.get("easy") or []:
        if isinstance(e, str) and _key(e) not in {_key(x) for x in data["easy"]}:
            data["easy"].append(e.strip())
    for h in caps.get("hard") or []:
        if isinstance(h, dict) and h.get("what"):
            _add_hard(data, h["what"].strip(), [p.strip() for p in h.get("avoid_phrases") or [] if p.strip()],
                      (h.get("instead") or "").strip(), "muse_report")
    data["reported_by_muse"] = _now().isoformat(timespec="seconds")
    save(data, path)
    return True


def record_issues(issues: list[str], path: Path | None = None) -> None:
    """Muse's own needs_fix reasons for a clip: each is a hard item (counted)."""
    issues = [i.strip() for i in issues or [] if i and i.strip()]
    if not issues:
        return
    data = load(path)
    for i in issues:
        _add_hard(data, i, [], "", "muse_needs_fix")
    save(data, path)


def matches(text: str, path: Path | None = None) -> list[dict]:
    """Hard items whose avoid_phrases appear in `text` (whole words, any case)."""
    found = []
    for item in load(path)["hard"]:
        for phrase in item.get("avoid_phrases") or []:
            if any(not _negated(text, m.start())
                   for m in re.finditer(r"\b" + re.escape(phrase) + r"\b", text, re.I)):
                found.append({**item, "phrase": phrase})
                break
    return found


NEGATOR = re.compile(r"\b(no|not|never|without|avoid|zero|none of)\b[^.;,!?]{0,25}$", re.I)


def _negated(text: str, at: int) -> bool:
    """'No letters or text appear' tells the engine to AVOID the thing; it is not a request for it. (ep007: the
    critic added that sentence, the check flagged 'letters', and the rewrite loop could never pass.)"""
    return bool(NEGATOR.search(text[max(0, at - 40):at]))


def text_block(path: Path | None = None, limit: int = 12) -> str:
    """For the outline/screenplay writers and the prompt critic."""
    data = load(path)
    if not data["easy"] and not data["hard"]:
        return ""
    hard = sorted(data["hard"], key=lambda h: -h.get("seen", 1))[:limit]
    lines = ["WHAT MUSE (THE VIDEO ENGINE) RENDERS (reported by Muse and its own rejections):"]
    if data["easy"]:
        lines.append("Renders reliably (build shots from these):")
        lines += [f"- {e}" for e in data["easy"][:limit]]
    if hard:
        lines.append("Renders badly (never plan these):")
        lines += [f"- {h['what']}" + (f" -> instead: {h['instead']}" if h.get("instead") else "")
                  + (f" (avoid words: {', '.join(h['avoid_phrases'])})" if h.get("avoid_phrases") else "")
                  + f" [seen {h.get('seen', 1)}x]" for h in hard]
    return "\n".join(lines)


if __name__ == "__main__":
    sys.stdout.write((text_block() or "No Muse capability report yet; the next Muse job asks for one.") + "\n")

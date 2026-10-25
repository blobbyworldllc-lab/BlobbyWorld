"""
Learning to write prompts Muse renders on the first take.

Every Muse outcome is logged with the exact prompt that produced it
(pipeline/muse_prompt_log.jsonl, tracked in git so every machine and session
learns from the same history):

  passed          a take passed clip QA (takes = takes it needed)
  needs_fix       Muse's own checker rejected the take (issues = its reasons)
  qa_retry        our clip QA rejected the take (issues = what was wrong)
  no_clip         Muse returned nothing usable
  human_approved / human_rejected
  probe_clean / probe_problems   test renders (muse_rewrite = Muse's wording)

From that log, in code:
  lessons_block()   what the shot critic and the screenplay writer are shown:
                    prompts that rendered cleanly (copy their style), Muse's
                    own rewrites of failed shots, the most common failures
  risky_phrases()   words that keep showing up in failed prompts and not in
                    passed ones; prompt_qa warns on them
  stats()           takes per approved shot (= Muse credits per usable shot),
                    first-take pass rate; muse_bridge status prints it
"""

import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).parent
LOG = BASE / "muse_prompt_log.jsonl"
GOOD = ("passed", "human_approved", "probe_clean")
BAD = ("needs_fix", "qa_retry", "no_clip", "human_rejected", "probe_problems")
STOP = set("""a an the and or of to in on at by with for from into onto as is are be his her its
their them they he she it this that these those while then than so up down out over under
shot scene viv mom flamewelp astrid turbo bolt zoom bot blobbies blobby""".split())


def record(beat_id: str, prompt: str, outcome: str, issues=(), muse_rewrite: str = "",
           takes: int = 1, log: Path | None = None) -> None:
    if outcome not in GOOD + BAD:
        raise ValueError(f"unknown outcome {outcome!r}")
    row = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "beat_id": beat_id,
           "outcome": outcome, "prompt": prompt or "", "issues": [str(i) for i in issues or [] if i],
           "muse_rewrite": muse_rewrite or "", "takes": int(takes)}
    with (log or LOG).open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


def load(log: Path | None = None) -> list[dict]:
    log = log or LOG
    if not log.exists():
        return []
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]


def _shot_text(prompt: str) -> str:
    """The part of a prompt that varies per shot (ACTION and END ON lines)."""
    keep = [l for l in prompt.splitlines() if l.startswith(("ACTION", "END ON"))]
    return " ".join(keep) if keep else prompt[:400]


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z][a-z'-]+", text.lower()) if w not in STOP and len(w) > 2}


def stats(log: Path | None = None) -> dict:
    rows = [r for r in load(log) if not r["outcome"].startswith("probe")]
    passed = [r for r in rows if r["outcome"] in ("passed", "human_approved")]
    takes = sum(r["takes"] for r in rows if r["outcome"] in BAD) + len(passed)
    first = [r for r in passed if r["takes"] == 1]
    return {"approved_shots": len(passed), "takes_used": takes,
            "takes_per_approved_shot": round(takes / len(passed), 2) if passed else None,
            "first_take_pass_rate": round(len(first) / len(passed), 2) if passed else None}


def risky_phrases(log: Path | None = None, min_seen: int = 3) -> dict[str, int]:
    """{word: times in failed prompts} for words in >= min_seen failed shot
    prompts and in no passed one. Needs real outcomes; empty until then."""
    rows = load(log)
    bad, good = Counter(), set()
    for r in rows:
        words = _words(_shot_text(r["prompt"]))
        if r["outcome"] in GOOD:
            good |= words
        else:
            bad.update(words)
    return {w: n for w, n in bad.most_common() if n >= min_seen and w not in good}


def lessons_block(log: Path | None = None, limit: int = 5) -> str:
    rows = load(log)
    if not rows:
        return ""
    lines = ["WHAT MUSE ACTUALLY RENDERED (real outcomes, pipeline/muse_prompt_log.jsonl):"]
    good = [r for r in rows if r["outcome"] in GOOD][-limit:]
    if good:
        lines.append("Rendered cleanly (write shots like these):")
        lines += [f"- {_shot_text(r['prompt'])[:300]}" for r in good]
    rewrites = [r for r in rows if r["muse_rewrite"]][-limit:]
    if rewrites:
        lines.append("Muse's own rewrites of shots that went wrong (before -> after):")
        lines += [f"- {_shot_text(r['prompt'])[:160]} -> {r['muse_rewrite'][:200]}" for r in rewrites]
    issues = Counter(i for r in rows if r["outcome"] in BAD for i in r["issues"])
    if issues:
        lines.append("Failed most often (never plan or prompt these):")
        lines += [f"- {i} [{n}x]" for i, n in issues.most_common(limit * 2)]
    risky = risky_phrases(log)
    if risky:
        lines.append("Words only ever seen in failed prompts: " + ", ".join(
            f"{w} ({n}x)" for w, n in list(risky.items())[:limit * 2]))
    s = stats(log)
    if s["approved_shots"]:
        lines.append(f"So far: {s['takes_per_approved_shot']} takes per approved shot, "
                     f"{int(s['first_take_pass_rate'] * 100)}% pass on the first take.")
    return "\n".join(lines)

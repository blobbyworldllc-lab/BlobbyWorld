"""Writers' room debate: a rival editor (ChatGPT with OPENAI_API_KEY, else Gemini as adversarial editor) rates every script before it is rendered.

The writer drafts; the editor scores it; scripts below the bar get the editor's notes and one rewrite; the
rewrite is linted and scored again; a script still below the bar is dropped (fail closed: nothing weak is
rendered or uploaded). Every score and note is saved in the day's plan record.

Bar (all must hold): every score >= MIN_SCORE, average >= MIN_AVG, accuracy == 10 (nothing beyond the
checked facts), and no must-fix notes.
"""
from __future__ import annotations

import json
import os

CRITERIA = ("hook", "curiosity", "clarity", "payoff", "accuracy", "originality")
MIN_SCORE = 8
MIN_AVG = 8.5

SCHEMA = {
    "type": "object", "required": ["scores", "must_fix", "verdict"],
    "properties": {
        "scores": {"type": "object", "required": list(CRITERIA),
                   "properties": {c: {"type": "integer", "minimum": 1, "maximum": 10} for c in CRITERIA}},
        "must_fix": {"type": "array", "items": {"type": "string"}},
        "verdict": {"type": "string"},
    },
}

SYSTEM = """You are the toughest story editor at a top YouTube Shorts studio (fact and "why" explainers with
millions of views). You did not write this script and you are paid to find what would make a viewer swipe away.
Score honestly; a 10 is rare. You never invent facts and you punish any claim not in the checked facts."""

PROMPT = """Rate this Gus Asks Why Short script (a curious cartoon guy asks one "why" question; a smart, funny
friend answers it in under a minute; faceless, AI narration).

Score 1-10 each:
- hook: do the first 2 seconds stop the scroll?
- curiosity: does every beat make the viewer need the next one?
- clarity: could a 10-year-old follow it the first time, with no pause?
- payoff: is the answer surprising and satisfying, said plainly?
- accuracy: 10 only if every claim is in the CHECKED FACTS below; lower for anything beyond them.
- originality: does it feel made by a person with a point of view, not a generic template?

must_fix: concrete, line-level changes (empty only if it is ready to publish as is).

QUESTION: {question}
CHECKED FACTS:
{facts}

SCRIPT (JSON):
{script}"""


class OpenAIEditor:
    """ChatGPT through the OpenAI API (secret OPENAI_API_KEY)."""
    URL = "https://api.openai.com/v1/chat/completions"

    def __init__(self, key: str, model: str | None = None):
        self.key, self.model = key, model or os.environ.get("DEBATE_OPENAI_MODEL", "gpt-4.1")

    def generate_json(self, prompt, schema, system=None, temperature=0.2, **_):
        import requests
        sys_text = (system or "") + "\n\nAnswer with one JSON object only, matching this JSON schema:\n" + json.dumps(schema)
        r = requests.post(self.URL, timeout=120, headers={"Authorization": f"Bearer {self.key}"},
                          json={"model": self.model, "temperature": temperature,
                                "response_format": {"type": "json_object"},
                                "messages": [{"role": "system", "content": sys_text},
                                             {"role": "user", "content": prompt}]})
        r.raise_for_status()
        return json.loads(r.json()["choices"][0]["message"]["content"])


def editor_client():
    """The rival editor: ChatGPT when OPENAI_API_KEY is set; otherwise Gemini in a separate, adversarial editor
    role (GitHub Models, the old free ChatGPT route, was retired by GitHub on 30 Jul 2026). None = no model at all
    (the plan then ships nothing)."""
    if os.environ.get("OPENAI_API_KEY"):
        return OpenAIEditor(os.environ["OPENAI_API_KEY"])
    if os.environ.get("GEMINI_API_KEY"):
        from daily.gemini import Gemini
        return Gemini()
    return None


def rate(editor, topic: dict, facts: list[dict], script: dict) -> dict:
    fl = "\n".join(f"- {f['claim']}" for f in facts)
    return editor.generate_json(PROMPT.format(question=topic["question"], facts=fl,
                                              script=json.dumps(script, ensure_ascii=False)[:12000]),
                                SCHEMA, system=SYSTEM, temperature=0.2)


def passes(r: dict) -> tuple[bool, list[str]]:
    s = r.get("scores", {})
    why = [f"{c} {s.get(c)}/10 < {MIN_SCORE}" for c in CRITERIA if (s.get(c) or 0) < MIN_SCORE]
    avg = sum(s.get(c) or 0 for c in CRITERIA) / len(CRITERIA)
    if avg < MIN_AVG:
        why.append(f"average {avg:.1f} < {MIN_AVG}")
    if (s.get("accuracy") or 0) < 10:
        why.append("accuracy below 10: a claim goes beyond the checked facts")
    if r.get("must_fix"):
        why.append(f"{len(r['must_fix'])} must-fix note(s)")
    return (not why), why


def run(editor, writer, topic, facts, script, draft, revise) -> tuple[dict | None, dict]:
    """Rate; if below the bar, one rewrite with the editor's notes (revise(notes) -> (script, problems, draft)),
    then rate again. Returns (script or None when dropped, record)."""
    rec = {"rounds": []}
    r = rate(editor, topic, facts, script)
    ok, why = passes(r)
    rec["rounds"].append({"scores": r.get("scores"), "must_fix": r.get("must_fix"), "pass": ok, "why": why})
    if ok:
        return script, rec
    notes = list(r.get("must_fix") or []) + why
    new_script, probs, _ = revise(notes)
    if probs:
        rec["dropped"] = "rewrite failed lint: " + "; ".join(probs[:4])
        return None, rec
    r2 = rate(editor, topic, facts, new_script)
    ok2, why2 = passes(r2)
    rec["rounds"].append({"scores": r2.get("scores"), "must_fix": r2.get("must_fix"), "pass": ok2, "why": why2})
    if not ok2:
        rec["dropped"] = "below the editor's bar after one rewrite: " + "; ".join(why2[:4])
        return None, rec
    return new_script, rec

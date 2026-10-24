"""
Stage 1 — The Creative Director (Fable 5 API)

Generates the master episode script: plot, dialogue, original song lyrics,
and grade-2 educational hooks, grounded in the character bible.

Usage:
  python pipeline/creative_director.py --episode ep001 --idea "Blobby and Wobble learn to count clouds"

Backend:
  - Claude Code (Default, Pro account): No API key needed, zero extra charge.
  - Anthropic API: Opt-in via config.json ("llm": {"backend": "api"}).
"""

import argparse
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).parent
CONFIG = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))
BIBLE = json.loads((BASE / "character_bible.json").read_text(encoding="utf-8-sig"))

MASTER_SCRIPT_SCHEMA = {
    "type": "object",
    "properties": {
        "episode_id": {"type": "string"},
        "title": {"type": "string"},
        "logline": {"type": "string"},
        "educational_hooks": {
            "type": "object",
            "properties": {
                "spelling_words": {"type": "array", "items": {"type": "string"}},
                "math_concept": {"type": "string"},
            },
            "required": ["spelling_words", "math_concept"],
            "additionalProperties": False,
        },
        "song": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "lyrics": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["title", "lyrics"],
            "additionalProperties": False,
        },
        "scenes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "integer"},
                    "start": {"type": "string"},
                    "end": {"type": "string"},
                    "setting": {"type": "string"},
                    "characters": {"type": "array", "items": {"type": "string"}},
                    "action": {"type": "string"},
                    "dialogue": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "speaker": {"type": "string"},
                                "line": {"type": "string"},
                            },
                            "required": ["speaker", "line"],
                            "additionalProperties": False,
                        },
                    },
                    "camera": {"type": "string"},
                    "mood": {"type": "string"},
                },
                "required": ["id", "start", "end", "setting", "characters",
                             "action", "dialogue", "camera", "mood"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["episode_id", "title", "logline", "educational_hooks", "song", "scenes"],
    "additionalProperties": False,
}


def build_system_prompt() -> str:
    return f"""You are the Creative Director of Blobby World Official, a 4K YouTube
channel for children aged 3-7 (Made for Kids, COPPA-compliant).

CHARACTER BIBLE (authoritative — never contradict it):
{json.dumps(BIBLE, indent=2)}

HARD RULES:
1. 100% ORIGINAL. Never reference, quote, or imitate any third-party
   character, franchise, brand, or existing song. Song lyrics and melodies
   described must be entirely original.
2. DREAM WORLD STANDARD. Every scene is a warm dream world: magic sparkle
   particles, layered depth, constant gentle motion. Kids mesmerized,
   parents trusting, algorithm rewarding.
3. EDUCATION WOVEN IN. Include exactly {CONFIG['education']['spelling_words_per_episode']}
   grade-{CONFIG['education']['grade_level']} spelling words and one math concept from:
   {', '.join(CONFIG['education']['math_concepts'])}. Zoom-Bot delivers the
   learning moments; leave a 2-second pause beat after each question so
   children can answer aloud (drives retention).
4. STRUCTURE. 8-12 scenes, each 8-12 seconds (Kling clips are ~10s), total
   90-140 seconds. First scene must hook within 3 seconds (bright motion +
   direct question to the viewer). Include exactly one song moment.
5. SAFETY. No fear, no peril beyond mild suspense, no flashing imagery,
   conflict always resolved with kindness."""


def generate_master_script(episode_id: str, idea: str) -> dict:
    import llm

    prompt = (
        f"Write the master script for episode '{episode_id}'.\n"
        f"Episode idea: {idea}\n"
        f"Set episode_id to '{episode_id}'."
    )

    backend = CONFIG.get("llm", {}).get("backend", "claude_code")
    if backend == "api":
        import anthropic
        client = anthropic.Anthropic()
        models = CONFIG["models"]
        with client.beta.messages.stream(
            model=models["creative_director"],
            max_tokens=models["max_tokens_script"],
            betas=[models["fallback_beta"]],
            fallbacks=[{"model": models["fallback"]}],
            system=build_system_prompt(),
            output_config={
                "effort": "high",
                "format": {"type": "json_schema", "schema": MASTER_SCRIPT_SCHEMA},
            },
            messages=[{"role": "user", "content": prompt}],
        ) as stream:
            response = stream.get_final_message()
        if response.stop_reason == "refusal":
            detail = response.stop_details.explanation if response.stop_details else "no detail"
            raise RuntimeError(f"Model declined the request (refusal): {detail}")
        text = next(b.text for b in response.content if b.type == "text")
        return json.loads(text)

    # Claude Code runner (default, Pro plan)
    result = llm.call_llm(
        prompt=prompt,
        schema=MASTER_SCRIPT_SCHEMA,
        system_prompt=build_system_prompt(),
        backend="claude_code",
    )
    if isinstance(result, str):
        return json.loads(result)
    return result


def save_master_script(script: dict) -> Path:
    ep_dir = BASE / "episodes" / script["episode_id"]
    ep_dir.mkdir(parents=True, exist_ok=True)
    out = ep_dir / "master_script.json"
    out.write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", required=True, help="e.g. ep001")
    ap.add_argument("--idea", required=True, help="one-line episode idea")
    args = ap.parse_args()

    backend = CONFIG.get("llm", {}).get("backend", "claude_code")
    model_label = "claude_code" if backend == "claude_code" else CONFIG["models"]["creative_director"]
    print(f"Creative Director ({model_label}) writing {args.episode}...")
    script = generate_master_script(args.episode, args.idea)
    out = save_master_script(script)
    print(f"Master script saved: {out}")
    print(f"  Title : {script['title']}")
    print(f"  Scenes: {len(script['scenes'])}")
    print(f"  Hooks : {script['educational_hooks']}")


if __name__ == "__main__":
    main()

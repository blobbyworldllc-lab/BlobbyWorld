"""
Runs the pipeline's AI steps (script writing, vision QA) through the Claude
Code CLI signed in with your Claude subscription (Pro/Max), so they use your
plan's usage limits instead of a pay-per-token API key.

    config.json -> "llm": {"backend": "claude_code"}   (default; subscription)
                           {"backend": "api"}          (pay-per-token API key)

One-time setup on the machine that runs the pipeline:
    npm install -g @anthropic-ai/claude-code   # if `claude` isn't installed yet
    claude                                       # sign in with your Claude account, then /exit

ANTHROPIC_API_KEY / ANTHROPIC_AUTH_TOKEN are removed from the CLI's
environment: if either were set, the CLI would bill that key instead of
using the subscription.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

# Variables that would make the CLI bill an API account instead of the plan.
BILLING_ENV = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")


class LLMUnavailable(Exception):
    """The AI step could not run (not installed, not signed in, usage limit,
    timeout, bad output). Callers must treat this as 'not checked', never as
    a pass."""


def _chatgpt_fallback(prompt: str, schema: dict) -> dict | None:
    try:
        import re
        import uuid
        import writers_room
        if not writers_room.bridge_up():
            return None
        full = f"{prompt}\n\nReturn ONLY a valid JSON object matching this JSON schema with no other text, markdown fences or explanations:\n{json.dumps(schema)}"
        session_id = f"fallback-{uuid.uuid4().hex[:8]}"
        for attempt in range(2):
            try:
                msg = full if attempt == 0 else f"Fix the JSON syntax error and return valid JSON matching this schema with no trailing commas:\n{json.dumps(schema)}"
                reply = writers_room.ask_chatgpt(msg, session=session_id)
                text = reply.strip()
                if text.startswith("```"):
                    text = text.split("\n", 1)[1] if "\n" in text else text
                    text = text.rsplit("```", 1)[0]
                start, end = text.find("{"), text.rfind("}")
                if start >= 0 and end > start:
                    sub = text[start:end + 1]
                    try:
                        return json.loads(sub)
                    except json.JSONDecodeError:
                        cleaned = re.sub(r',\s*([}\]])', r'\1', sub)
                        return json.loads(cleaned)
            except Exception as e:
                if attempt == 1:
                    print(f"  [LLM fallback warning: {e}]")
    except Exception as e:
        print(f"  [LLM fallback warning: {e}]")
    return None


TIMINGS = Path(__file__).parent / "llm_timings.jsonl"


def fast_model(config: dict) -> str | None:
    """Model for mechanical passes (fix-only edits, restating an idea):
    config.json -> llm.fast_model. Writing and judging use llm.model."""
    return (config.get("llm") or {}).get("fast_model") or (config.get("llm") or {}).get("model")


def _log_timing(seconds: float, model: str | None, prompt: str, ok: bool) -> None:
    import time
    try:
        with open(TIMINGS, "a", encoding="utf-8") as f:
            f.write(json.dumps({"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "seconds": round(seconds, 1),
                                "model": model or "default", "prompt_chars": len(prompt),
                                "task": prompt[:70].replace("\n", " "), "ok": ok}) + "\n")
    except OSError:
        pass


def backend(config: dict) -> str:
    return (config.get("llm") or {}).get("backend", "api")


def claude_code_json(prompt: str, schema: dict, images: list[Path] | None = None,
                     system: str | None = None, model: str | None = None,
                     timeout: int = 900, runner=subprocess.run) -> dict:
    """Ask Claude Code for one JSON answer matching `schema`.

    Images are passed as file paths; Claude Code opens them with its Read
    tool (the only tool it gets). Returns the parsed structured output."""
    exe = shutil.which("claude")
    if not exe:
        raise LLMUnavailable("the `claude` command is not installed; see pipeline/llm.py setup")

    images = [Path(p).resolve() for p in images or []]
    for p in images:
        if not p.exists():
            raise LLMUnavailable(f"image not found: {p}")
    missing = [p for p in images if str(p) not in prompt]
    if missing:
        # Claude Code only sees files the prompt names; list any the caller didn't.
        prompt = image_list_text([(f"image {i}", p) for i, p in enumerate(images)]) + "\n\n" + prompt

    cmd = [exe, "-p", prompt,
           "--output-format", "json",
           "--json-schema", json.dumps(schema),
           "--no-session-persistence",
           "--permission-mode", "dontAsk"]
    if images:
        cmd += ["--tools", "Read", "--allowedTools", "Read"]
        for d in sorted({str(p.parent) for p in images}):
            cmd += ["--add-dir", d]
    else:
        cmd += ["--tools", ""]
    if system:
        cmd += ["--system-prompt", system]
    if model:
        cmd += ["--model", model]

    env = {k: v for k, v in os.environ.items() if k not in BILLING_ENV}
    import time
    t0 = time.monotonic()
    try:
        out = runner(cmd, capture_output=True, text=True, timeout=timeout, env=env,
                     stdin=subprocess.DEVNULL)  # else the CLI waits 3 s for stdin on every call
    except subprocess.TimeoutExpired:
        if runner is subprocess.run:
            _log_timing(time.monotonic() - t0, model, prompt, False)
        raise LLMUnavailable(f"Claude Code did not answer within {timeout}s")
    except OSError as e:
        if runner is subprocess.run:
            fb = _chatgpt_fallback(prompt, schema)
            if fb is not None:
                return fb
        raise LLMUnavailable(f"could not start Claude Code: {e}")
    if runner is subprocess.run:  # real calls only; tests pass a fake runner
        _log_timing(time.monotonic() - t0, model, prompt, out.returncode == 0)

    try:
        data = json.loads(out.stdout or "")
    except json.JSONDecodeError:
        if runner is subprocess.run:
            fb = _chatgpt_fallback(prompt, schema)
            if fb is not None:
                return fb
        detail = (out.stderr or out.stdout or "").strip()[:300]
        raise LLMUnavailable(f"Claude Code returned no JSON (exit {out.returncode}): {detail}")

    if data.get("is_error") or data.get("subtype") != "success":
        if runner is subprocess.run:
            fb = _chatgpt_fallback(prompt, schema)
            if fb is not None:
                return fb
        detail = str(data.get("result") or data.get("subtype") or "unknown error")[:300]
        raise LLMUnavailable(f"Claude Code error: {detail}")
    answer = data.get("structured_output")
    if not isinstance(answer, dict):
        if runner is subprocess.run:
            fb = _chatgpt_fallback(prompt, schema)
            if fb is not None:
                return fb
        raise LLMUnavailable("Claude Code answered without structured output")
    return answer


def image_list_text(labelled: list[tuple[str, Path]]) -> str:
    """Prompt section telling Claude Code which files to open, in order."""
    lines = ["Open each of these image files with the Read tool before answering, in this order:"]
    lines += [f"- {label}: {Path(p).resolve()}" for label, p in labelled]
    return "\n".join(lines)

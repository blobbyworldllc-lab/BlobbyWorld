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

import quiet_console

quiet_console.install()  # hidden child consoles when this process has none

# Variables that would make the CLI bill an API account instead of the plan.
BILLING_ENV = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")


class LLMUnavailable(Exception):
    """The AI step could not run (not installed, not signed in, usage limit,
    timeout, bad output). Callers must treat this as 'not checked', never as
    a pass."""


def _clean_schema_for_gemini(s):
    if not isinstance(s, dict):
        return s
    res = {}
    for k, v in s.items():
        if k == "additionalProperties":
            continue
        if k == "type" and isinstance(v, list):
            types = [t for t in v if t != "null"]
            res["type"] = types[0] if len(types) == 1 else "string"
            if "null" in v:
                res["nullable"] = True
        elif isinstance(v, dict):
            res[k] = _clean_schema_for_gemini(v)
        elif isinstance(v, list):
            res[k] = [_clean_schema_for_gemini(x) for x in v]
        else:
            res[k] = v
    return res


def _gemini_fallback(prompt: str, schema: dict, images: list[Path] | None = None) -> dict | None:
    try:
        import sys
        import time
        ws_root = str(Path(__file__).resolve().parent.parent)
        if ws_root not in sys.path:
            sys.path.insert(0, ws_root)
        from PIL import Image
        from google.genai import types
        import blobby_pipeline.key_rotator as kr
        rotator = kr.KeyRotator()

        contents = []
        if images:
            for p in images:
                p_path = Path(p)
                if p_path.exists():
                    try:
                        contents.append(Image.open(p_path))
                    except Exception:
                        pass
        contents.append(prompt)

        gemini_schema = _clean_schema_for_gemini(schema)
        models_to_try = ["gemini-3.8-flash", "gemini-flash-latest", "gemini-3-flash-preview"]
        for attempt in range(len(rotator.keys)):
            client = rotator.get_client()
            model_name = models_to_try[attempt % len(models_to_try)]
            try:
                res = client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=gemini_schema,
                    )
                )
                if res.text:
                    return json.loads(res.text)
            except Exception as err:
                err_str = str(err)
                if "503" in err_str or "429" in err_str or "UNAVAILABLE" in err_str:
                    print(f"  [Gemini retry on {model_name}: {err_str[:80]}]")
                    rotator.rotate_key()
                    time.sleep(1.5)
                    continue
                print(f"  [Gemini fallback warning: {err}]")
                break
    except Exception as e:
        print(f"  [Gemini fallback warning: {e}]")
    return None


FALLBACKS: list[dict] = []   # every answer a fallback model gave in place of Claude, this process
FALLBACK_LOG = Path(__file__).parent / "llm_fallbacks.jsonl"
LAST_VIA: str | None = None  # which engine produced the most recent answer


def last_answer_via() -> str | None:
    """Engine of the most recent successful answer: 'claude_code', 'gemini'
    or 'chatgpt'. QA records it so every verdict names its judge."""
    return LAST_VIA


def fallback_calls() -> int:
    """How many answers came from a fallback model (Gemini / ChatGPT) instead of
    Claude. Stored with every story review and prompt QA, so a pass judged by a
    different model never looks like one judged by the Claude editor."""
    return len(FALLBACKS)


def _note_fallback(via: str, prompt: str) -> None:
    global LAST_VIA
    LAST_VIA = via
    import datetime
    row = {"at": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
           "via": via, "task": " ".join(prompt.split())[:80]}
    FALLBACKS.append(row)
    print(f"  [answered by the {via} fallback, not Claude]")
    try:
        with FALLBACK_LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        pass


def _try_fallback(prompt: str, schema: dict, images: list[Path] | None = None,
                  reason: str = "") -> dict | None:
    if reason:
        print(f"  [Claude Code fell back: {reason[:200]}]")
    if images:
        # A question that carries images may only be answered by a model that
        # can see them: the text-only ChatGPT bridge once judged vision QA
        # frames it could not see (ep007, 2026-10-26). Gemini or nothing.
        fb = _gemini_fallback(prompt, schema, images)
        if fb is not None:
            _note_fallback("gemini", prompt)
        return fb
    fb = _chatgpt_fallback(prompt, schema)
    if fb is not None:
        _note_fallback("chatgpt", prompt)
        return fb
    fb = _gemini_fallback(prompt, schema)
    if fb is not None:
        _note_fallback("gemini", prompt)
    return fb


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
    import speed_budget  # count it against the run's budget (raises when a loop runs away)
    speed_budget.note(prompt, seconds)


def backend(config: dict) -> str:
    return (config.get("llm") or {}).get("backend", "api")


SIGNED_OUT_FILE = Path(__file__).parent.parent / ".claude_signed_out"
SIGNED_OUT_SECONDS = 600   # after a signed-out answer, no process starts the CLI again for this long
STATUS_CACHE_SECONDS = 300
_status_seen: dict = {"at": 0.0, "ok": None}
SIGNED_OUT_WORDS = ("not logged in", "please run /login", "/login", "invalid api key", "oauth", "sign in",
                    "authentication", "expired")


def signed_out_recently(now: float | None = None) -> bool:
    import time
    try:
        return (time.time() if now is None else now) - float(SIGNED_OUT_FILE.read_text().strip()) < SIGNED_OUT_SECONDS
    except (OSError, ValueError):
        return False


def _note_signed_out(now: float | None = None) -> None:
    import time
    try:
        SIGNED_OUT_FILE.write_text(str(time.time() if now is None else now))
    except OSError:
        pass


def _note_signed_in() -> None:
    try:
        SIGNED_OUT_FILE.unlink()
    except OSError:
        pass


def require_signed_in(exe: str, run=subprocess.run, now: float | None = None) -> None:
    """Never start `claude -p` while Claude Code is signed out. A signed-out CLI opens its sign-in page in the
    browser on every call, and loops that retry (clip QA, reviews) made that a new tab every few seconds.
    `claude auth status` never opens a browser; its answer is cached for 5 minutes, and a signed-out answer
    is remembered across processes for 10 minutes (.claude_signed_out)."""
    import time
    t = time.time() if now is None else now
    if signed_out_recently(t):
        raise LLMUnavailable("Claude Code is signed out. Run `claude auth login` once in PowerShell and finish "
                             "the sign-in; nothing starts it again until then (no new browser tabs).")
    if _status_seen["ok"] and t - _status_seen["at"] < STATUS_CACHE_SECONDS:
        return
    try:
        out = run([exe, "auth", "status"], capture_output=True, text=True, timeout=30,
                  stdin=subprocess.DEVNULL, shell=(os.name == "nt"))
        logged_in = bool(json.loads(out.stdout or "{}").get("loggedIn"))
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
        return  # cannot tell: let the call itself report what is wrong
    if not logged_in:
        _note_signed_out(t)
        _status_seen.update(at=0.0, ok=None)
        raise LLMUnavailable("Claude Code is signed out. Run `claude auth login` once in PowerShell and finish "
                             "the sign-in; nothing starts it again until then (no new browser tabs).")
    _status_seen.update(at=t, ok=True)
    _note_signed_in()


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

    # The prompt goes through stdin, never argv: Windows caps a command line
    # at ~32K characters, and the vision-QA prompt blew past it (ep007,
    # 2026-10-26: "The command line is too long").
    cmd = [exe, "-p",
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
    if runner is subprocess.run:  # real calls only; tests pass a fake runner
        require_signed_in(exe)
    import time
    t0 = time.monotonic()
    try:
        out = runner(cmd, capture_output=True, text=True, timeout=timeout, env=env,
                     input=prompt)  # stdin closes after the prompt, so the CLI never waits on it
    except subprocess.TimeoutExpired:
        if runner is subprocess.run:
            _log_timing(time.monotonic() - t0, model, prompt, False)
        raise LLMUnavailable(f"Claude Code did not answer within {timeout}s")
    except OSError as e:
        if runner is subprocess.run:
            fb = _try_fallback(prompt, schema, images, reason=f"could not start: {e}")
            if fb is not None:
                return fb
        raise LLMUnavailable(f"could not start Claude Code: {e}")
    if runner is subprocess.run:  # real calls only; tests pass a fake runner
        _log_timing(time.monotonic() - t0, model, prompt, out.returncode == 0)

    try:
        data = json.loads(out.stdout or "")
    except json.JSONDecodeError:
        detail = (out.stderr or out.stdout or "").strip()[:300]
        if runner is subprocess.run:
            fb = _try_fallback(prompt, schema, images,
                               reason=f"no JSON (exit {out.returncode}): {detail}")
            if fb is not None:
                return fb
        raise LLMUnavailable(f"Claude Code returned no JSON (exit {out.returncode}): {detail}")

    if data.get("is_error") or data.get("subtype") != "success":
        detail = str(data.get("result") or data.get("subtype") or "unknown error")[:300]
        if runner is subprocess.run:
            fb = _try_fallback(prompt, schema, images, reason=detail)
            if fb is not None:
                return fb
        if runner is subprocess.run and any(w in detail.lower() for w in SIGNED_OUT_WORDS[:4]):
            _note_signed_out()  # the next callers stop at once instead of starting the CLI again
        raise LLMUnavailable(f"Claude Code error: {detail}")
    answer = data.get("structured_output")
    if not isinstance(answer, dict):
        if runner is subprocess.run:
            fb = _try_fallback(prompt, schema, images, reason="no structured output")
            if fb is not None:
                return fb
        raise LLMUnavailable("Claude Code answered without structured output")
    if runner is subprocess.run and "not accessible for visual inspection" in json.dumps(answer):
        fb = _try_fallback(prompt, schema, images,
                           reason="Claude answered that it could not see the images")
        if fb is not None:
            return fb
    global LAST_VIA
    LAST_VIA = "claude_code"
    return answer


def image_list_text(labelled: list[tuple[str, Path]]) -> str:
    """Prompt section telling Claude Code which files to open, in order."""
    lines = ["Open each of these image files with the Read tool before answering, in this order:"]
    lines += [f"- {label}: {Path(p).resolve()}" for label, p in labelled]
    return "\n".join(lines)

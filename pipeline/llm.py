"""
Blobby World Shared LLM Runner & Claude Code CLI Integration
(pipeline/llm.py)

Supports running LLM calls via:
1. Claude Code CLI (Default, Pro account):
   Runs `claude -p "<prompt>"` in non-interactive print mode with `--tools ""`.
   Strips ANTHROPIC_API_KEY from the environment so usage counts toward normal Pro
   subscription limits without pay-per-token API billing.
2. Anthropic API Client (Opt-in pay-per-token):
   Activated when config.json specifies `"llm": {"backend": "api"}`.

Handles structured JSON output (--json-schema) and distinguishes between
normal QA evaluations and temporary usage limit pauses / deferred checks.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(__file__).resolve().parent
CONFIG_PATH = BASE / "config.json"


class LLMError(Exception):
    """Base exception for pipeline LLM calls."""
    pass


class LLMUsageLimitError(LLMError):
    """Raised when usage limit / quota has been reached on the Pro account or API."""
    pass


class LLMUnavailableError(LLMError):
    """Raised when Claude Code or the LLM backend cannot run (auth, missing CLI, etc.)."""
    pass


def load_config() -> dict:
    if CONFIG_PATH.exists():
        try:
            return json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
        except Exception:
            return {}
    return {}


def get_clean_env() -> dict:
    """Return environment variables without ANTHROPIC_API_KEY to prevent accidental billing."""
    env = os.environ.copy()
    env.pop("ANTHROPIC_API_KEY", None)
    return env


def get_configured_backend() -> str:
    cfg = load_config()
    return cfg.get("llm", {}).get("backend", "claude_code")


def _extract_json_from_text(text: str) -> dict:
    """Robustly extract and decode a JSON object from raw CLI output."""
    cleaned = text.strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    # Look for fenced code blocks ```json ... ```
    match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", cleaned)
    if match:
        try:
            return json.loads(match.group(1).strip())
        except json.JSONDecodeError:
            pass

    # Look for outermost matching curly braces
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end != -1 and end > start:
        candidate = cleaned[start:end + 1]
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            pass

    raise json.JSONDecodeError(f"Could not parse valid JSON from output:\n{text[:500]}", text, 0)


def call_claude_code(
    prompt: str,
    schema: dict | None = None,
    images: list[Path | str] | None = None,
    system_prompt: str | None = None,
    timeout: float = 120.0,
    claude_cmd: str | None = None,
) -> dict | str:
    """
    Execute prompt via Claude Code CLI in headless non-interactive mode.
    Usage counts toward Pro plan limits with zero extra billing.
    """
    cfg = load_config()
    cmd = claude_cmd or cfg.get("llm", {}).get("claude_code_command", "claude")

    args = [cmd, "-p", prompt, "--tools", ""]

    if schema:
        schema_json = json.dumps(schema)
        args.extend(["--json-schema", schema_json])

    if system_prompt:
        args.extend(["--append-system-prompt", system_prompt])

    # Ensure ANTHROPIC_API_KEY is not in subprocess environment
    clean_env = get_clean_env()

    try:
        # Use shell=True on Windows if command is npm script or executable
        use_shell = sys.platform == "win32"
        proc = subprocess.run(
            args,
            capture_output=True,
            text=True,
            env=clean_env,
            timeout=timeout,
            shell=use_shell,
        )
    except FileNotFoundError as e:
        raise LLMUnavailableError(f"Claude Code CLI '{cmd}' not found: {e}")
    except subprocess.TimeoutExpired as e:
        raise LLMUnavailableError(f"Claude Code CLI timed out after {timeout}s: {e}")
    except Exception as e:
        raise LLMUnavailableError(f"Failed to invoke Claude Code CLI: {e}")

    stdout = proc.stdout or ""
    stderr = proc.stderr or ""
    combined_output = f"{stdout}\n{stderr}".lower()

    # Detect usage limit / rate limit conditions
    usage_limit_indicators = [
        "usage limit", "rate limit", "limit reached", "too many requests",
        "try again later", "429", "capacity exceeded", "quota reached",
    ]
    if any(ind in combined_output for ind in usage_limit_indicators):
        raise LLMUsageLimitError(
            f"Claude Pro usage limit reached: {stdout.strip() or stderr.strip()}"
        )

    # Detect authentication / session failures
    auth_indicators = [
        "failed to authenticate", "oauth session expired", "please run `claude` to sign in",
        "not logged in", "authentication required",
    ]
    if any(ind in combined_output for ind in auth_indicators):
        raise LLMUnavailableError(
            f"Claude Code authentication required: {stdout.strip() or stderr.strip()}"
        )

    if proc.returncode != 0:
        err_msg = stderr.strip() or stdout.strip() or f"exit code {proc.returncode}"
        raise LLMError(f"Claude Code failed: {err_msg}")

    if schema:
        return _extract_json_from_text(stdout)

    return stdout.strip()


def call_anthropic_api(
    prompt: str,
    schema: dict | None = None,
    images: list[Path | str] | None = None,
    system_prompt: str | None = None,
    model: str | None = None,
    max_tokens: int = 4000,
    timeout: float = 60.0,
) -> dict | str:
    """Execute prompt via Anthropic API (opt-in pay-per-token backend)."""
    import anthropic

    cfg = load_config()
    models = cfg.get("models", {})
    selected_model = model or models.get("qa_vision", "claude-fable-5")

    client = anthropic.Anthropic()

    content = []
    if images:
        import base64
        for img in images:
            img_path = Path(img)
            if img_path.exists():
                media_type = "image/png" if img_path.suffix.lower() == ".png" else "image/jpeg"
                content.append({
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": media_type,
                        "data": base64.standard_b64encode(img_path.read_bytes()).decode(),
                    },
                })
    content.append({"type": "text", "text": prompt})

    kwargs = {
        "model": selected_model,
        "max_tokens": max_tokens,
        "messages": [{"role": "user", "content": content}],
        "timeout": timeout,
    }
    if system_prompt:
        kwargs["system"] = system_prompt

    if schema:
        kwargs["output_config"] = {"format": {"type": "json_schema", "schema": schema}}

    try:
        response = client.beta.messages.create(**kwargs)
        if response.stop_reason == "refusal":
            raise LLMError("Request declined by safety classifiers")
        text_block = next(b.text for b in response.content if b.type == "text")
        if schema:
            return json.loads(text_block)
        return text_block
    except Exception as e:
        err_str = str(e).lower()
        if "rate_limit" in err_str or "429" in err_str or "overloaded" in err_str:
            raise LLMUsageLimitError(f"Anthropic API rate limit reached: {e}")
        raise LLMError(f"Anthropic API call failed: {e}")


def call_llm(
    prompt: str,
    schema: dict | None = None,
    images: list[Path | str] | None = None,
    system_prompt: str | None = None,
    backend: str | None = None,
    model: str | None = None,
    timeout: float = 120.0,
) -> dict | str:
    """Unified entry point for LLM execution across Claude Code and API backends."""
    active_backend = backend or get_configured_backend()

    if active_backend == "api":
        return call_anthropic_api(
            prompt=prompt,
            schema=schema,
            images=images,
            system_prompt=system_prompt,
            model=model,
            timeout=timeout,
        )

    # Default: claude_code (Pro plan, zero extra bill)
    # If images are provided, incorporate their paths into the prompt
    final_prompt = prompt
    if images:
        img_notes = "\n\nRefer to the following local image files for visual inspection:\n"
        for idx, img in enumerate(images):
            img_notes += f"- Image {idx + 1}: {Path(img).resolve().as_posix()}\n"
        final_prompt = f"{prompt}{img_notes}"

    return call_claude_code(
        prompt=final_prompt,
        schema=schema,
        images=images,
        system_prompt=system_prompt,
        timeout=timeout,
    )

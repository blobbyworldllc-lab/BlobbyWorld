#!/usr/bin/env python3
"""
generate_veo3_shot.py — Generate one Blobby World shot with Veo 3.1 via the
Google Gen AI (Gemini API) Python SDK, poll until done, download the result,
and record generation metadata to a JSON sidecar file.

Supports MULTIPLE API keys (e.g. one per Google account) with automatic
fallback: if the current key comes back quota-exhausted, it tries the next
key in the list. It does NOT rotate keys on content-policy rejections, bad
parameters, or other non-quota errors — those would fail identically on
every account, so retrying across keys would just waste time and risk
tripping moderation on multiple accounts for nothing.

WHY THIS EXISTS
----------------
This session does NOT have a Google AI Studio / Gemini API key configured
anywhere in its own environment (checked env vars and every uploaded file —
none found). This script is a ready-to-run scaffold. You must supply your
own key(s) before it can do anything.

REQUIREMENTS
------------
    pip install --upgrade google-genai --break-system-packages

AUTHENTICATION — choose ONE of these
--------------------------------------
(A) Multiple keys with fallback (recommended if you have several accounts):
    Create a local file, one key per line, each line optionally labeled
    "label: key" (the label is just for logging — it never leaves your
    machine and is never printed alongside the key itself). Do NOT paste
    key values into chat with an assistant; keep this file local.

        # .veo_api_keys.txt
        account-a: AQ.Ab8xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
        account-b: AQ.Cd9xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx

    Then run with --keys-file /path/to/.veo_api_keys.txt

(B) Single key via environment variable:
        export GEMINI_API_KEY="your-key-from-aistudio.google.com"

Get a key at https://aistudio.google.com/apikey (requires a Google account;
Veo 3 video generation is billed per second of output on that account/project
— check current pricing on the API pricing page before running).

USAGE
-----
    python3 generate_veo3_shot.py \\
        --prompt-file shot02_prompt.txt \\
        --reference-image /path/to/title_characters.png \\
        --duration-seconds 8 \\
        --resolution 1080p \\
        --aspect-ratio 16:9 \\
        --out-dir ./output \\
        --shot-name EP003_SHOT02 \\
        --keys-file .veo_api_keys.txt

    # Text-only (no reference image), single env-var key:
    python3 generate_veo3_shot.py --prompt-file shot02_prompt.txt --out-dir ./output

This performs exactly ONE generation per invocation — it does not loop or
retry automatically on success/failure of the *shot* itself, and it does not
spend credits until you run it with a real key. Review the printed request
summary (model, duration, resolution, aspect ratio, whether a reference
image is attached, and how many fallback keys are loaded) before it submits.
Use --dry-run first to see all of this with zero cost and zero API calls.
"""

import argparse
import datetime
import json
import mimetypes
import os
import re
import sys
import time
from pathlib import Path

DEFAULT_MODEL = "veo-3.1-generate-preview"  # confirm the exact model id in
# your AI Studio / API docs at run time — Veo model ids have changed before
# (e.g. veo-3.0-generate-001, veo-3.1-generate-preview) and may again.

POLL_INTERVAL_SECONDS = 10
POLL_TIMEOUT_SECONDS = 600  # 10 minutes; Veo 3 generations commonly take 1-6 min

# Substrings that mark a failure as "quota/billing exhausted on this account"
# rather than a real problem with the request. Only these trigger key
# fallback. Checked against both the exception's status code (if present)
# and its stringified message, case-insensitively.
QUOTA_ERROR_MARKERS = (
    "resource_exhausted",
    "quota",
    "rate limit",
    "rate_limit",
    "429",
    "insufficient",
    "billing",
)


class QuotaExhausted(Exception):
    """Raised when a key is out of quota/credits — safe to try the next key."""


def parse_args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--prompt-file", required=True, help="Path to a text file containing the full prompt.")
    p.add_argument("--reference-image", default=None, help="Optional path to a PNG/JPG identity-reference image.")
    p.add_argument("--model", default=DEFAULT_MODEL, help=f"Veo model id (default: {DEFAULT_MODEL}).")
    p.add_argument("--duration-seconds", type=int, default=8, help="Target clip duration in seconds (default: 8).")
    p.add_argument("--resolution", default="1080p", choices=["720p", "1080p"], help="Output resolution, if the model supports the choice.")
    p.add_argument("--aspect-ratio", default="16:9", choices=["16:9", "9:16"], help="Output aspect ratio.")
    p.add_argument("--negative-prompt", default=None, help="Optional negative prompt text.")
    p.add_argument("--out-dir", default="./output", help="Directory to write the downloaded video + metadata JSON.")
    p.add_argument("--shot-name", default=None, help="Label used in output filenames (default: derived from prompt file name).")
    p.add_argument("--keys-file", default=None, help="Path to a file with one API key per line (optionally 'label: key'). Enables multi-account fallback on quota exhaustion.")
    p.add_argument("--dry-run", action="store_true", help="Print the request that WOULD be sent and exit without calling the API.")
    return p.parse_args()


def load_keys(keys_file_arg):
    """Return a list of (label, key) tuples, in priority order.

    Priority: --keys-file (if given) > GEMINI_API_KEY / GOOGLE_API_KEY env var.
    Never prints key values.
    """
    keys = []

    if keys_file_arg:
        path = Path(keys_file_arg)
        if not path.exists():
            print(f"ERROR: keys file not found: {path}", file=sys.stderr)
            sys.exit(1)
        for lineno, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            if ":" in line:
                label, _, value = line.partition(":")
                label, value = label.strip(), value.strip()
            else:
                label, value = f"key-{len(keys) + 1}", line
            if not value:
                continue
            keys.append((label, value))
        if not keys:
            print(f"ERROR: keys file {path} contained no usable keys.", file=sys.stderr)
            sys.exit(1)
        return keys

    env_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if env_key:
        keys.append(("env", env_key))
    return keys


def is_quota_error(exc) -> bool:
    status = str(getattr(exc, "status", "") or getattr(exc, "code", "")).lower()
    message = str(exc).lower()
    haystack = f"{status} {message}"
    return any(marker in haystack for marker in QUOTA_ERROR_MARKERS)


def attempt_generation(api_key, model, call_kwargs):
    """Run one full generate -> poll -> return-result cycle on a single key.
    Raises QuotaExhausted if this key is out of quota/credits (safe to retry
    with the next key). Raises the original exception for anything else
    (not safe to blindly retry across accounts)."""
    from google import genai

    client = genai.Client(api_key=api_key)

    try:
        operation = client.models.generate_videos(**call_kwargs)
    except Exception as exc:
        if is_quota_error(exc):
            raise QuotaExhausted(str(exc)) from exc
        raise

    started_at = datetime.datetime.utcnow()
    print(f"Operation started: {getattr(operation, 'name', '<unknown>')}")

    elapsed = 0
    while not operation.done:
        if elapsed >= POLL_TIMEOUT_SECONDS:
            raise TimeoutError(f"timed out after {POLL_TIMEOUT_SECONDS}s waiting for generation.")
        time.sleep(POLL_INTERVAL_SECONDS)
        elapsed += POLL_INTERVAL_SECONDS
        try:
            operation = client.operations.get(operation)
        except Exception as exc:
            if is_quota_error(exc):
                raise QuotaExhausted(str(exc)) from exc
            raise
        print(f"  ... still generating ({elapsed}s elapsed)")

    finished_at = datetime.datetime.utcnow()

    if getattr(operation, "error", None):
        err = operation.error
        if is_quota_error(err):
            raise QuotaExhausted(str(err))
        raise RuntimeError(f"generation failed: {err}")

    result = operation.response
    generated_videos = getattr(result, "generated_videos", None)
    if not generated_videos:
        raise RuntimeError(f"no video returned in the operation response: {result}")

    return client, operation, generated_videos[0].video, started_at, finished_at


def main():
    args = parse_args()

    keys = load_keys(args.keys_file)
    if not keys and not args.dry_run:
        print(
            "ERROR: No API key(s) found. Either:\n"
            "  --keys-file /path/to/.veo_api_keys.txt   (one key per line, multi-account fallback)\n"
            "  export GEMINI_API_KEY=\"...\"               (single key)\n"
            "Get a key at https://aistudio.google.com/apikey\n"
            "Re-run with --dry-run to preview the request without a key.",
            file=sys.stderr,
        )
        sys.exit(1)

    prompt_path = Path(args.prompt_file)
    if not prompt_path.exists():
        print(f"ERROR: prompt file not found: {prompt_path}", file=sys.stderr)
        sys.exit(1)
    prompt_text = prompt_path.read_text(encoding="utf-8").strip()
    if not prompt_text:
        print("ERROR: prompt file is empty.", file=sys.stderr)
        sys.exit(1)

    shot_name = args.shot_name or prompt_path.stem
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    ref_image_path = None
    if args.reference_image:
        ref_image_path = Path(args.reference_image)
        if not ref_image_path.exists():
            print(f"ERROR: reference image not found: {ref_image_path}", file=sys.stderr)
            sys.exit(1)

    request_summary = {
        "model": args.model,
        "duration_seconds_requested": args.duration_seconds,
        "resolution_requested": args.resolution,
        "aspect_ratio": args.aspect_ratio,
        "negative_prompt": args.negative_prompt,
        "reference_image": str(ref_image_path) if ref_image_path else None,
        "prompt_chars": len(prompt_text),
        "prompt_preview": prompt_text[:200] + ("..." if len(prompt_text) > 200 else ""),
        "fallback_accounts_loaded": [label for label, _ in keys] if keys else [],
    }
    print("=== Request summary (review before this spends credits) ===")
    print(json.dumps(request_summary, indent=2))
    print("=============================================================")

    if args.dry_run:
        print("--dry-run set: not calling the API. Exiting.")
        return

    # Import here so --dry-run works even without the SDK installed.
    try:
        from google.genai import types
    except ImportError:
        print(
            "ERROR: google-genai SDK not installed. Run:\n"
            "  pip install --upgrade google-genai --break-system-packages",
            file=sys.stderr,
        )
        sys.exit(1)

    gen_config_kwargs = {}
    if args.negative_prompt:
        gen_config_kwargs["negative_prompt"] = args.negative_prompt
    if args.aspect_ratio:
        gen_config_kwargs["aspect_ratio"] = args.aspect_ratio
    # NOTE: exact field names (duration_seconds / resolution / etc.) are set
    # by whatever google-genai version you install — print(dir(types.GenerateVideosConfig))
    # or check the current SDK reference if the API rejects a field name below.
    if args.duration_seconds:
        gen_config_kwargs["duration_seconds"] = args.duration_seconds
    if args.resolution:
        gen_config_kwargs["resolution"] = args.resolution

    video_config = types.GenerateVideosConfig(**gen_config_kwargs) if gen_config_kwargs else None

    call_kwargs = {
        "model": args.model,
        "prompt": prompt_text,
    }
    if video_config is not None:
        call_kwargs["config"] = video_config

    if ref_image_path:
        mime_type = mimetypes.guess_type(str(ref_image_path))[0] or "image/png"
        image_bytes = ref_image_path.read_bytes()
        call_kwargs["image"] = types.Image(image_bytes=image_bytes, mime_type=mime_type)

    print(f"Submitting generation for shot '{shot_name}' ...")

    used_label = None
    client = operation = video = started_at = finished_at = None
    last_error = None

    for label, key in keys:
        print(f"--- Trying account '{label}' ---")
        try:
            client, operation, video, started_at, finished_at = attempt_generation(key, args.model, call_kwargs)
            used_label = label
            break
        except QuotaExhausted as exc:
            print(f"  Account '{label}' is quota-exhausted, trying next key if any. ({exc})", file=sys.stderr)
            last_error = exc
            continue
        except Exception as exc:
            # Non-quota failure: do NOT rotate keys, this would fail the
            # same way on every account.
            print(f"ERROR: generation failed on account '{label}' (not a quota issue, not retrying other keys): {exc}", file=sys.stderr)
            sys.exit(1)

    if used_label is None:
        print(f"ERROR: all {len(keys)} account(s) are quota-exhausted. Last error: {last_error}", file=sys.stderr)
        sys.exit(1)

    timestamp = started_at.strftime("%Y%m%d_%H%M%S")
    out_video_path = out_dir / f"{shot_name}_{timestamp}.mp4"

    client.files.download(file=video)
    video.save(str(out_video_path))

    metadata = {
        "shot_name": shot_name,
        "model": args.model,
        "account_used_label": used_label,
        "accounts_configured": [label for label, _ in keys],
        "request": request_summary,
        "started_at_utc": started_at.isoformat() + "Z",
        "finished_at_utc": finished_at.isoformat() + "Z",
        "duration_wall_clock_seconds": (finished_at - started_at).total_seconds(),
        "output_video_path": str(out_video_path),
        "operation_name": getattr(operation, "name", None),
    }
    meta_path = out_dir / f"{shot_name}_{timestamp}.metadata.json"
    meta_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    print(f"Done (account used: {used_label}). Video saved to: {out_video_path}")
    print(f"Metadata saved to: {meta_path}")
    print("Next step: actually open and inspect the video before treating this as PASS.")


if __name__ == "__main__":
    main()

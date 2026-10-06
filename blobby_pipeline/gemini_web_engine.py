"""
gemini_web_engine.py — Gemini web (Veo) clip bridge via Playwright
==================================================================
Drives gemini.google.com in a browser to request a video clip, download it, and run it through
the quality gate.

Notes
-----
* Uses a DEDICATED browser profile (default: <repo>/.browser_profile/gemini, git-ignored), never your
  everyday Chrome profile, which is locked while Chrome is open. Sign in once with:
      python gemini_web_engine.py --login
* Automating the consumer Gemini UI is brittle (selectors change) and may be restricted by Google's
  terms of service; prefer the official API where possible. Use at your own risk.
* Env overrides: GEMINI_PROFILE_DIR, GEMINI_BROWSER_CHANNEL (default "chrome"; "" = bundled
  Chromium), GEMINI_HEADLESS=1.
"""

import asyncio
import base64
import os
import sys
import time
from pathlib import Path

try:
    from blobby_pipeline.quality_gate import quality_gate
except ImportError:  # run from inside blobby_pipeline/ (the pipeline's flat-import convention)
    from quality_gate import quality_gate

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SCRIPT_DIR.parent
DEFAULT_PROFILE_DIR = PROJECT_DIR / ".browser_profile" / "gemini"
GEMINI_URL = "https://gemini.google.com/app"

INPUT_SELECTOR = "rich-textarea div[contenteditable='true'], div[contenteditable='true'], textarea"
VIDEO_SELECTOR = "video"


class GeminiEngineError(RuntimeError):
    """Raised for any failure to obtain a clip; nothing is silently swallowed."""


def _looks_like_mp4(path: Path) -> bool:
    try:
        with open(path, "rb") as f:
            head = f.read(12)
        return len(head) >= 12 and head[4:8] == b"ftyp"
    except OSError:
        return False


class GeminiWebEngine:
    def __init__(self, user_data_dir: str = None, output_dir: str = None):
        self.user_data_dir = Path(user_data_dir or os.getenv("GEMINI_PROFILE_DIR") or DEFAULT_PROFILE_DIR)
        self.output_dir = Path(output_dir) if output_dir else PROJECT_DIR / "output" / "Episode 3" / "raw_clips"
        self.channel = os.getenv("GEMINI_BROWSER_CHANNEL", "chrome") or None
        self.headless = os.getenv("GEMINI_HEADLESS", "0") == "1"

    async def _launch(self, p, headless: bool):
        self.user_data_dir.mkdir(parents=True, exist_ok=True)
        return await p.chromium.launch_persistent_context(
            user_data_dir=str(self.user_data_dir),
            channel=self.channel,
            headless=headless,
            accept_downloads=True,
            ignore_default_args=["--disable-component-update"],
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
            ],
        )

    async def login(self):
        """Opens a visible browser so you can sign in once; the profile is reused afterwards."""
        from playwright.async_api import async_playwright
        async with async_playwright() as p:
            context = await self._launch(p, headless=False)
            page = context.pages[0] if context.pages else await context.new_page()
            await page.goto(GEMINI_URL)
            input("Sign in to Google in the opened browser, then press Enter here to save the session...")
            await context.close()

    @staticmethod
    async def _save_video(page, context, video_elem, out_path: Path):
        """Fetches the video bytes with the page's own cookies (plain urlretrieve is unauthenticated)."""
        src = await video_elem.get_attribute("src")
        if not src:
            src = await video_elem.evaluate("v => (v.querySelector('source') || {}).src || v.currentSrc || ''")
        if not src:
            raise GeminiEngineError("Video element has no source URL.")

        if src.startswith("blob:"):
            b64 = await page.evaluate(
                """async (u) => {
                    const buf = await (await fetch(u)).arrayBuffer();
                    let bin = '', bytes = new Uint8Array(buf);
                    for (let i = 0; i < bytes.length; i += 0x8000)
                        bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
                    return btoa(bin);
                }""",
                src,
            )
            out_path.write_bytes(base64.b64decode(b64))
        elif src.startswith("http"):
            resp = await context.request.get(src)
            if not resp.ok:
                raise GeminiEngineError(f"Video download failed: HTTP {resp.status}")
            out_path.write_bytes(await resp.body())
        else:
            raise GeminiEngineError(f"Unsupported video source: {src[:60]}")

    async def generate_3d_clip(self, raw_prompt: str, clip_name: str, timeout_seconds: int = 300,
                               expect_emerald: bool = False) -> str:
        """
        Returns the saved clip path. Raises ValueError if the pre-flight gate rejects the prompt,
        GeminiEngineError for automation/download failures, and returns "" if the clip is
        downloaded but rejected by the post-flight audit (the file is kept as *.rejected.mp4).
        """
        passed, msg, enriched_prompt = quality_gate.pre_flight_prompt_check(raw_prompt)
        if not passed:
            raise ValueError(f"Quality Gate Rejected Prompt: {msg}")
        print(f"[*] Pre-flight Gate Passed: {msg}")

        from playwright.async_api import async_playwright

        self.output_dir.mkdir(parents=True, exist_ok=True)
        out_path = self.output_dir / f"{clip_name}.mp4"
        tmp_path = self.output_dir / f"{clip_name}.part"
        for stale in (out_path, tmp_path):  # never mistake a previous run's clip for this one
            if stale.exists():
                stale.unlink()

        async with async_playwright() as p:
            context = await self._launch(p, headless=self.headless)
            try:
                page = context.pages[0] if context.pages else await context.new_page()
                await page.goto(GEMINI_URL, wait_until="domcontentloaded", timeout=30000)

                if "accounts.google.com" in page.url:
                    raise GeminiEngineError("Not signed in. Run: python gemini_web_engine.py --login")

                try:
                    input_elem = await page.wait_for_selector(INPUT_SELECTOR, timeout=20000)
                except Exception:
                    raise GeminiEngineError("Could not find the Gemini chat input box (UI may have changed).")

                videos_before = await page.locator(VIDEO_SELECTOR).count()
                print("[*] Submitting video generation prompt...")
                await input_elem.click()
                await input_elem.fill(f"Generate a video: {enriched_prompt}")
                await page.keyboard.press("Enter")

                print(f"[*] Waiting up to {timeout_seconds}s for the new video...")
                deadline = time.time() + timeout_seconds
                video_elem = None
                while time.time() < deadline:
                    if await page.locator(VIDEO_SELECTOR).count() > videos_before:
                        video_elem = page.locator(VIDEO_SELECTOR).last
                        break
                    await asyncio.sleep(5)
                if video_elem is None:
                    raise GeminiEngineError(f"No new video appeared within {timeout_seconds}s.")

                await self._save_video(page, context, await video_elem.element_handle(), tmp_path)
            finally:
                await context.close()

        if not _looks_like_mp4(tmp_path):
            tmp_path.unlink(missing_ok=True)
            raise GeminiEngineError("Downloaded file is not a valid MP4 (likely an error page).")
        tmp_path.rename(out_path)
        print(f"[*] Saved generated clip: {out_path}")

        ok, vmsg = quality_gate.post_flight_visual_check(str(out_path), expect_emerald=expect_emerald)
        print(f"[*] Post-Flight Audit: {ok} — {vmsg}")
        if ok:
            return str(out_path)
        rejected = out_path.with_suffix(".rejected.mp4")
        out_path.replace(rejected)
        return ""


gemini_web_engine = GeminiWebEngine()

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Gemini Web Engine Video Clip Generator")
    parser.add_argument("--login", action="store_true", help="Launch visible browser for login")
    parser.add_argument("--clip", type=str, default="zoombot_scene_1_test", help="Clip output name")
    parser.add_argument("prompt", nargs="?", default="Herpet lifts the toy chest lid and toys erupt like a volcano, Mom ducks, bright cozy playroom, original 3D cartoon animation, 4K, kid-friendly", help="Video generation prompt")
    args = parser.parse_args()

    if args.login:
        asyncio.run(gemini_web_engine.login())
    else:
        print(f"[*] Generating clip: {args.clip}")
        result = asyncio.run(gemini_web_engine.generate_3d_clip(args.prompt, args.clip))
        print(f"[*] Result: {result or 'REJECTED'}")


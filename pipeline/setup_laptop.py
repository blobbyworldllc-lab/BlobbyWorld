"""
One-command laptop setup and health check for the Blobby World pipeline.

    python pipeline/setup_laptop.py

Checks everything the pipeline needs and fixes what it can by itself:
gets the latest code, installs missing Python packages and ffmpeg/Claude
Code where a package manager is available, creates the Muse bridge
folders, schedules the daily analytics run. It only stops for the steps a
person has to do in a browser (Claude and YouTube sign-ins), and opens
those for you. Ends with one short list, saved to setup_status.json and
sent to your Telegram.

Safe to re-run any time; anything already fine is left alone.
  --check   report only, change nothing
"""

import argparse
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).parent
ROOT = BASE.parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

PY_PACKAGES = {  # import name -> pip name
    "numpy": "numpy", "PIL": "pillow", "requests": "requests", "dotenv": "python-dotenv",
    "googleapiclient": "google-api-python-client", "google_auth_oauthlib": "google-auth-oauthlib",
    "google.auth": "google-auth", "edge_tts": "edge-tts",
    "playwright": "playwright",  # song.py reads Gemini song links (uses Edge if no Chromium)
}
ANALYTICS_SCOPE = "https://www.googleapis.com/auth/yt-analytics.readonly"
MUSE_MESSAGE = ("Yes, install the watcher. Process character_corrections + muse_instructions "
                "first (save to intermuse_context), then generate. Viv is a 6-year-old boy, not a "
                "toddler. Please sync inbox/ and outbox/ with my laptop folder: {bridge}\n"
                "One question, answer in the bridge README: Can you render clips natively in 4K "
                "(3840x2160)? If yes, do that for every job.")

WINDOWS = platform.system() == "Windows"


class Report:
    def __init__(self):
        self.rows = []

    def add(self, name, state, detail=""):
        self.rows.append({"check": name, "state": state, "detail": detail})
        mark = {"ok": "OK   ", "fixed": "FIXED", "you": "YOU  ", "info": "INFO "}[state]
        print(f"[{mark}] {name}" + (f": {detail}" if detail else ""))

    def needs_you(self):
        return [r for r in self.rows if r["state"] == "you"]


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def check_git(r: Report, fix: bool):
    if not (ROOT / ".git").exists():
        return r.add("Latest code", "info", "not a git checkout")
    branch = run(["git", "-C", str(ROOT), "rev-parse", "--abbrev-ref", "HEAD"]).stdout.strip()
    run(["git", "-C", str(ROOT), "fetch", "-q", "origin", "main"])
    behind = run(["git", "-C", str(ROOT), "rev-list", "--count", "HEAD..origin/main"]).stdout.strip()
    if behind in ("", "0"):
        return r.add("Latest code", "ok", f"on {branch}")
    if fix and branch == "main":
        out = run(["git", "-C", str(ROOT), "pull", "--ff-only", "origin", "main"])
        if out.returncode == 0:
            return r.add("Latest code", "fixed", f"pulled {behind} new commit(s)")
    r.add("Latest code", "you", f"{behind} commit(s) behind main on branch {branch}: "
          "run `git checkout main && git pull` (local changes block an automatic pull)")


def check_python(r: Report, fix: bool):
    missing = [pip for mod, pip in PY_PACKAGES.items() if importlib.util.find_spec(mod.split(".")[0]) is None]
    if not missing:
        return r.add("Python packages", "ok")
    if fix:
        out = run([sys.executable, "-m", "pip", "install", "-q", *missing])
        if out.returncode == 0:
            return r.add("Python packages", "fixed", "installed " + ", ".join(missing))
    r.add("Python packages", "you", "pip install " + " ".join(missing))


def check_ffmpeg(r: Report, fix: bool):
    if shutil.which("ffmpeg") and shutil.which("ffprobe"):
        return r.add("ffmpeg", "ok")
    if fix and WINDOWS and shutil.which("winget"):
        out = run(["winget", "install", "-e", "--id", "Gyan.FFmpeg", "--accept-source-agreements",
                   "--accept-package-agreements"])
        if out.returncode == 0:
            return r.add("ffmpeg", "fixed", "installed with winget; open a new terminal to use it")
    r.add("ffmpeg", "you", "install ffmpeg and add it to PATH")


SIGN_IN_COOLDOWN_SECONDS = 3600


def sign_in_allowed(name: str, now: float | None = None) -> bool:
    """A browser sign-in page may be opened at most once an hour per service. A loop that re-runs setup
    (an agent, a scheduled task) used to open a new Claude sign-in tab every few seconds; now the second
    attempt is refused until the cooldown ends, and the stamp survives restarts."""
    import time
    now = time.time() if now is None else now
    stamp = ROOT / f".signin_{name}_opened"
    try:
        if now - float(stamp.read_text().strip()) < SIGN_IN_COOLDOWN_SECONDS:
            return False
    except (OSError, ValueError):
        pass
    try:
        stamp.write_text(str(now))
    except OSError:
        return False  # cannot record the attempt: do not risk opening it again and again
    return True


def check_claude(r: Report, fix: bool, interactive: bool):
    exe = shutil.which("claude")
    if not exe and fix and shutil.which("npm"):
        run(["npm", "install", "-g", "@anthropic-ai/claude-code"], shell=WINDOWS)
        exe = shutil.which("claude")
    if not exe:
        return r.add("Claude Code (AI on your Pro plan)", "you",
                     "install Claude Code from claude.com/claude-code")
    status = run([exe, "auth", "status"], shell=WINDOWS)
    try:
        logged_in = json.loads(status.stdout or "{}").get("loggedIn")
    except json.JSONDecodeError:
        logged_in = False
    if logged_in:
        return r.add("Claude Code (AI on your Pro plan)", "ok", "signed in")
    if fix and interactive and not sign_in_allowed("claude"):
        return r.add("Claude Code (AI on your Pro plan)", "you",
                     "the Claude sign-in page was opened less than an hour ago; finish it in that browser tab "
                     "(setup never opens it again before then)")
    if fix and interactive:
        print("    Opening the Claude sign-in in your browser...")
        subprocess.run([exe, "auth", "login"], shell=WINDOWS,
                       **({"creationflags": 0} if WINDOWS else {}))  # interactive: keep its window
        status = run([exe, "auth", "status"], shell=WINDOWS)
        if '"loggedIn": true' in status.stdout:
            return r.add("Claude Code (AI on your Pro plan)", "fixed", "signed in")
    r.add("Claude Code (AI on your Pro plan)", "you", "run `claude auth login` and sign in with your Pro account")


ENV_FILE = ROOT / "blobby_pipeline" / ".env"


def _read_env_file(path: Path) -> dict:
    """KEY=VALUE lines of a .env file, read without python-dotenv so the
    override below never silently depends on an optional package."""
    out = {}
    if not Path(path).is_file():
        return out
    for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.removeprefix("export ").split("=", 1)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        elif " #" in value:
            value = value.split(" #", 1)[0].rstrip()
        out[key.strip()] = value
    return out


def _env():
    # Blobby World .env must ALWAYS override system env (hard rule: never send to other bots)
    blobby_env = {k: v for k, v in _read_env_file(ENV_FILE).items() if v}
    return {**os.environ, **blobby_env}


def check_telegram(r: Report) -> tuple[str | None, str | None]:
    env = _env()
    token, chat = env.get("TELEGRAM_BOT_TOKEN"), env.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        r.add("Telegram approvals", "you", "add TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID to blobby_pipeline/.env")
        return None, None
    try:
        import requests
        ok = requests.get(f"https://api.telegram.org/bot{token}/getMe", timeout=15).json().get("ok")
    except Exception as e:
        ok = False
        r.add("Telegram approvals", "you", f"could not reach Telegram ({e})")
        return None, None
    if not ok:
        r.add("Telegram approvals", "you", "TELEGRAM_BOT_TOKEN is not valid: get a new one from @BotFather")
        return None, None
    r.add("Telegram approvals", "ok")
    return token, chat


def check_youtube(r: Report, fix: bool, interactive: bool):
    token = ROOT / "blobby_pipeline" / "token.json"
    secrets = ROOT / "blobby_pipeline" / "client_secrets.json"
    scopes = json.loads(token.read_text(encoding="utf-8")).get("scopes", []) if token.exists() else []
    if token.exists() and ANALYTICS_SCOPE in scopes:
        return r.add("YouTube sign-in (upload + analytics)", "ok")
    if not secrets.exists():
        return r.add("YouTube sign-in (upload + analytics)", "you",
                     "blobby_pipeline/client_secrets.json is missing (Google Cloud OAuth client)")
    if fix and interactive and not sign_in_allowed("youtube"):
        return r.add("YouTube sign-in (upload + analytics)", "you",
                     "the YouTube sign-in page was opened less than an hour ago; finish it in that browser tab")
    if fix and interactive:
        print("    Opening the YouTube sign-in: choose the Blobby World channel (blobbyworldllc@gmail.com)...")
        subprocess.run([sys.executable, str(ROOT / "blobby_pipeline" / "auth_youtube.py")])
        scopes = json.loads(token.read_text(encoding="utf-8")).get("scopes", []) if token.exists() else []
        if ANALYTICS_SCOPE in scopes:
            return r.add("YouTube sign-in (upload + analytics)", "fixed", "signed in")
    r.add("YouTube sign-in (upload + analytics)", "you",
          "run python blobby_pipeline/auth_youtube.py and choose blobbyworldllc@gmail.com")


def check_bridge(r: Report, fix: bool) -> Path:
    import muse_accounts
    import muse_bridge
    bridge = muse_bridge.bridge_dir()
    many = len([a for a in muse_accounts.accounts() if a.enabled]) > 1
    for acct in muse_accounts.accounts():
        if not acct.enabled:
            continue
        label = f"Muse bridge folder ({acct.name})" if many else "Muse bridge folder"
        folder = acct.bridge_dir
        if fix:
            for sub in ("inbox", "outbox", "done", "assets"):
                (folder / sub).mkdir(parents=True, exist_ok=True)
        if not folder.exists():
            r.add(label, "you", f"create {folder}")
            continue
        results = sorted((folder / "outbox").glob("*/result.json"), key=lambda p: p.stat().st_mtime)
        if results:
            r.add(label, "ok", f"{folder} (last Muse result: {results[-1].parent.name})")
        else:
            r.add(label, "you", f"{folder} exists but Muse has never written to it: paste that account's "
                  f"setup message into its Muse chat once (python pipeline/muse_accounts.py setup {acct.name})")
    return bridge


def check_screenshots(r: Report):
    import canon
    folder = ROOT / "branding" / "characters"
    have, missing = [], []
    for key, entry in canon.BIBLE["characters"].items():
        names = [key] + [canon._key(a) for a in entry.get("aliases", [])]
        n = sum(len([p for p in (folder / k).glob("*") if p.suffix.lower() in (".png", ".jpg", ".jpeg")])
                for k in names if (folder / k).is_dir())
        (have if n else missing).append(entry["name"])
    if not missing:
        return r.add("Character screenshots for QA", "ok")
    r.add("Character screenshots for QA", "info",
          f"none yet for {', '.join(missing)} (optional: QA uses written checklists until Anusha's "
          f"screenshots are in branding/characters/<name>/)")


def check_upscaler(r: Report, fix: bool):
    import upscale
    name = "AI upscaler (sharper 4K)"
    engine = upscale.find_engine()
    if not engine and fix and WINDOWS:
        import io
        import zipfile
        try:
            import requests
            data = requests.get(upscale.WINDOWS_ZIP, timeout=300).content
            upscale.TOOLS_DIR.mkdir(parents=True, exist_ok=True)
            zipfile.ZipFile(io.BytesIO(data)).extractall(upscale.TOOLS_DIR)
            engine = upscale.find_engine()
        except Exception as e:
            return r.add(name, "info", f"could not download Real-ESRGAN ({e}); episodes use a "
                         "sharpened resize until it is in tools/realesrgan/")
    if not engine:
        return r.add(name, "info", "Real-ESRGAN not installed; episodes use a sharpened resize")
    problem = upscale.self_test(engine)
    if problem:
        return r.add(name, "info", f"installed but cannot use the GPU ({problem}); "
                     "update the graphics driver for sharper 4K")
    try:  # a 2-minute episode of 1080p Muse clips, x2 to 4K
        minutes = upscale.seconds_per_frame(engine, 1920, 1080, 2) * 120 * 30 / 60
    except upscale.UpscaleFailed as e:
        return r.add(name, "info", str(e))
    import assemble_episode
    limit = assemble_episode.settings()["upscale_max_minutes"]
    if minutes > limit:
        return r.add(name, "info", f"this GPU needs about {minutes:.0f} min per episode (limit {limit}); "
                     "episodes use the sharpened resize instead")
    r.add(name, "ok", f"about {minutes:.0f} min per episode on this GPU")


def check_writers_room(r: Report):
    import writers_room
    try:
        import urllib.request
        url = os.environ.get("BRIDGE_SERVER_URL") or writers_room.settings()["bridge_url"]
        with urllib.request.urlopen(f"{url}/health", timeout=5) as resp:
            ok = json.loads(resp.read().decode("utf-8")).get("status") == "ok"
    except Exception:
        ok = False
    if ok:
        r.add("ChatGPT writers' room", "ok", "chatgpt-integration bridge is running")
    else:
        r.add("ChatGPT writers' room", "info", "chatgpt-integration bridge not running; scripts are "
              "written and reviewed by Claude only until it is")


def check_encoder(r: Report):
    import encoding
    enc = encoding.pick()
    if enc in encoding.HARDWARE:
        r.add("Video encoder", "ok", f"hardware ({enc}): fast, leaves the processor free")
    else:
        r.add("Video encoder", "info", "processor (libx264): no working hardware encoder found; "
              "renders take longer")


def task_target(query_output: str) -> str:
    """The 'Task To Run' line of `schtasks /Query /V /FO LIST`."""
    for line in query_output.splitlines():
        if line.lower().startswith("task to run:"):
            return line.split(":", 1)[1].strip()
    return ""


def target_is_broken(target: str) -> bool:
    """A task whose program is missing or mangled (a quote left as \\" gives \\C:\\...\\python.exe\\\\)."""
    exe = target.strip()
    if exe.startswith('"'):
        exe = exe[1:].split('"', 1)[0]
    else:
        exe = exe.split(" ")[0] if not Path(exe).exists() else exe
    return not exe or exe.startswith("\\") or exe.endswith("\\") or '\\"' in target or not Path(exe).exists()


def analytics_launcher() -> Path:
    """A one-line .cmd that holds the quoted command: schtasks mangles quotes passed on its own
    command line (the task target became \\C:\\...\\python.exe\\\\), so it is given only this plain path."""
    cmd = ROOT / "run_analytics.cmd"
    cmd.write_text(f'@echo off\r\n"{sys.executable}" "{BASE / "analytics.py"}" >> "{ROOT / "analytics_task.log"}" 2>&1\r\n',
                   encoding="utf-8")
    return cmd


def schedule_analytics(r: Report, fix: bool):
    task = "BlobbyWorldAnalytics"
    if not WINDOWS:
        return r.add("Daily analytics run", "info",
                     f"add to crontab: 0 9 * * * {sys.executable} {BASE / 'analytics.py'}")
    query = run(["schtasks", "/Query", "/TN", task, "/V", "/FO", "LIST"])
    exists = query.returncode == 0
    if exists and not target_is_broken(task_target(query.stdout or "")):
        return r.add("Daily analytics run", "ok", "scheduled")
    if fix:
        launcher = analytics_launcher()
        out = run(["schtasks", "/Create", "/SC", "DAILY", "/ST", "09:07", "/TN", task, "/TR", str(launcher), "/F"])
        if out.returncode == 0:
            return r.add("Daily analytics run", "fixed",
                         ("repaired: its program was missing; " if exists else "") + "scheduled every day at 09:07")
    r.add("Daily analytics run", "you", f"schedule `{ROOT / 'run_analytics.cmd'}` daily (setup_laptop.py writes it)")


def main():
    ap = argparse.ArgumentParser(description="Blobby World laptop setup")
    ap.add_argument("--check", action="store_true", help="report only, change nothing")
    ap.add_argument("--no-browser", action="store_true", help="skip sign-ins that open a browser")
    args = ap.parse_args()
    fix, interactive = not args.check, not args.check and not args.no_browser and sys.stdin.isatty()

    r = Report()
    check_git(r, fix)
    check_python(r, fix)
    check_ffmpeg(r, fix)
    check_claude(r, fix, interactive)
    token, chat = check_telegram(r)
    check_youtube(r, fix, interactive)
    bridge = check_bridge(r, fix)
    check_screenshots(r)
    check_writers_room(r)
    check_encoder(r)
    check_upscaler(r, fix)
    schedule_analytics(r, fix)

    todo = r.needs_you()
    lines = [f"- {t['check']}: {t['detail']}" for t in todo]
    if any(t["check"] == "Muse bridge folder" for t in todo):  # one account: the message is below
        lines.append("\nMessage for Muse (paste once):\n" + MUSE_MESSAGE.format(bridge=bridge))
    summary = ("Blobby World setup: all set." if not todo else
               f"Blobby World setup: {len(todo)} thing(s) only you can do:\n" + "\n".join(lines))
    print("\n" + summary)
    (ROOT / "setup_status.json").write_text(json.dumps({"rows": r.rows, "summary": summary}, indent=2),
                                            encoding="utf-8")
    if token and chat:
        try:
            import requests
            requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                          json={"chat_id": chat, "text": summary[:4000]}, timeout=15)
        except Exception:
            pass
    sys.exit(1 if todo else 0)


if __name__ == "__main__":
    main()

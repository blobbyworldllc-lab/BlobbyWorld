"""
The weekly batch, run unattended on the VM (cron, Sunday morning Eastern).

  run      Pick the week due (weekly_plan.json: upload day within the next 7 days),
           render the compilation with ffmpeg from the media library (each song,
           then a sing-along version with burned-in words), filled from the rest
           of the library to 25-40 minutes, upload the compilation, the week's new
           song and its Shorts as PRIVATE + made for kids, and write a short report.
           Sing-along words come from a hand-made .srt, or are heard from the song
           itself the first time (make_lyrics.py, faster-whisper).
  release  Make an approved week public. Needs --approved-by: nothing goes public
           without the owner's approval (pipeline/upload_policy.py).
  status   Print what each week has uploaded and released.

The new songs themselves are made on the laptop (Muse); this job never calls a
model. Song files reach the VM through pipeline/push_media.py (a private GitHub
release that the deploy workflow copies to the VM).

Every finished step is saved in <data>/weekly_state.json, so a re-run carries on
and never uploads anything twice. Work files are deleted after the uploads.

Data folder: $BLOBBY_DATA (VM: /home/opc/blobbyworld-data), holding
  media/song--<slug>.mp4      a finished song (episode master)
  media/song--<slug>.srt      optional hand-made words for its sing-along version
  media/song--<slug>.auto.srt words heard from the song (made here when there is no .srt)
  media/week<N>--short_<k>.mp4  optional Shorts for week N's new song
  token.json                  the YouTube sign-in (written by the deploy)
  weekly_state.json, reports/week<N>.md

Usage:
  python pipeline/weekly_run.py run [--week N] [--dry-run]
  python pipeline/weekly_run.py release --week N --approved-by vijay
  python pipeline/weekly_run.py status
"""

from __future__ import annotations  # the VM may run Python 3.9

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

BASE = Path(__file__).parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import upload_policy  # noqa: E402

ROOT = BASE.parent
PLAN_FILE = BASE / "weekly_plan.json"
SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube"]
CATEGORY = "27"
TAGS = ["kids songs", "nursery rhymes", "preschool songs", "songs for kids",
        "toddler learning", "sing along", "Blobby World"]
MIN_FREE_GB = 5


class WeeklyStop(Exception):
    """The run cannot go on; the message says why (it goes in the report)."""


# --------------------------------------------------------------------------
# files
# --------------------------------------------------------------------------

def data_dir() -> Path:
    return Path(os.environ.get("BLOBBY_DATA") or ROOT / "weekly_data")


def load_plan(path: Path = PLAN_FILE) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _read(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def pick_week(plan: dict, today: date, state: dict) -> dict | None:
    """The first week whose upload day is today or within the next 7 days and
    whose batch is not finished yet."""
    for w in plan["weeks"]:
        up = date.fromisoformat(w["upload"])
        if today <= up <= today + timedelta(days=7) and not state.get(f"week{w['week']}", {}).get("completed_at"):
            return w
    return None


def week_by_number(plan: dict, n: int) -> dict:
    for w in plan["weeks"]:
        if w["week"] == n:
            return w
    raise WeeklyStop(f"week {n} is not in weekly_plan.json")


def today_eastern(plan: dict) -> date:
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo(plan.get("timezone", "America/New_York"))).date()
    except Exception:
        return datetime.now(timezone.utc).date()


# --------------------------------------------------------------------------
# ffmpeg
# --------------------------------------------------------------------------

def ffmpeg_exe() -> str:
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        raise WeeklyStop("ffmpeg is not installed (system ffmpeg or pip imageio-ffmpeg)")


def _nice() -> list[str]:
    return ["nice", "-n", "19"] if shutil.which("nice") else []


def probe(path: Path) -> dict:
    """Duration in seconds and whether there is an audio stream (from ffmpeg -i)."""
    out = subprocess.run([ffmpeg_exe(), "-hide_banner", "-i", str(path)],
                         capture_output=True, text=True, errors="replace").stderr
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", out)
    if not m:
        raise WeeklyStop(f"cannot read {path.name}")
    h, mi, s = m.groups()
    return {"seconds": int(h) * 3600 + int(mi) * 60 + float(s), "audio": " Audio:" in out}


def _srt_filter_path(p: Path) -> str:
    # the subtitles filter needs ':' and '\' escaped, and quotes around the path
    return str(p).replace("\\", "/").replace(":", r"\:").replace("'", r"\'")


def normalize(src: Path, dst: Path, srt: Path | None = None, threads: int = 2) -> None:
    """One part of the compilation: 1920x1080, 30 fps, AAC stereo, same codec
    settings for every part so they join without re-encoding."""
    info = probe(src)
    vf = ("scale=1920:1080:force_original_aspect_ratio=decrease,"
          "pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=black,fps=30,format=yuv420p,setsar=1")
    if srt:
        vf += (f",subtitles='{_srt_filter_path(srt)}':force_style="
               "'FontName=DejaVu Sans,FontSize=34,Bold=1,Outline=3,MarginV=60'")
    cmd = _nice() + [ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y", "-i", str(src)]
    if not info["audio"]:
        cmd += ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
    cmd += ["-map", "0:v:0", "-map", "0:a:0" if info["audio"] else "1:a:0", "-vf", vf,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-threads", str(threads),
            "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2",
            "-t", f"{info['seconds']:.3f}", "-movflags", "+faststart", str(dst)]
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    if r.returncode != 0 or not dst.exists():
        raise WeeklyStop(f"ffmpeg failed on {src.name}: {r.stderr.strip()[-400:]}")


def concat(parts: list[Path], dst: Path) -> None:
    listing = dst.with_suffix(".txt")
    listing.write_text("".join(f"file '{p.as_posix()}'\n" for p in parts), encoding="utf-8")
    r = subprocess.run(_nice() + [ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y",
                                  "-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy",
                                  "-movflags", "+faststart", str(dst)],
                       capture_output=True, text=True, errors="replace")
    if r.returncode != 0 or not dst.exists():
        raise WeeklyStop(f"joining the compilation failed: {r.stderr.strip()[-400:]}")


def thumbnail(video: Path, dst: Path, at: float = 3.0) -> Path:
    r = subprocess.run([ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y", "-ss", f"{at:.2f}",
                        "-i", str(video), "-frames:v", "1", "-vf", "scale=1280:720", "-q:v", "3", str(dst)],
                       capture_output=True, text=True, errors="replace")
    if r.returncode != 0 or not dst.exists():
        raise WeeklyStop(f"thumbnail failed: {r.stderr.strip()[-300:]}")
    return dst


def stamp(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


# --------------------------------------------------------------------------
# the compilation
# --------------------------------------------------------------------------

def song_files(media: Path, slug: str) -> tuple[Path | None, Path | None]:
    """The song and its words: a hand-made .srt wins over the automatic .auto.srt."""
    mp4 = media / f"song--{slug}.mp4"
    srt = next((p for p in (media / f"song--{slug}.srt", media / f"song--{slug}.auto.srt") if p.exists()), None)
    return (mp4 if mp4.exists() else None), srt


def ensure_lyrics(slugs: list[str], media: Path, transcriber=None) -> dict:
    """Make the automatic sing-along words for each song that has none yet.
    Returns {slug: "made" | "hand-made" | "automatic" | "<why not>"}. A song that
    gave no usable words is not tried again until its file changes."""
    import make_lyrics
    transcriber = transcriber or make_lyrics.transcribe
    result = {}
    for slug in dict.fromkeys(slugs):
        mp4 = media / f"song--{slug}.mp4"
        if not mp4.exists():
            continue
        if (media / f"song--{slug}.srt").exists():
            result[slug] = "hand-made"
            continue
        auto = media / f"song--{slug}.auto.srt"
        if auto.exists() and auto.stat().st_mtime >= mp4.stat().st_mtime:
            result[slug] = "automatic"
            continue
        skip = media / f"song--{slug}.nolyrics.txt"
        if skip.exists() and skip.stat().st_mtime >= mp4.stat().st_mtime:
            result[slug] = skip.read_text(encoding="utf-8").strip()
            continue
        try:
            make_lyrics.make(mp4, auto, transcriber)
            skip.unlink(missing_ok=True)
            result[slug] = "made"
        except make_lyrics.LyricsProblem as e:
            if "not installed" not in str(e):
                skip.write_text(str(e), encoding="utf-8")
            result[slug] = str(e)
    return result


def compilation_order(week: dict, plan: dict, media: Path) -> tuple[list[tuple], list[str]]:
    """Which parts go in, in order: (slug, label, words file, seconds).

    The week's own songs come first, each sung and then as a sing-along. If that
    is shorter than min_minutes, more songs from the library are added (the
    week's "fill" list first, then the rest), then the new song once more, until
    the target is reached. Nothing is added that would pass max_minutes."""
    lo, hi = plan.get("min_minutes", 25) * 60, plan.get("max_minutes", 40) * 60
    order, missing, used, t = [], [], set(), 0.0
    secs = {}

    def length(slug, mp4):
        if slug not in secs:
            secs[slug] = probe(mp4)["seconds"]
        return secs[slug]

    def add(slug, filler):
        nonlocal t
        mp4, srt = song_files(media, slug)
        if not mp4:
            if not filler:
                missing.append(slug)
            return
        d = length(slug, mp4)
        for label, words in [("", None)] + ([(" (Sing-Along)", srt)] if srt else []):
            if filler and t >= lo:
                break
            if t + d > hi:
                continue
            order.append((slug, label, words, d))
            t += d
        used.add(slug)

    for slug in week["compilation"]["songs"]:
        add(slug, filler=False)
    later = {w["new_song"] for w in plan["weeks"] if w["week"] > week["week"]}
    if t < lo:
        for slug in list(week["compilation"].get("fill", [])) + list(plan["songs"]):
            if t >= lo:
                break
            if slug not in used and slug not in later:
                add(slug, filler=True)
    new = week["new_song"]
    mp4, _ = song_files(media, new)
    if t < lo and mp4 and t + length(new, mp4) <= hi:
        order.append((new, " (One More Time!)", None, secs[new]))
    return order, missing


def build_compilation(week: dict, plan: dict, media: Path, work: Path) -> dict:
    """Render the compilation. Returns file, seconds, chapters and what was missing."""
    work.mkdir(parents=True, exist_ok=True)
    order, missing = compilation_order(week, plan, media)
    parts, chapters, no_words, added = [], [], [], []
    listed = set(week["compilation"]["songs"])
    t = 0.0
    for slug in dict.fromkeys(s for s, *_ in order):
        if not song_files(media, slug)[1]:
            no_words.append(slug)
        if slug not in listed:
            added.append(slug)
    for slug, label, words, _ in order:
        name = plan["songs"].get(slug, slug)
        part = work / f"part{len(parts):02d}.mp4"
        try:
            normalize(media / f"song--{slug}.mp4", part, words)
        except WeeklyStop:
            if not words:
                raise
            no_words.append(f"{slug} (words could not be drawn: ffmpeg has no subtitles filter)")
            continue
        chapters.append((t, f"{name}{label}"))
        t += probe(part)["seconds"]
        parts.append(part)
    if len(parts) < 3:
        raise WeeklyStop(f"only {len(parts)} song file(s) in the media library for this compilation; "
                         f"missing: {', '.join(missing) or 'none'} (push them with pipeline/push_media.py)")
    out = work / "compilation.mp4"
    concat(parts, out)
    for p in parts:
        p.unlink(missing_ok=True)
    return {"file": out, "seconds": probe(out)["seconds"], "chapters": chapters,
            "missing": missing, "no_words": no_words, "added": added}


def compilation_description(week: dict, comp: dict) -> str:
    lines = [f"{week['compilation']['title'].split('|')[0].strip()}: sing, dance and learn with "
             f"Blobby World. This week's new song is about {week['lesson'].lower()}.", ""]
    lines += [f"{stamp(t)} {name}" for t, name in comp["chapters"]]
    lines += ["", "#KidsSongs #PreschoolSongs #BlobbyWorld"]
    return "\n".join(lines)[:5000]


# --------------------------------------------------------------------------
# YouTube
# --------------------------------------------------------------------------

def youtube_client(data: Path):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    token = data / "token.json"
    if not token.exists():
        raise WeeklyStop("YouTube sign-in missing on the VM (token.json); see docs/VM_WEEKLY_RUN.md")
    creds = Credentials.from_authorized_user_file(str(token), SCOPES)
    if not creds.valid and creds.refresh_token:
        creds.refresh(Request())
        token.write_text(creds.to_json(), encoding="utf-8")
    return build("youtube", "v3", credentials=creds)


def _media(path: Path, mimetype: str):
    from googleapiclient.http import MediaFileUpload
    return MediaFileUpload(str(path), mimetype=mimetype, chunksize=-1, resumable=True)


def upload_video(yt, path: Path, title: str, description: str, media=_media) -> str:
    body = {"snippet": {"title": title[:100], "description": description, "tags": TAGS,
                        "categoryId": CATEGORY, "defaultLanguage": "en", "defaultAudioLanguage": "en"},
            "status": upload_policy.upload_status()}
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media(path, "video/mp4"))
    response = None
    while response is None:
        _, response = req.next_chunk()
    return response["id"]


# --------------------------------------------------------------------------
# run / release
# --------------------------------------------------------------------------

def _free_gb(path: Path) -> float:
    path.mkdir(parents=True, exist_ok=True)
    return shutil.disk_usage(path).free / 1e9


def run_week(week: dict, plan: dict, data: Path, yt=None, media=_media, dry_run=False,
             transcriber=None) -> dict:
    state_file = data / "weekly_state.json"
    state = _read(state_file, {})
    key = f"week{week['week']}"
    ws = state.setdefault(key, {"uploads": {}, "notes": []})
    ws["notes"] = []
    save = lambda: _write(state_file, state)  # noqa: E731
    lib = data / "media"
    work = data / "work" / key
    if _free_gb(data) < MIN_FREE_GB:
        raise WeeklyStop(f"less than {MIN_FREE_GB} GB free on the VM disk; nothing rendered")

    todo = []  # (key, file, title, description)
    new_mp4, _ = song_files(lib, week["new_song"])
    new_title = plan["songs"].get(week["new_song"], week["new_song"])
    if new_mp4:
        todo.append(("new_song", new_mp4, f"{new_title} | Blobby World",
                     f"{new_title}: a new Blobby World song about {week['lesson'].lower()}.\n\n"
                     "#KidsSongs #PreschoolSongs #BlobbyWorld"))
    else:
        ws["notes"].append(f"This week's new song ({week['new_song']}) is not in the media library yet; "
                           "it is made on the laptop, then pushed with push_media.py.")
    for k in (1, 2, 3):
        sh = lib / f"week{week['week']}--short_{k}.mp4"
        if sh.exists():
            todo.append((f"short_{k}", sh, f"{new_title} #Shorts",
                         f"{new_title}\n\n#Shorts #BlobbyWorld #KidsSongs"))
    if not any(k.startswith("short_") for k, *_ in todo):
        ws["notes"].append("No Shorts for this week in the media library.")

    comp = None
    if "compilation" not in ws["uploads"]:
        lyrics = ensure_lyrics(list(week["compilation"]["songs"]) + list(week["compilation"].get("fill", []))
                               + list(plan["songs"]), lib, transcriber)
        auto = [s for s, v in lyrics.items() if v in ("made", "automatic")]
        if auto:
            ws["notes"].append("Sing-along words were made automatically for: " + ", ".join(auto)
                               + ". Check them in the private compilation before release.")
        comp = build_compilation(week, plan, lib, work)
        mins = comp["seconds"] / 60
        ws["compilation"] = {"seconds": round(comp["seconds"]), "chapters": len(comp["chapters"]),
                             "missing_songs": comp["missing"], "no_sing_along": comp["no_words"],
                             "songs_added_to_reach_length": comp["added"]}
        if mins < plan.get("min_minutes", 25):
            ws["notes"].append(f"Compilation is {mins:.0f} min, under the {plan.get('min_minutes', 25)} min "
                               "target: the media library needs more songs, or lyrics files for the "
                               "songs without a sing-along (" + (", ".join(comp["no_words"]) or "none") + ").")
        if comp["missing"]:
            ws["notes"].append("Songs missing from the media library: " + ", ".join(comp["missing"]))
        save()
    if dry_run:
        return ws

    if any(k not in ws["uploads"] for k, *_ in todo) or comp:
        yt = yt or youtube_client(data)
    for k, f, title, desc in todo:
        if k in ws["uploads"]:
            continue
        ws["uploads"][k] = {"video_id": upload_video(yt, f, title, desc, media), "title": title[:100],
                            "privacy": upload_policy.PRIVACY, "uploaded_at": _now()}
        save()
    if comp:
        title = week["compilation"]["title"]
        vid = upload_video(yt, comp["file"], title, compilation_description(week, comp), media)
        ws["uploads"]["compilation"] = {"video_id": vid, "title": title, "privacy": upload_policy.PRIVACY,
                                        "uploaded_at": _now()}
        save()
        try:
            thumb = thumbnail(comp["file"], work / "thumbnail.jpg")
            yt.thumbnails().set(videoId=vid, media_body=media(thumb, "image/jpeg")).execute()
        except Exception as e:  # custom thumbnails need a verified channel
            ws["notes"].append(f"Compilation thumbnail not set: {str(e)[:160]}")
    shutil.rmtree(work, ignore_errors=True)
    ws["completed_at"] = ws.get("completed_at") or _now()
    save()
    return ws


def release_week(week_n: int, approved_by: str, data: Path, yt=None) -> dict:
    status = upload_policy.release_status(approved_by)  # raises without an approver
    status["containsSyntheticMedia"] = True
    state_file = data / "weekly_state.json"
    state = _read(state_file, {})
    ws = state.get(f"week{week_n}")
    if not ws or not ws.get("uploads"):
        raise WeeklyStop(f"week {week_n} has no uploads to release")
    yt = yt or youtube_client(data)
    released = ws.setdefault("released", {})
    for k, up in ws["uploads"].items():
        if k in released:
            continue
        yt.videos().update(part="status", body={"id": up["video_id"], "status": status}).execute()
        released[k] = {"video_id": up["video_id"], "at": _now(), "approved_by": approved_by}
        _write(state_file, state)
    return ws


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def report(week: dict | None, ws: dict | None, error: str | None = None) -> str:
    if not week:
        return "Blobby World weekly run: no batch is planned for the coming week (weekly_plan.json)."
    head = f"Blobby World week {week['week']} (planned public day {week['upload']})"
    lines = [head, ""]
    if error:
        lines += [f"STOPPED: {error}", ""]
    for k, up in (ws or {}).get("uploads", {}).items():
        lines.append(f"- {k}: {up['title']} https://youtu.be/{up['video_id']} (private, made for kids)")
    c = (ws or {}).get("compilation")
    if c:
        lines.append(f"- compilation length {stamp(c['seconds'])}, {c['chapters']} chapters")
    lines += [f"- note: {n}" for n in (ws or {}).get("notes", [])]
    if (ws or {}).get("uploads") and not error:
        lines += ["", "Nothing is public. To release this batch after approval:",
                  f"  python pipeline/weekly_run.py release --week {week['week']} --approved-by <name>"]
    return "\n".join(lines)


def _notify(text: str) -> None:
    exe = shutil.which("vnotify")  # the VM's Telegram gateway (vijay-ops)
    if exe:
        subprocess.run([exe, text[:3500]], capture_output=True, timeout=60)
        return
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "8776642470")
    if token and chat_id:
        try:
            import urllib.request
            payload = json.dumps({"chat_id": chat_id, "text": text[:4000], "disable_web_page_preview": False}).encode("utf-8")
            req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage",
                                         data=payload, headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=15)
        except Exception as e:
            print(f"Telegram notify warning: {e}", file=sys.stderr)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["run", "release", "status"])
    ap.add_argument("--week", type=int)
    ap.add_argument("--approved-by")
    ap.add_argument("--dry-run", action="store_true", help="render and report, upload nothing")
    args = ap.parse_args(argv)
    plan, data = load_plan(), data_dir()

    if args.action == "status":
        print(json.dumps(_read(data / "weekly_state.json", {}), indent=2))
        return 0
    if args.action == "release":
        if not args.week:
            ap.error("release needs --week")
        try:
            ws = release_week(args.week, args.approved_by or "", data)
        except (ValueError, WeeklyStop) as e:
            print(f"STOPPED: {e}")
            return 1
        msg = f"Blobby World week {args.week} is public ({len(ws['released'])} videos), approved by {args.approved_by}."
        print(msg)
        _notify(msg)
        return 0

    state = _read(data / "weekly_state.json", {})
    week = week_by_number(plan, args.week) if args.week else pick_week(plan, today_eastern(plan), state)
    ws, err = None, None
    if week:
        try:
            ws = run_week(week, plan, data, dry_run=args.dry_run)
        except WeeklyStop as e:
            err = str(e)
            ws = _read(data / "weekly_state.json", {}).get(f"week{week['week']}")
        except Exception as e:  # the report must still go out
            err = f"{type(e).__name__}: {str(e)[:300]}"
            ws = _read(data / "weekly_state.json", {}).get(f"week{week['week']}")
    text = report(week, ws, err)
    print(text)
    if week:
        (data / "reports").mkdir(parents=True, exist_ok=True)
        (data / "reports" / f"week{week['week']}.md").write_text(text + "\n", encoding="utf-8")
        _notify(text)
    return 1 if err else 0


if __name__ == "__main__":
    sys.exit(main())

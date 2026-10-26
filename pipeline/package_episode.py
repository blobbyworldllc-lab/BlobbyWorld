"""
Package an assembled episode for YouTube: metadata, thumbnail, 3 Shorts.

Needs the episode master and its cut review (assemble_episode.py). AI steps
run on the Claude subscription (llm.py):

  1. Metadata: title, description hook, tags, hashtags, chapter titles,
     thumbnail candidates + text, and the 3 strongest Shorts moments.
  2. Thumbnail: a frame from each candidate shot; the AI picks the most
     clickable one (expressive faces, characters clear, bright); 3-4 bold
     words are added. 1280x720 JPEG under 2 MB.
  3. Shorts: 9:16 1080x1920, 1.2 s snappy brand hook with a 0.25 s
     crossfade, a full-height crop that follows the characters shot by shot
     (AI finds them; "fit_blur" layout keeps the whole frame instead), a
     hook banner for the first 2.5 s, yellow captions in the lower third,
     0.6 s fade-out; under 60 s.
  4. Package check against YouTube's limits. Nothing is uploaded here.

Output: episodes/<ep>/package/ (package.json, thumbnail.jpg, short_1..3.mp4)

Usage:
  python pipeline/package_episode.py --episode ep007
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import canon  # noqa: E402
import encoding  # noqa: E402
import llm  # noqa: E402
from analytics import learnings_text  # noqa: E402
from paths import EPISODES, ROOT  # noqa: E402

CONFIG = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))

DEFAULTS = {
    "short_hook": "blobby_pipeline/assets/intro_snappy_hook.mp4",
    "shorts_count": 3,
    "short_max_seconds": 58,
    "short_min_seconds": 12,
    "short_caption_style": ("FontName=Arial,FontSize=16,Bold=1,PrimaryColour=&H003CFFFF,"
                            "OutlineColour=&H00000000,BorderStyle=1,Outline=2,Shadow=1,"
                            "Alignment=2,MarginV=60"),
    "banner_seconds": 2.5,
    # "follow_crop": full-height 9:16 window centred on the characters, one
    # position per shot (AI picks it). "fit_blur": whole 16:9 frame over a
    # blurred backdrop, nothing cropped (the earlier playbook layout).
    "short_layout": "follow_crop",
    "fade_out_seconds": 0.6,
    "hashtags": ["#BlobbyWorld", "#KidsSongs", "#KidsCartoon"],
    "footer": ("Blobby World is a 100% original animated series for kids aged 2-6: funny "
               "adventures, original songs and big feelings with Mom, Viv and friends. "
               "Subscribe for a new adventure every week!"),
}
FONT_CANDIDATES = [
    "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/seguibl.ttf", "C:/Windows/Fonts/segoeuib.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]

META_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "description_hook": {"type": "string"},
        "tags": {"type": "array", "items": {"type": "string"}},
        "chapters": {"type": "array", "items": {
            "type": "object",
            "properties": {"scene_id": {"type": "integer"}, "title": {"type": "string"}},
            "required": ["scene_id", "title"], "additionalProperties": False}},
        "thumbnail": {"type": "object", "properties": {
            "scene_ids": {"type": "array", "items": {"type": "integer"}},
            "text": {"type": "string"}},
            "required": ["scene_ids", "text"], "additionalProperties": False},
        "shorts": {"type": "array", "items": {
            "type": "object",
            "properties": {"start_scene": {"type": "integer"}, "end_scene": {"type": "integer"},
                           "hook_banner": {"type": "string"}, "title": {"type": "string"}},
            "required": ["start_scene", "end_scene", "hook_banner", "title"],
            "additionalProperties": False}},
    },
    "required": ["title", "description_hook", "tags", "chapters", "thumbnail", "shorts"],
    "additionalProperties": False,
}
CROP_SCHEMA = {
    "type": "object",
    "properties": {"centers": {"type": "array", "items": {
        "type": "object",
        "properties": {"index": {"type": "integer"},
                       "center_x": {"type": "number", "minimum": 0, "maximum": 1}},
        "required": ["index", "center_x"], "additionalProperties": False}}},
    "required": ["centers"], "additionalProperties": False,
}
PICK_SCHEMA = {
    "type": "object",
    "properties": {"best_index": {"type": "integer"},
                   "text_position": {"type": "string", "enum": ["top", "bottom"]},
                   "reason": {"type": "string"}},
    "required": ["best_index", "text_position", "reason"], "additionalProperties": False,
}


class PackagingFailed(Exception):
    pass


def settings() -> dict:
    return {**DEFAULTS, **(CONFIG.get("packaging") or {})}


def _ask(prompt, schema, images=None):
    s = CONFIG.get("llm") or {}
    try:
        return llm.claude_code_json(prompt, schema, images, model=s.get("model"),
                                    timeout=int(s.get("timeout_seconds", 900)))
    except llm.LLMUnavailable as e:
        raise PackagingFailed(f"AI packaging step could not run ({e}); re-run when your "
                              "plan's usage resets")


def _ff(args, cwd=None):
    return subprocess.run(["ffmpeg", "-hide_banner", "-v", "error", "-y", *args], cwd=cwd,
                          capture_output=True, text=True, check=True)


def _clock(sec: float) -> str:
    sec = int(sec)
    return f"{sec // 3600}:{sec // 60 % 60:02d}:{sec % 60:02d}" if sec >= 3600 else f"{sec // 60}:{sec % 60:02d}"


def font(size: int):
    from PIL import ImageFont
    for f in FONT_CANDIDATES:
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default(size=size)


# --------------------------------------------------------------------------
# 1. Metadata
# --------------------------------------------------------------------------

def metadata_prompt(script: dict, spans: dict) -> str:
    scenes = "\n".join(
        f"- scene {sc['id']} ({spans[sc['id']][0]:.0f}-{spans[sc['id']][1]:.0f}s, {sc.get('purpose', '')}): "
        f"{sc.get('action', '')}" for sc in script["scenes"])
    cast = ", ".join(e["name"] for e in canon.BIBLE["characters"].values())
    s = settings()
    return (
        "You package episodes of Blobby World (YouTube, made for kids aged 2-6; cast: "
        f"{cast}) to maximise click-through and watch time while staying honest and "
        "parent-friendly. No clickbait that the video doesn't deliver, no third-party brand "
        "or character names, no ALL-CAPS titles.\n\n"
        f"EPISODE: {script.get('title', '')}\nLOGLINE: {script.get('logline', '')}\n"
        f"STORY: {json.dumps(script.get('story', {}), ensure_ascii=False)}\n"
        f"SONG: {(script.get('song') or {}).get('title', '')}\nSCENES:\n{scenes}\n\n"
        + ((learnings_text(("title_thumbnail_lessons", "shorts_lessons")) + "\n\n")
           if learnings_text(("title_thumbnail_lessons", "shorts_lessons")) else "")
        + "Return:\n"
        "- title: under 60 characters, shaped '<parent search phrase> | <plain descriptor> | "
        "Blobby World'. It OPENS with the exact phrase parents type (e.g. 'Brush Your Teeth', "
        "'Clean Up Song') — top-ranking kids videos all do (pipeline/benchmarks/); no character "
        "name before the first '|' (one may appear in the descriptor); one emoji at most.\n"
        "- description_hook: 2 short sentences for the first lines of the description.\n"
        "- tags: 12-20 search phrases parents type (no hashtags).\n"
        "- chapters: 3-8 chapters; the first must be scene 1; each at least 10 seconds apart; "
        "short fun titles.\n"
        "- thumbnail: scene_ids of the 3 shots most likely to have an expressive close-up of a "
        "character at a peak moment; text of 2-4 punchy words (no emoji).\n"
        f"- shorts: exactly {s['shorts_count']} non-overlapping moments, each a run of "
        f"consecutive scenes lasting {s['short_min_seconds']}-{s['short_max_seconds'] - 2} "
        "seconds that works on its own (starts on a clear action, ends on a payoff); "
        "hook_banner: 2-4 words shown for the first 2 seconds (e.g. 'CAN YOU STEER?'); "
        "title under 60 characters ending with ' #Shorts'."
    )


def build_description(meta: dict, chapters: list[tuple[float, str]], s: dict) -> str:
    chap = "\n".join(f"{_clock(t)} {title}" for t, title in chapters)
    return (f"{meta['description_hook'].strip()}\n\n{chap}\n\n{s['footer']}\n\n"
            + " ".join(s["hashtags"]))


def resolve_chapters(meta: dict, spans: dict) -> list[tuple[float, str]]:
    """Chapters at real timestamps; first forced to 0:00 (covers the intro);
    any chapter closer than 10 s to the previous one is dropped."""
    out = []
    for ch in sorted(meta["chapters"], key=lambda c: spans.get(c["scene_id"], (1e9,))[0]):
        if ch["scene_id"] not in spans:
            continue
        t = 0.0 if not out else spans[ch["scene_id"]][0]
        if out and t - out[-1][0] < 10:
            continue
        out.append((t, ch["title"].strip()))
    return out


# --------------------------------------------------------------------------
# 2. Thumbnail
# --------------------------------------------------------------------------

def make_thumbnail(master: Path, spans: dict, meta: dict, work: Path, out: Path,
                   ask=_ask) -> dict:
    from PIL import Image, ImageDraw, ImageEnhance
    ids = [i for i in meta["thumbnail"]["scene_ids"] if i in spans][:3] or list(spans)[:3]
    frames = []
    for n, sid in enumerate(ids):
        a, b = spans[sid]
        f = work / f"thumb_candidate_{n}.png"
        _ff(["-ss", f"{a + (b - a) * 0.55:.2f}", "-i", str(master), "-frames:v", "1",
             "-vf", "scale=1280:720", str(f)])
        frames.append(f)
    pick = ask(
        "These are candidate frames for a kids' YouTube thumbnail (shown small on a phone). "
        "Pick the most clickable: a big expressive face at a peak emotion, characters clearly "
        "visible and on-model, bright and uncluttered, room for 2-4 words of text. "
        "best_index is 0-based in the order the images are listed (image 0, image 1, ...). "
        "text_position: where 2-4 big words would cover no face and no logo in that frame.",
        PICK_SCHEMA, frames)
    idx = pick["best_index"] if 0 <= pick["best_index"] < len(frames) else 0

    img = Image.open(frames[idx]).convert("RGB")
    img = ImageEnhance.Color(img).enhance(1.15)
    img = ImageEnhance.Contrast(img).enhance(1.05)
    draw = ImageDraw.Draw(img)
    text = meta["thumbnail"]["text"].strip().upper()
    size = 150
    while size > 50:
        f = font(size)
        box = draw.textbbox((0, 0), text, font=f, stroke_width=size // 12)
        if box[2] - box[0] <= 1280 * 0.9:
            break
        size -= 6
    w, h = box[2] - box[0], box[3] - box[1]
    y = 30 if pick.get("text_position") == "top" else 720 - h - 40
    draw.text(((1280 - w) / 2, y - box[1]), text, font=f, fill=(255, 220, 40),
              stroke_width=size // 12, stroke_fill=(0, 0, 0))
    q = 92
    while True:
        img.save(out, "JPEG", quality=q)
        if out.stat().st_size < 2_000_000 or q <= 60:
            break
        q -= 8
    return {"frame": frames[idx].name, "scene_id": ids[idx], "reason": pick.get("reason", ""),
            "text": text, "text_position": pick.get("text_position", "bottom")}


# --------------------------------------------------------------------------
# 3. Shorts
# --------------------------------------------------------------------------

def _parse_srt(path: Path | None) -> list[tuple[float, float, str]]:
    if not path or not Path(path).exists():
        return []

    def sec(t):
        h, m, rest = t.split(":")
        s_, ms = rest.split(",")
        return int(h) * 3600 + int(m) * 60 + int(s_) + int(ms) / 1000
    cues = []
    for block in Path(path).read_text(encoding="utf-8").strip().split("\n\n"):
        lines = block.strip().splitlines()
        if len(lines) >= 3 and "-->" in lines[1]:
            a, b = (x.strip() for x in lines[1].split("-->"))
            cues.append((sec(a), sec(b), "\n".join(lines[2:])))
    return cues


def _srt_ts(t: float) -> str:
    ms = int(round(max(t, 0) * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def shift_captions(cues, start: float, end: float, offset: float) -> str:
    out, n = [], 0
    for a, b, text in cues:
        if b <= start or a >= end:
            continue
        n += 1
        out.append(f"{n}\n{_srt_ts(max(a, start) - start + offset)} --> "
                   f"{_srt_ts(min(b, end) - start + offset)}\n{text}\n")
    return "\n".join(out)


def banner_png(text: str, out: Path):
    from PIL import Image, ImageDraw
    img = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    text = text.strip().upper()
    size = 120
    while size > 40:
        f = font(size)
        box = d.textbbox((0, 0), text, font=f, stroke_width=10)
        if box[2] - box[0] <= 980:
            break
        size -= 6
    w, h = box[2] - box[0], box[3] - box[1]
    x, y = (1080 - w) / 2, 1920 * 0.70
    d.rounded_rectangle((x - 40, y - 30, x + w + 40, y + h + 50), radius=36, fill=(255, 64, 129, 235))
    d.text((x, y), text, font=f, fill=(255, 255, 255), stroke_width=6, stroke_fill=(90, 0, 40))
    img.save(out)


FIT_BLUR = ("[0:v]split[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,"
            "crop=1080:1920,boxblur=24:2,eq=brightness=-0.05[bg];"
            "[b]scale=1080:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1,fps=30,format=yuv420p[v]")


def crop_x_expr(cuts: list[tuple[float, float]]) -> str:
    """ffmpeg expression for the crop window's left edge: one position per
    shot. cuts = [(time from Short-body start, centre 0..1), ...] in order."""
    def x(c):
        return f"min(max({c:.4f}*iw-ow/2,0),iw-ow)"
    expr = x(cuts[-1][1])
    for (t_next, _), (_, c) in zip(reversed(cuts[1:]), reversed(cuts[:-1])):
        expr = f"if(lt(t,{t_next:.3f}),{x(c)},{expr})"
    return expr


def follow_crop_filter(cuts: list[tuple[float, float]]) -> str:
    return (f"[0:v]crop=w=trunc(ih*9/16/2)*2:h=ih:x='{crop_x_expr(cuts)}':y=0,"
            "scale=1080:1920:flags=lanczos,setsar=1,fps=30,format=yuv420p[v]")


def character_centers(master: Path, start: float, end: float, spans: dict, work: Path,
                      tag: str, ask=_ask) -> list[tuple[float, float]]:
    """One frame per shot inside [start, end]; the AI says where the
    characters are so the 9:16 window can follow them."""
    shots = [(a, b) for a, b in sorted(spans.values()) if b > start and a < end]
    frames = []
    for i, (a, b) in enumerate(shots):
        f = work / f"{tag}_crop_{i}.jpg"
        mid = (max(a, start) + min(b, end)) / 2
        _ff(["-ss", f"{mid:.2f}", "-i", str(master), "-frames:v", "1", "-vf", "scale=960:-2", str(f)])
        frames.append(f)
    res = ask("Each image is one shot of a kids' cartoon that will be cropped to a tall 9:16 "
              "phone frame (about a third of the width). For each image give center_x, the "
              "horizontal centre (0 = left edge, 1 = right edge) of what must stay in frame: "
              "the main characters' faces and the key action. If two characters are far "
              "apart, centre on the one doing the action. index is 0-based in image order.",
              CROP_SCHEMA, frames)
    centers = {c["index"]: min(max(float(c["center_x"]), 0.0), 1.0) for c in res["centers"]}
    return [(max(a, start) - start, centers.get(i, 0.5)) for i, (a, _) in enumerate(shots)]


def make_short(master: Path, start: float, end: float, banner: str, cues, out: Path,
               work: Path, s: dict, cuts: list[tuple[float, float]] | None = None) -> float:
    hook = ROOT / s["short_hook"]
    n = out.stem
    body = work / f"{n}_body.mp4"
    layout = follow_crop_filter(cuts) if cuts else FIT_BLUR
    _ff(["-ss", f"{start:.3f}", "-to", f"{end:.3f}", "-i", str(master), "-filter_complex",
         layout,
         "-map", "[v]", "-map", "0:a", *encoding.video_args(18, final=False),
         "-c:a", "aac", "-ar", "48000", "-ac", "2", str(body)])
    body_len = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                     "-of", "csv=p=0", str(body)], capture_output=True,
                                    text=True).stdout.strip())
    banner_file = work / f"{n}_banner.png"
    banner_png(banner, banner_file)

    xf = 0.25
    if hook.exists():
        hook_len = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                         "-of", "csv=p=0", str(hook)], capture_output=True,
                                        text=True).stdout.strip())
        offset = hook_len - xf
        inputs = ["-i", str(hook), "-i", str(body)]
        join = (f"[0:v]scale=1080:1920,setsar=1,fps=30,format=yuv420p,settb=1/30[h];"
                f"[1:v]setsar=1,fps=30,format=yuv420p,settb=1/30[bd];[h][bd]xfade=transition=fade:duration={xf}:offset={offset:.3f}[j];"
                f"[0:a]aresample=48000,aformat=channel_layouts=stereo[ha];"
                f"[1:a]afade=t=in:d=0.25[ba];[ha][ba]acrossfade=d={xf}[ja];")
        total = offset + body_len
    else:
        offset, inputs = 0.0, ["-i", str(body)]
        join = "[0:v]copy[j];[0:a]afade=t=in:d=0.25[ja];"
        total = body_len
    srt = shift_captions(cues, start, end, offset)
    subs = ""
    if srt.strip():
        (work / f"{n}.srt").write_text(srt, encoding="utf-8")
        subs = f",subtitles={n}.srt:force_style='{s['short_caption_style']}'"
    fade = s["fade_out_seconds"]
    banner_idx = len(inputs) // 2
    fc = (join +
          f"[j][{banner_idx}:v]overlay=0:0:enable='lt(t,{s['banner_seconds']})'{subs},"
          f"fade=t=out:st={total - fade:.3f}:d={fade}[v];"
          f"[ja]afade=t=out:st={total - fade:.3f}:d={fade}[a]")
    _ff([*inputs, "-i", banner_file.name, "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
         *encoding.video_args(20),
         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out.resolve())], cwd=work)
    return total


# --------------------------------------------------------------------------
# 4. Check + orchestration
# --------------------------------------------------------------------------

def title_opener_problem(title: str) -> str | None:
    """Search phrase first: winners open with what parents type
    (pipeline/benchmarks/), so no character name before the first '|'."""
    opener = title.split("|")[0]
    named = [e["name"] for e in canon.BIBLE["characters"].values() if e["name"] in opener]
    if named:
        return (f"title opens with character name(s) {named}; "
                "open with the parent search phrase instead")
    return None


def check_package(pkg: dict, folder: Path) -> list[str]:
    from PIL import Image
    s = settings()
    problems = []
    if not 10 <= len(pkg["title"]) <= 100:
        problems.append(f"title length {len(pkg['title'])} (YouTube allows up to 100)")
    opener_problem = title_opener_problem(pkg["title"])
    if opener_problem:
        problems.append(opener_problem)
    if len(pkg["description"]) > 5000:
        problems.append("description over 5000 characters")
    if sum(len(t) for t in pkg["tags"]) + len(pkg["tags"]) > 500:
        problems.append("tags over YouTube's 500-character total")
    chapters = pkg["chapters"]
    if len(chapters) < 3 or chapters[0][0] != 0:
        problems.append("YouTube chapters need at least 3, the first at 0:00")
    thumb = folder / "thumbnail.jpg"
    if not thumb.exists() or thumb.stat().st_size >= 2_000_000:
        problems.append("thumbnail missing or 2 MB or more")
    else:
        with Image.open(thumb) as im:
            if im.size != (1280, 720):
                problems.append(f"thumbnail is {im.size}, expected 1280x720")
    for sh in pkg["shorts"]:
        if sh["seconds"] > 60:
            problems.append(f"{sh['file']} is {sh['seconds']:.0f}s (Shorts must be 60s or less)")
        if "#shorts" not in sh["title"].lower():
            problems.append(f"{sh['file']} title lacks #Shorts")
        if len(sh["title"]) > 100:
            problems.append(f"{sh['file']} title over 100 characters")
    if len(pkg["shorts"]) < s["shorts_count"]:
        problems.append(f"only {len(pkg['shorts'])} Shorts, wanted {s['shorts_count']}")
    return problems


def pick_short_windows(meta: dict, spans: dict, s: dict) -> list[dict]:
    """Clamp each AI-picked moment to real times, under the length cap,
    dropping overlaps."""
    picked, used = [], []
    for sh in meta["shorts"]:
        a_id, b_id = sh["start_scene"], sh["end_scene"]
        if a_id not in spans or b_id not in spans or b_id < a_id:
            continue
        start, end = spans[a_id][0], spans[b_id][1]
        end = min(end, start + s["short_max_seconds"] - 1.5)  # room for the hook
        if end - start < s["short_min_seconds"] or any(start < u1 and end > u0 for u0, u1 in used):
            continue
        used.append((start, end))
        picked.append({**sh, "start": round(start, 3), "end": round(end, 3)})
    return picked[: s["shorts_count"]]


def package(episode: str, episodes_dir: Path | None = None, ask=_ask) -> dict:
    s = settings()
    ep_dir = Path(episodes_dir or EPISODES) / episode
    review = json.loads((ep_dir / "cut_review.json").read_text(encoding="utf-8"))
    if review.get("verdict") != "pass":
        raise PackagingFailed("the episode master has not passed its cut review")
    master = Path(review["video"])
    script = json.loads((ep_dir / "master_script.json").read_text(encoding="utf-8-sig"))
    spans = {sid: tuple(sp) for sid, sp in zip(review["scene_ids"], review["spans"])}

    folder = ep_dir / "package"
    if folder.exists():
        shutil.rmtree(folder)
    work = folder / "work"
    work.mkdir(parents=True)

    meta = ask(metadata_prompt(script, spans), META_SCHEMA)
    chapters = resolve_chapters(meta, spans)
    thumb = make_thumbnail(master, spans, meta, work, folder / "thumbnail.jpg", ask=ask)

    cues = _parse_srt(review.get("captions"))
    shorts = []
    for n, sh in enumerate(pick_short_windows(meta, spans, s), 1):
        out = folder / f"short_{n}.mp4"
        cuts = (character_centers(master, sh["start"], sh["end"], spans, work, out.stem, ask=ask)
                if s["short_layout"] == "follow_crop" else None)
        secs = make_short(master, sh["start"], sh["end"], sh["hook_banner"], cues, out, work, s, cuts)
        shorts.append({"file": out.name, "title": sh["title"].strip(), "seconds": round(secs, 2),
                       "layout": s["short_layout"],
                       "crop_centers": [round(c, 3) for _, c in cuts] if cuts else None,
                       "hook_banner": sh["hook_banner"], "source_start": sh["start"],
                       "source_end": sh["end"]})

    title = meta["title"].strip()
    pkg = {
        "episode_id": episode,
        "video": str(master),
        "title": title,
        "description": build_description(meta, chapters, s),
        "tags": list(dict.fromkeys(t.strip() for t in meta["tags"] if t.strip()))[:30],
        "chapters": chapters,
        "thumbnail": "thumbnail.jpg",
        "thumbnail_pick": thumb,
        "shorts": shorts,
        "made_for_kids": True,
        "contains_synthetic_media": True,
        "category_id": str((CONFIG.get("publish") or {}).get("category_id", "27")),
    }
    pkg["problems"] = check_package(pkg, folder)
    pkg["verdict"] = "fail" if pkg["problems"] else "pass"
    (folder / "package.json").write_text(json.dumps(pkg, indent=2, ensure_ascii=False), encoding="utf-8")
    shutil.rmtree(work, ignore_errors=True)
    if pkg["problems"]:
        raise PackagingFailed("Package check FAILED:\n  - " + "\n  - ".join(pkg["problems"]))
    return pkg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--episode", required=True)
    args = ap.parse_args()
    encoding.lower_priority()
    try:
        pkg = package(args.episode)
    except PackagingFailed as e:
        print(f"STOPPED: {e}")
        sys.exit(1)
    print(f"Title    : {pkg['title']}")
    print(f"Chapters : {len(pkg['chapters'])}")
    print(f"Thumbnail: thumbnail.jpg ({pkg['thumbnail_pick']['text']})")
    for sh in pkg["shorts"]:
        print(f"Short    : {sh['file']} {sh['seconds']:.0f}s  {sh['title']}")


if __name__ == "__main__":
    main()

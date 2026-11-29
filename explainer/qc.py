"""Render QC: checks the finished mp4 itself, not the script.

Measures what code can measure and lays out frame sheets for the render QC agent, who looks at them and scores:
  - pictures: black, frozen or blank stretches; a frame every few seconds, every cut, and every break-room
    and outtake scene sampled each second, so the agent can spot glitches, cut-off or unreadable text
  - sound: clipping, true peak and loudness, voice above the music, silent gaps that the screenplay didn't ask for
  - sync: speech actually present under every caption, captions short and on screen long enough to read
  - cuts: where every beat-map moment actually lands, break 1 before 2:00, outtakes 20-40 s, total length

  python explainer/qc.py --video out/ep001.mp4 --timeline out/ep001--timeline.json --out out/qc
"""
import argparse
import json
import re
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

SR = 16000


def _ff(args: list) -> str:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", *args], capture_output=True, text=True)
    return r.stderr


def probe(video: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height,r_frame_rate",
                        "-of", "json", str(video)], capture_output=True, text=True, check=True)
    j = json.loads(r.stdout)
    v = next(s for s in j["streams"] if s["codec_type"] == "video")
    return {"seconds": round(float(j["format"]["duration"]), 2), "width": v["width"], "height": v["height"],
            "fps": v["r_frame_rate"], "audio": any(s["codec_type"] == "audio" for s in j["streams"])}


def spans(log: str, start_key: str, end_key: str) -> list:
    st = [float(x) for x in re.findall(start_key + r":\s*([\d.]+)", log)]
    en = [float(x) for x in re.findall(end_key + r":\s*([\d.]+)", log)]
    return [[round(a, 2), round(b, 2)] for a, b in zip(st, en + [None] * (len(st) - len(en))) if b is not None]


def audio(video: Path) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32)


def rms_db(x: np.ndarray) -> float:
    return round(float(20 * np.log10(np.sqrt(np.mean(x.astype(np.float64) ** 2)) + 1e-9)), 1)


def loudness(video: Path) -> dict:
    log = _ff(["-i", str(video), "-af", "ebur128=peak=true", "-f", "null", "-"])
    tail = log[log.rfind("Summary:"):]
    get = lambda k: float(re.search(k + r":\s*(-?[\d.]+)", tail).group(1)) if re.search(k + r":\s*(-?[\d.]+)", tail) else None
    return {"lufs": get("I"), "true_peak_dbfs": get("Peak"), "lra": get("LRA")}


def _font(size):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",):
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def grab(video: Path, t: float, w: int) -> Image.Image:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, t):.3f}", "-i", str(video), "-frames:v", "1",
                          "-vf", f"scale={w}:-2", "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True).stdout
    from io import BytesIO
    return Image.open(BytesIO(raw)).convert("RGB") if raw else Image.new("RGB", (w, w * 9 // 16), (255, 0, 255))


def sheet(video: Path, times: list, labels: list, path: Path, cols: int = 4, w: int = 480) -> None:
    ims = [grab(video, t, w) for t in times]
    h = ims[0].height
    rows = (len(ims) + cols - 1) // cols
    out = Image.new("RGB", (cols * w, rows * (h + 26)), (20, 20, 20))
    d = ImageDraw.Draw(out)
    f = _font(18)
    for k, (im, lab) in enumerate(zip(ims, labels)):
        x, y = (k % cols) * w, (k // cols) * (h + 26)
        out.paste(im, (x, y + 26))
        d.text((x + 6, y + 3), lab, fill=(255, 220, 90), font=f)
    out.save(path, quality=88)


def mmss(t: float) -> str:
    return f"{int(t // 60)}:{t % 60:04.1f}"


def run(video: Path, timeline: list, out: Path, step: float = 3.0, beat_plan: dict | None = None) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    info = probe(video)
    dur = info["seconds"]
    issues = []
    end = timeline[-1]["start"] + timeline[-1]["dur"]
    if abs(dur - (end + 1.0)) > 1.0:
        issues.append(f"length {dur:.1f} s does not match the timeline {end + 1:.1f} s")
    if not info["audio"]:
        issues.append("no audio track")

    # pictures
    black = spans(_ff(["-i", str(video), "-vf", "blackdetect=d=0.3:pix_th=0.06:pic_th=0.98", "-an", "-f", "null", "-"]),
                  "black_start", "black_end")
    frozen = spans(_ff(["-i", str(video), "-vf", "freezedetect=n=-60dB:d=3", "-an", "-f", "null", "-"]),
                   "freeze_start", "freeze_end")
    for a, b in black:
        issues.append(f"black frames {mmss(a)}-{mmss(b)}")
    for a, b in frozen:
        if b - a >= 3.0 and b < dur - 1.5:      # the last second holds the final picture on purpose
            issues.append(f"picture frozen {mmss(a)}-{mmss(b)} ({b - a:.1f} s)")

    # sound
    x = audio(video)
    clipped = int(np.sum(np.abs(x) >= 0.999))
    lo = loudness(video)
    if clipped > 0:
        issues.append(f"{clipped} clipped audio samples")
    if lo["true_peak_dbfs"] is not None and lo["true_peak_dbfs"] > -0.5:
        issues.append(f"true peak {lo['true_peak_dbfs']} dBFS is too hot (want -1 or lower)")
    if lo["lufs"] is not None and not -20 <= lo["lufs"] <= -12:
        issues.append(f"loudness {lo['lufs']} LUFS outside -20 to -12 (YouTube plays near -14)")
    seg = lambda a, b: x[int(a * SR):int(b * SR)]
    drops = [(s["start"], s["start"] + s["dur"]) for s in timeline if s["music"] == "drop"]
    sil = spans(_ff(["-i", str(video), "-af", "silencedetect=noise=-50dB:d=1.5", "-vn", "-f", "null", "-"]),
                "silence_start", "silence_end")
    for a, b in sil:
        if not any(a >= d0 - 1 and b <= d1 + 1 for d0, d1 in drops) and a > 0.5 and b < dur - 2.5:
            issues.append(f"silent gap {mmss(a)}-{mmss(b)} not asked for by the screenplay")

    speech, gaps, scene_audio, sync = [], [], [], []
    for s in timeline:
        sents = s["sentences"]
        sp = [seg(a, b) for _, a, b in sents]
        gp = [seg(sents[k][2] + 0.04, sents[k + 1][1] - 0.04) for k in range(len(sents) - 1)
              if sents[k + 1][1] - sents[k][2] > 0.15]
        speech += sp
        gaps += gp
        v = rms_db(np.concatenate(sp)) if sp else None
        g = rms_db(np.concatenate(gp)) if gp else None
        scene_audio.append({"scene": s["scene"], "voice_db": v, "pause_db": g,
                            "margin_db": None if v is None or g is None else round(v - g, 1)})
        if v is not None and g is not None and v - g < 10:
            issues.append(f"scene {s['scene']} at {mmss(s['start'])}: voice only {v - g:.1f} dB above the music")
        # every caption must sit over real speech, and stay up long enough to read
        for text, a, b in s["captions"]:
            words = len(text.split())
            head = text.split(":", 1)[0]
            if s["break"] and ":" in text and len(head.split()) <= 3:
                words -= len(head.split())          # the speaker's name is read, not spoken
            if len(text.split()) > 7:
                issues.append(f"caption over 7 words at {mmss(a)}: '{text}'")
            if b - a < 0.7:
                issues.append(f"caption too short to read at {mmss(a)}: '{text}' ({b - a:.2f} s)")
            elif words / (b - a) > 4.5:
                issues.append(f"caption too fast at {mmss(a)}: '{text}' ({words / (b - a):.1f} words/s)")
            c = rms_db(seg(a, b))
            sync.append(c)
            if g is not None and c < g + 6:
                issues.append(f"caption at {mmss(a)} has no speech under it: '{text}'")
        for text, a, b in ([] if s.get("music") == "sting" else sents):   # the voice should start where the caption starts
            # (the channel opener's sting plays under its first words on purpose)
            env = np.abs(seg(a - 0.3, a + 0.5))
            if len(env):
                k = np.convolve(env, np.ones(160) / 160, mode="same")
                thr = 0.25 * float(np.max(k) + 1e-9)
                on = (int(np.argmax(k > thr)) / SR) - 0.3
                if abs(on) > 0.25:
                    issues.append(f"voice starts {on:+.2f} s off its caption at {mmss(a)}: '{text[:40]}'")
    voice_db = rms_db(np.concatenate(speech)) if speech else None
    pause_db = rms_db(np.concatenate(gaps)) if gaps else None

    # cuts and structure
    beats = []
    for s in timeline:
        if s.get("moment"):
            plan = (beat_plan or {}).get(str(s["scene"]))
            beats.append({"scene": s["scene"], "moment": s["moment"], "at": mmss(s["start"]), "plan": plan})
            if plan:
                m, sec = plan.split(":")
                drift = s["start"] - (int(m) * 60 + float(sec))
                beats[-1]["drift_s"] = round(drift, 1)

    # the director's beat map is planned from word counts, so real times drift; what must hold is the rhythm:
    # no stretch over 40 s without a moment, and the beats keep their order
    mt = [s["start"] for s in timeline if s.get("moment")] + [end]
    for a, b in zip(mt, mt[1:]):
        if b - a > 40:
            issues.append(f"{b - a:.0f} s with no beat-map moment, {mmss(a)}-{mmss(b)}")
    brk = [s for s in timeline if s["break"]]
    outs = [s for s in brk if s["start"] > end * 0.85]
    if brk and brk[0]["start"] > 120:
        issues.append(f"first break starts at {mmss(brk[0]['start'])}, after 2:00")
    outtake_s = round(sum(s["dur"] for s in outs), 1)
    if outs and not 20 <= outtake_s <= 40:
        issues.append(f"outtakes run {outtake_s} s (want 20-40 s)")

    # frame sheets for the agent
    ts = list(np.arange(1.0, dur - 0.5, step))
    sheets = []
    for k in range(0, len(ts), 16):
        p = out / f"every{int(step)}s_{k // 16 + 1:02d}.jpg"
        sheet(video, ts[k:k + 16], [mmss(t) for t in ts[k:k + 16]], p)
        sheets.append(p.name)
    cuts = [s["start"] for s in timeline[1:]]
    ct, cl = [], []
    for c in cuts:
        ct += [c - 0.25, c + 0.5]
        cl += [f"before {mmss(c)}", f"after {mmss(c)}"]
    for k in range(0, len(ct), 16):
        p = out / f"cuts_{k // 16 + 1:02d}.jpg"
        sheet(video, ct[k:k + 16], cl[k:k + 16], p)
        sheets.append(p.name)
    bt, bl = [], []
    for s in brk:
        for t in np.arange(s["start"] + 0.3, s["start"] + s["dur"], 1.0):
            bt.append(float(t))
            bl.append(f"scene {s['scene']} {mmss(t)}")
    for k in range(0, len(bt), 16):
        p = out / f"breaks_{k // 16 + 1:02d}.jpg"
        sheet(video, bt[k:k + 16], bl[k:k + 16], p)
        sheets.append(p.name)

    rep = {"video": video.name, "probe": info, "issues": issues,
           "pictures": {"black": black, "frozen": frozen},
           "sound": {**lo, "clipped_samples": clipped, "voice_db": voice_db, "pause_db": pause_db,
                     "voice_over_music_db": None if voice_db is None or pause_db is None else round(voice_db - pause_db, 1),
                     "silences": sil, "scenes": scene_audio},
           "cuts": {"scenes": len(timeline), "beats": beats, "first_break": mmss(brk[0]["start"]) if brk else None,
                    "outtakes_s": outtake_s, "length": mmss(dur)},
           "sheets": sheets}
    (out / "qc.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
    return rep


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--timeline", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--script")
    a = ap.parse_args()
    plan = None
    if a.script:
        plan = json.loads(Path(a.script).read_text(encoding="utf-8")).get("beat_map")
    r = run(Path(a.video), json.loads(Path(a.timeline).read_text()), Path(a.out), beat_plan=plan)
    print(json.dumps({"issues": r["issues"], "sound": {k: v for k, v in r["sound"].items() if k != "scenes"}}, indent=2))

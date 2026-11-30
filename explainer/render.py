"""Turn a reviewed script (with its fetched pictures) into a finished video.

Every frame is made here: slow camera moves over real photographs (Ken Burns), charts
drawn from real data that reveal as they are explained, big-number cards, chapter
cards, burned-in captions timed to the voice, and a credit line for every picture.
Audio is the narration plus a quiet code-made ambient music bed. ffmpeg encodes it.
"""

from __future__ import annotations

import math
import os
import random
import re
import subprocess
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import motion

from tts import SR, say, split_sentences

_SURF = None        # planet surfaces, shared by every animated scene in a render

FPS = 30
XFADE = 0.45
GAP = 0.28          # pause between sentences
TAIL = 0.4          # pause at the end of a scene (render QC: tighter)

BG = (10, 14, 28)
ACCENT = (255, 196, 64)
WHITE = (245, 245, 250)

_FONTS: dict = {}


def font(size: int, bold: bool = True):
    key = (size, bold)
    if key not in _FONTS:
        names = ([os.environ.get("EXPLAINER_FONT_BOLD"), "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
                 if bold else [os.environ.get("EXPLAINER_FONT"), "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"])
        for n in names:
            if n and Path(n).exists():
                _FONTS[key] = ImageFont.truetype(n, size)
                break
        else:
            _FONTS[key] = ImageFont.load_default(size)
    return _FONTS[key]


def wrap(text: str, f, width: int) -> list[str]:
    lines, cur = [], ""
    d = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    for w in [x for x in text.split(" ") if x.strip()]:   # a no-break space (\xa0) keeps a name together
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= width or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def text_block(text: str, size: int, width: int, fill=WHITE, stroke=6, bold=True, align="center",
               line_gap=1.18) -> Image.Image:
    f = font(size, bold)
    lines = wrap(text, f, width)
    lh = int(size * line_gap)
    im = Image.new("RGBA", (width + stroke * 4, lh * len(lines) + stroke * 4 + 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for i, ln in enumerate(lines):
        tw = d.textlength(ln, font=f)
        x = (im.width - tw) / 2 if align == "center" else stroke * 2
        d.text((x, stroke * 2 + i * lh), ln, font=f, fill=fill, stroke_width=stroke, stroke_fill=(0, 0, 0))
    return im


# --------------------------------------------------------------------------
# audio
# --------------------------------------------------------------------------

CAST_FILE = Path(__file__).resolve().parent.parent / "channel" / "cast.json"


def cast_voices() -> dict:
    import json
    return json.loads(CAST_FILE.read_text()) if CAST_FILE.exists() else {}


def _voice_for(who: str, cast: dict, guests: dict) -> dict:
    k = who.lower()
    if k in cast.get("voices", {}):
        return cast["voices"][k]
    if k not in guests:
        pool = cast.get("guest_pool", [{"voice": "am_eric"}])
        guests[k] = pool[len(guests) % len(pool)]
    return guests[k]


def narrate(scenes: list) -> None:
    """Adds 'audio' and 'sentences' [(text, start, end)] (relative to the scene) to each scene.
    A scene with 'lines' [{who, text, fact}] is voiced by its cast (break room, outtakes); the line timings go to
    the scene's animation so the speaking planet lights up."""
    cast, guests = cast_voices(), {}
    for sc in scenes:
        parts, t, sents = [], 0.15, []
        parts.append(np.zeros(int(0.15 * SR), np.float32))
        if sc.get("lines"):
            pre = float(sc.get("lead_in", 1.0))                  # time for the slate
            parts.append(np.zeros(int(pre * SR), np.float32))
            t += pre
            timeline = []
            for ln in sc["lines"]:
                v = _voice_for(ln["who"], cast, guests)
                a = say(ln["text"], v.get("voice"), v.get("speed"))
                cap = f"{ln['who']}: {ln['text']}" if ln["who"].lower() != "director" else f"DIRECTOR: {ln['text']}"
                sents.append((cap, t, t + len(a) / SR))
                timeline.append({"who": ln["who"], "start": t, "end": t + len(a) / SR, "fact": ln.get("fact")})
                gap = float(ln.get("pause", 0.35))
                parts += [a, np.zeros(int(gap * SR), np.float32)]
                t += len(a) / SR + gap
            for v in _visual_specs(sc.get("visual", {})):
                v.setdefault("timeline", timeline)
            sc.setdefault("narration", " ".join(ln["text"] for ln in sc["lines"]))
        if not sc.get("lines") and sc.get("lead_in"):          # e.g. the channel opener: the sting plays first
            pre = float(sc["lead_in"])
            parts.append(np.zeros(int(pre * SR), np.float32))
            t += pre
        for s in ([] if sc.get("lines") else split_sentences(sc["narration"])):
            a = say(s)
            sents.append((s, t, t + len(a) / SR))
            parts += [a, np.zeros(int(GAP * SR), np.float32)]
            t += len(a) / SR + GAP
        parts.append(np.zeros(int(TAIL * SR), np.float32))
        sc["audio"] = np.concatenate(parts)
        sc["sentences"] = sents
        sc["dur"] = max(len(sc["audio"]) / SR, float(sc.get("min_seconds", 2.5)))
        v = sc.get("visual") or {}
        offs = [(v.get("spec") or {}, 0.0)]
        if v.get("kind") == "shots":
            shs = v["shots"]
            if any(x.get("start_on") for x in shs):   # interest meter r16: a shot can start as the voice says a word
                starts = [0.0] + [_word_time(sents, [x["start_on"]]) if x.get("start_on") else None for x in shs[1:]]
                if all(st is not None for st in starts):
                    starts = [max(0.0, st - 0.15) for st in starts] + [sc["dur"]]
                    for k, x in enumerate(shs):
                        x["w"] = max(0.05, starts[k + 1] - starts[k])
            tot, t0, offs = sum(float(x.get("w", 1.0)) for x in shs), 0.0, []
            for x in shs:
                offs.append((x.get("spec") or {}, t0))
                t0 += sc["dur"] * float(x.get("w", 1.0)) / tot
        for bs, off in offs:
            if bs.get("type") == "brand" and bs.get("mode") == "subscribe" and "press_at" not in bs:
                for text, s0, s1 in sents:          # press the button as the voice says "subscribe"
                    i = text.lower().find("subscribe")
                    if i >= 0:
                        bs["press_at"] = round(max(0.9, s0 + (s1 - s0) * i / max(1, len(text)) + 0.2 - off), 2)
                        break


def _visual_specs(v: dict) -> list:
    """The animation specs inside a visual (and its shots), so narrate() can hand them the line timings."""
    out = []
    if v.get("kind") == "anim" and isinstance(v.get("spec"), dict):
        out.append(v["spec"])
    for sh in v.get("shots", []):
        out += _visual_specs(sh)
    return out


def ambient_bed(seconds: float, seed: int) -> np.ndarray:
    """Slow, soft synth pad (minor-ish chords, long fades). Made by code, so no licence is needed."""
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    out = np.zeros(n + SR * 8, np.float32)
    progressions = [[57, 53, 48, 55], [50, 46, 53, 48], [52, 48, 55, 50], [45, 53, 48, 52]]
    prog = progressions[int(rng.integers(len(progressions)))]
    bar = 8.0
    t = np.arange(int(bar * 1.5 * SR)) / SR
    env = np.minimum(1, t / 2.5) * np.minimum(1, np.maximum(0, (bar * 1.5 - t) / 3.0))
    k = 0
    pos = 0
    while pos < n:
        root = prog[k % len(prog)]
        chord = [root, root + 7, root + 12, root + (3 if k % 2 else 4) + 12]
        tone = np.zeros_like(t, dtype=np.float32)
        for m in chord:
            f = 440 * 2 ** ((m - 69) / 12)
            for det in (-0.6, 0.6):
                tone += np.sin(2 * np.pi * (f + det) * t + rng.uniform(0, 6.28)).astype(np.float32)
        tone *= env.astype(np.float32) / (len(chord) * 2)
        seg = out[pos:pos + len(tone)]
        seg += tone[:len(seg)]
        pos += int(bar * SR)
        k += 1
    # gentle low-pass via moving average
    ker = np.ones(24, np.float32) / 24
    return np.convolve(out[:n], ker, mode="same")


MUSIC = {"calm": 1.0, "wonder": 1.2, "lift": 1.15, "tension": 0.85, "drop": 0.0, "breakroom": 0.45, "sting": 0.2}


def _sting(stab_at: float = 1.4) -> np.ndarray:
    """The channel sting, identical in every video: an airy rising swell into a bright major chord stab and a high chime,
    landing as the opener's score badge hits 100."""
    n = int((stab_at + 2.6) * SR)
    out = np.zeros(n, np.float32)
    rng = np.random.default_rng(2026)
    m = int(stab_at * SR)
    sw = rng.standard_normal(m).astype(np.float32)
    tt = np.linspace(0, 1, m, dtype=np.float32)
    for k in (60, 25, 10):                    # noise sweep that brightens as it rises
        seg = slice(int(m * (1 - 10 / k / 1.2)) if k != 60 else 0, m)
        sw[seg] = np.convolve(sw[seg], np.ones(k, np.float32) / k, mode="same")
    out[:m] = sw * tt ** 2.2 * 0.35
    rise = 2 * np.pi * np.cumsum(220 + 220 * tt ** 2) / SR      # a tone gliding up an octave into the stab
    out[:m] += np.sin(rise).astype(np.float32) * tt ** 3 * 0.18
    t = np.arange(n - m, dtype=np.float32) / SR
    env = np.exp(-t * 2.4) * np.minimum(1, t / 0.008)
    for f, g in ((261.6, 1.0), (329.6, 0.8), (392.0, 0.8), (523.3, 0.6), (130.8, 0.7)):
        out[m:] += (np.sin(2 * np.pi * f * t) + 0.25 * np.sin(4 * np.pi * f * t)) * env * g * 0.16
    c = _chime(1568.0, 2.4)[:n - m]
    out[m:m + len(c)] += c * 0.5
    return out


def _whoosh(rng, seconds=0.9) -> np.ndarray:
    """Soft air sweep for chapter cuts: filtered noise with a rising then falling envelope."""
    n = int(seconds * SR)
    x = rng.standard_normal(n).astype(np.float32)
    ker = np.ones(40, np.float32) / 40
    x = np.convolve(x, ker, mode="same")
    t = np.linspace(0, 1, n, dtype=np.float32)
    return x * (np.sin(np.pi * t) ** 2) * (0.4 + 0.6 * t)


def _chime(f0=880.0, seconds=1.6) -> np.ndarray:
    t = np.arange(int(seconds * SR), dtype=np.float32) / SR
    return (np.sin(2 * np.pi * f0 * t) + 0.4 * np.sin(2 * np.pi * f0 * 1.5 * t)) * np.exp(-t * 3.2) * 0.5


def _layers(n: int, rng) -> tuple:
    """Extra music colours: a slow low pulse for tension and a high shimmer for wonder."""
    t = np.arange(n, dtype=np.float32) / SR
    pulse = (np.sin(2 * np.pi * 55 * t) + 0.5 * np.sin(2 * np.pi * 82.4 * t)) * (0.55 + 0.45 * np.sin(2 * np.pi * 0.5 * t)) ** 3
    notes = [880.0, 1046.5, 1318.5, 1174.7]
    shim = np.zeros(n, np.float32)
    step = int(1.6 * SR)
    for k, i in enumerate(range(0, n, step)):
        c = _chime(notes[k % len(notes)], 2.4)
        shim[i:i + len(c)] += c[:max(0, n - i)] * 0.5
    return pulse.astype(np.float32), shim


def _groove(n: int) -> np.ndarray:
    """Warm lo-fi loop for break-room scenes: soft swung kick, brushed hat and a mellow two-chord pad (78 bpm)."""
    t = np.arange(n, dtype=np.float32) / SR
    beat = 60 / 78
    out = np.zeros(n, np.float32)
    kick = np.sin(2 * np.pi * 52 * np.arange(int(0.25 * SR)) / SR) * np.exp(-np.arange(int(0.25 * SR)) / SR * 14)
    rng = np.random.default_rng(7)
    hat = rng.standard_normal(int(0.06 * SR)).astype(np.float32) * np.exp(-np.arange(int(0.06 * SR)) / SR * 60)
    hat = np.diff(hat, prepend=0)
    k = 0
    pos = 0.0
    while pos * SR < n:
        i = int(pos * SR)
        if k % 4 in (0, 2):
            out[i:i + len(kick)] += kick[:max(0, n - i)] * 0.9
        j = int((pos + beat * 0.58) * SR)       # swung off-beat hat
        out[j:j + len(hat)] += hat[:max(0, n - j)] * 0.25
        pos += beat
        k += 1
    bar = 4 * beat
    chords = [(220.0, 261.6, 329.6, 392.0), (174.6, 220.0, 261.6, 329.6)]   # Am7 then Fmaj7
    pad = np.zeros(n, np.float32)
    for ci, b0 in enumerate(np.arange(0, n / SR, bar)):
        a0, a1 = int(b0 * SR), min(n, int((b0 + bar) * SR))
        tt = t[a0:a1] - b0
        env = np.minimum(1, tt / 0.6) * np.minimum(1, (bar - tt) / 0.6)
        for f in chords[ci % 2]:
            pad[a0:a1] += np.sin(2 * np.pi * f * tt + 0.3 * np.sin(2 * np.pi * 0.25 * tt)) * env * 0.18
    wobble = 1 + 0.004 * np.sin(2 * np.pi * 0.7 * t)              # tape wobble
    return (out + pad) * wobble


def mix(scenes: list, starts: list, total: float, seed: int) -> np.ndarray:
    n = int(total * SR) + SR
    voice = np.zeros(n, np.float32)
    talk = np.zeros(n, np.float32)
    for sc, st in zip(scenes, starts):
        i = int(st * SR)
        a = sc["audio"]
        voice[i:i + len(a)] += a[:max(0, n - i)]
        for _, s0, s1 in sc["sentences"]:
            talk[int((st + s0) * SR):int((st + s1) * SR)] = 1
    peak = max(1e-6, float(np.percentile(np.abs(voice), 99.9)))
    voice = voice / peak * 0.8
    bed = ambient_bed(total + 1, seed)[:n]
    bed = np.pad(bed, (0, n - len(bed)))
    bed = bed / max(1e-6, float(np.max(np.abs(bed)))) * 0.115     # render QC: voice 10 dB+ above the music
    # music cues from the screenplay: each scene can ask for calm, wonder, lift, tension or a drop to silence
    rng = np.random.default_rng(seed + 1)
    gain = np.ones(n, np.float32)
    tens = np.zeros(n, np.float32)
    wond = np.zeros(n, np.float32)
    lofi = np.zeros(n, np.float32)
    sfx = np.zeros(n, np.float32)
    for sc, st in zip(scenes, starts):
        a, b = int(st * SR), int((st + sc["dur"]) * SR)
        cue = sc.get("music", "calm")
        gain[a:b] = MUSIC.get(cue, 1.0)
        tens[a:b] = cue == "tension"
        wond[a:b] = cue in ("wonder", "lift")
        lofi[a:b] = cue == "breakroom"
        kind = sc["visual"].get("kind")
        hit = _whoosh(rng) * 0.10 if kind == "title" else (_chime(660.0) * 0.06 if kind == "stat" else None)
        if sc.get("sfx") == "whoosh":
            hit = _whoosh(rng) * 0.10
        if cue == "sting":                     # channel opener: the sting starts on the scene's first frame
            st_ = _sting() * 0.55
            sfx[a:a + len(st_)] += st_[:max(0, n - a)]
        if hit is not None:
            i0 = max(0, a - int(0.25 * SR))
            sfx[i0:i0 + len(hit)] += hit[:max(0, n - i0)]
    sm = np.ones(int(0.8 * SR), np.float32) / int(0.8 * SR)
    gain, tens, wond, lofi = (np.convolve(x, sm, mode="same") for x in (gain, tens, wond, lofi))
    pulse, shim = _layers(n, rng)
    bed = bed * gain + 0.05 * pulse * tens + 0.035 * shim * wond
    if lofi.any():
        g = _groove(n)
        bed = bed + g / max(1e-6, float(np.max(np.abs(g)))) * 0.11 * lofi
    ker = np.ones(int(0.4 * SR), np.float32) / int(0.4 * SR)
    duck = np.convolve(talk, ker, mode="same")
    bed *= 1.0 - 0.72 * duck              # render QC: voice at least 10 dB over the music everywhere
    fade = np.ones(n, np.float32)
    f = int(2 * SR)
    fade[:f] = np.linspace(0, 1, f)
    end = int(total * SR)
    fade[max(0, end - f):end] = np.linspace(1, 0, min(f, end))
    fade[end:] = 0
    out = voice + bed * fade + sfx
    a = np.abs(out)                         # soft limiter: no hard clipping on loud peaks
    k = 0.85
    over = a > k
    out[over] = np.sign(out[over]) * (k + (1 - k) * np.tanh((a[over] - k) / (1 - k)))
    return np.clip(out * 0.97, -1, 1)


def write_wav(path: Path, a: np.ndarray) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((a * 32767).astype(np.int16).tobytes())


# --------------------------------------------------------------------------
# pictures
# --------------------------------------------------------------------------

_KEEP_NOTE = ("not to scale", "imagined", "not nasa", "made-up", "greenhouse", "exaggerated", "bare rock")


def clean_credit(text: str) -> str:
    """Rule 19: keep only notes a viewer needs (footage credits, imagined views, our-score and to-scale hedges)."""
    text = (text or "").strip()
    if not text or "·" in text:          # required footage credit
        return text
    parts = [p.strip() for p in re.split(r"(?<!\()[;.](?:\s+|$)", text) if p.strip()]
    keep = [p.split(":", 1)[1].strip() if p.lower().startswith("illustration:") else p
            for p in parts if any(k in p.lower() for k in _KEEP_NOTE)]
    keep = [k[0].upper() + k[1:] for k in keep if k]
    return " · ".join(keep)


class Frame:
    """Draws one scene's frames. Each kind prepares a big canvas once, then crops per frame."""

    def __init__(self, sc: dict, W: int, H: int, rng: random.Random):
        self.sc, self.W, self.H, self.rng = sc, W, H, rng
        v = sc["visual"]
        self.kind = v["kind"]
        self.credit = v.get("credit", "")
        self.anim = None
        if self.kind in ("stat", "title") and not v.get("path"):
            spec = dict(v, type=self.kind)
            self.anim = motion.make(spec, W, H, sc["dur"], rng.randint(0, 10 ** 6), _SURF)
        elif self.kind == "anim":
            self.anim = motion.make(v["spec"], W, H, sc["dur"], rng.randint(0, 10 ** 6), _SURF)
            self.credit = self.credit or self.anim.note_text
        elif self.kind == "chart" and v.get("frames"):
            # bars and histograms grow in, then the camera eases in a little
            self.frames = [Image.open(f).convert("RGB") for f in v["frames"]]
            self.move = (1.0, 1.05, 0, 0)
        elif self.kind in ("image", "chart", "map"):
            self.canvas = self._picture(Path(v["path"]), cover=True)
            z0, z1 = (1.0, 1.12) if rng.random() < 0.6 else (1.12, 1.0)
            if self.kind != "image":
                z0, z1 = 1.0, 1.04
            ang = rng.uniform(0, 2 * math.pi)
            self.move = (z0, z1, math.cos(ang), math.sin(ang))
        elif self.kind == "video":
            from assets import probe_seconds
            length = probe_seconds(v["path"])
            start = float(v.get("start", max(0.0, length * 0.15)))
            start = bright_in(v["path"], start, sc["dur"] * float(v.get("speed", 1.0)), length, v.get("min_luma"))
            if start is None:
                fb = v.get("fallback") or {}
                if fb.get("kind") == "anim":       # render QC: never sit on black footage
                    self.kind = "anim"
                    self.anim = motion.make(fb["spec"], W, H, sc["dur"], rng.randint(0, 10 ** 6), _SURF)
                    self.credit = self.anim.note_text
                    self._finish(sc, v, W, H)
                    return
                start = float(v.get("start", max(0.0, length * 0.15)))
            speed = float(v.get("speed", 1.0))
            vf = (f"setpts=PTS/{speed},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},format=rgb24")
            if v.get("fit"):                   # render QC: shrink and lift footage whose own labels sit where captions go
                fw, fh = int(W * float(v["fit"])) // 2 * 2, int(H * float(v["fit"])) // 2 * 2
                vf = (f"setpts=PTS/{speed},scale={fw}:{fh}:force_original_aspect_ratio=increase,crop={fw}:{fh},"
                      f"pad={W}:{H}:{(W - fw) // 2}:{max(0, (H - fh) // 2 - int(H * 0.05))}:color=0x0a0e1e,fps={FPS},format=rgb24")
            self.proc = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-stream_loop", "-1", "-ss", f"{start:.2f}",
                                          "-i", v["path"], "-an", "-vf", vf, "-f", "rawvideo", "-"],
                                         stdout=subprocess.PIPE)
            self.last = Image.new("RGB", (W, H), BG)
            self.move = None
        elif self.kind == "stat":
            self.canvas = self._stat(v)
            self.move = (1.0, 1.05, 0, 0)
        elif self.kind == "title":
            self.canvas = self._title(v)
            self.move = (1.04, 1.0, 0, 0)
        else:
            raise ValueError(self.kind)
        self._finish(sc, v, W, H)

    def _finish(self, sc, v, W, H):
        self.label = None
        if sc.get("label") and self.kind in ("image", "video", "stat"):
            self.label = text_block(sc["label"], 40 if W > H else 46, int(W * 0.8), fill=ACCENT, stroke=5)
        self.credit = clean_credit(self.credit)
        self.cred = None
        if self.credit:                     # rule 19: one small line in the fixed top-right corner
            for fs in ((18, 16, 14) if W > H else (21, 18, 16)):
                cb = text_block(self.credit, fs, int(W * (0.6 if W > H else 0.9)), fill=(205, 205, 215),
                                stroke=3, bold=False, align="right")
                bb = cb.getbbox()
                if bb and bb[3] - bb[1] < fs * 1.7:
                    break
            self.cred = cb.crop(bb) if bb else cb
        self.reveal = self.kind == "chart" and not v.get("frames")
        self.low = self.kind in ("chart", "map", "stat") or bool(self.anim and self.anim.low_caption) or bool(v.get("caption_low"))

    def close(self):
        p = getattr(self, "proc", None)
        if p and p.poll() is None:
            p.kill()
            p.wait()

    def _picture(self, path: Path, cover: bool) -> Image.Image:
        cw, ch = int(self.W * 1.15), int(self.H * 1.15)
        im = Image.open(path).convert("RGB")
        r = im.width / im.height
        target = cw / ch
        if cover and 0.75 * target <= r <= 1.6 * target:
            scale = max(cw / im.width, ch / im.height)
            im = im.resize((max(cw, int(im.width * scale)), max(ch, int(im.height * scale))), Image.LANCZOS)
            x, y = (im.width - cw) // 2, (im.height - ch) // 2
            return im.crop((x, y, x + cw, y + ch))
        # very different shape (e.g. portrait photo in a landscape video): blurred fill + fitted picture
        bg = im.resize((cw, ch), Image.BILINEAR).filter(ImageFilter.GaussianBlur(40))
        bg = Image.blend(bg, Image.new("RGB", bg.size, BG), 0.35)
        scale = min(cw * 0.86 / im.width, ch * 0.86 / im.height)
        fg = im.resize((int(im.width * scale), int(im.height * scale)), Image.LANCZOS)
        bg.paste(fg, ((cw - fg.width) // 2, (ch - fg.height) // 2))
        return bg

    def _backdrop(self) -> Image.Image:
        cw, ch = int(self.W * 1.15), int(self.H * 1.15)
        y = np.linspace(0, 1, ch)[:, None, None]
        a = np.array([16, 24, 48])[None, None, :] * (1 - y) + np.array(BG)[None, None, :] * y
        im = Image.fromarray(np.repeat(a, cw, axis=1).astype(np.uint8))
        d = ImageDraw.Draw(im, "RGBA")
        for _ in range(140):
            x, yy, r = self.rng.randint(0, cw), self.rng.randint(0, ch), self.rng.choice([1, 1, 1, 2])
            d.ellipse([x - r, yy - r, x + r, yy + r], fill=(255, 255, 255, self.rng.randint(40, 160)))
        return im

    def _stat(self, v) -> Image.Image:
        im = self._backdrop()
        big = text_block(v["big"], 190 if self.W > self.H else 150, int(self.W * 0.9), fill=ACCENT, stroke=0)
        small = text_block(v.get("small", ""), 64 if self.W > self.H else 58, int(self.W * 0.8), stroke=0, bold=False)
        y = (im.height - big.height - small.height - 20) // 2 - 40
        im.paste(big, ((im.width - big.width) // 2, y), big)
        im.paste(small, ((im.width - small.width) // 2, y + big.height + 20), small)
        return im

    def _title(self, v) -> Image.Image:
        if v.get("path"):
            im = self._picture(Path(v["path"]), cover=True)
            im = Image.blend(im, Image.new("RGB", im.size, BG), 0.45)
        else:
            im = self._backdrop()
        if v.get("kicker"):
            k = text_block(v["kicker"].upper(), 48, int(self.W * 0.8), fill=ACCENT, stroke=0)
            im.paste(k, ((im.width - k.width) // 2, im.height // 2 - 170), k)
        t = text_block(v["text"], 110 if self.W > self.H else 92, int(self.W * 0.82), stroke=0)
        im.paste(t, ((im.width - t.width) // 2, im.height // 2 - 90), t)
        return im

    def at(self, u: float) -> Image.Image:
        """u = 0..1 through the scene."""
        if self.anim is not None:
            im = self.anim.frame(u * self.sc["dur"])
            if getattr(self.anim, "push", False):          # render QC: no frozen holds on cards and charts
                z0, z1 = getattr(self, "push_range", (1.0, 1.04))   # a card carrying on starts where the last one ended
                z = z0 + (z1 - z0) * (u * u * (3 - 2 * u))
                w, h = int(im.width / z), int(im.height / z)
                x, y = (im.width - w) // 2, (im.height - h) // 2
                im = im.crop((x, y, x + w, y + h)).resize((self.W, self.H), Image.BILINEAR)
            return im
        if self.kind == "video":
            if u < 1.0 or self.proc.poll() is None:
                buf = self.proc.stdout.read(self.W * self.H * 3) if self.proc.poll() is None else b""
                if len(buf) == self.W * self.H * 3:
                    self.last = Image.frombytes("RGB", (self.W, self.H), buf)
            if u >= 1.0:
                self.close()
            z = 1.0 + 0.06 * (u * u * (3 - 2 * u))      # render QC: a slow push so still footage never reads frozen
            w, h = self.W / z, self.H / z
            return self.last.resize((self.W, self.H), Image.BILINEAR,
                                    box=((self.W - w) / 2, (self.H - h) / 2, (self.W + w) / 2, (self.H + h) / 2))
        z0, z1, dx, dy = self.move
        e = u * u * (3 - 2 * u)
        z = z0 + (z1 - z0) * e
        if getattr(self, "frames", None):
            t = u * self.sc["dur"]
            k = min(len(self.frames) - 1, max(0, int((t - 0.25) / 1.4 * len(self.frames))))
            im = self.frames[k]
            w, h = self.W / z, self.H / z
            return im.resize((self.W, self.H), Image.BILINEAR,
                             box=((self.W - w) / 2, (self.H - h) / 2, (self.W + w) / 2, (self.H + h) / 2))
        cw, ch = self.canvas.size
        w, h = min(cw, cw / (1.15 * z) * 1.1), min(ch, ch / (1.15 * z) * 1.1)
        mx, my = (cw - w) / 2, (ch - h) / 2
        cx = cw / 2 + dx * mx * (e - 0.5) * 1.6
        cy = ch / 2 + dy * my * (e - 0.5) * 1.6
        box = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
        frame = self.canvas.resize((self.W, self.H), Image.BILINEAR, box=box)
        if self.reveal and u < 0.55:
            # charts draw themselves left to right while they are explained
            k = min(1.0, 0.12 + u / 0.55 * 0.88)
            x = int(self.W * (0.08 + 0.9 * k))
            y0, y1 = int(self.H * 0.14), int(self.H * 0.86)
            part = frame.crop((x, y0, self.W, y1))
            frame.paste(Image.blend(part, Image.new("RGB", part.size, BG), 0.92), (x, y0))
        return frame


class Shots:
    """A scene told in several quick shots (each its own Frame), with short dissolves between them."""
    FADE = 0.35

    def __init__(self, sc: dict, W: int, H: int, rng: random.Random):
        self.sc, self.W, self.H, self.rng = sc, W, H, rng
        shots = sc["visual"]["shots"]
        wts = [float(x.get("w", 1.0)) for x in shots]
        tot = sum(wts)
        self.bounds, t = [], 0.0
        for w in wts:
            self.bounds.append((t, t + sc["dur"] * w / tot))
            t += sc["dur"] * w / tot
        self.shots = shots
        self.i, self.fr, self.prev_last = -1, None, None
        self.kind, self.label, self.cred, self.low = "shots", None, None, False

    def _open(self, i):
        if self.fr is not None:
            self.prev_last = self.fr.at(1.0)
            self.fr.close()
        a, b = self.bounds[i]
        sub = {"visual": self.shots[i], "dur": b - a, "label": self.shots[i].get("label")}
        self.fr = Frame(sub, self.W, self.H, self.rng)
        self.i = i
        self.kind, self.label, self.cred, self.low = self.fr.kind, self.fr.label, self.fr.cred, self.fr.low

    def at(self, u: float) -> Image.Image:
        t = u * self.sc["dur"]
        i = next((k for k, (a, b) in enumerate(self.bounds) if t < b), len(self.bounds) - 1)
        if i != self.i:
            self._open(i)
        a, b = self.bounds[i]
        im = self.fr.at(min(1.0, (t - a) / max(1e-6, b - a)))
        if i > 0 and self.prev_last is not None and t - a < self.FADE:
            drawn = ("anim", "title", "stat")
            if self.shots[i - 1].get("kind") in drawn and self.shots[i].get("kind") in drawn:
                h = self.FADE / 2          # render QC: two drawn shots both carry text, so dip through the background
                bg = Image.new("RGB", im.size, BG)
                im = Image.blend(self.prev_last, bg, (t - a) / h) if t - a < h else Image.blend(bg, im, (t - a - h) / h)
            else:
                im = Image.blend(self.prev_last, im, (t - a) / self.FADE)
        return im

    def close(self):
        if self.fr is not None:
            self.fr.close()


_LUMA = {}


def bright_in(path, start: float, need: float, length: float, min_luma=None) -> float:
    """Render QC: pick a clip in-point near the screenplay's that never sits on a near-black stretch
    (98% of pixels under 6% brightness for more than a quarter second) and doesn't run off the clip's end.
    Returns None when the clip has no such window, so the scene falls back to its drawn stand-in."""
    if path not in _LUMA:
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-an", "-vf", "fps=4,scale=64:36,format=gray",
                              "-f", "rawvideo", "-"], capture_output=True).stdout
        fr = np.frombuffer(raw, np.uint8).reshape(-1, 36 * 64) if raw else np.zeros((0, 2304), np.uint8)
        _LUMA[path] = (np.mean(fr < 15, axis=1) >= 0.98) if len(fr) else np.zeros(0, bool)
    dark = _LUMA[path]
    if min_luma:                       # render QC: a mostly black opening counts as dark for this clip
        key = (path, "mean")
        if key not in _LUMA:
            raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-an", "-vf", "fps=4,scale=64:36,format=gray",
                                  "-f", "rawvideo", "-"], capture_output=True).stdout
            _LUMA[key] = np.frombuffer(raw, np.uint8).reshape(-1, 2304).mean(axis=1) if raw else np.zeros(0)
        m = _LUMA[key][:len(dark)]
        dark = dark.copy()
        dark[:len(m)] |= m < float(min_luma)
    if not len(dark):
        return start
    n = int(round(need * 4))

    def ok(s0):
        w = dark[int(s0 * 4):int(s0 * 4) + n]
        if len(w) < min(n, len(dark)):
            return False
        run = 0
        for x in w:
            run = run + 1 if x else 0
            if run > 1:
                return False
        return True
    tries = sorted(np.arange(0, max(0.0, length - need) + 0.01, 0.25), key=lambda x: abs(x - start))
    for s0 in tries:
        if ok(s0):
            if abs(s0 - start) > 0.3:
                print(f"clip {Path(path).name}: in-point moved {start:.1f} -> {s0:.1f} s to avoid a dark stretch", flush=True)
            return float(s0)
    print(f"clip {Path(path).name}: no bright {need:.1f} s window; using the scene's drawn stand-in", flush=True)
    return None


_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen " \
        "seventeen eighteen nineteen".split()
_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def number_words(n: int) -> str:
    n = int(round(n))
    if n == 100:
        return "hundred"
    if n < 20:
        return _ONES[n]
    t, o = divmod(n, 10)
    return _TENS[t] + ("-" + _ONES[o] if o else "")


ROW_WORDS = {"size": ("size", "earth-sized", "width", "wider", "big"), "ground": ("ground", "rocky"),
             "temperature": ("temperature", "bare rock", "water", "too hot", "too cold"),
             "star": ("star", "red dwarf", "sun-like")}


def _word_time(sentences, words, last=False, end=False):
    """When a word is spoken in a scene, estimated from its place in its sentence (speech runs at an even pace).
    end=True gives the time the word or phrase finishes."""
    hits = []
    for text, a, b in sentences:
        low = text.lower()
        for w in words:
            for mm in re.finditer(r"\b" + re.escape(w.lower()) + r"\b", low):
                hits.append(a + (b - a) * (mm.end() if end else mm.start()) / max(1, len(low)))
    if not hits:
        return None
    return max(hits) if last else min(hits)


def cue_scorecard(sc: dict):
    """Render QC: a score card's rows fill as each one is named and its total lands on the spoken number."""
    v = sc["visual"]
    if v.get("kind") != "anim" or not sc.get("sentences"):
        return
    sp = v["spec"]
    if sp.get("type") == "league" and sp.get("late_on"):      # the late row appears as it is introduced
        t = _word_time(sc["sentences"], [sp["late_on"]], end=True)
        if t is not None:
            sp["late_t"] = t
        return
    if sp.get("type") != "scorecard":
        return
    cues = {}
    for k in sp.get("rows", list(ROW_WORDS)):
        t = _word_time(sc["sentences"], (sp.get("row_words") or {}).get(k) or ROW_WORDS.get(k, ()))
        if t is not None:
            cues[k] = t
    sp["cue_rows"] = cues
    if sp.get("total", True) and sp.get("score"):
        t = _word_time(sc["sentences"], [number_words(sp["score"]["total"])], last=True)
        if sp.get("land_on"):           # no number spoken: the total lands as this phrase ends
            t = _word_time(sc["sentences"], [sp["land_on"]], end=True)
        if t is not None:
            sp["cue_total"] = t
    if sp.get("score") and sp["score"].get("raw", 0) > sp["score"]["total"]:   # a capped score: count to raw, then drop
        for key, words in (("cue_raw", [number_words(sp["score"]["raw"])]), ("cue_drop", ["drops", "held"])):
            t = _word_time(sc["sentences"], words)
            if t is not None:
                sp[key] = t
    t = _word_time(sc["sentences"], ["deal-breaker"])
    if t is not None:
        sp["cue_breaker"] = t
    if sp.get("done") and sp.get("score") and sp.get("total", True):   # a card carrying on keeps its running total up
        sp["carry_sub"] = int(round(sum(sp["score"]["parts"].get(k) or 0 for k in sp["done"])))
    if sp.get("subtotal") and sp.get("score"):      # a spoken running total gets a grey "so far" chip
        sub = int(round(sum(sp["score"]["parts"].get(k) or 0 for k in sp.get("rows", list(ROW_WORDS)))))
        sp["sub_value"] = sub
        t = _word_time(sc["sentences"], [number_words(sub)], last=True)
        if t is not None:
            sp["cue_sub"] = t


_BANDS = {}


def cap_band(img):
    """A rounded dark band a little larger than the caption."""
    key = (img.width, img.height)
    if key not in _BANDS:
        b = Image.new("RGBA", (img.width + 40, img.height + 12), (0, 0, 0, 0))
        ImageDraw.Draw(b).rounded_rectangle([0, 0, b.width - 1, b.height - 1], 14, fill=(6, 8, 18, 150))
        _BANDS[key] = b
    return _BANDS[key]


def cue_items(sc: dict):
    """Interest meter: lineup planets, their tags and postcard lines appear as the voice names them.
    An item's "on" (and "tag_on") lists words; a postcard's "line_on" lists one word per line."""
    if not sc.get("sentences"):
        return
    v = sc["visual"]
    if v.get("kind") == "shots":
        wts = [float(x.get("w", 1.0)) for x in v["shots"]]
        tot, t0, parts = sum(wts), 0.0, []
        for x, w in zip(v["shots"], wts):
            parts.append((x, t0))
            t0 += sc["dur"] * w / tot
    else:
        parts = [(v, 0.0)]
    for x, off in parts:
        sp = x.get("spec") or (x.get("fallback") or {}).get("spec") or {}
        seen = {}
        for it in (sp.get("items", []) or []) + (sp.get("zones", []) or []):
            for key, out in (("on", "at"), ("tag_on", "tag_at")):
                if it.get(key):
                    t = _word_time(sc["sentences"], it[key] if isinstance(it[key], list) else [it[key]])
                    if t is not None:
                        n = seen.get((key, round(t, 2)), 0)       # same cue word: stagger the pops 0.25 s apart
                        seen[(key, round(t, 2))] = n + 1
                        it[out] = max(0.0, t - off - 0.1) + 0.25 * n
        if sp.get("type") == "orbits":   # first-time viewer r18: when each planet's name is spoken in this shot
            for it in sp.get("items", []) or []:
                if it.get("name") and not it.get("nolabel"):
                    t = _word_time(sc["sentences"], [it["name"]])
                    if t is not None and t - off > -1.0:
                        it["say_at"] = max(0.0, t - off)
        if sp.get("line_on"):
            ts = [_word_time(sc["sentences"], [w]) for w in sp["line_on"]]
            sp["line_at"] = [None if t is None else max(0.3, t - off - 0.1) for t in ts]


def make_frame(sc: dict, W: int, H: int, rng: random.Random):
    return Shots(sc, W, H, rng) if sc["visual"]["kind"] == "shots" else Frame(sc, W, H, rng)


CAP_FITS = None      # set by render(): True when a caption fits on one line at the caption size


_WEAK_END = {"a", "an", "the", "of", "to", "for", "and", "or", "but", "in", "on", "at", "is", "it's", "its", "our",
             "your", "their", "by", "with", "from", "as", "than", "that", "so", "if", "about"}


_NUMW = {"one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen",
         "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty", "thirty", "forty", "fifty",
         "sixty", "seventy", "eighty", "ninety", "hundred", "thousand", "million", "billion"}


def _num_cut(a: str, b: str) -> bool:
    """True when a cut between words a and b would split a number phrase such as 'two thousand four hundred'."""
    a, b = a.lower().strip(",;:.?!"), b.lower().strip(",;:.?!")
    an = a in _NUMW or a.split("-")[0] in _NUMW or a.isdigit()
    bn = b in _NUMW or b.split("-")[0] in _NUMW or b in ("hundred", "thousand", "million", "billion")
    return (an and (bn or b == "and")) or (a in ("a", "and") and b in _NUMW)


def _split_balanced(ph: list, max_words: int, fits) -> list:
    """Fewest chunks that fit; among those, the cut points that even out the letters per chunk (render QC: no caption
    flashes by faster than the rest) and never end a chunk on a little word like 'the' or 'a'."""
    from itertools import combinations
    n = len(ph)
    for k in range(1, n + 1):
        best, best_cost = None, None
        cuts_iter = combinations(range(1, n), k - 1) if k - 1 <= 4 and n <= 40 else None
        if cuts_iter is None:
            size = -(-n // k)
            chunks = [ph[a:a + size] for a in range(0, n, size)]
            if all(len(c) <= max_words and fits(" ".join(c)) for c in chunks):
                return chunks
            continue
        for cuts in cuts_iter:
            idx = (0,) + cuts + (n,)
            chunks = [ph[idx[i]:idx[i + 1]] for i in range(k)]
            if not all(len(c) <= max_words and fits(" ".join(c)) for c in chunks):
                continue
            lens = [len(" ".join(c)) for c in chunks]
            cost = max(lens) - min(lens)
            cost += sum(30 for c in chunks[:-1] if c[-1].lower().strip(",;:") in _WEAK_END)
            cost += sum(40 for c in chunks if len(c) == 1 and k > 1)
            cost += sum(60 for i in range(k - 1) if _num_cut(chunks[i][-1], chunks[i + 1][0]))
            if best_cost is None or cost < best_cost:
                best, best_cost = chunks, cost
        if best:
            return best
    return [ph]


def caption_chunks(sentences: list, max_words: int = 7, fits=None, drop_speaker: bool = False) -> list:
    """Split each spoken line into short one-line caption chunks, timed in proportion to their letters.
    Render QC rules: at most 7 words (a speaker's name counts), one line only, never across a sentence end,
    a speaker's name stays with their first words, and no chunk is up for under 0.8 s if it can be merged."""
    fits = fits or CAP_FITS or (lambda t: len(t) <= 46)

    def fits2(words):                                 # fits on at most two lines
        line, n = [], 1
        for w in words:
            if line and not fits(" ".join(line + [w])):
                n, line = n + 1, [w]
            else:
                line.append(w)
        return n <= 2 and all(fits(w) for w in words)
    out = []
    for text, s0, s1 in sentences:
        if drop_speaker:          # render QC: the lower third already names who is talking
            text = re.sub(r"^\s*[^:]{1,24}:\s+", "", text)
        parts = re.split(r"(?<=[.!?])\s+(?=\S)", text.strip())
        groups = []                                   # list of (words, sentence index)
        for si, part in enumerate(parts):
            words = part.split()
            phrases, cur = [], []                     # break at commas first (a speaker's name stays put)
            for w in words:
                cur.append(w)
                label = w.endswith(":") and si == 0 and not phrases and len(cur) <= 3
                if w[-1] in ",;:" and len(cur) >= 3 and not label:
                    phrases.append(cur)
                    cur = []
            if cur:
                phrases.append(cur)
            merged = []
            for ph in phrases:                        # rejoin short phrases that fit on one line together
                if merged and (len(ph) <= 2 or len(merged[-1]) <= 2) and len(merged[-1]) + len(ph) <= max_words \
                        and fits(" ".join(merged[-1] + ph)):
                    merged[-1] = merged[-1] + ph
                else:
                    merged.append(ph)
            for ph in merged:                         # then split long phrases, balanced by letters (even reading speed)
                chunks = _split_balanced(ph, max_words, fits)
                groups += [(c, si) for c in chunks]
        total = sum(len(" ".join(g)) for g, _ in groups) or 1
        secs = lambda g: (s1 - s0) * len(" ".join(g)) / total
        k = 0
        while k < len(groups) and len(groups) > 1:
            j = k + 1 if k + 1 < len(groups) else k - 1
            lo, hi = min(k, j), max(k, j)
            merged = groups[lo][0] + groups[hi][0]
            whole = lambda g: sum(1 for x in groups if x[1] == g[1]) == 1 or isinstance(g[1], tuple)
            same = groups[lo][1] == groups[hi][1] or (whole(groups[lo]) and whole(groups[hi]))   # whole sentences only
            quick = secs(groups[k][0]) < 0.9 or len(groups[k][0]) / max(0.05, secs(groups[k][0])) > 4.4
            if quick and same and len(merged) <= max_words + 5 and fits2(merged):   # render QC: a 2-line caption beats a flash
                tag = groups[lo][1] if groups[lo][1] == groups[hi][1] else ("joined", groups[lo][1], groups[hi][1])
                groups[lo:hi + 1] = [(merged, tag)]
                k = max(0, lo - 1)
                continue
            k += 1
        t = s0
        for g, _ in groups:
            d = secs(g)
            out.append((" ".join(g), t, t + d))
            t += d
    for i in range(len(out)):                           # hold a caption through the pause that follows it
        nxt = out[i + 1][1] if i + 1 < len(out) else out[i][2] + 0.5
        out[i] = (out[i][0], out[i][1], max(out[i][2], min(nxt - 0.05, out[i][2] + 0.5)))
    return out


def render(scenes: list, out: Path, work: Path, seed: int = 0, vertical: bool = False, threads: int = 2) -> dict:
    W, H = (1080, 1920) if vertical else (1920, 1080)
    work.mkdir(parents=True, exist_ok=True)
    narrate(scenes)
    starts, t = [], 0.0
    for sc in scenes:
        starts.append(t)
        t += sc["dur"]
    total = t + 1.0
    wav = work / ("mix_v.wav" if vertical else "mix.wav")
    write_wav(wav, mix(scenes, starts, total, seed)[:int(total * SR)])

    global _SURF
    _SURF = motion.Surfaces(work)
    rng = random.Random(seed)
    cap_size = 52 if not vertical else 64
    cap_w = int(W * (0.78 if not vertical else 0.86))
    global CAP_FITS
    _cf, _cd = font(cap_size), ImageDraw.Draw(Image.new("RGB", (1, 1)))
    CAP_FITS = lambda t: _cd.textlength(t, font=_cf) <= cap_w - 12 and len(t) <= 42      # one line only
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", str(wav), "-c:v", "libx264", "-preset", "veryfast",
           "-crf", "18", "-pix_fmt", "yuv420p", "-threads", str(threads),
           # render QC: YouTube-level loudness with a true-peak ceiling, so nothing clips after AAC encoding
           "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "48000", "-ac", "2", "-c:a", "aac", "-b:a", "192k",
           "-shortest", "-movflags", "+faststart", str(out)]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    chapters = []
    timeline = []           # what was cut where, for the render QC agent
    for i, (sc, st) in enumerate(zip(scenes, starts)):
        _sp = sc["visual"].get("spec") or {}
        caps0 = [] if sc["visual"]["kind"] == "title" or (_sp.get("type"), _sp.get("mode")) == ("brand", "opener") \
            or (vertical and _sp.get("type") == "brand" and _sp.get("mode") == "opener") \
            else caption_chunks(sc["sentences"], drop_speaker=bool(sc.get("lines")))
        timeline.append({"scene": i, "start": round(st, 3), "dur": round(sc["dur"], 3), "kind": sc["visual"]["kind"],
                         "music": sc.get("music", "calm"), "moment": sc.get("moment"), "break": bool(sc.get("lines")),
                         "sentences": [[t, round(st + a, 3), round(st + b, 3)] for t, a, b in sc["sentences"]],
                         "captions": [[t, round(st + a, 3), round(st + b, 3)] for t, a, b in caps0]})
    prev_last, prev_kind, prev_spec, prev_push_end = None, None, None, 1.04
    bg_img = Image.new("RGB", (W, H), BG)
    try:
        for sc, st in zip(scenes, starts):
            cue_scorecard(sc)
            cue_items(sc)
            fr = make_frame(sc, W, H, rng)
            kind_now = sc["visual"]["kind"]
            drawn = ("anim", "shots", "title", "stat")
            dip_cut = "title" in (kind_now, prev_kind) or (kind_now in drawn and prev_kind in drawn)
            spec_now = sc["visual"].get("spec") or {}
            note_y = 34 if not vertical else int(H * 0.1)
            if vertical:   # render QC r18: a Short's corner note sits under any heading
                v_ = sc["visual"]
                sps = [v_.get("spec") or {}] + [(x.get("spec") or (x.get("fallback") or {}).get("spec") or {})
                                               for x in v_.get("shots", []) or []]
                for sp_ in sps:
                    txt = sp_.get("heading") or sp_.get("title") or ""
                    if txt:
                        tb_ = motion._text(txt, 52, int(W * 0.86), fill=(255, 255, 255), stroke=4)
                        note_y = max(note_y, int(H * 0.07 + tb_.height + 16))
            if prev_spec and spec_now.get("type") == "scorecard" and prev_spec.get("type") == "scorecard" \
                    and spec_now.get("world") == prev_spec.get("world"):
                dip_cut = False             # the same card carrying on: no blink
                if getattr(fr, "anim", None) is not None and getattr(fr.anim, "push", False):
                    fr.push_range = (prev_push_end, 1.0 if prev_push_end > 1.02 else 1.04)   # render QC: no doubled text
            prev_push_end = getattr(fr, "push_range", (1.0, 1.04))[1]
            prev_kind, prev_spec = kind_now, spec_now
            caps = [(text_block(c, cap_size, cap_w, stroke=5), a, b)
                    for c, a, b in caption_chunks(sc["sentences"], drop_speaker=bool(sc.get("lines")))]
            if (spec_now.get("type"), spec_now.get("mode")) == ("brand", "opener"):
                caps = []           # the opener already shows the name and tagline (rule 19: no doubled text)
            if sc["visual"]["kind"] == "title":
                caps = []           # the card already shows the words
                chapters.append((st, sc["visual"]["text"]))
            n = max(1, int(round(sc["dur"] * FPS)))
            last = None
            for i in range(n):
                lt = i / FPS
                im = fr.at(i / max(1, n - 1))
                if prev_last is not None and lt < XFADE:
                    if dip_cut:                 # render QC: both sides carry text, so go through the background
                        h = XFADE / 2
                        im = Image.blend(prev_last, bg_img, lt / h) if lt < h else Image.blend(bg_img, im, (lt - h) / h)
                    else:
                        im = Image.blend(prev_last, im, lt / XFADE)
                if fr.label and lt > 0.3:
                    im.paste(fr.label, ((W - fr.label.width) // 2, int(H * (0.06 if not vertical else 0.12))), fr.label)
                for img, a, b in caps:
                    if a - 0.05 <= lt < b + 0.05 and not (dip_cut and prev_last is not None and lt < XFADE / 2):
                        low = fr.low
                        y = int(H * ((0.925 if low else 0.80) if not vertical else (0.76 if low else 0.70))) - img.height // 2
                        if vertical and spec_now.get("type") == "brand" and spec_now.get("mode") != "opener":
                            y = int(H * 0.835) - img.height // 2   # render QC: under the end card's "Next" line
                        y = min(y, H - img.height - 8)
                        band = cap_band(img)  # render QC: every caption gets a soft backing band, so no planet or glow sits under bare words
                        im.paste(band, ((W - band.width) // 2, y - 6), band)
                        im.paste(img, ((W - img.width) // 2, y), img)
                        break
                if fr.cred and not (prev_last is not None and lt < XFADE):   # render QC r15: no note over the outgoing scene
                    im.paste(fr.cred, (W - fr.cred.width - 54, note_y), fr.cred)
                ff.stdin.write(im.tobytes())
                last = im
            prev_last = fr.at(1.0)
            fr.close()
        # one second of the last picture to end on
        for _ in range(FPS):
            ff.stdin.write(prev_last.tobytes())
    finally:
        ff.stdin.close()
        ff.wait()
    if ff.returncode != 0:
        raise RuntimeError("ffmpeg failed")
    return {"file": str(out), "seconds": round(total, 1), "chapters": chapters, "timeline": timeline}


def chapter_text(chapters: list) -> str:
    lines = []
    for st, title in chapters:
        m, s = divmod(int(st), 60)
        lines.append(f"{m}:{s:02d} {title}")
    if lines and not lines[0].startswith("0:00"):
        lines.insert(0, "0:00 Intro")
    return "\n".join(lines)

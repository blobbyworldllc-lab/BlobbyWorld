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
import subprocess
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from tts import SR, say, split_sentences

FPS = 30
XFADE = 0.45
GAP = 0.28          # pause between sentences
TAIL = 0.55         # pause at the end of a scene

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
    for w in text.split():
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

def narrate(scenes: list) -> None:
    """Adds 'audio' and 'sentences' [(text, start, end)] (relative to the scene) to each scene."""
    for sc in scenes:
        parts, t, sents = [], 0.15, []
        parts.append(np.zeros(int(0.15 * SR), np.float32))
        for s in split_sentences(sc["narration"]):
            a = say(s)
            sents.append((s, t, t + len(a) / SR))
            parts += [a, np.zeros(int(GAP * SR), np.float32)]
            t += len(a) / SR + GAP
        parts.append(np.zeros(int(TAIL * SR), np.float32))
        sc["audio"] = np.concatenate(parts)
        sc["sentences"] = sents
        sc["dur"] = max(len(sc["audio"]) / SR, float(sc.get("min_seconds", 2.5)))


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
    bed = bed / max(1e-6, float(np.max(np.abs(bed)))) * 0.16
    ker = np.ones(int(0.4 * SR), np.float32) / int(0.4 * SR)
    duck = np.convolve(talk, ker, mode="same")
    bed *= 1.0 - 0.55 * duck
    fade = np.ones(n, np.float32)
    f = int(2 * SR)
    fade[:f] = np.linspace(0, 1, f)
    end = int(total * SR)
    fade[max(0, end - f):end] = np.linspace(1, 0, min(f, end))
    fade[end:] = 0
    out = voice + bed * fade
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

class Frame:
    """Draws one scene's frames. Each kind prepares a big canvas once, then crops per frame."""

    def __init__(self, sc: dict, W: int, H: int, rng: random.Random):
        self.sc, self.W, self.H, self.rng = sc, W, H, rng
        v = sc["visual"]
        self.kind = v["kind"]
        self.credit = v.get("credit", "")
        if self.kind in ("image", "chart", "map"):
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
            vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},format=rgb24")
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
        self.label = None
        if sc.get("label") and self.kind in ("image", "video", "stat"):
            self.label = text_block(sc["label"], 40 if W > H else 46, int(W * 0.8), fill=ACCENT, stroke=5)
        self.cred = text_block(self.credit, 22, int(W * 0.6), fill=(220, 220, 225), stroke=3, bold=False,
                               align="right") if self.credit else None
        self.reveal = self.kind == "chart"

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
        if self.kind == "video":
            if u < 1.0 or self.proc.poll() is None:
                buf = self.proc.stdout.read(self.W * self.H * 3) if self.proc.poll() is None else b""
                if len(buf) == self.W * self.H * 3:
                    self.last = Image.frombytes("RGB", (self.W, self.H), buf)
            if u >= 1.0:
                self.close()
            return self.last.copy()
        z0, z1, dx, dy = self.move
        e = u * u * (3 - 2 * u)
        z = z0 + (z1 - z0) * e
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


def caption_chunks(sentences: list, max_words: int = 7) -> list:
    """Split each sentence into short caption chunks, timed in proportion to their letters."""
    out = []
    for text, s0, s1 in sentences:
        words = text.split()
        groups, cur = [], []
        for w in words:
            cur.append(w)
            if len(cur) >= max_words or (w[-1] in ",;:" and len(cur) >= 3):
                groups.append(cur)
                cur = []
        if cur:
            if groups and len(cur) <= 2:
                groups[-1] += cur
            else:
                groups.append(cur)
        total = sum(len(" ".join(g)) for g in groups) or 1
        t = s0
        for g in groups:
            d = (s1 - s0) * len(" ".join(g)) / total
            out.append((" ".join(g), t, t + d))
            t += d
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

    rng = random.Random(seed)
    cap_size = 52 if not vertical else 64
    cap_w = int(W * (0.78 if not vertical else 0.86))
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", str(wav), "-c:v", "libx264", "-preset", "veryfast",
           "-crf", "20", "-pix_fmt", "yuv420p", "-threads", str(threads), "-c:a", "aac", "-b:a", "192k",
           "-shortest", "-movflags", "+faststart", str(out)]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    chapters = []
    prev_last = None
    try:
        for sc, st in zip(scenes, starts):
            fr = Frame(sc, W, H, rng)
            caps = [(text_block(c, cap_size, cap_w, stroke=5), a, b) for c, a, b in caption_chunks(sc["sentences"])]
            if sc["visual"]["kind"] == "title":
                caps = []           # the card already shows the words
                chapters.append((st, sc["visual"]["text"]))
            n = max(1, int(round(sc["dur"] * FPS)))
            last = None
            for i in range(n):
                lt = i / FPS
                im = fr.at(i / max(1, n - 1))
                if prev_last is not None and lt < XFADE:
                    im = Image.blend(prev_last, im, lt / XFADE)
                if fr.label and lt > 0.3:
                    im.paste(fr.label, ((W - fr.label.width) // 2, int(H * (0.06 if not vertical else 0.12))), fr.label)
                for img, a, b in caps:
                    if a - 0.05 <= lt < b + 0.05:
                        low = fr.kind in ("chart", "map")
                        y = int(H * ((0.925 if low else 0.80) if not vertical else (0.86 if low else 0.70))) - img.height // 2
                        im.paste(img, ((W - img.width) // 2, y), img)
                        break
                if fr.cred:
                    im.paste(fr.cred, (W - fr.cred.width - 18, H - fr.cred.height - 10), fr.cred)
                ff.stdin.write(im.tobytes())
                last = im
            prev_last = last if fr.kind == "video" else fr.at(1.0)
            fr.close()
        # one second of the last picture to end on
        for _ in range(FPS):
            ff.stdin.write(prev_last.tobytes())
    finally:
        ff.stdin.close()
        ff.wait()
    if ff.returncode != 0:
        raise RuntimeError("ffmpeg failed")
    return {"file": str(out), "seconds": round(total, 1), "chapters": chapters}


def chapter_text(chapters: list) -> str:
    lines = []
    for st, title in chapters:
        m, s = divmod(int(st), 60)
        lines.append(f"{m}:{s:02d} {title}")
    if lines and not lines[0].startswith("0:00"):
        lines.insert(0, "0:00 Intro")
    return "\n".join(lines)

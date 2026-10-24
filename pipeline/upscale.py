"""
AI upscaling of Muse clips to the channel's 4K output.

Muse renders at 1080p or less; a plain resize to 4K looks soft. Each clip
(and the intro) is upscaled with Real-ESRGAN's animated-video model
(realesrgan-ncnn-vulkan: free, runs on the laptop's GPU through Vulkan, no
key), which redraws clean edges and textures instead of stretching pixels.
Results are cached by file content, so re-assembling an episode is quick.

Without the engine the assembler falls back to a lanczos resize with light
sharpening; setup_laptop.py installs the engine into tools/realesrgan/.

Each shot is upscaled in the background as soon as it passes QA
(start_background, called by muse_bridge), while Muse makes the next shot,
so on a slow GPU the time is hidden in the wait for Muse. Jobs take a lock
and run one at a time, at low priority; assembly then finds them cached.

Engine lookup: config.json -> assembly.upscaler_path, then PATH, then
tools/realesrgan/.

  python pipeline/upscale.py --clip path/to/shot.mp4      (what the background job runs)
"""

import argparse
import contextlib
import hashlib
import json
import math
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import encoding  # noqa: E402
from paths import ROOT  # noqa: E402

ENGINE = "realesrgan-ncnn-vulkan"
MODEL = "realesr-animevideov3"  # trained for animation; has x2, x3 and x4 weights
CACHE = BASE / "upscale_cache"
TOOLS_DIR = ROOT / "tools" / "realesrgan"


WINDOWS_ZIP = ("https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/"
               "realesrgan-ncnn-vulkan-20220424-windows.zip")


class UpscaleFailed(Exception):
    pass


def find_engine(configured: str | None = None) -> Path | None:
    exe = ENGINE + (".exe" if platform.system() == "Windows" else "")
    for candidate in (configured, shutil.which(ENGINE), TOOLS_DIR / exe):
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    return None


def self_test(engine: Path, runner=subprocess.run) -> str | None:
    """None when the engine can upscale on this machine's GPU, else why not."""
    from PIL import Image
    with tempfile.TemporaryDirectory(prefix="upscale_test_") as tmp:
        src, dst = Path(tmp) / "in.png", Path(tmp) / "out.png"
        Image.new("RGB", (64, 36), (40, 160, 90)).save(src)
        cmd = [str(engine), "-i", str(src), "-o", str(dst), "-n", MODEL, "-s", "2"]
        if (Path(engine).parent / "models").is_dir():
            cmd += ["-m", str(Path(engine).parent / "models")]
        try:
            done = runner(cmd, capture_output=True, text=True, timeout=120)
        except (OSError, subprocess.TimeoutExpired) as e:
            return str(e)
        if done.returncode == 0 and dst.exists() and Image.open(dst).size == (128, 72):
            return None
        return ((done.stderr or done.stdout or "").strip().splitlines() or ["no output"])[-1]


def seconds_per_frame(engine: Path, width: int, height: int, scale: int,
                      runner=subprocess.run) -> float:
    """Time one frame of this size through the engine (includes model load,
    so it errs on the slow side)."""
    import time
    from PIL import Image
    with tempfile.TemporaryDirectory(prefix="upscale_speed_") as tmp:
        src, dst = Path(tmp) / "in.jpg", Path(tmp) / "out.jpg"
        Image.effect_noise((width, height), 60).convert("RGB").save(src, quality=90)
        cmd = [str(engine), "-i", str(src), "-o", str(dst), "-n", MODEL, "-s", str(scale)]
        if (Path(engine).parent / "models").is_dir():
            cmd += ["-m", str(Path(engine).parent / "models")]
        t0 = time.monotonic()
        done = runner(cmd, capture_output=True, text=True, timeout=600)
        if done.returncode != 0 or not dst.exists():
            raise UpscaleFailed("speed test failed: " + (done.stderr or done.stdout or "").strip()[-200:])
        return time.monotonic() - t0


def work_left(src: Path, target_height: int, cache: Path | None = None) -> dict | None:
    """What upscaling `src` would cost: {"scale", "frames", "width", "height"},
    or None when it is cached or already big enough."""
    info = _probe(Path(src))
    scale = scale_for(info["height"], target_height)
    if scale == 1 or (Path(cache or CACHE) / f"{_key(Path(src), scale)}.mp4").exists():
        return None
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                          str(src)], capture_output=True, text=True)
    frames = int(float(out.stdout.strip() or 0) * info["fps"]) + 1
    return {"scale": scale, "frames": frames, "width": info["width"], "height": info["height"]}


def _probe(path: Path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height,avg_frame_rate", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True)
    w, h, rate = out.stdout.strip().split(",")[:3]
    num, _, den = rate.partition("/")
    return {"width": int(w), "height": int(h), "fps": float(num) / float(den or 1)}


def scale_for(height: int, target_height: int) -> int:
    """Smallest model scale (2-4) that reaches the target; 1 = already big enough."""
    if height >= target_height * 0.95:
        return 1
    return min(max(math.ceil(target_height / height), 2), 4)


def _key(src: Path, scale: int) -> str:
    h = hashlib.sha1()
    with open(src, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    h.update(f"{MODEL}x{scale}".encode())
    return h.hexdigest()[:16]


@contextlib.contextmanager
def _one_at_a_time(cache: Path):
    """Exclusive lock across processes: one upscale at a time on the GPU, and
    assembly waits for a background job working on the same clip."""
    cache.mkdir(parents=True, exist_ok=True)
    with open(cache / ".lock", "a+b") as f:
        if platform.system() == "Windows":
            import msvcrt
            while True:
                try:
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)  # retries ~10 s, then raises
                    break
                except OSError:
                    continue
            try:
                yield
            finally:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def upscale_video(src: Path, target_height: int, engine: Path, cache: Path | None = None,
                  runner=subprocess.run) -> Path:
    """Upscaled copy of `src` (same frames, fps and sound), or `src` itself
    when it is already big enough."""
    src = Path(src)
    info = _probe(src)
    scale = scale_for(info["height"], target_height)
    if scale == 1:
        return src
    cache = Path(cache or CACHE)
    out = cache / f"{_key(src, scale)}.mp4"
    if out.exists() and out.stat().st_size > 0:
        return out
    with _one_at_a_time(cache):
        if out.exists() and out.stat().st_size > 0:
            return out  # a background job finished it while we waited
        return _upscale(src, info, scale, out, engine, cache, runner)


def _upscale(src: Path, info: dict, scale: int, out: Path, engine: Path, cache: Path, runner) -> Path:
    with tempfile.TemporaryDirectory(prefix="upscale_", dir=cache) as tmp:
        frames_in, frames_out = Path(tmp) / "in", Path(tmp) / "out"
        frames_in.mkdir()
        frames_out.mkdir()
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-q:v", "2",
                        str(frames_in / "f%06d.jpg")], check=True)
        cmd = [str(engine), "-i", str(frames_in), "-o", str(frames_out), "-n", MODEL,
               "-s", str(scale), "-f", "jpg"]
        if (Path(engine).parent / "models").is_dir():
            cmd += ["-m", str(Path(engine).parent / "models")]
        done = runner(cmd, capture_output=True, text=True)
        n_in, n_out = len(list(frames_in.glob("*.jpg"))), len(list(frames_out.glob("*.jpg")))
        if done.returncode != 0 or n_out != n_in or n_in == 0:
            detail = (done.stderr or done.stdout or "").strip()[-300:]
            raise UpscaleFailed(f"{ENGINE} failed on {src.name} ({n_out}/{n_in} frames): {detail}")
        partial = out.with_suffix(".part.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", f"{info['fps']:.6f}",
                        "-i", str(frames_out / "f%06d.jpg"), "-i", str(src),
                        "-map", "0:v", "-map", "1:a?", *encoding.video_args(16, final=False),
                        "-c:a", "copy",
                        "-shortest", str(partial)], check=True)
        partial.replace(out)
    return out


def _settings() -> dict:
    config = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))
    return {"ai_upscale": True, "upscaler_path": None, **(config.get("assembly") or {}),
            "height": config["video"]["height"]}


def start_background(clip: Path, popen=subprocess.Popen) -> bool:
    """Upscale `clip` in a detached low-priority process. False when there is
    nothing to do (upscaling off or no engine installed)."""
    s = _settings()
    if not s["ai_upscale"] or not find_engine(s.get("upscaler_path")) or not Path(clip).exists():
        return False
    CACHE.mkdir(parents=True, exist_ok=True)
    log = open(CACHE / "background.log", "a", encoding="utf-8")
    kw = {"stdout": log, "stderr": subprocess.STDOUT, "stdin": subprocess.DEVNULL}
    if platform.system() == "Windows":
        # DETACHED_PROCESS | CREATE_NO_WINDOW | BELOW_NORMAL_PRIORITY_CLASS
        kw["creationflags"] = 0x00000008 | 0x08000000 | 0x00004000
    else:
        kw["start_new_session"] = True
    popen([sys.executable, str(Path(__file__).resolve()), "--clip", str(Path(clip).resolve())], **kw)
    return True


def main():
    ap = argparse.ArgumentParser(description="AI-upscale one clip into the cache")
    ap.add_argument("--clip", required=True)
    args = ap.parse_args()
    encoding.lower_priority()
    s = _settings()
    engine = find_engine(s.get("upscaler_path"))
    if not engine:
        print(f"{args.clip}: no {ENGINE}; skipped")
        return
    problem = self_test(engine)
    if problem:
        print(f"{args.clip}: {ENGINE} cannot run here ({problem}); skipped")
        return
    try:
        out = upscale_video(Path(args.clip), s["height"], engine)
        print(f"{args.clip}: upscaled -> {out}")
    except (UpscaleFailed, subprocess.CalledProcessError) as e:
        print(f"{args.clip}: upscale failed ({e}); assembly will use the sharpened resize")


if __name__ == "__main__":
    main()

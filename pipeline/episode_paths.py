"""
Where an episode's finished files land: <repo>/output/Episode <N>/.

On the laptop that is C:\\Users\\movov\\Videos\\BlobbyWorld\\output\\Episode 7 for
ep007 (the owner's permanent folder; Episode 6's master already lives in
output\\Episode 6). The folder is created when an episode starts, and the
master, thumbnail, Shorts and package.json are copied there after
--compile. Working files stay in pipeline/episodes/<ep>/.
Configured in config.json "output" (root relative to the repo, folder name).
"""

import json
import re
import shutil
from pathlib import Path

BASE = Path(__file__).parent
ROOT = BASE.parent
CONFIG = json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))


def number(episode: str) -> int:
    m = re.fullmatch(r"ep0*(\d+)", episode.strip().lower())
    if not m:
        raise ValueError(f"episode id must look like ep007, got {episode!r}")
    return int(m.group(1))


def output_dir(episode: str, create: bool = True, root: Path | None = None) -> Path:
    s = {"root": "output", "folder": "Episode {n}", **(CONFIG.get("output") or {})}
    folder = (root or ROOT) / s["root"] / s["folder"].format(n=number(episode))
    if create:
        folder.mkdir(parents=True, exist_ok=True)
    return folder


def deliver(episode: str, files, root: Path | None = None) -> list[Path]:
    """Copy finished files into the episode's output folder; returns the copies."""
    out = output_dir(episode, root=root)
    copied = []
    for f in files:
        f = Path(f)
        if f.is_file():
            dest = out / f.name
            shutil.copy2(f, dest)
            copied.append(dest)
    return copied

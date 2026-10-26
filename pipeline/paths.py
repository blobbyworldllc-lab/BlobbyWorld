"""
Repo-relative paths for every pipeline script.

The repo root is found from this file's location, so the same code runs on the
laptop (wherever the repo is cloned), in GitHub Actions, and in tests. Set
BLOBBY_ROOT to point at a different checkout or media drive.

Usage:
  from paths import ROOT, OUTPUT, DOWNLOADS
  episode_dir = OUTPUT / "Episode 6"
"""

import os
import sys
from pathlib import Path

if str(Path(__file__).parent) not in sys.path:  # importable as pipeline.paths too
    sys.path.insert(0, str(Path(__file__).parent))
import quiet_console  # noqa: E402

quiet_console.install()  # no stray console windows on Windows (see quiet_console.py)

ROOT = Path(os.environ.get("BLOBBY_ROOT") or Path(__file__).resolve().parent.parent)

PIPELINE = ROOT / "pipeline"
BRANDING = ROOT / "branding"
OUTPUT = ROOT / "output"
SCRATCH = ROOT / "scratch"
EPISODES = PIPELINE / "episodes"
DOWNLOADS = PIPELINE / "downloads"
QUEUE_APPROVED = PIPELINE / "queue" / "approved"
QUEUE_RETRY = PIPELINE / "queue" / "retry"
QUEUE_FLAGGED = PIPELINE / "queue" / "flagged"
BLOBBY_PIPELINE = ROOT / "blobby_pipeline"
REFERENCE_IMAGE = ROOT / "Blobby World.png"

# Where draft previews go. Previously hard-coded to a Gemini/Antigravity
# scratch folder on one laptop; override with BLOBBY_PREVIEW_DIR.
PREVIEWS = Path(os.environ.get("BLOBBY_PREVIEW_DIR") or SCRATCH / "previews")


def resolve(p) -> Path:
    """Resolve a config path: absolute paths pass through, relative ones are
    taken relative to the repo root (not the current working directory)."""
    p = Path(p)
    return p if p.is_absolute() else ROOT / p

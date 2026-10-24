"""
Single source of truth for how characters look, read from character_bible.json.

Every prompt builder, guard and QA check uses these functions so the wording
of each character is IDENTICAL in every shot. Different wording between shots
(e.g. "messy dark hair" in one prompt, "neat parted hair" in another) is one
of the causes of the drift seen in ep003-ep006.

Usage:
  from canon import lock_text, height_line, resolve, reference_images
"""

import json
import re
import sys
from pathlib import Path

BASE = Path(__file__).parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

from paths import ROOT  # noqa: E402

BIBLE_PATH = BASE / "character_bible.json"

# Order traits are written in every prompt. Also the per-character traits
# vision QA must score.
LOCK_ORDER = ["age", "height", "build", "skin", "face", "eyes", "brows", "hair",
              "top", "bottom", "shoes", "accessories", "body", "details"]

# Short form for generation prompts: the traits that most often drift. Faces
# come from the reference images, height from height_line(), and the "never"
# lists are enforced by vision QA. QA always uses the full form.
COMPACT_ORDER = ["age", "skin", "hair", "top", "bottom", "shoes", "body", "details"]


def load_bible(path: Path | None = None) -> dict:
    return json.loads(Path(path or BIBLE_PATH).read_text(encoding="utf-8-sig"))


BIBLE = load_bible()


def _key(name: str) -> str:
    return re.sub(r"[^a-z]", "", name.lower())


def resolve(name: str, bible: dict | None = None) -> tuple[str, dict]:
    """Return (bible_key, entry) for a canonical name or alias. Raises KeyError."""
    bible = bible or BIBLE
    k = _key(name)
    for key, entry in bible["characters"].items():
        names = [entry["name"], *entry.get("aliases", [])]
        if k == key or k in (_key(n) for n in names):
            return key, entry
    raise KeyError(f"unknown character {name!r}; not in character_bible.json")


def canonical_name(name: str, bible: dict | None = None) -> str:
    return resolve(name, bible)[1]["name"]


def lock_text(name: str, bible: dict | None = None, compact: bool = False) -> str:
    """'Viv: 6-year-old boy; child height ...; never: ...' — identical every call."""
    _, entry = resolve(name, bible)
    locks = entry.get("locks") or {}
    order = COMPACT_ORDER if compact else LOCK_ORDER
    if compact and not locks.get("age"):
        order = order + ["face"]  # robots/creatures: no face reference image to lean on
    parts = [locks[t] for t in order if locks.get(t)]
    text = f"{entry['name']}: " + "; ".join(parts)
    if entry.get("never") and not compact:
        text += ". Never: " + ", ".join(entry["never"])
    return text


def by_height(names: list[str], bible: dict | None = None) -> list[str]:
    """Canonical names, de-duplicated, tallest first (stable prompt order)."""
    bible = bible or BIBLE
    keys = []
    for n in names:
        key, _ = resolve(n, bible)
        if key not in keys:
            keys.append(key)
    order = bible.get("height_order", [])
    keys.sort(key=lambda k: order.index(k) if k in order else len(order))
    return [bible["characters"][k]["name"] for k in keys]


def height_line(names: list[str], bible: dict | None = None) -> str | None:
    """Relative size rule for the characters in one shot (None if fewer than 2)."""
    bible = bible or BIBLE
    ordered = by_height(names, bible)
    if len(ordered) < 2:
        return None
    sizes = "; ".join(f"{n}: {resolve(n, bible)[1].get('locks', {}).get('height', '')}"
                      for n in ordered)
    return f"SIZE LOCK (same proportions in every frame): {' > '.join(ordered)}. {sizes}"


def reference_images(bible: dict | None = None, root: Path | None = None) -> list[Path]:
    """Reference images that exist on disk, in priority order."""
    bible = bible or BIBLE
    root = Path(root or ROOT)
    anchor = bible.get("identity_anchor", {})
    images = anchor.get("images") or [anchor.get("image")]
    return [root / p for p in images if p and (root / p).exists()]


def required_reference(bible: dict | None = None, root: Path | None = None) -> Path | None:
    bible = bible or BIBLE
    req = bible.get("identity_anchor", {}).get("required")
    return Path(root or ROOT) / req if req else None


def all_locks_text(bible: dict | None = None) -> str:
    bible = bible or BIBLE
    return "\n".join(lock_text(e["name"], bible) for e in bible["characters"].values())

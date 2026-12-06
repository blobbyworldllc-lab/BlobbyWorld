"""Picture check: does every scene SHOW what the voice is saying? (owner's rule, Dec 3 2026)

Runs on the GitHub runner with a free, local image-text model (OpenCLIP ViT-B-32, no API, no quota). Every Short
must pass it before upload; review.py calls it and fails the Short on any problem (fail closed: if the model can't
load or a frame can't be read, the Short fails).

For each story scene (everything except the brand opener, locator map and end card):
  1. take 4 frames spread over the scene and crop the art area (below the captions, above the road);
  2. score each frame against the scene's `shows` text (what the picture must show, written with the script;
     old scripts without it fall back to the scene's narration) and against "wrong picture" texts: a cartoon
     face, a smiley/devil emoji, an arrow icon, an empty sky, the mascot alone;
  3. the scene passes when, on its best frame, the right text wins against every wrong-picture text by at
     least MARGIN and its share (softmax) is at least MIN_SHARE.
Code checks on the script (no model): a scene whose only art is a face emoji fails ("shows a face, not the
subject"); an abstract symbol emoji (arrows, marks, signs) fails; `shows` must share a content word with the
scene's own lines or the title; two story scenes with the same main emoji, or near-identical frames, fail
(except two g_stage scenes: the animal-story format keeps one growing scene on purpose, and every g_stage
scene must add at least one new beat or the render refuses it).

  python -m daily.picture_check OUT_DIR/ID/ID.mp4 OUT_DIR/ID/timeline.json [SCRIPT.json] > picture.json
Exit code 0 = passed, 1 = failed.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

SKIP = {"opener", "locator", "end"}
CROP = (0, 340, 1080, 1180)                 # x0, y0, x1, y1 on the 1080x1920 frame: the art area
MARGIN = float(os.environ.get("PICTURE_MARGIN", "0.01"))
MIN_SHARE = float(os.environ.get("PICTURE_MIN_SHARE", "0.30"))
SAME_FRAME = 0.975                          # image-image cosine above this = the same picture again
MODEL = (os.environ.get("PICTURE_MODEL", "ViT-B-32"), os.environ.get("PICTURE_WEIGHTS", "laion2b_s34b_b79k"))

WRONG = [
    "a cartoon face emoji",
    "a yellow smiley face emoji",
    "a purple devil face emoji",
    "circular arrows icon",
    "an abstract symbol icon",
    "an empty blue sky over a city skyline",
    "a cartoon boy in a sailor uniform standing alone",
]

# Twemoji code points that are only a face or a person's head (no subject), and abstract symbols.
FACE_RANGES = [(0x1F600, 0x1F64F), (0x1F910, 0x1F92F), (0x1F970, 0x1F97A), (0x1F9D0, 0x1F9D0), (0x1F47F, 0x1F47F),
               (0x1F608, 0x1F608), (0x1F921, 0x1F925), (0x1F92A, 0x1F92F), (0x1FAE0, 0x1FAE8), (0x263A, 0x263A)]
SYMBOL_RANGES = [(0x1F500, 0x1F53D), (0x2194, 0x21FF), (0x2B05, 0x2B55), (0x2753, 0x2757), (0x2795, 0x27BF),
                 (0x1F195, 0x1F19A), (0x2714, 0x2716), (0x274C, 0x274E), (0x1F6AB, 0x1F6AB), (0x2705, 0x2705)]
STOP = set("a an the of in on at to with and or its it is are was this that from for by into onto over under "
           "next show shows showing picture drawing diagram card answer".split())


def _in(cp, ranges):
    return any(a <= cp <= b for a, b in ranges)


def _main_cp(ch: str) -> int:
    for x in ch:
        if ord(x) not in (0xFE0F, 0x200D):
            return ord(x)
    return 0


def scene_emojis(sc: dict) -> list:
    out = []
    if sc.get("emoji"):
        out.append(sc["emoji"])
    for k in ("left", "right", "small", "big"):
        if isinstance(sc.get(k), dict) and sc[k].get("emoji"):
            out.append(sc[k]["emoji"])
    for k in ("steps", "events"):
        for it in sc.get(k) or []:
            if it.get("emoji"):
                out.append(it["emoji"])
    for ev in sc.get("beats") or []:            # g_stage: the animals that enter in this scene
        if ev.get("do") == "enter" and ev.get("emoji"):
            out.append(ev["emoji"])
    return out


def _words(s: str) -> set:
    return {w for w in re.findall(r"[a-z]+", s.lower()) if len(w) > 3 and w not in STOP}


def _stem(w: str) -> str:
    return re.sub(r"(ing|es|s|ed)$", "", w)


ACTION_DOS = {"blast", "spray", "spit", "swallow", "hop", "enter"}


def script_problems(script: dict) -> list:
    """Code checks on the script alone (no model)."""
    probs, mains = [], {}
    # Repeat rule (6 Dec 2026, toad video looped the same blast): an action beat is a change to the picture.
    # The same action on the same animal at the same spot (or with no spot) in two places is a repeat.
    seen_actions = {}
    for i, sc in enumerate(script.get("scenes", [])):
        for ev in sc.get("beats") or []:
            if ev.get("do") in ACTION_DOS:
                key = (ev.get("do"), ev.get("id") or ev.get("by"), ev.get("x"), ev.get("y"))
                if key in seen_actions:
                    probs.append(f"scene {i} repeats the action {key[0]!r} on {key[1]!r} "
                                 f"(already in scene {seen_actions[key]}): show it differently")
                seen_actions.setdefault(key, i)
    title = script.get("title", "")
    for i, sc in enumerate(script.get("scenes", [])):
        p = sc.get("painter", "")
        if p in SKIP or not p.startswith("g_"):
            continue
        ems = scene_emojis(sc)
        if ems and all(_in(_main_cp(e), FACE_RANGES) for e in ems):
            probs.append(f"scene {i} ({p}) shows only a face emoji, not what the line is about")
        elif ems and all(_in(_main_cp(e), SYMBOL_RANGES + FACE_RANGES) for e in ems):
            probs.append(f"scene {i} ({p}) shows only an abstract symbol, not what the line is about")
        if sc.get("emoji") and p not in ("g_payoff", "g_hook"):
            mains.setdefault(sc["emoji"], []).append(i)
        shows = sc.get("shows")
        if shows:
            have = {_stem(w) for w in _words(" ".join(sc.get("lines", [])) + " " + title)}
            if not {_stem(w) for w in _words(shows)} & have:
                probs.append(f"scene {i} ({p}): what it shows ({shows!r}) shares no word with what is said")
    for e, idx in mains.items():
        if len(idx) > 1:
            probs.append(f"scenes {idx} all use the same picture {e}")
    return probs


def frames(mp4: Path, start: float, dur: float, n: int = 4) -> list:
    from PIL import Image
    imgs = []
    with tempfile.TemporaryDirectory() as td:
        for k in range(n):
            t = start + dur * (0.2 + 0.7 * k / max(1, n - 1))
            out = Path(td) / f"f{k}.png"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", str(mp4), "-frames:v", "1",
                            str(out)], check=False, capture_output=True)
            if out.exists():
                im = Image.open(out).convert("RGB")
                imgs.append((round(t, 2), im.crop(CROP)))
    return imgs


class Model:
    def __init__(self):
        import open_clip
        import torch
        self.torch = torch
        self.model, _, self.pre = open_clip.create_model_and_transforms(MODEL[0], pretrained=MODEL[1])
        self.model.eval()
        self.tok = open_clip.get_tokenizer(MODEL[0])

    def text(self, texts: list):
        with self.torch.no_grad():
            f = self.model.encode_text(self.tok(texts))
        return f / f.norm(dim=-1, keepdim=True)

    def image(self, ims: list):
        with self.torch.no_grad():
            f = self.model.encode_image(self.torch.stack([self.pre(im) for im in ims]))
        return f / f.norm(dim=-1, keepdim=True)


def target_for(sc: dict) -> str:
    if sc.get("shows"):
        return sc["shows"]
    return " ".join(sc.get("lines", []))[:200]


def check(mp4: Path, timeline: list, script: dict | None = None, model: Model | None = None) -> dict:
    out = {"passed": False, "problems": [], "scenes": [], "model": "/".join(MODEL)}
    scenes = (script or {}).get("scenes") or []
    if script:
        out["problems"] += script_problems(script)
    m = model or Model()
    wrong = m.text(WRONG)
    bests = []
    for i, tl in enumerate(timeline):
        p = tl.get("painter", "")
        if p in SKIP:
            continue
        sc = dict(tl)
        if i < len(scenes) and scenes[i].get("painter") == p:
            sc = {**tl, **scenes[i]}
        target = target_for(sc)
        ims = frames(mp4, tl["start"], tl["dur"])
        if not ims:
            out["problems"].append(f"scene {i} ({p}): no frames could be read")
            continue
        feats = m.image([im for _, im in ims])
        tf = m.text([target])
        sims_t = (feats @ tf.T).squeeze(1)                       # per frame
        sims_w = feats @ wrong.T                                 # frames x wrong
        logits = 100 * m.torch.cat([sims_t.unsqueeze(1), sims_w], dim=1)
        share = logits.softmax(dim=1)[:, 0]
        margin = sims_t - sims_w.max(dim=1).values
        k = int(margin.argmax())
        worst = WRONG[int(sims_w[k].argmax())]
        ok = float(margin[k]) >= MARGIN and float(share[k]) >= MIN_SHARE
        row = {"scene": i, "painter": p, "at_s": ims[k][0], "shows": target, "match": round(float(sims_t[k]), 4),
               "margin": round(float(margin[k]), 4), "share": round(float(share[k]), 3), "closest_wrong": worst,
               "ok": ok}
        out["scenes"].append(row)
        bests.append((i, feats[k], p))
        if not ok:
            out["problems"].append(f"scene {i} ({p}) at {ims[k][0]:.1f}s doesn't show what is said "
                                   f"({target[:60]!r}); looks more like {worst!r}")
    for a in range(len(bests)):
        for b in range(a + 1, len(bests)):
            if bests[a][2] == bests[b][2] == "g_stage":
                continue        # one growing scene by design: render refuses a g_stage scene with no new beat
            s = float(bests[a][1] @ bests[b][1])
            if s > SAME_FRAME:
                out["problems"].append(f"scenes {bests[a][0]} and {bests[b][0]} show the same picture ({s:.3f})")
    out["passed"] = not out["problems"]
    return out


def main(argv) -> int:
    mp4, tl = Path(argv[1]), json.loads(Path(argv[2]).read_text())
    script = json.loads(Path(argv[3]).read_text()) if len(argv) > 3 and argv[3] else None
    try:
        res = check(mp4, tl, script)
    except Exception as e:                                      # fail closed
        res = {"passed": False, "problems": [f"picture check could not run: {type(e).__name__}: {str(e)[:300]}"]}
    print(json.dumps(res, indent=1, ensure_ascii=False))
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))

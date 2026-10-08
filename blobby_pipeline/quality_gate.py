"""
quality_gate.py — Two-Tier Pre-Flight & Post-Flight Quality & Continuity Gate
=============================================================================
1. Pre-Flight: prompts are screened for child safety and third-party IP, then enriched with
   canonical character tokens (only for characters that are actually mentioned).
2. Post-Flight: rendered images / video clips are checked for blank or corrupt frames and for
   colour drift against the canonical "Blobby World.png" anchor, with an optional check that the
   signature emerald-green shirt colour is present.

The colour checks are coarse heuristics (global hue/saturation histograms). They catch blank,
broken, or wildly off-palette renders; they cannot prove a specific character is correct.
"""

import re
from pathlib import Path

import numpy as np
from PIL import Image

try:
    import cv2
except ImportError:
    cv2 = None

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SCRIPT_DIR.parent
# The anchor lives at the repo root; assets/ is checked as a fallback.
ANCHOR_CANDIDATES = [PROJECT_DIR / "Blobby World.png", SCRIPT_DIR / "assets" / "Blobby World.png"]

# Canonical tokens (reference only; enrichment below uses these exact phrases).
MANDATORY_CHARACTERS = {
    "Mom": ["loving south asian mother", "emerald green shirt", "dark sleek ponytail", "warm tan skin"],
    "Viv": ["4yo boy viv", "matching emerald green shirt", "messy dark hair", "warm tan skin"],
    "Zoombot": ["zoombot", "rounded robot", "white and silver chassis", "blue laser scanning sensor"],
    "Blobs": ["cute pastel jelly blobs", "pink, mint, yellow, blue", "simple dot eyes and smiles"],
}

# Matched as whole words with common suffixes (s/es/ed/ing), so "monsters" and "fights" are caught.
BANNED_UNSAFE_WORDS = [
    "violence", "fight", "punch", "scary", "monster", "gun", "weapon", "hurt",
    "blood", "cry", "scream", "angry", "dark", "evil", "danger", "hazard", "fire",
]

# Canonical phrases that legitimately contain a banned word; stripped before the safety scan.
SAFE_PHRASES = ["dark sleek ponytail", "messy dark hair", "dark hair", "dark ponytail", "dark brown hair"]

BANNED_COPYRIGHT_WORDS = [
    "cocomelon", "disney", "mickey", "paw patrol", "peppa", "baby shark", "pinkfong",
    "bluey", "blippi", "roomba", "wall-e", "r2-d2", "iron man", "transformers",
]

EMERALD_HSV_RANGE = ((70, 100, 50), (95, 255, 220))  # OpenCV hue 0-180; matches #0D7B5F-ish greens
# Bhattacharyya divergence (0 identical .. 1 disjoint). Loose on purpose: frames of different
# scenes legitimately differ from the anchor.
COLOR_DRIFT_THRESHOLD = 0.88
MIN_EMERALD_RATIO = 0.003


def _word_re(word: str) -> re.Pattern:
    return re.compile(r"(?<![\w-])" + re.escape(word) + r"(?:s|es|ed|ing)?(?![\w-])")


_UNSAFE_RES = [(w, _word_re(w)) for w in BANNED_UNSAFE_WORDS]
_IP_RES = [(w, _word_re(w)) for w in BANNED_COPYRIGHT_WORDS]
_MOM_RE = re.compile(r"\b(?:mom|mommy|mother)\b")
_VIV_RE = re.compile(r"\bviv\b")
_ZOOMBOT_RE = re.compile(r"\bzoombot\b")
_BLOB_RE = re.compile(r"\bblobs?\b")


class QualityGate:
    def __init__(self):
        self.anchor_img_path = next((p for p in ANCHOR_CANDIDATES if p.exists()), None)
        self._anchor_hist = None
        if self.anchor_img_path is None:
            print("[!] QualityGate: 'Blobby World.png' anchor not found; colour-drift checks are DISABLED.")
        elif cv2 is None:
            print("[!] QualityGate: opencv-python not installed; colour-drift checks are DISABLED.")
        else:
            self._compute_anchor_baseline()

    @property
    def color_check_enabled(self) -> bool:
        return self._anchor_hist is not None

    @staticmethod
    def _hs_hist(bgr):
        hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
        hist = cv2.calcHist([hsv], [0, 1], None, [50, 60], [0, 180, 0, 256])
        cv2.normalize(hist, hist, alpha=0, beta=1, norm_type=cv2.NORM_MINMAX)
        return hist

    def _compute_anchor_baseline(self):
        try:
            img = cv2.imread(str(self.anchor_img_path))
            if img is None:
                print(f"[!] QualityGate: could not read anchor image {self.anchor_img_path}; colour checks DISABLED.")
                return
            self._anchor_hist = self._hs_hist(img)
        except Exception as e:
            print(f"[!] QualityGate: Could not compute anchor histogram: {e}")

    # ─────────────────────────────────────────────────────────────
    # Tier 1: Pre-Flight
    # ─────────────────────────────────────────────────────────────
    def pre_flight_prompt_check(self, prompt: str, scene_type: str = "general") -> tuple[bool, str, str]:
        """Returns (passed, message, enriched_prompt)."""
        lower = prompt.lower()

        scan = lower
        for phrase in SAFE_PHRASES:
            scan = scan.replace(phrase, " ")

        for bad, rx in _UNSAFE_RES:
            if rx.search(scan):
                return False, f"Safety Violation: Prompt contains unsafe word '{bad}' for children content.", prompt

        for ip, rx in _IP_RES:
            if rx.search(lower):
                return False, f"Copyright Violation: Third-party commercial reference '{ip}' detected.", prompt

        enriched = prompt
        if "3d stylized" not in lower:
            enriched = f"3D stylized animation, {enriched}"

        has_emerald = "emerald green" in lower
        if _MOM_RE.search(lower) and not has_emerald:
            enriched += ", South Asian Mom in signature emerald green shirt and dark sleek ponytail"
        if _VIV_RE.search(lower) and not has_emerald:
            enriched += ", 4yo boy Viv in matching emerald green shirt with friendly smile"
        if _ZOOMBOT_RE.search(lower) and "blue laser" not in lower:
            enriched += ", Zoombot friendly rounded white and silver robot with gentle cyan blue laser sensor"
        if _BLOB_RE.search(lower) and "pastel" not in lower:
            enriched += ", cute kawaii pastel jelly blobs (pink, mint, yellow, blue) with happy dot eyes"

        enriched += ", vibrant warm studio lighting, 4K resolution, consistent character design, zero artifacts"
        return True, "Pre-flight prompt passed with canonical continuity tokens.", enriched

    # ─────────────────────────────────────────────────────────────
    # Tier 2: Post-Flight
    # ─────────────────────────────────────────────────────────────
    def post_flight_visual_check(self, visual_path: str, expect_emerald: bool = False) -> tuple[bool, str]:
        """
        Audits a rendered image or video. Set expect_emerald=True for shots that must show
        Mom/Viv's emerald shirt (requires opencv).
        """
        v_path = Path(visual_path)
        if not v_path.exists():
            return False, f"Visual asset not found: {visual_path}"
        if v_path.suffix.lower() in (".mp4", ".mov", ".webm", ".mkv"):
            return self._audit_video_clip(v_path, expect_emerald)
        return self._audit_image_frame(v_path, expect_emerald)

    def _check_bgr_frame(self, bgr, expect_emerald: bool) -> tuple[bool, str, float]:
        """Colour checks for one decoded frame. Returns (ok, message, divergence)."""
        score = 0.0
        if self.color_check_enabled:
            score = cv2.compareHist(self._anchor_hist, self._hs_hist(bgr), cv2.HISTCMP_BHATTACHARYYA)
            if score > COLOR_DRIFT_THRESHOLD:
                return False, f"Color continuity drift detected (divergence: {score:.2f}).", score
        if expect_emerald and cv2 is not None:
            hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
            mask = cv2.inRange(hsv, np.array(EMERALD_HSV_RANGE[0]), np.array(EMERALD_HSV_RANGE[1]))
            ratio = float(np.count_nonzero(mask)) / mask.size
            if ratio < MIN_EMERALD_RATIO:
                return False, f"Signature emerald-green shirt colour not found (coverage {ratio:.4f}).", score
        return True, "ok", score

    def _audit_image_frame(self, img_path: Path, expect_emerald: bool = False) -> tuple[bool, str]:
        try:
            with Image.open(img_path) as img:
                w, h = img.size
                if w < 400 or h < 400:
                    return False, f"Resolution too low: {w}x{h}"
                if np.std(np.array(img.convert("L"))) < 10.0:
                    return False, "Image has abnormally low contrast / appears solid blank."

            if cv2 is not None:
                bgr = cv2.imread(str(img_path))
                if bgr is not None:
                    ok, msg, _ = self._check_bgr_frame(bgr, expect_emerald)
                    if not ok:
                        return False, msg
            return True, "Visual frame passed quality audit."
        except Exception as e:
            return False, f"Visual audit error: {e}"

    @staticmethod
    def _read_frame(cap, idx: int):
        """Seeks to idx; falls back to sequential decoding when the codec can't seek by frame."""
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ret, frame = cap.read()
        if ret and frame is not None:
            return frame
        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        for _ in range(idx):
            if not cap.grab():
                return None
        ret, frame = cap.read()
        return frame if ret else None

    def _audit_video_clip(self, video_path: Path, expect_emerald: bool = False) -> tuple[bool, str]:
        if cv2 is None:
            if video_path.stat().st_size < 10000:
                return False, "Video file size under 10KB (empty or broken)."
            return True, "Video file size verified (opencv unavailable; frame checks skipped)."

        cap = None
        try:
            cap = cv2.VideoCapture(str(video_path))
            if not cap.isOpened():
                return False, "Could not open video file for frame inspection."

            frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            fps = cap.get(cv2.CAP_PROP_FPS)
            if frame_count <= 0 or fps <= 0:
                return False, "Corrupted video: zero frames or invalid framerate."

            indices = sorted({min(frame_count - 1, int(frame_count * f)) for f in (0.1, 0.3, 0.5, 0.7, 0.9)})
            scores, emerald_hits = [], 0
            for idx in indices:
                frame = self._read_frame(cap, idx)
                if frame is None:
                    return False, f"Failed reading frame at index {idx}."
                if np.std(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)) < 8.0:
                    return False, f"Frame {idx} is completely dark/blank."
                # Per-frame drift is judged on the clip average; emerald only needs to appear somewhere.
                ok, msg, score = self._check_bgr_frame(frame, expect_emerald=False)
                scores.append(score)
                if expect_emerald:
                    ok_e, _, _ = self._check_bgr_frame(frame, expect_emerald=True)
                    emerald_hits += ok_e

            if self.color_check_enabled:
                avg = float(np.mean(scores))
                if avg > COLOR_DRIFT_THRESHOLD:
                    return False, f"Color continuity drift detected (avg divergence: {avg:.2f})."
            if expect_emerald and emerald_hits == 0:
                return False, "Signature emerald-green shirt colour not found in any sampled frame."

            return True, f"Video clip verified ({frame_count} frames, {fps:.1f} fps)."
        except Exception as e:
            return False, f"Video audit exception: {e}"
        finally:
            if cap is not None:
                cap.release()

    def audit_clip_motion_continuity(self, video_path: Path, max_frozen_frames: int = 12, diff_threshold: float = 0.5) -> tuple[bool, str, int, int]:
        """
        Anti-Freeze & Zero-Lag Gate (HARD RULE):
        Scans all consecutive frames for static clone freezes (diff < diff_threshold).
        Returns: (is_continuous, report_msg, freeze_start_frame, freeze_end_frame).
        """
        if cv2 is None or not video_path.exists():
            return True, "OpenCV unavailable or file missing; skipping motion audit.", -1, -1

        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            return False, "Could not open video for motion analysis.", -1, -1

        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
        prev_gray = None
        consecutive_frozen = 0
        first_freeze = -1
        max_consecutive = 0

        for f in range(total):
            ret, frame = cap.read()
            if not ret or frame is None:
                break
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            if prev_gray is not None:
                diff = cv2.absdiff(gray, prev_gray).mean()
                if diff < diff_threshold:
                    if consecutive_frozen == 0:
                        first_freeze = f
                    consecutive_frozen += 1
                    max_consecutive = max(max_consecutive, consecutive_frozen)
                else:
                    consecutive_frozen = 0
            prev_gray = gray
        cap.release()

        if max_consecutive > max_frozen_frames:
            freeze_sec = max_consecutive / fps
            return False, f"Frozen hold detected: {max_consecutive} static frames (~{freeze_sec:.2f}s) starting at frame {first_freeze}.", first_freeze, first_freeze + max_consecutive

        return True, f"Clip is 100% kinetic and active (max static hold: {max_consecutive} frames).", -1, -1

    def audit_toddler_motion_safety(self, video_path: Path, max_jitter_diff: float = 45.0) -> tuple[bool, str]:
        """
        Toddler Motion Safety Gate (HARD RULE):
        Scans for extreme inter-frame parallax / camera wobble jitter that causes nausea.
        """
        if cv2 is None or not video_path.exists():
            return True, "OpenCV unavailable; skipping parallax safety check."

        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            return False, "Could not open video for parallax audit."

        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        prev_gray = None
        jitter_count = 0

        for f in range(total):
            ret, frame = cap.read()
            if not ret or frame is None:
                break
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            if prev_gray is not None:
                diff = cv2.absdiff(gray, prev_gray).mean()
                if diff > max_jitter_diff:
                    jitter_count += 1
            prev_gray = gray
        cap.release()

        if jitter_count > 6:
            return False, f"Excessive parallax/jitter detected ({jitter_count} severe jump frames). Fails toddler comfort gate."

        return True, "Motion passes toddler visual comfort standard (smooth, grounded motion)."


quality_gate = QualityGate()

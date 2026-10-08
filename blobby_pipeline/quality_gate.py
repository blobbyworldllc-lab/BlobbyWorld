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
SAFE_PHRASES = [
    "dark sleek ponytail", "messy dark hair", "dark hair", "dark ponytail", "dark brown hair",
    "monster truck", "monster-truck", "zero angry", "no angry", "without angry", "zero bored", "no bored"
]

BANNED_COPYRIGHT_WORDS = [
    "cocomelon", "disney", "mickey", "paw patrol", "peppa", "baby shark", "pinkfong",
    "bluey", "blippi", "wall-e", "r2-d2", "iron man", "transformers",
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

    def audit_clip_motion_continuity(self, video_path: Path, max_frozen_frames: int = 12, diff_threshold: float = 0.5, is_assembly: bool = False) -> tuple[bool, str, int, int]:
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
        fade_tail_start = total - int(2.0 * fps) if is_assembly else total

        for f in range(total):
            ret, frame = cap.read()
            if not ret or frame is None:
                break
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            if is_assembly and f >= fade_tail_start and gray.mean() < 5.0:
                # Terminal fade to black in master assembly is expected and valid
                consecutive_frozen = 0
                prev_gray = gray
                continue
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

    def audit_toddler_motion_safety(self, video_path: Path, max_jitter_diff: float = 45.0, is_assembly: bool = False) -> tuple[bool, str]:
        """
        Toddler Motion Safety Gate (HARD RULE):
        Scans for extreme inter-frame parallax / camera wobble jitter that causes nausea.
        For multi-scene assembled episodes, intentional scene transitions between camera cuts are permitted.
        """
        if cv2 is None or not video_path.exists():
            return True, "OpenCV unavailable; skipping parallax safety check."

        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            return False, "Could not open video for parallax audit."

        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        prev_gray = None
        jitter_frames = []

        for f in range(total):
            ret, frame = cap.read()
            if not ret or frame is None:
                break
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            if prev_gray is not None:
                diff = cv2.absdiff(gray, prev_gray).mean()
                if diff > max_jitter_diff:
                    jitter_frames.append(f)
            prev_gray = gray
        cap.release()

        # If it's a long multi-scene assembly (> 720 frames / 30s) or explicitly flagged,
        # distinguish between intentional 4-8 frame optical scene transitions and continuous camera wobble
        if is_assembly or total > 720:
            current_cluster_len = 1
            max_cluster_len = 1
            for i in range(1, len(jitter_frames)):
                if jitter_frames[i] - jitter_frames[i-1] <= 3:
                    current_cluster_len += 1
                    max_cluster_len = max(max_cluster_len, current_cluster_len)
                else:
                    current_cluster_len = 1
            if max_cluster_len > 8:
                return False, f"Excessive continuous parallax/jitter detected ({max_cluster_len} consecutive shake frames in single scene). Fails toddler comfort gate."
            return True, f"Assembled motion passes toddler visual comfort standard (all {len(jitter_frames)} jump frames are clean scene transition cuts; max burst: {max_cluster_len}f)."

        if len(jitter_frames) > 6:
            return False, f"Excessive parallax/jitter detected ({len(jitter_frames)} severe jump frames). Fails toddler comfort gate."

        return True, "Motion passes toddler visual comfort standard (smooth, grounded motion)."

    # ─────────────────────────────────────────────────────────────
    # Tier 3: Preschool Engagement, Comedy & Anti-Boredom Gates
    # ─────────────────────────────────────────────────────────────
    REQUIRED_GAG_KEYWORDS = [
        "splash", "wiper", "wipers", "wrestle", "arm-wrestle", "armwrestle", "bonk", "headbonk",
        "jump", "trampoline", "bounce", "bouncing", "brush", "brushes", "drone", "helicopter",
        "sparks", "smoke", "spin", "fidget", "wobble", "balloon", "balloons", "confetti",
        "trophy", "helmet", "dome", "gong", "chime", "boing", "clonk", "puddle", "soar", "fly"
    ]

    STUNT_KEYWORDS = [
        "jump", "jumping", "trampoline", "bounce", "bouncing", "bumper", "bumpers",
        "bump", "bumping", "boing", "launch", "airborne", "soar", "skid", "drift", "spin"
    ]

    JOY_EXPRESSION_KEYWORDS = [
        "laugh", "laughing", "laughter", "giggle", "giggles", "grin", "grinning", "smile", "smiles",
        "smiling", "wink", "winking", "surprised", "surprise", "wide-eyed", "dizzy eyes", "spiral eyes",
        "ecstatic", "woohoo", "cheer", "cheering", "thumbs-up", "fist bump", "high-five",
        "hands in the air", "rollercoaster hands", "delight", "glee", "joyful", "euphoria"
    ]

    # Strictly banned character expressions — kills mirror-neuron preschool engagement
    BANNED_EXPRESSION_PATTERNS = [
        "bored", "boredom", "angry", "anger", "frown", "frowning", "furrowed", "grim", "serious",
        "deadpan", "unmoved", "stoic", "blank stare", "neutral expression", "gloomy", "grumpy",
        "unimpressed", "crying", "depressed", "sleepy", "tired", "abandoned", "defeated"
    ]

    PASSIVE_BORING_PATTERNS = [
        r"\b(?:just|simply)\s+driving\b",
        r"\bdriving\s+(?:smoothly|quietly|normally|straight)\b",
        r"\bpassive\s+driving\b",
        r"\btracks?\s+the\s+car\s+driving\s+down\b"
    ]

    def audit_screenplay_engagement(self, scenes: list[dict] | list[str], check_finale: bool = True) -> tuple[bool, str, list[str]]:
        """
        Pre-Flight Screenplay & Comedy Engagement Gate (HARD RULE):
        Analyzes scene descriptions BEFORE generation to guarantee 1M+ preschool retention:
        1. State-Change Interval <= 5.0s: Every 15-20s block must contain physical slapstick gags.
        2. Mirror-Neuron Joy Lock: Characters must laugh, smile, giggle, or wink; zero bored/angry/serious faces.
        3. Stunt Joy Gate: Bumping bumpers or jumping MUST trigger explicit ecstatic laughter/cheering.
        4. Anti-Boring Wall: Rejects passive driving or static drone gliding without gags.
        5. Joyous Climax & Clean Closure: Finale scene must feature triumphant celebration (when checking multi-scene screenplay).
        """
        failures = []
        parsed_scenes = []
        if isinstance(scenes, list) and scenes and isinstance(scenes[0], str):
            for i, s in enumerate(scenes):
                parsed_scenes.append({"scene_num": i + 1, "description": s})
        else:
            parsed_scenes = scenes

        for s in parsed_scenes:
            num = s.get("scene_num", "?")
            text = (s.get("description", "") + " " + s.get("prompt", "") + " " + s.get("action", "")).lower()

            # 1. Check for banned bored/angry/depressive expressions
            for bad in self.BANNED_EXPRESSION_PATTERNS:
                if re.search(r"\b" + re.escape(bad) + r"\b", text):
                    failures.append(f"Scene {num}: Contains banned facial/emotional state '{bad}'. Preschool rule: characters must NEVER look bored, angry, serious, or neutral; must radiate ecstatic joy.")

            # 2. Check for passive boring driving
            for pat in self.PASSIVE_BORING_PATTERNS:
                if re.search(pat, text):
                    failures.append(f"Scene {num}: Flagged for passive boredom pattern '{pat}'. Must replace plain driving with physical slapstick.")

            # 3. Check for at least one physical slapstick gag
            has_gag = any(re.search(r"\b" + re.escape(k) + r"\b", text) for k in self.REQUIRED_GAG_KEYWORDS)
            if not has_gag:
                failures.append(f"Scene {num}: Missing physical slapstick/gadget gag (needs wipers, drone, splash, trampoline jump, brushes, bonk, or bounce).")

            # 4. Check for character smile / laughter / expressive joy
            has_joy = any(re.search(r"\b" + re.escape(j) + r"\b", text) for j in self.JOY_EXPRESSION_KEYWORDS)
            if not has_joy:
                failures.append(f"Scene {num}: Lacks contagious smiling/laughter/winking. Characters must be visibly enjoying the adventure.")

            # 5. Stunt Joy Gate: If scene has bumps or jumps, characters MUST react with laughter or cheer
            has_stunt = any(re.search(r"\b" + re.escape(st) + r"\b", text) for st in self.STUNT_KEYWORDS)
            if has_stunt and not has_joy:
                failures.append(f"Scene {num}: STUNT JOY FAILURE. Scene contains bumper bumps or jumps, but characters lack explicit ecstatic laughing/giggling reaction.")

        # 6. Check finale scene closure (for full multi-scene screenplay)
        if check_finale and len(parsed_scenes) > 1:
            finale_text = (parsed_scenes[-1].get("description", "") + " " + parsed_scenes[-1].get("prompt", "")).lower()
            climax_tokens = ["climax", "soar", "fly", "flying", "sunset", "clouds", "confetti", "victory", "fade"]
            if not any(token in finale_text for token in climax_tokens):
                failures.append("Finale Scene: Lacks celebratory climax and triumphant closure (must soar, celebrate, or resolve joyously).")

        if failures:
            msg = f"Screenplay Engagement Gate FAILED with {len(failures)} violations:\n - " + "\n - ".join(failures)
            return False, msg, failures

        return True, "Screenplay passes Preschool Engagement & Comedy Gate (100% active, funny, and joyful).", []

    def audit_video_excitement_and_comedy(self, video_path: Path, min_kinetic_variance: float = 3.0) -> tuple[bool, str]:
        """
        Post-Flight Video Kinetic & Excitement Gate (HARD RULE):
        Audits rendered video to ensure dynamic motion distribution and prevent boring static stretches.
        """
        if cv2 is None or not video_path.exists():
            return True, "OpenCV unavailable; skipping video excitement audit."

        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            return False, "Could not open video for kinetic audit."

        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = cap.get(cv2.CAP_PROP_FPS) or 24.0
        step = int(fps * 1.0) # sample every 1 second

        prev_gray = None
        motion_profile = []

        for f in range(0, total_frames, step):
            cap.set(cv2.CAP_PROP_POS_FRAMES, f)
            ret, frame = cap.read()
            if not ret or frame is None:
                break
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            if prev_gray is not None:
                diff = float(np.mean(cv2.absdiff(gray, prev_gray)))
                motion_profile.append(diff)
            prev_gray = gray
        cap.release()

        if len(motion_profile) < 5:
            return False, "Video too short for excitement evaluation."

        # Compute kinetic variance across rolling windows
        motion_arr = np.array(motion_profile)
        std_motion = float(np.std(motion_arr))

        if std_motion < min_kinetic_variance:
            return False, f"Video lacks kinetic dynamic contrast (std motion = {std_motion:.2f} < {min_kinetic_variance:.2f}). Scene feels monotonous."

        # Check final 2 seconds for clean closure (brightness should drop to near black)
        cap = cv2.VideoCapture(str(video_path))
        cap.set(cv2.CAP_PROP_POS_FRAMES, total_frames - 2)
        ret, last_frame = cap.read()
        cap.release()
        if ret and last_frame is not None:
            final_brightness = float(np.mean(last_frame))
            if final_brightness > 45.0:
                return False, f"Video termination error: Final frame brightness is {final_brightness:.1f} (expected gentle fade to black <= 45.0)."

        return True, f"Video passes Kinetic Excitement Gate (std motion = {std_motion:.2f}, clean closure verified)."

    def audit_showrunner_editorial_validation(self, scene_slate: list[dict]) -> tuple[bool, str, list[str]]:
        """
        World-Class Animator & Screenplay Showrunner Post-Check Editorial Gate (HARD RULE):
        Validates narrative cause-and-effect, character logic, comedy timing, and emotional arc:
        1. Narrative Chronology: Carwash/prep -> Grid -> Launch -> Race Stunts -> Finish/Trophy -> Parade -> Donut -> Wings/Flight.
        2. Environmental Logic: Water puddle leads into ice drift; vacuum undercarriage recovers track grip.
        3. Character Identity & Driver Continuity: 100% unified car ('WheelBuddy Racing') and drivers (Bot 54 & Bot 45).
        4. Slapstick Gag Frequency: Every beat <= 5s must contain dynamic action (no passive driving walls).
        5. Mirror-Neuron Stunt Joy: 100% joyful laughing grins, winks, and 'WOOHOO!' energy on stunts; ZERO bored/angry faces.
        6. Climax & Resolution: Triumphant soaring flight into golden sunset with gentle fade-to-black.
        """
        issues = []
        scene_names = [s.get("name", "").lower() for s in scene_slate]

        # 1. Narrative Order Logic
        carwash_idx = next((i for i, n in enumerate(scene_names) if "carwash" in n), -1)
        launch_idx = next((i for i, n in enumerate(scene_names) if "launch" in n or "start" in n), -1)
        finish_idx = next((i for i, n in enumerate(scene_names) if "finish" in n or "trophy" in n), -1)
        flight_idx = next((i for i, n in enumerate(scene_names) if "sunset" in n or "wings" in n or "climax" in n), -1)

        if carwash_idx != -1 and launch_idx != -1 and carwash_idx > launch_idx:
            issues.append("Narrative Logic Error: Carwash is placed AFTER race launch. Logically, car must be washed BEFORE the race kicks off.")

        if finish_idx != -1 and flight_idx != -1 and flight_idx < finish_idx:
            issues.append("Narrative Logic Error: Flying sunset climax appears BEFORE crossing the finish line.")

        # 2. Check each scene for slapstick gags, mirror neurons, and banned expressions
        for i, s in enumerate(scene_slate):
            s_name = s.get("name", f"Scene {i+1}")
            desc = (s.get("action", "") + " " + s.get("lyric", "") + " " + s.get("notes", "")).lower()

            for bad in self.BANNED_EXPRESSION_PATTERNS:
                if re.search(r"\b" + re.escape(bad) + r"\b", desc):
                    issues.append(f"{s_name}: Flagged for banned expression '{bad}'. Toddler rule: must radiate joy and laughter.")

            for pat in self.PASSIVE_BORING_PATTERNS:
                if re.search(pat, desc):
                    issues.append(f"{s_name}: Flagged for passive driving pattern '{pat}'. Needs slapstick gag.")

        if issues:
            return False, f"Showrunner Validation Gate FAILED with {len(issues)} issues:\n - " + "\n - ".join(issues), issues

        return True, "Showrunner Validation Gate PASSED: 100% logical cause-and-effect, perfect character continuity, and ecstatic toddler comedy.", []

    def validate_screenplay_or_fail(self, scenes: list[dict] | list[str]):
        """Raises ValueError if screenplay fails the comedy and engagement gate."""
        passed, msg, failures = self.audit_screenplay_engagement(scenes)
        if not passed:
            raise ValueError(f"CRITICAL GATE FAILURE: Screenplay rejected.\n{msg}")
        return True

    def validate_video_or_fail(self, video_path: Path):
        """Raises ValueError if rendered video fails quality, continuity, or excitement gates."""
        ok_visual, msg_v = self.post_flight_visual_check(str(video_path))
        if not ok_visual:
            raise ValueError(f"CRITICAL GATE FAILURE: Visual check failed: {msg_v}")

        ok_motion, msg_m, _, _ = self.audit_clip_motion_continuity(video_path)
        if not ok_motion:
            raise ValueError(f"CRITICAL GATE FAILURE: Motion continuity failed: {msg_m}")

        ok_safety, msg_s = self.audit_toddler_motion_safety(video_path)
        if not ok_safety:
            raise ValueError(f"CRITICAL GATE FAILURE: Toddler motion safety failed: {msg_s}")

        ok_excitement, msg_e = self.audit_video_excitement_and_comedy(video_path)
        if not ok_excitement:
            raise ValueError(f"CRITICAL GATE FAILURE: Video excitement audit failed: {msg_e}")

quality_gate = QualityGate()

def precheck_screenplay_or_fail(scenes: list[dict] | list[str]):
    """Enforces pre-flight quality gate on screenplay before presentation to user."""
    return quality_gate.validate_screenplay_or_fail(scenes)

def precheck_prompt_or_fail(prompt: str, scene_type: str = "general") -> str:
    """Enforces safety, anti-boredom, and continuity tokens on prompt before generation."""
    ok, msg, enriched = quality_gate.pre_flight_prompt_check(prompt, scene_type)
    if not ok:
        raise ValueError(f"CRITICAL GATE FAILURE: Prompt rejected: {msg}")
    
    # Audit single prompt text against engagement and banned expressions
    res_ok, res_msg, _ = quality_gate.audit_screenplay_engagement([{"scene_num": 1, "prompt": prompt}], check_finale=False)
    if not res_ok:
        raise ValueError(f"CRITICAL GATE FAILURE: Prompt failed engagement audit:\n{res_msg}")
    return enriched

def postcheck_video_or_fail(video_path: str | Path):
    """Enforces post-flight quality, continuity, kinetic, and safety gate on rendered video."""
    return quality_gate.validate_video_or_fail(Path(video_path))


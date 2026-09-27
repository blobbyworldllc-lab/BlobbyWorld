"""
Blobby World — Global Configuration
All constants, paths, and quality settings in one place.
"""

from pathlib import Path

# ── Paths ──────────────────────────────────────────────────────────────────
BASE_DIR        = Path(__file__).parent
BRANDING_DIR    = BASE_DIR / "branding"
ASSETS_DIR      = BASE_DIR / "assets"
OUTPUT_DIR      = BASE_DIR / "output"
STORYBOARDS_DIR = BASE_DIR / "storyboards"

SIGNATURE_IMAGE = BRANDING_DIR / "blobby_world_signature.png"

# ── Video Quality ──────────────────────────────────────────────────────────
VIDEO_WIDTH   = 3840
VIDEO_HEIGHT  = 2160
VIDEO_FPS     = 30
VIDEO_CODEC   = "libx264"
AUDIO_CODEC   = "aac"
AUDIO_BITRATE = "320k"
CRF           = 18          # Near-lossless
PRESET        = "slow"

# ── Audio ──────────────────────────────────────────────────────────────────
SAMPLE_RATE   = 44100
AUDIO_CHANNELS = 2

VOICES = {
    "narrator": "en-US-AriaNeural",
    "child":    "en-US-AnaNeural",
    "singing":  "en-US-JennyNeural",
}
TTS_RATE  = "-10%"
TTS_PITCH = "+10Hz"   # edge-tts 7.x uses Hz format (was "+5%" in older versions)
SONG_RATE  = "-15%"
SONG_PITCH = "+20Hz"  # edge-tts 7.x uses Hz format (was "+10%" in older versions)

# ── Music Volumes ──────────────────────────────────────────────────────────
BG_MUSIC_DUCK_DB   = -17   # ~15% volume under narration
SONG_MUSIC_BOOST_DB = -2   # ~80% volume during song

# ── Watermark ──────────────────────────────────────────────────────────────
WATERMARK_WIDTH   = 180    # px at 4K
WATERMARK_OPACITY = 0.25
WATERMARK_MARGIN  = 40     # px from edges

# ── Subtitles ──────────────────────────────────────────────────────────────
SUBTITLE_ZONE_Y     = int(VIDEO_HEIGHT * 0.88)   # top of subtitle zone
SUBTITLE_FONT_SIZE  = 72
SUBTITLE_MAX_CHARS  = 45
SUBTITLE_MAX_LINES  = 2
SUBTITLE_STROKE_W   = 4

# ── Transitions ────────────────────────────────────────────────────────────
TRANSITION_DURATION = 1.2   # seconds

# ── Blobby World Color Palette ─────────────────────────────────────────────
PALETTE = {
    "sky_day":       "#87CEEB",
    "sky_sunset":    "#FFB347",
    "sky_night":     "#4A5899",
    "grass":         "#90EE90",
    "sand":          "#F4C896",
    "cloud":         "#FFFFFF",
    "water":         "#87CEEB",
    "blobby_blue":   "#4A90E2",
    "wobble_pink":   "#FF9EB5",
    "zap_yellow":    "#FFD966",
    "grumble_brown": "#C8A882",
    "tiny_green":    "#A8E6A3",
    "title_text":    "#4A90E2",
    "warmth":        "#FFF8F0",
}

FORBIDDEN_COLORS = ["#FF0000", "#000000", "#FF00FF"]

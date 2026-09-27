"""
Blobby World Character Definitions
Each character has a color, size, personality, and emotion palette.
"""

CHARACTERS = {
    "Blobby": {
        "color":       "#4A90E2",   # Blobby blue
        "size":        1.0,
        "personality": "curious, kind, brave, loves learning",
        "voice_type":  "child",
        "default_emotion": "happy",
    },
    "Wobble": {
        "color":       "#FF9EB5",   # Soft pink
        "size":        0.90,
        "personality": "gentle, sensitive, empathetic, artistic",
        "voice_type":  "child",
        "default_emotion": "happy",
    },
    "Zap": {
        "color":       "#FFD966",   # Warm yellow
        "size":        0.85,
        "personality": "energetic, playful, enthusiastic, funny",
        "voice_type":  "child",
        "default_emotion": "excited",
    },
    "Grumble": {
        "color":       "#C8A882",   # Warm tan
        "size":        1.10,
        "personality": "gruff outside, gentle inside, protective, loyal",
        "voice_type":  "narrator",
        "default_emotion": "curious",
    },
    "Tiny": {
        "color":       "#A8E6A3",   # Soft mint green
        "size":        0.65,
        "personality": "small but brave, big-hearted, cheerful",
        "voice_type":  "child",
        "default_emotion": "excited",
    },
}

EMOTIONS = {
    "happy":   {"mouth": "wide_smile",    "eyes": "squint",      "breathing": "normal",  "bounce": True},
    "sad":     {"mouth": "downturned",    "eyes": "droop",       "breathing": "slow",    "bounce": False},
    "excited": {"mouth": "big_smile",     "eyes": "wide",        "breathing": "fast",    "bounce": True},
    "curious": {"mouth": "small_o",       "eyes": "asymmetric",  "breathing": "normal",  "bounce": False},
    "scared":  {"mouth": "small_oval",    "eyes": "wide",        "breathing": "tremble", "bounce": False},
    "loving":  {"mouth": "soft_smile",    "eyes": "soft",        "breathing": "slow",    "bounce": False},
}

POSITIONS = {
    "left":         (-4.5, -0.5, 0),
    "center":       (0,    -0.5, 0),
    "right":        (4.5,  -0.5, 0),
    "left_back":    (-4.0,  0.5, 0),
    "right_back":   (4.0,   0.5, 0),
    "center_back":  (0,     1.0, 0),
    "far_left":     (-6.0, -0.5, 0),
    "far_right":    (6.0,  -0.5, 0),
}

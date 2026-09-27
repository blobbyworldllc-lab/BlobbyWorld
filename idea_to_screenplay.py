"""
Blobby World Idea-to-Screenplay Engine
Converts a text idea into a complete storyboard.json.
Uses the theme library, song library, and episode structure to build
a full 6-8 minute 4K episode with all 12 viral ingredients baked in.
"""

import re
import json
import datetime
from pathlib import Path
from config import STORYBOARDS_DIR


# ── Theme Library ──────────────────────────────────────────────────────────
THEME_LIBRARY = {
    r"sad|cry|upset|hurt|feel": {
        "lesson":      "All feelings are valid, and it is okay to feel sad sometimes",
        "setting":     "house_interior",
        "moral":       "Feelings",
        "song_theme":  "feelings_are_ok",
        "interactive": "Can you show me your happy face? Now your sad face? Blobby says all feelings are okay!",
    },
    r"share|sharing|take turns": {
        "lesson":      "Sharing makes everyone happier",
        "setting":     "playground",
        "moral":       "Sharing",
        "song_theme":  "sharing_song",
        "interactive": "Have you shared something today? Give yourself a big clap!",
    },
    r"brave|scared|fear|dark|try": {
        "lesson":      "Being brave means trying even when you are scared",
        "setting":     "night_sky",
        "moral":       "Bravery",
        "song_theme":  "brave_song",
        "interactive": "Take a deep breath with Blobby! In... and out. You are SO brave!",
    },
    r"abc|alphabet|letter|word|read": {
        "lesson":      "Letters open up a whole world of stories",
        "setting":     "classroom",
        "moral":       "Learning",
        "song_theme":  "alphabet_song",
        "interactive": "Say the letter with Blobby! A... B... C! Great job!",
    },
    r"friend|alone|lonely|together": {
        "lesson":      "True friends care for each other",
        "setting":     "meadow",
        "moral":       "Friendship",
        "song_theme":  "friendship_song",
        "interactive": "Who is YOUR best friend? Give them a big imaginary hug!",
    },
    r"help|kind|care|gentle|love": {
        "lesson":      "Small acts of kindness make the world brighter",
        "setting":     "garden",
        "moral":       "Kindness",
        "song_theme":  "kindness_song",
        "interactive": "Can you think of one kind thing to do today? Blobby believes in you!",
    },
    r"nature|flower|tree|plant|grow|garden": {
        "lesson":      "Nature is precious and we should care for it",
        "setting":     "garden",
        "moral":       "Nature",
        "song_theme":  "nature_song",
        "interactive": "Name a flower you love! Blobby loves sunflowers and daisies!",
    },
    r"ocean|beach|water|fish|sea|wave": {
        "lesson":      "The ocean is magical and we must protect it",
        "setting":     "ocean_beach",
        "moral":       "Environment",
        "song_theme":  "ocean_song",
        "interactive": "Make a wave with your arm! Swoooosh! Beautiful!",
    },
    r"sorry|mistake|wrong|apologize|oops": {
        "lesson":      "Saying sorry and making things right shows real strength",
        "setting":     "house_interior",
        "moral":       "Responsibility",
        "song_theme":  "sorry_song",
        "interactive": "Practice with Blobby! I am... sorry! That felt good, did it not?",
    },
    r"number|count|math|one|two|three": {
        "lesson":      "Numbers are everywhere and counting is fun!",
        "setting":     "meadow",
        "moral":       "Numbers",
        "song_theme":  "counting_song",
        "interactive": "Count with Blobby! One... Two... Three! You are a counting champion!",
    },
    r"color|colour|rainbow|red|blue|yellow|green": {
        "lesson":      "Colors make our world beautiful and bright",
        "setting":     "meadow",
        "moral":       "Colors",
        "song_theme":  "color_song",
        "interactive": "What is your favorite color? Blobby loves ALL the colors of the rainbow!",
    },
    r"puppy|dog|cat|animal|pet|bird": {
        "lesson":      "Animals are our friends and deserve gentle care",
        "setting":     "garden",
        "moral":       "Kindness to Animals",
        "song_theme":  "animal_song",
        "interactive": "What is your favorite animal? Blobby loves all animals!",
    },
    r"dance|music|sing|song": {
        "lesson":      "Music and dance fill our hearts with joy",
        "setting":     "meadow",
        "moral":       "Joy",
        "song_theme":  "friendship_song",
        "interactive": "Dance with Blobby! Wiggle wiggle wiggle! You are amazing!",
    },
    r"rain|storm|weather|cloud|thunder": {
        "lesson":      "Even rainy days can be cozy and warm inside",
        "setting":     "rainy_day",
        "moral":       "Finding Joy",
        "song_theme":  "rainy_song",
        "interactive": "What do you like to do on rainy days? Blobby loves hot cocoa!",
    },
}

SONG_LIBRARY = {
    "feelings_are_ok": (
        "It is okay to feel sad sometimes, that is okay!\n"
        "It is okay to need a friend sometimes, that is okay!\n"
        "All your feelings are your own, your very own!\n"
        "Feelings make you, you alone! That is okay!"
    ),
    "sharing_song": (
        "Share, share, share today! Clap clap!\n"
        "Sharing makes the clouds go away! Clap clap!\n"
        "Give a piece to me and you! Clap clap!\n"
        "Sharing is the kind thing to do! Clap clap!"
    ),
    "brave_song": (
        "I am brave, I can try! Stomp stomp!\n"
        "Even when I want to cry! Stomp stomp!\n"
        "Blobby is brave and so am I! Stomp stomp!\n"
        "Together we can touch the sky! Reach up high!"
    ),
    "alphabet_song": (
        "A B C, sing with me! Clap clap!\n"
        "Letters are the magic key! Clap clap!\n"
        "D E F, now we know! Clap clap!\n"
        "Watch our reading start to grow! Clap clap!"
    ),
    "friendship_song": (
        "Friends, friends, friends are we! Wave wave!\n"
        "Happy as can be! Wave wave!\n"
        "You for me and me for you! Wave wave!\n"
        "That is what real friends always do! Wave wave!"
    ),
    "kindness_song": (
        "One kind word, one kind smile! Smile big!\n"
        "Makes the whole world shine a while! Arms wide!\n"
        "One kind deed, one helping hand! Help up!\n"
        "Makes this world a brighter land! Clap clap!"
    ),
    "nature_song": (
        "Trees and flowers, birds and bees! Sway sway!\n"
        "Love the earth with me please! Sway sway!\n"
        "Sun and rain and rainbow bright! Arms wide!\n"
        "Nature fills our hearts with light! Hands on heart!"
    ),
    "ocean_song": (
        "Waves go swoosh! Arms wave!\n"
        "Fish go splash! Jump!\n"
        "Beautiful ocean, vast and vast! Arms wide!\n"
        "Protect the sea every day! Hands together!\n"
        "Keep it blue, hooray hooray! Cheer!"
    ),
    "sorry_song": (
        "Sorry is a magic word! Hands on heart!\n"
        "The kindest sound that is ever heard! Hands on heart!\n"
        "When we make a mistake, that is fine! Nod!\n"
        "Sorry makes the sun still shine! Smile big!"
    ),
    "counting_song": (
        "One, two, three, count with me! Count fingers!\n"
        "Four and five, we are so alive! Count fingers!\n"
        "Six, seven, eight, this is great! Count fingers!\n"
        "Nine and ten, let us count again! Clap clap!"
    ),
    "color_song": (
        "Red like roses, blue like sky! Look around!\n"
        "Yellow sunshine way up high! Look up!\n"
        "Green like grass beneath our feet! Look down!\n"
        "All the colors, what a treat! Spin around!"
    ),
    "animal_song": (
        "Animals, animals, big and small! Arms wide then small!\n"
        "Blobby loves them, loves them all! Hug yourself!\n"
        "Gentle, caring, kind and true! Soft voice!\n"
        "Animals need us, me and you! Point to self then friend!"
    ),
    "rainy_song": (
        "Pitter patter, hear the rain! Tap fingers!\n"
        "Cozy inside, warm refrain! Hug yourself!\n"
        "Every raindrop feeds a flower! Think of flowers!\n"
        "Rainy days have their own power! Arms wide!"
    ),
}

DEFAULT_THEME = {
    "lesson":      "Every day is a chance to learn something wonderful",
    "setting":     "meadow",
    "moral":       "Wonder",
    "song_theme":  "friendship_song",
    "interactive": "What did you learn today? Tell Blobby! He loves hearing from you!",
}


def _detect_theme(idea: str) -> dict:
    idea_lower = idea.lower()
    for pattern, theme in THEME_LIBRARY.items():
        if re.search(pattern, idea_lower):
            return theme
    return DEFAULT_THEME


def _make_episode_id(idea: str) -> str:
    words = re.sub(r"[^a-zA-Z0-9 ]", "", idea.lower()).split()[:4]
    return "ep_" + "_".join(words)


def idea_to_storyboard(idea: str) -> dict:
    """
    Converts a text idea into a complete storyboard dict.
    All 11 episode slots are populated with narration, characters, and timing.
    """
    theme      = _detect_theme(idea)
    ep_id      = _make_episode_id(idea)
    setting    = theme["setting"]
    lesson     = theme["lesson"]
    song_theme = theme["song_theme"]
    lyrics     = SONG_LIBRARY.get(song_theme, SONG_LIBRARY["friendship_song"])
    interactive = theme["interactive"]

    # Derive a warm episode title from the idea
    title_words = idea.strip().rstrip(".!?")
    if len(title_words) > 60:
        title_words = title_words[:57] + "..."
    episode_title = "Blobby and Friends: " + title_words.title()

    now = datetime.datetime.utcnow().isoformat() + "Z"

    storyboard = {
        "episode_id":                   ep_id,
        "episode_title":                episode_title,
        "version":                      1,
        "created_at":                   now,
        "source_idea":                  idea,
        "lesson":                       lesson,
        "duration_target_seconds":      305,
        "viral_ingredients_validated":  False,
        "safety_check_passed":          False,
        "layout_check_passed":          False,
        "song": {
            "title":            theme["moral"] + " Song",
            "lyrics":           lyrics,
            "mood":             "gentle",
            "duration_seconds": 55,
            "song_theme":       song_theme,
        },
        "scenes": _build_scenes(ep_id, idea, theme, setting, lesson, lyrics, interactive),
    }

    return storyboard


def _build_scenes(ep_id, idea, theme, setting, lesson, lyrics, interactive):
    setting2 = "forest" if setting == "meadow" else "meadow"

    return [
        {
            "scene_id":         "scene_001",
            "scene_type":       "signature_card",
            "slot":             "signature_card",
            "duration_seconds": 5,
            "assets":           {"signature_image": "branding/blobby_world_signature.png",
                                 "audio_path": "", "video_path": "", "generated": False},
        },
        {
            "scene_id":         "scene_002",
            "scene_type":       "story",
            "scene_name":       "Title Card",
            "slot":             "title_card",
            "duration_seconds": 12,
            "background":       setting,
            "characters":       [{"name": "Blobby", "emotion": "happy", "position": "center"}],
            "action":           "Blobby waves to the camera as the episode title appears.",
            "narration":        f"Hello friends! Welcome to Blobby World! Today's adventure is: {idea}.",
            "music_mood":       "happy",
            "voice_type":       "narrator",
            "interactive":      None,
            "transition_in":    "fade_from_white",
            "transition_out":   "fade_to_white",
            "assets":           {"audio_path": "", "video_path": "", "generated": False},
        },
        {
            "scene_id":         "scene_003",
            "scene_type":       "story",
            "scene_name":       "Opening Hook",
            "slot":             "opening_hook",
            "duration_seconds": 40,
            "background":       setting,
            "characters":       [
                {"name": "Blobby",  "emotion": "happy",   "position": "left"},
                {"name": "Wobble", "emotion": "curious", "position": "right"},
            ],
            "action":           "Blobby and Wobble explore the setting together, discovering something interesting.",
            "narration": (
                f"It was a beautiful day in Blobby World! "
                f"Blobby and his friend Wobble were out exploring when something caught their eye. "
                f"Today was going to be a very special day!"
            ),
            "music_mood":       "gentle",
            "voice_type":       "narrator",
            "interactive":      None,
            "transition_in":    "fade_from_white",
            "transition_out":   "fade_to_white",
            "assets":           {"audio_path": "", "video_path": "", "generated": False},
        },
        {
            "scene_id":         "scene_004",
            "scene_type":       "story",
            "scene_name":       "Problem Introduction",
            "slot":             "problem_introduction",
            "duration_seconds": 35,
            "background":       setting,
            "characters":       [
                {"name": "Blobby",  "emotion": "curious", "position": "left"},
                {"name": "Wobble",  "emotion": "sad",     "position": "right"},
            ],
            "action":           "The challenge or situation arises that connects to the episode idea.",
            "narration": (
                f"But then, Blobby noticed something. {idea}. "
                f"Blobby looked at Wobble and thought: how can I help? "
                f"This was the very question that would start their adventure today."
            ),
            "music_mood":       "gentle",
            "voice_type":       "narrator",
            "interactive":      None,
            "transition_in":    "fade_from_white",
            "transition_out":   "fade_to_white",
            "assets":           {"audio_path": "", "video_path": "", "generated": False},
        },
        {
            "scene_id":         "scene_005",
            "scene_type":       "story",
            "scene_name":       "Exploration",
            "slot":             "exploration",
            "duration_seconds": 45,
            "background":       setting2,
            "characters":       [
                {"name": "Blobby",   "emotion": "curious", "position": "left"},
                {"name": "Wobble",   "emotion": "curious", "position": "center"},
                {"name": "Tiny",     "emotion": "excited", "position": "right"},
            ],
            "action":           "The friends explore, try different approaches, and discuss the situation.",
            "narration": (
                f"So Blobby, Wobble, and little Tiny decided to explore together. "
                f"They tried one thing... and then another. "
                f"Each step brought them closer to understanding the important lesson of the day: {lesson}."
            ),
            "music_mood":       "playful",
            "voice_type":       "narrator",
            "interactive":      None,
            "transition_in":    "fade_from_white",
            "transition_out":   "fade_to_white",
            "assets":           {"audio_path": "", "video_path": "", "generated": False},
        },
        {
            "scene_id":         "scene_006",
            "scene_type":       "song",
            "scene_name":       "Song Moment",
            "slot":             "song_moment",
            "duration_seconds": 55,
            "background":       setting,
            "characters":       [
                {"name": "Blobby",   "emotion": "excited", "position": "left"},
                {"name": "Wobble",   "emotion": "happy",   "position": "center"},
                {"name": "Zap",      "emotion": "excited", "position": "right"},
                {"name": "Tiny",     "emotion": "excited", "position": "right_back"},
            ],
            "action":           "All blobs dance and sing together! The song fills the air with joy.",
            "narration":        lyrics,
            "song_lyrics":      lyrics,
            "music_mood":       "celebration",
            "voice_type":       "singing",
            "interactive":      None,
            "transition_in":    "fade_from_white",
            "transition_out":   "fade_to_white",
            "assets":           {"audio_path": "", "video_path": "", "generated": False},
        },
        {
            "scene_id":         "scene_007",
            "scene_type":       "story",
            "scene_name":       "Resolution",
            "slot":             "resolution",
            "duration_seconds": 40,
            "background":       setting,
            "characters":       [
                {"name": "Blobby",  "emotion": "loving",  "position": "left"},
                {"name": "Wobble",  "emotion": "happy",   "position": "right"},
            ],
            "action":           "The lesson is learned. The situation is resolved with warmth and smiles.",
            "narration": (
                f"And just like that, everything felt better! "
                f"Blobby and Wobble hugged each other warmly. "
                f"Because they had learned something very important today. "
                f"{lesson}."
            ),
            "music_mood":       "gentle",
            "voice_type":       "narrator",
            "interactive":      None,
            "transition_in":    "fade_from_white",
            "transition_out":   "fade_to_white",
            "assets":           {"audio_path": "", "video_path": "", "generated": False},
        },
        {
            "scene_id":         "scene_008",
            "scene_type":       "story",
            "scene_name":       "Lesson Recap",
            "slot":             "lesson_recap",
            "duration_seconds": 25,
            "background":       setting,
            "characters":       [{"name": "Blobby", "emotion": "loving", "position": "center"}],
            "action":           "Blobby faces the camera and shares the lesson warmly and directly.",
            "narration": (
                f"Friends, today Blobby learned something so important. "
                f"{lesson}. "
                f"And Blobby wants you to remember that too!"
            ),
            "music_mood":       "calm",
            "voice_type":       "narrator",
            "interactive":      None,
            "transition_in":    "fade_from_white",
            "transition_out":   "fade_to_white",
            "assets":           {"audio_path": "", "video_path": "", "generated": False},
        },
        {
            "scene_id":         "scene_009",
            "scene_type":       "story",
            "scene_name":       "Interactive Moment",
            "slot":             "interactive_moment",
            "duration_seconds": 20,
            "background":       setting,
            "characters":       [{"name": "Blobby", "emotion": "excited", "position": "center"}],
            "action":           "Blobby looks directly at the viewer with a warm pause for their answer.",
            "narration":        interactive + " ... Blobby is waiting for you!",
            "music_mood":       "gentle",
            "voice_type":       "narrator",
            "interactive":      interactive,
            "transition_in":    "fade_from_white",
            "transition_out":   "fade_to_white",
            "assets":           {"audio_path": "", "video_path": "", "generated": False},
        },
        {
            "scene_id":         "scene_010",
            "scene_type":       "story",
            "scene_name":       "Goodbye",
            "slot":             "goodbye",
            "duration_seconds": 20,
            "background":       setting,
            "characters":       [
                {"name": "Blobby",   "emotion": "happy", "position": "left"},
                {"name": "Wobble",   "emotion": "happy", "position": "center"},
                {"name": "Zap",      "emotion": "happy", "position": "right"},
            ],
            "action":           "All blobs wave goodbye together with big smiles.",
            "narration": (
                "Goodbye friends! See you next time in Blobby World! "
                "Remember to be kind, be brave, and keep learning every single day. "
                "Bye bye!"
            ),
            "music_mood":       "happy",
            "voice_type":       "narrator",
            "interactive":      None,
            "transition_in":    "fade_from_white",
            "transition_out":   "fade_to_white",
            "assets":           {"audio_path": "", "video_path": "", "generated": False},
        },
        {
            "scene_id":         "scene_011",
            "scene_type":       "outro_card",
            "slot":             "outro_card",
            "duration_seconds": 8,
            "assets":           {"signature_image": "branding/blobby_world_signature.png",
                                 "audio_path": "", "video_path": "", "generated": False},
        },
    ]


def save_storyboard(storyboard: dict, path: str):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(storyboard, f, indent=2, ensure_ascii=False)
    print(f"   Storyboard saved: {path}")


def load_storyboard(path: str) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

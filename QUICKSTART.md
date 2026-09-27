# Blobby World — Quick Start Guide

## One-Time Setup
```bat
setup.bat
```
This installs all dependencies and checks your system.

## Add Your Logo (Required)
Copy your `35493.png` (Blobby World signature) to:
```
branding\blobby_world_signature.png
```

## Make Your First Episode
```bash
python main.py --idea "Blobby helps Wobble feel better when she is sad"
```
Output: `output\ep_blobby_helps_wobble_v1_4K.mp4` + `.srt`

## More Examples
```bash
# Learning episode
python main.py --idea "Blobby and the magical alphabet adventure"

# Bravery episode
python main.py --idea "Blobby is scared of the dark but tries anyway"

# Kindness episode
python main.py --idea "Wobble gives away her last cookie to a hungry bird"

# With your own song
python main.py --idea "Blobby dances in the rain" --audio my_song.mp3 --confirm_copyright

# Apply feedback (partial re-render only)
python main.py --feedback "Make the song slower and add more butterflies" \
               --storyboard storyboards/ep_blobby_dances_v1.json
```

## Output Files
Every episode produces:
- `output/ep_XXXX_v1_4K.mp4` — 4K UHD MP4 (3840×2160, 30fps, H.264)
- `output/ep_XXXX_v1.srt`    — Subtitle file (word-synced)

## What Every Episode Contains
1. **Blobby World signature card** (5s animated intro with jingle)
2. **Title card** with Blobby waving
3. **Opening hook** — sets the scene and adventure
4. **Problem introduction** — relatable situation
5. **Exploration** — friends try to understand together
6. **Original song** (55s) — JennyNeural + programmatic backing
7. **Resolution** — lesson learned with warmth
8. **Lesson recap** — Blobby faces camera directly
9. **Interactive moment** — viewer question with pause
10. **Goodbye** — all blobs wave together
11. **Outro card** (8s) — subscribe call to action

## Episode Themes Supported
- Feelings & emotions
- Sharing & kindness
- Bravery & trying new things
- Alphabet & reading
- Friendship
- Nature & environment
- Ocean & environment
- Numbers & counting
- Colors & rainbows
- Animals & pets
- Saying sorry
- Dancing & music
- Rainy days

## Quality Settings
- **Resolution**: 3840×2160 (4K UHD)
- **Frame rate**: 30 FPS
- **Video codec**: H.264, CRF 18 (near-lossless)
- **Audio**: AAC 320kbps stereo 44.1kHz
- **Voices**: Edge TTS (AriaNeural/AnaNeural/JennyNeural) — free, natural, offline
- **Music**: Programmatically generated — 100% copyright-free

## Copyright Safety
- ✅ Animation: Manim (MIT) — 100% yours
- ✅ Voices: Edge TTS (Microsoft free commercial use)
- ✅ Music: Pure Python math — 100% yours
- ✅ Logo: Your uploaded PNG — 100% yours
- ✅ No stock footage, no licensed music, no commercial APIs

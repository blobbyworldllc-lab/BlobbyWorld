# Shorts pipeline ("Why Though?" pilot)

Faceless animated Shorts made entirely in code at $0: original mascot (Gus), vector animation drawn with cairo,
narration by the open Kokoro-82M voice (Apache-2.0), music and sound effects synthesised in numpy, captions, QC.

- `channel/scripts/<id>.json`: one Short (lines per scene, caption positions, highlighted words, sources).
- `shorts/draw.py`: drawing kit (sky, sea, lighthouse, Gus, captions, badge). `shorts/scenes.py`: scene painters.
- `shorts/make_short.py`: narration, timeline, frames, audio mix (-14 LUFS), QC (loudness, black frames, contact sheet).
- `.github/workflows/make_short.yml`: renders on push and copies results to branch `shorts-output`. Never uploads.

Local: `python shorts/make_short.py channel/scripts/s001_lighthouses.json --out out/s001`
(`--stills 1.5,12` renders single frames; `SHORTS_TTS=silent` skips the voice.)

Fonts: Inter (SIL Open Font License, see fonts/LICENSE-Inter.txt).

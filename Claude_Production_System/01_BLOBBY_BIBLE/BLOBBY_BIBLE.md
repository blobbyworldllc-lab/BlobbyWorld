# BLOBBY WORLD — THE BIBLE (v1.0 — built from your existing character_bible.json + config.py)

> Source of truth for every future episode, script, and generation prompt.
> Merged from `pipeline/character_bible.json` and `config.py` (already in production) —
> nothing here contradicts what you've already built; gaps are marked 🔲 for you to fill.

---

## 1. WORLD

**Name:** Blobby World
**Description:** A warm, cozy family home that opens into bursts of imagination. Soft
pastel "blobby" creatures appear as friendly mascots and plush toys. Everything is
rounded, glowing, and gentle — perpetual golden-hour warmth.
**Visual anchor (use verbatim in every generation prompt):** warm golden-pastel palette,
soft 3D clay-jelly render, cozy home interiors, cute pastel blob mascots with rosy
cheeks, gentle floating sparkle particles.
**Originality rule (hard):** All characters, music, and settings are 100% original. No
third-party IP referenced in prompts, scripts, or lyrics — ever.

**Identity anchor (hard rule):** Every generation featuring Mom or Vroom MUST be
image-to-video conditioned on `branding/title_characters.png` (or the previous clip's
last frame, chained back to it). Text descriptions alone cause identity drift.

## 2. CHARACTERS

### Mom — parent guide
- Early 30s, warm tan-brown skin, thick dark eyebrows, large warm brown eyes, gentle
  smile, dark brown hair in a low side ponytail over her shoulder, deep-green t-shirt
  with a light-green outlined smiley face.
- Short form for prompts: *"the Blobby World title mom: low side ponytail, deep-green
  smiley-outline tee, warm brown eyes"*
- Personality: energetic, loving, never lectures — always invites wonder; sings to guide.
- Voice: adult female, warm.
- Continuity note: Episode 1 had her in a flowing flower-motif dress — the green
  smiley-tee look (from the channel intro) is canonical going forward.

### Vroom — protagonist child
- 6 years old, warm tan skin, rosy cheeks, enormous sparkling brown eyes, huge joyful
  smile with visible teeth, thick chestnut-brown hair swooped to the side, dark-green
  graphic t-shirt, khaki-tan pants.
- Short form: *"the Blobby World title boy Vroom: swoopy chestnut hair, huge brown
  eyes, dark-green tee, khaki pants"*
- Personality: curious, full of mischief, genuinely good-hearted, learns one big lesson
  per episode.
- Voice: child.

### Zoom-Bot — robot helper
- Cute round robot vacuum, shiny white and mint body, spinning green wheel accents,
  glowing blue laser light strip, big friendly LED eyes on its dome, one glowing start
  button on top.
- Personality: eager helper, communicates in happy beeps ("beep boop"), loves cleaning
  and games.
- Voice: robotic beeps + occasional synthesized words.

### Blobbies — mascot ensemble
- Small soft pastel jelly blob creatures (pink, blue, yellow, peach) with rosy cheeks,
  tiny arms, and happy dot eyes.
- Personality: playful background friends; peek from corners, cheer, mimic the action.
- Voice: giggles.

🔲 Any other recurring characters not yet in the bible? (Wobble and Vroom's other
friends were referenced in QUICKSTART examples — confirm if Wobble is canon or an
earlier-naming draft of Vroom.)

## 3. VISUAL STYLE

**Style suffix (append to every generation prompt, verbatim):**
"original 3D cartoon animation, soft rounded shapes, warm dreamy pastel lighting,
floating magic sparkle particles, layered depth of field background, gentle constant
motion, cinematic, 4K, kid-friendly"

**Color palette (locked hex values):**
| Element | Hex |
|---|---|
| Sky (day) | #87CEEB |
| Sky (sunset) | #FFB347 |
| Sky (night) | #4A5899 |
| Grass | #90EE90 |
| Sand | #F4C896 |
| Cloud | #FFFFFF |
| Water | #87CEEB |
| Blobby blue | #4A90E2 |
| Wobble pink | #FF9EB5 |
| Zap yellow | #FFD966 |
| Grumble brown | #C8A882 |
| Tiny green | #A8E6A3 |
| Title text | #4A90E2 |
| Warmth (highlight) | #FFF8F0 |

**Forbidden colors (never use):** #FF0000 (red), #000000 (black), #FF00FF (magenta)

**Recurring visual motifs:**
- Channel intro (`branding/channel_intro.mp4`) opens every episode, first ~5 sec, never modified
- Golden sparkle burst on achievements/correct answers
- One interactive participation beat per episode (freeze dance, answer aloud, count along)
- Episodes are built around one original song; visuals illustrate the lyrics
- Ending anchor for generated shots: final frame shows Mom, Vroom, and Zoom-Bot all
  together, clearly visible, playroom background behind them

**Banned reference terms (never appear in any prompt):** disney, pixar, dreamworks,
mickey, elsa, peppa, bluey, cocomelon, pokemon, mario, minion, baby shark, paw patrol,
sesame, elmo, spongebob, hello kitty, sanrio, nintendo, marvel, spiderman, batman, moana

## 4. STORYTELLING RULES

**Standard episode structure (10-beat template, already in production):**
1. Blobby World signature card (5s animated intro + jingle)
2. Title card, Blobby/Vroom waving
3. Opening hook — sets the scene and adventure
4. Problem introduction — relatable situation
5. Exploration — friends try to understand together
6. Original song (~55s)
7. Resolution — lesson learned with warmth
8. Lesson recap — character faces camera directly
9. Interactive moment — viewer question with pause
10. Goodbye — all characters wave together, then outro card (8s, subscribe CTA)

**Educational themes already supported:** feelings & emotions, sharing & kindness,
bravery & trying new things, alphabet & reading, friendship, nature/environment, ocean,
numbers & counting, colors & rainbows, animals & pets, saying sorry, dancing & music,
rainy days.

**Education spec (from config):** grade level 2 target; 3 spelling words per episode;
math concepts drawn from counting to 100, skip counting by 2s, simple addition/subtraction,
shapes, comparing numbers.

**Target metrics this content is built against (per your own standards check, May 2026):**
- Retention target: 70%+ average view duration
- Duration sweet spot: 6-8 minutes (360-480s) — note: Episode 1 ran 305s, below this window
- Thumbnail CTR target: 4-8% (expressive character face + max 4 words + single subject)

## 5. CONTINUITY RULES

🔲 Canon tracker (what's actually happened across ep001/ep002/ep003) — needs to be built;
none of your existing files track "what happened last episode." This is the biggest gap
in your existing system and should be built before Episode 4 scripts are written, so
future episodes can reference past ones instead of resetting to zero each time.

🔲 Running gags / callbacks log — none currently tracked.

## 6. BRAND SAFETY & IP CLEARANCES

This section is enforced programmatically by `03_CONTENT_ENGINE/validation_gate.py`
before any character name, episode title, or topic reaches script generation. Nothing
in this section is optional guidance — a failure here blocks production.

### 6.1 No Conflicting Media IP
Character names, episode titles, and recurring motifs must not mimic or collide with
existing registered children's media, book series, or major animation franchises —
whether by exact match, literal substring, or close phonetic resemblance.

**Naming history (logged 2026-08-23):**
- "Herpet" — **rejected**: phonetic collision with "herpes" (caught by the audio-purity
  check, section 6.2).
- "Kip" — **rejected**: literal substring of "Kipper," an existing children's book series
  (Mick Inkpen) and TV adaptation (Nick Jr / CBeebies). Real IP collision, not just a
  sound-alike.
- "Vivaan" — **rejected on a different basis: not a safety/IP failure, a privacy one.**
  It's the channel owner's real child's name. A public, monetized, searchable kids'-media
  character permanently tied to a real child's identity is a privacy/safety risk for that
  child, independent of anything `validation_gate.py` checks for. This is now a standing
  rule (see 6.4 below), not just a one-off catch.
- **"Vroom" — retained.** Zero literal or phonetic collision against the known-franchise
  blocklist, zero brand-safety hits, and it's a generic onomatopoeia rather than anyone's
  registered character name — genuinely toddler-easy to say, which also helps the
  low-trademark-risk case (very hard to claim exclusive rights over a common sound word).

Any future name/title candidate is checked against a maintained blocklist of major
kids'-media franchises and characters (Peppa Pig, Bluey, Cocomelon, Paw Patrol, Sesame
Street, Pokémon, Disney/Pixar characters, and similar — see `KNOWN_MEDIA_FRANCHISES`
in the validator) for exact, substring, and phonetic (Soundex/Metaphone) matches.

**Known limitation:** the blocklist is a maintained heuristic, not a live trademark
database — it catches well-known franchises but cannot guarantee full legal
trademark clearance. Treat a PASS as "no obvious collision found," not as legal
sign-off; a genuinely new brand name should still get a human trademark check before
merchandising or heavy marketing spend.

### 6.2 Phonetic & Audio Purity
Names must not have homophones or near-rhymes with medical terms, profanity, or
negative slang that auto-captioning or TTS models could mis-transcribe or that a
child could mishear. This is the rule that caught "Herpet" (phonetic collision with
"herpes") before it reached production. Enforced via Soundex/Metaphone phonetic
distance checks in `validation_gate.py`, scoped to single-word name candidates (see
that file's docstring for why phrase-level phonetic scanning was tried and rejected
as too noisy).

### 6.3 100% Original Elements
All visual generation prompts must use original descriptions only. Proprietary
studio/franchise names must never appear in a prompt: Disney, Pixar, DreamWorks,
Cocomelon, Nickelodeon, and similar are hard-banned terms (see `banned_terms` in
`pipeline/config.json` and the mirrored list in `validation_gate.py`). This rule
already existed in the production pipeline's prompt rules — this section makes it
canon-level and gates it earlier, before a script is even written.

### 6.4 Real-Person / Real-Child Names
No character, recurring name, or channel identity may be a real, identifiable person's
name — especially not a child connected to the channel's owner or crew. This protects
that person's privacy/safety (a name tied to a public monetized kids' channel is
permanently searchable) and is checked by a human, not by `validation_gate.py` — no
automated check can know whether a candidate name belongs to someone real. Treat this
as a mandatory question at the IDEA gate for every new name, not just "Vivaan."

## 7. HARD CANON — NEVER CHANGE
1. Mom and Vroom's faces/identity — always image-conditioned off `title_characters.png`
2. The 3D clay-jelly warm-pastel visual style
3. #FF0000 / #000000 / #FF00FF never appear anywhere
4. No third-party IP references, ever, in any prompt or script
5. Channel intro card is unmodified at the start of every episode
6. Made-for-Kids compliance: no comments, no personalized ads, contextual ads only,
   mandatory Made-for-Kids flag, AI-disclosure at upload
7. A human reviews every episode before it uploads — no batch/auto-publish, ever
   (this is not just a preference — it's active YouTube policy risk mitigation per your
   own standards_check_latest.json)

---
*Last synced from production files: 2026-08-23. Update this file only through the
Approval Queue — never silently.*

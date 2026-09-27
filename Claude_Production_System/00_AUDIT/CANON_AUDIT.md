# CANON AUDIT — BLOBBY WORLD
Produced 2026-08-23, in response to a stop-and-verify request. **No files were
modified, renamed, or deleted to produce this report.** Everything below comes from
re-inspecting your original source files on `C:\Users\movov\Videos\BlobbyWorld`.

---

## HEADLINE FINDING

**Your project contains two different, incompatible character rosters, in two
different production systems, and neither one is something I invented.** "Herpet"
is the name in your more advanced, currently-active production pipeline, and it
already appears in real upload-ready metadata (title, tags, description, transcript)
for a prepared episode — not just in a draft I generated. Separately, there is an
even older, more foundational roster (the one your channel's own color palette is
built around) that I had not surfaced to you before this audit. Read the full
findings before deciding anything.

---

## 1. WHAT CHARACTERS ALREADY EXIST (two separate rosters, both real)

### Roster A — "Blob mascots" (in `characters/config.py`, Manim engine)
This is the **oldest and most foundational** roster I found. It's foundational
because your channel's own locked color palette (`config.py` `PALETTE`, which I
already carried into the Bible) is *named after these five characters* — I had
carried the colors into the Bible without ever surfacing that they're characters:

| Name | Color (hex) | Personality |
|---|---|---|
| **Blobby** | `#4A90E2` (blobby_blue) | curious, kind, brave, loves learning |
| **Wobble** | `#FF9EB5` (wobble_pink) | gentle, sensitive, empathetic, artistic |
| **Zap** | `#FFD966` (zap_yellow) | energetic, playful, enthusiastic, funny |
| **Grumble** | `#C8A882` (grumble_brown) | gruff outside, gentle inside, protective, loyal |
| **Tiny** | `#A8E6A3` (tiny_green) | small but brave, big-hearted, cheerful |

Source: `characters/config.py` (`CHARACTERS` dict) + `characters/blob_builder.py`
(renders these as simple soft "blob" shapes — no human characters at all in this
system). **The channel is very likely named after "Blobby" himself** — "Blobby
World" = Blobby's world. This is the strongest single piece of evidence for an
original, pre-existing canonical name, and it is not "Herpet," "Vivaan," or "Vroom."

`generation_log.txt` (a real, timestamped production run from 2026-05-30) confirms
"Wobble" as a real, already-used character: idea = *"Blobby helps Wobble feel
better when she is sad."* `QUICKSTART.md`'s example commands reference the same
idea. This is corroborating evidence, not a guess.

### Roster B — "Human family" (in `pipeline/character_bible.json`, Kling engine)
This is the roster your **newer, currently-active** Kling-based pipeline uses —
the one with the token budget, QA vision gate, and the episode that's furthest
along in production (ep003):

| Name | Role | Visual |
|---|---|---|
| **Mom** | parent guide | early-30s woman, low side ponytail, green smiley-tee |
| **Herpet** | protagonist child | 6-year-old boy, chestnut hair, dark-green tee, khaki pants |
| **Zoom-Bot** | robot helper | round robot vacuum, white/mint, blue laser light |
| **Blobbies** (plural, generic) | mascot ensemble | small pastel jelly blobs, unnamed individually |

Source: `pipeline/character_bible.json`, `pipeline/config.json`.

**These two rosters do not overlap at all** except for the word "Blobbies"/"Blobby,"
and even that means different things in each system (an individually-named lead
character in Roster A vs. an unnamed background ensemble in Roster B). Nothing in
your files explains when or why the roster changed from A to B, or whether both are
still considered active. **This is the first thing I'd want you to resolve.**

---

## 2. IS "HERPET" ALREADY PUBLISHED? (evidence, not a guess)

I found real, non-draft evidence that "Herpet" has left the idea stage:

- **`pipeline/episodes/ep003/upload_package.json`** — a real upload-ready package
  with `"human_review_required": "Do NOT upload until a human has watched the full
  video..."` (i.e., prepared for upload, gated on your review — not confirmed
  live, but built to go live). It contains "Herpet" in the video **title tags**,
  **description** (twice, by name), and the full **spoken transcript reference**.
  This means if ep003 is one of the "2 episodes already live" you mentioned earlier
  in our conversation, **"Herpet" may already be in a live YouTube title/description/
  transcript right now.**
- **`output/BLOBBY WORLD - HERPET DONT KILL BUGS.mp4`** (1.4GB, a fully rendered
  final file, not a draft) and **`output/Short2_Herpet_DontKillBugs.mp4`** (a
  rendered Short) — both real, finished renders with "Herpet" in the filename.

I could not directly confirm via YouTube itself which videos are actually live
(the channel page blocked automated fetching). **You told me earlier in this
conversation that "2 episodes with video songs are already live on YouTube" — I
don't know which two.** This is the single most important open question: if a
video with "Herpet" in the title/description is already public and indexed, a
rename is an SEO and continuity decision (redirects, re-uploads, losing existing
watch history/comments), not just a canon edit — materially different from
catching it pre-launch.

Interesting side note, not confirmed either way: "Herpet" phonetically resembles
both "herpes" (the safety concern already raised) *and* "herpetology" (the study
of reptiles/amphibians) — and the flagged video is about not killing **bugs**.
It's possible the name was originally a deliberate pun related to that theme
rather than an accident. I'm not asserting this — flagging it because it changes
how you might want to fix it (a different pun vs. an unrelated new name).

---

## 3. WHICH NAMES CAME FROM MY OWN GENERATED CONTENT

**"Vivaan" and "Vroom" both originated inside `Claude_Production_System/`** — the
folder I built this session, containing my own derived `BLOBBY_BIBLE.md`,
`json_script_generator.py`, and `validation_gate.py`. Neither name exists anywhere
in your original project files (`pipeline/character_bible.json`,
`characters/config.py`, any output file, any upload package, any generation log).

For the record, precisely:
- **"Vivaan"** — you gave me this name directly ("We are changing the main
  character's name to Vivaan immediately"), I executed the rename into my own
  derived files only. I never touched `pipeline/character_bible.json` or
  `characters/config.py`. You later told me it's your son's real name.
- **"Vroom"** — you asked me to evaluate it ("what about vroom"); I ran it through
  my validator, it passed, and I adopted it as the working name in the same derived
  files. I should not have treated that as settled, permanent canon without your
  explicit sign-off that it supersedes "Herpet" — that's the mistake this audit is
  correcting.

**Neither "Vivaan" nor "Vroom" has ever been written into your original pipeline
files, into any rendered video, or into any upload package.** They exist only in
`Claude_Production_System/01_BLOBBY_BIBLE/BLOBBY_BIBLE.md` and
`Claude_Production_System/05_PRODUCTION_SYSTEM/json_script_generator.py`
(and the sample `episode_01.json`, which was never fed into your real Kling
pipeline or rendered).

---

## 4. WHICH NAMES ARE REAL-PERSON NAMES

- **"Vivaan"** — confirmed by you as your son's real name. Should not be used as
  public character canon. This finding stands regardless of what the rest of this
  audit concludes about "Herpet."
- **"Vroom," "Herpet," "Blobby," "Wobble," "Zap," "Grumble," "Tiny," "Mom,"
  "Zoom-Bot"** — no evidence any of these are real people's names. "Mom" is a role
  label, not a proper name, so it carries no real-person risk by construction.

---

## 5. WHAT FILES CONTAIN AUTHORITATIVE CANON

Ranked by how authoritative/production-real they are:

1. **`pipeline/character_bible.json`** — read directly by your active Kling
   production code (`creative_director.py`, `qa_vision.py`). This is the closest
   thing to a single source of truth for the *current* production system. States
   "Herpet." **Untouched by me this entire session.**
2. **`characters/config.py`** + **`characters/blob_builder.py`** — read directly
   by the Manim engine (`generate_video.py`, `scenes/*.py`). States "Blobby,"
   "Wobble," "Zap," "Grumble," "Tiny." **Untouched by me this entire session.**
   This is the roster your channel's own color palette is named after.
3. **`pipeline/episodes/ep003/upload_package.json`** — real, upload-ready public
   metadata. States "Herpet." Evidence of real-world exposure, not just internal
   canon.
4. **`generation_log.txt`, `QUICKSTART.md`** — real production history/examples.
   Reference "Wobble" and "Blobby."
5. **`Claude_Production_System/01_BLOBBY_BIBLE/BLOBBY_BIBLE.md`** — **my own
   derived document, not an original source file.** Currently states "Vroom."
   This is a synthesis I built and have now changed twice at your direction; it
   is not authoritative on its own and should be treated as a draft until you
   decide how to reconcile it with #1 and #2 above.

**No original file (#1–#4) has been modified, renamed, or deleted by me at any
point in this session.** Every canon change I made was confined to files I
created myself under `Claude_Production_System/`.

---

## 6. OPEN QUESTIONS FOR YOU (needed before resuming)

1. **Rosters A and B — which is actually current?** Is "Blobby/Wobble/Zap/Grumble/
   Tiny" (the original blob mascots) a retired concept, a parallel cast, or the
   roster you actually want going forward — possibly *alongside* Mom/Zoom-Bot?
2. **Is "Herpet" already live on YouTube?** Which two episodes are published?
   If ep003 (or anything using "Herpet") is one of them, a rename has real SEO/
   continuity consequences beyond just editing files going forward.
3. **Do you still want the protagonist renamed at all**, now that "Herpet" turns
   out to be established, possibly-already-public canon rather than a fresh draft
   I invented? If yes — to what, and does it replace "Herpet" system-wide (both
   rosters, `pipeline/character_bible.json`, `characters/config.py`) or only the
   Kling-pipeline character?
4. Was "Herpet" possibly an intentional pun (herpetology/reptiles, tied to the
   "don't kill bugs" story), or genuinely just an accident? This affects whether
   the fix is "pick an unrelated safe name" or "pick a different pun that doesn't
   collide with 'herpes.'"

I have made no further changes. Standing by for your direction.

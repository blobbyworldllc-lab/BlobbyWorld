# VROOM CANON MIGRATION — Herpet → Vroom

Produced 2026-08-23, per your explicit canon decision. This is a name-only
migration: **character design, personality, voice, and visual reference do not
change.** No blind find/replace was performed — every occurrence of "Herpet" in
the project was located and categorized individually before anything was
touched. No Kling/Flow credits were spent, no video was regenerated, nothing was
published, and no unrelated system was modified.

---

## Full inventory — every occurrence of "Herpet" found, categorized

A case-insensitive search covered file contents (`.py .json .md .txt .csv .srt
.ipynb .bat .log`) and filenames across the entire connected folder, including
directories not previously explored in this project (`assets`, `audio`, `media`,
`scenes`, `storyboards`, `subtitles`, `transitions`, `viral_formula`, `renderer`,
`safety`, `scripts`, `Input`, `characters`, `branding`) — all came back clean
(zero matches). Everywhere "Herpet" actually appears:

| # | Location | Category | Occurrences | Action |
|---|---|---|---|---|
| 1 | `pipeline/character_bible.json` — `characters.herpet` entry, `identity_anchor.rule` | **character canon** | 4 | **Updated** (see below) |
| 2 | `pipeline/config.json` — `prompt_rules.ending_anchor` | **prompt** (active production config) | 1 | **Updated** |
| 3 | `pipeline/extract_last_frame.py` — docstring comment | **code comment** (documentation, not logic) | 1 | **Updated** |
| 4 | `pipeline/episodes/ep003/beats.json` — `characters` lists, `kling_prompt`, `dialogue` fields | **screenplay / prompt / historical record** | 23 | **Left unchanged** (historical) |
| 5 | `pipeline/episodes/ep003/master_script.json` — screenplay text | **screenplay / historical record** | 29 | **Left unchanged** (historical) |
| 6 | `pipeline/episodes/ep003/master_script_v1_backup.json` — screenplay actually used for the real 2026-07-11 generation | **screenplay / historical record** | 26 | **Left unchanged** (historical) |
| 7 | `pipeline/queue/approved/ep003_beat_{02,03,06,07,08,09,10,13,16}.json` (9 files) | **historical record** (per-beat mirror of the above) | — | **Left unchanged** (historical) |
| 8 | `pipeline/episodes/ep003/upload_package.json` — `tags[1]`, `description` | **upload metadata (draft, unpublished)** | 2 | **Left unchanged**, flagged for your decision (see below) |
| 9 | `output/BLOBBY WORLD - HERPET DONT KILL BUGS.mp4` (appears at `output/`, `output/Episode 2/`, `output/Shorts_Input/`) | **rendered-video filename** | 3 copies | **Left unchanged** (not renamed/deleted, per your instruction) |
| 10 | `output/Short2_Herpet_DontKillBugs.mp4` | **rendered-video filename** | 1 | **Left unchanged** |
| 11 | `herpet_s_mercy.mp4` (project root) | **rendered-video filename** | 1 | **Left unchanged** |
| 12 | `Claude_Production_System/00_AUDIT/{CANON_AUDIT,EP003_PRODUCTION_TRACE,PRODUCTION_ECONOMICS_AUDIT,BLOBBY_CONTENT_FACTORY_V2_DESIGN,QA_FALSE_PASS_ROOT_CAUSE}.md` | **documentation / historical record** (my own prior audit reports) | many | **Left unchanged** (these documented real findings using the terminology valid at the time; rewriting them would be rewriting history) |
| 13 | `Claude_Production_System/03_CONTENT_ENGINE/validation_gate.py` — comments/docstrings explaining why the phonetic-collision checker exists | **documentation / historical record** (code comments about a real past incident) | 5 | **Left unchanged** (accurate historical explanation, not canon) |
| 14 | `Claude_Production_System/05_PRODUCTION_SYSTEM/json_script_generator.py` — one comment | **documentation / historical record** | 1 | **Left unchanged** |
| 15 | `Claude_Production_System/01_BLOBBY_BIBLE/BLOBBY_BIBLE.md` | **documentation** (my earlier speculative draft) | — | Already uses "Vroom" as protagonist with "Herpet" correctly preserved only in its historical naming-log section — **already consistent with this migration, no change needed** |
| 16 | `pipeline/tests/test_qa_vision.py` (the regression suite from this session's earlier QA fix) | **test fixture** | 0 | N/A — checked, never referenced "Herpet" |
| 17 | any `.py` file, hardcoded dict-key access (e.g. `BIBLE["characters"]["herpet"]`) | **code variable** | 0 | N/A — confirmed via search: every script matches characters generically by the bible's `name` field, never by a hardcoded key. This made the rename low-risk. |
| 18 | third-party/reference material | **third-party/reference material** | 0 | N/A — none exists; "Herpet" was always an original name |

---

## 1. Files changed

- **`pipeline/character_bible.json`** — the `characters` dict key `"herpet"` is now `"vroom"`; `"name": "Herpet"` → `"Vroom"`; `"visual_short"` updated to say Vroom; `identity_anchor.rule` updated to say "Mom or Vroom." Added two new fields on the entry: `"aliases": ["Herpet"]` (so legacy production files still resolve correctly — see QA section below) and a `"canon_note"` explaining the rename and explicitly warning that "Vivaan" must never be used. `"visual"` (the actual appearance description), `"personality"`, `"role"`, and `"voice"` are untouched, word for word.
- **`pipeline/config.json`** — `prompt_rules.ending_anchor` updated to say "Mom, Vroom, and Zoom-Bot."
- **`pipeline/extract_last_frame.py`** — one docstring comment updated to say Vroom (comment only; no logic changed).
- **`pipeline/qa_vision.py`** — character matching now checks the bible's `aliases` list as well as `name` (see section 6).
- **`pipeline/tests/test_qa_vision.py`** — added two regression tests confirming a legacy `"Herpet"`-labeled beat still resolves to the Vroom bible entry, and a new `"Vroom"`-labeled beat resolves directly. All 20 tests pass (18 from the earlier QA fix + 2 new).

## 2. Files intentionally left unchanged

`pipeline/episodes/ep003/beats.json`, `master_script.json`, `master_script_v1_backup.json`, and the 9 mirrored files in `pipeline/queue/approved/` — these are the historical production log of what was actually screened and generated on 2026-07-11. Rewriting "Herpet" to "Vroom" inside them would misrepresent what was actually produced, which your instruction explicitly ruled out. My own prior audit reports (`CANON_AUDIT.md`, `EP003_PRODUCTION_TRACE.md`, `PRODUCTION_ECONOMICS_AUDIT.md`, `BLOBBY_CONTENT_FACTORY_V2_DESIGN.md`, `QA_FALSE_PASS_ROOT_CAUSE.md`) are likewise left as-is — they're dated records of findings made under the terminology valid at the time. `validation_gate.py`'s and `json_script_generator.py`'s comments about the original "Herpet" naming incident are also left alone — they're accurate history explaining why the phonetic-safety checker exists, not character canon.

## 3. Published material containing the legacy name

Three rendered video files still carry "Herpet" in their **filename** (not renamed or deleted, per your instruction):
- `output/BLOBBY WORLD - HERPET DONT KILL BUGS.mp4` (also copied at `output/Episode 2/` and `output/Shorts_Input/`)
- `output/Short2_Herpet_DontKillBugs.mp4`
- `herpet_s_mercy.mp4` (project root)

**I don't know which, if any, of these are the "2 episodes already live on YouTube" you mentioned earlier in this project** — I have no access to your actual YouTube channel to check. If any of these are genuinely published: the local filename doesn't affect what's live (YouTube's title/description/tags are stored on YouTube, not derived from the local file), so no urgent action is needed there. If you want the on-platform title/description/tags updated to reflect Vroom, that's a manual YouTube Studio edit on your end — I'd recommend against silently changing already-public metadata without you confirming which video is which and reviewing the new copy first.

Separately, **`pipeline/episodes/ep003/upload_package.json`** — the draft title/tags/description/transcript prepared for ep003 — still says "Herpet" in its `tags` and `description` fields. This file is explicitly gated `"human_review_required": true` and has **not** been published. I left it unchanged rather than guess, but recommend: before this episode is ever actually uploaded, its `tags[1]` ("herpet") and `description` text should be updated to "Vroom" so what goes public matches the new canon. This is a one-field, low-risk edit whenever you're ready — I did not make it automatically since it's tied to unpublished-but-real upload metadata and you asked me not to guess on this category.

## 4. Active material converted to Vroom

`pipeline/character_bible.json` (the canonical source of truth for all future generations), `pipeline/config.json` (the ending-anchor prompt fragment appended to every future Kling generation), and `pipeline/extract_last_frame.py` (a comment only). Together these mean **every new beat generated from this point forward** will be scripted, prompted, and QA'd under the name "Vroom."

## 5. Canonical Vroom description

Unchanged from the Herpet-era description — only the name changed:
> 6 years old, warm tan skin, rosy cheeks, enormous sparkling brown eyes, huge joyful smile with visible teeth, thick chestnut-brown hair swooped to the side, dark-green graphic t-shirt, khaki-tan pants. The exact boy from the Blobby World title image (`branding/title_characters.png`). Personality: curious, full of mischief, genuinely good-hearted, learns one big lesson per episode. Voice: child.

Confirmed still consistent with the two other real reference assets checked earlier this session (`output/Intro Video.mp4`, `output/Intial_v1.mp4`) — same boy, same green tee, same art style, all matching `title_characters.png`.

## 6. QA references updated

`pipeline/qa_vision.py`'s `vision_qa()` builds its `expected` character list by matching `beat["characters"]` against the bible. Before this change, that match was on `name` only — which would have silently returned an **empty** expected-characters list for any legacy beat still labeled "Herpet" (since the bible no longer has an entry named exactly that), defeating the identity check exactly where it matters most: re-checking ep003. Fixed by also matching against the new `aliases` field:

```python
expected = [
    BIBLE["characters"][k] for k in BIBLE["characters"]
    if BIBLE["characters"][k]["name"].lower() in beat_chars_lower
    or any(a.lower() in beat_chars_lower for a in BIBLE["characters"][k].get("aliases", []))
]
```

Practical effect: a beat labeled `"characters": ["Vroom", ...]` (new/active work) and a beat labeled `"characters": ["Herpet", ...]` (legacy, e.g. ep003) both now resolve to the same canonical bible entry — name "Vroom," current visual reference, `aliases: ["Herpet"]` — so QA is asking "does this match Vroom's canonical appearance" in both cases, per your instruction, rather than needing two different code paths or silently skipping legacy beats. Two new regression tests confirm this (`TestVroomCanonMigrationAliasMatching`), and all 20 tests in the suite pass.

## 7. Remaining "Herpet" references

Everything in rows 4-11 and 12-14 of the inventory table above: the ep003 historical production files (screenplay, beats, queue entries), the draft `upload_package.json`, three rendered-video filenames, and my own prior audit-report documentation. All are deliberate — see sections 2 and 3 for why each was left alone.

## 8. Risks requiring human review

- **`upload_package.json`'s draft metadata** (section 3) — low risk, but should be updated before ep003 is ever actually published, and I didn't do it automatically.
- **The three "Herpet"-named video files' publication status is unconfirmed by me** — if any are already live on YouTube, their on-platform metadata (not the local filename) is what the public sees, and that's a decision/action outside what I can verify or safely change from here.
- **This migration does not touch the ep003 character-drift problem** from earlier in this session (the "child-proportioned Mom" / environment drift, and the missing per-beat record of what image conditioned each Kling generation). That's a separate, still-open issue — this task was scoped to the name only, per your instructions, and I kept it that way.
- **The Kling Elements proposal** discussed just before this canon decision (creating persistent Mom/Vroom character references in Kling for future generations) is still pending your go-ahead and unrelated to this migration — happy to revisit once you've reviewed this report.

---

**STOP. No credits spent, no video regenerated, nothing published, no unrelated system touched. Awaiting your review.**

# EP003 CHARACTER MISMATCH — ROOT-CAUSE FORENSICS

Produced 2026-08-23. Read-only investigation. No file was modified, no video
regenerated, no API called, no credits spent. Every claim below is traceable to a
specific file/timestamp quoted in this report.

---

## FIRST — Canon (quoted, then summarized)

From `pipeline/character_bible.json` (last modified 2026-08-23, this session's own
Vroom migration):

- **Vroom**: `"visual": "the exact boy from the Blobby World title image: 6 years
  old, warm tan skin, rosy cheeks, enormous sparkling brown eyes, huge joyful smile
  with visible teeth, thick chestnut-brown hair swooped to the side, dark-green
  graphic t-shirt, khaki-tan pants"`. `aliases: ["Herpet"]`.
- **Mom**: `"visual": "the exact mother from the Blobby World title image: early
  30s, warm tan-brown skin, thick dark eyebrows, large warm brown eyes, gentle
  smile, dark brown hair swept back into a low side ponytail over her shoulder,
  deep-green t-shirt with a light-green outlined smiley face"`.
- **Zoom-Bot**: `"visual": "cute round robot vacuum, shiny white and mint body,
  spinning green wheel accents, glowing blue laser light strip, big friendly LED
  eyes on its dome, one big glowing start button on top"`.
- **Blobbies**: `"visual": "small soft pastel jelly blob creatures (pink, blue,
  yellow, peach) with rosy cheeks, tiny arms, and happy dot eyes"`.

Summary: the written bible explicitly names an *adult, early-30s* woman for Mom and
a *chestnut-brown, side-swooped* hairstyle for Vroom — both specific, unambiguous
descriptors that the Round 5 footage does not match.

## SECOND — Reference image (`branding/title_characters.png`)

Inspected directly (not paraphrased from memory — re-viewed this round). It shows a
mother and boy standing together against a pastel "Blobby World" title card. Mom:
dark brown hair in a low ponytail over one shoulder, plain deep-green t-shirt with a
lighter-green smiley outline, warm brown eyes, adult facial proportions. Boy: thick
chestnut-brown hair swept to one side, plain dark-green t-shirt (no visible badge
graphic), huge brown eyes, big smile with visible teeth.

**Finding: the reference image and the written bible agree with each other.**
Every descriptor in the bible text (hair color/style, shirt color, ponytail
position) is visibly present in the image. There is no image-vs-text discrepancy
(rules out hypothesis B in its literal form — but see the SIXTH section below for a
related discrepancy the task's five options didn't anticipate).

## THIRD — EP003 expectations (from `pipeline/episodes/ep003/beats.json`, the actual
screenplay/beat source of truth — not inferred from footage)

Extracted directly from the file, not from the queue mirror:

| Beat | Characters (from beats.json) |
|---|---|
| 02 | Herpet, Mom |
| 03 | Herpet, Zoom-Bot |
| 04 | Blobbies |
| 05 | Zoom-Bot |
| 06 | Zoom-Bot, Herpet |
| 07 | Zoom-Bot, Herpet, Mom |
| 08 | Herpet, Mom, Zoom-Bot |
| 09 | Herpet, Blobbies |
| 10 | Mom, Herpet, Zoom-Bot |
| 13 | Zoom-Bot, Herpet, Mom |
| 16 | Herpet, Mom, Zoom-Bot |

This matches exactly what the `queue/approved/*.json` records also say (both are
consistent) — the Round 5 report's per-beat character expectations were correct.

## FOURTH — Generation provenance

**No conditioning-image record exists anywhere for any of the 11 beats.** Confirmed
again this round by printing the complete, unfiltered JSON of `ep003_beat_02.json`
(and by field-by-field inspection of `beats.json` for all 11): the only generation
related fields are `kling_prompt` (a text string) and `token_cost`. There is no
`conditioning_image`, `reference_used`, `seed`, `source_frame`, or any other
provenance field. This matches what Round 1's investigation already found (see the
ADDENDUM in `QA_FALSE_PASS_ROOT_CAUSE.md`) and remains true today.

**Important and previously-unremarked: `pipeline/episodes/ep003/master_script.json`
states the actual generator used for ep003 was NOT Kling.** Quoting
`production_notes` verbatim:
> `"identity_anchor": "branding/title_characters.png - EVERY clip with Mom/Herpet is
> image-to-video conditioned on this image or the previous clip's last frame
> (chain). Never text-only."`
> `"generator": "Google Gemini (Veo), logged-in browser session"`

So the documented *intent* was image-to-video conditioning on `title_characters.png`
(or a chained previous frame), executed through a browser-automated Google Gemini
Veo session — the field name `kling_prompt` surviving in `beats.json` and
`queue/approved/*.json` is a leftover generic field name, not evidence that Kling
was the actual generator for these 11 clips. Because this was a browser-automated,
human-in-the-loop process rather than a logged API call, **there is no artifact
anywhere confirming whether the reference image was actually attached on any given
generation, or whether some/all of the 11 generations fell back to text-only.** This
is a genuine UNKNOWN, not something I can resolve from local files.

**However, the `kling_prompt` text itself is informative on its own.** Every beat's
prompt describes Herpet only as `"6-year-old boy, brown skin, messy dark hair, big
eyes, green t-shirt"` — this is a short, independently-written paraphrase, and
critically, it says **"messy dark hair," not "thick chestnut-brown hair swooped to
the side."** It also never specifies a shirt design beyond "green t-shirt," where
the bible's full description has no badge/graphic either, so that part isn't
explained by the prompt. Likewise, every beat's prompt describes Mom only as
`"mom, brown skin, dark ponytail, green smiley t-shirt"` — with **no age descriptor
at all** (nothing corresponding to the bible's "early 30s"), and "dark ponytail"
without "low side."

This is a directly verifiable textual fact, not a guess: **the short in-prompt
character descriptions actually used at generation time are a lossy paraphrase of
the full `character_bible.json` entries, and the specific words that were dropped or
changed ("messy" instead of "swooped chestnut," no adult-age descriptor for Mom)
line up closely with the specific defects Round 5 observed** (curly/messy hair
instead of the swoop style; a child-proportioned figure instead of a recognizably
adult woman). If image conditioning was not reliably applied on every generation (a
real possibility given the process was browser-automated and unlogged), this text
prompt is exactly the kind of input that would produce those specific results on its
own. I want to be precise about confidence here: this is a strong, evidence-backed
*textual* explanation for why the outputs look the way they do; it is not proof that
image conditioning failed, since no provenance exists to confirm or rule that out
either way.

## FIFTH — Cross-episode / pre-existing-asset comparison

This required more digging than "check an earlier episode," because **ep003 is the
first and only beat-pipeline episode in this project to generate footage of the
Mom/Herpet human characters at all.** `pipeline/episodes/ep001/` is a *different*
cast entirely — its `beats.json` describes "Blobby" and "Wobble," the original round
jelly-blob mascots, not Mom or Herpet — so there is no prior *beat-pipeline* episode
footage of Mom/Herpet to compare against.

There are, however, two other local Kling-generated assets featuring Mom/Herpet that
predate ep003 by about six weeks, both visibly carrying a **"KlingAI 3.0" watermark**
(confirmed by direct frame inspection this round):

| Asset | Created (UTC) | What it shows |
|---|---|---|
| `title_characters.png` (the QA reference) | 2026-05-31 04:45 | Boy: chestnut-brown hair swooped to the side, plain dark-green tee. Mom: low side ponytail, plain green smiley tee. |
| `branding/channel_intro.mp4` (used as the literal first 5 seconds of every episode, including ep003 beat_01) | 2026-05-31 06:23 (~1h38m after the reference PNG) | Boy: messy/side-swept dark hair, green tee **with a round badge/smiley graphic** on it. Mom: mid/high ponytail, green smiley tee. |
| `herpet_s_mercy.mp4` (a standalone title-card asset, not part of the pipeline) | 2026-05-30 19:38 (earliest of the three) | Mom in a navy patterned top (not green at all), boy with neater short side-part hair. A third, distinct look. |
| ep003 body clips (beats 02-16) | 2026-07-11 | Boy: messy/curly dark hair, green tee with a badge graphic — **closely resembles `channel_intro.mp4`, not `title_characters.png`.** Mom: mid-height ponytail, child-like proportions in most clips. |

**This is the single most important finding of this round.** The three "canonical"
Mom/Herpet assets that already existed in the project *before ep003 was ever
generated* do not agree with each other — `channel_intro.mp4`, which is itself
called out in `character_bible.json`'s `recurring_motifs` as playing in every
episode "never modified," visually resembles the ep003 body clips' character design
far more closely than it resembles `title_characters.png`, the one static image
`qa_vision.py` actually loads as ground truth. All three pre-existing assets carry
the 2026-05-30/05-31 timestamp cluster, roughly six weeks before ep003's July 11
generation — so this three-way inconsistency is **pre-existing and did not
originate with ep003's generation.** Whether ep003's generation process happened to
draw on `channel_intro.mp4`'s look (by chained-frame conditioning, by incidental
resemblance, or by pure coincidence of the text prompt converging on a similar
"messy hair" description) cannot be determined from local files — but the
resemblance is visually striking and worth stating plainly rather than omitting.

**Conclusion for this section: not an isolated EP003 problem, and not simply "EP003
generated wrong."** The project's own asset library already contained three
different visual interpretations of these two characters before EP003 existed. EP003
inherited that ambiguity; it didn't create it.

## SIXTH — Root-cause matrix

| Question | Finding | Evidence | Confidence |
|---|---|---|---|
| Written canon vs reference image | **Consistent** — no discrepancy | Direct comparison of `character_bible.json` text against `title_characters.png`, this round | High |
| Reference image vs EP003 Vroom | **Mismatch** — different hair style/texture, different shirt (badge graphic present in footage, absent in reference) | Round 5's 44-frame inspection, all 9 beats where Vroom appears | High |
| Reference image vs EP003 Mom | **Mismatch** — child-like proportions/face vs adult; ponytail height differs | Round 5's 44-frame inspection, all 6 beats where Mom appears | High |
| Written canon vs EP003 Vroom | **Mismatch**, same as above (canon and reference image agree, so this tracks the same finding) | Same as above | High |
| Written canon vs EP003 Mom | **Mismatch**, same as above | Same as above | High |
| Generation provenance | **UNKNOWN** — no per-beat record of what was actually sent to the generator beyond the text prompt | Full-field inspection of `beats.json` and `queue/approved/*.json`; no provenance field exists | High confidence that it's unknown |
| Conditioning-image provenance | **UNKNOWN whether the reference image was actually attached per generation** — intent is documented (`master_script.json` production_notes), execution is not logged (browser-automated Gemini Veo session) | `master_script.json` production_notes; absence of any conditioning field in beat records | High confidence that it's unknown |
| Earlier-episode continuity | **Not applicable / no prior data** — ep003 is the first beat-pipeline episode to generate Mom/Herpet footage at all; ep001's beat-pipeline footage is a different cast (Blobby/Wobble mascots) | `pipeline/episodes/ep001/beats.json` characters field | High |
| Pre-existing asset consistency (not one of the original five options, but load-bearing) | **Inconsistent before EP003 existed** — `title_characters.png`, `channel_intro.mp4`, and `herpet_s_mercy.mp4` show three different looks for the same two characters, all dated ~six weeks before EP003's generation | Frame inspection + mtime comparison, this round | High |
| Zoom-Bot consistency | **Inconsistent within EP003 itself** — at least 3, arguably 4, distinct robot designs across the 11 clips (flat vacuum-puck, domed car-bot with cartoon eyes, dark boxy variant, sleek toy-car variant) | Round 5's frame inspection | Medium (no photo reference exists for Zoom-Bot at all, so this is judged against text description + self-consistency only) |
| Is the current QA rubric detecting a real problem? | **Yes, for Vroom/Mom identity** — the rubric's own logic (fail-closed on any high-confidence trait mismatch) correctly flags every beat with a genuinely visible defect against the one photo reference it's designed to check. It cannot and does not detect the *upstream* ambiguity (three disagreeing canon assets) since that's outside its scope — it only ever compares footage to `title_characters.png`, never to `channel_intro.mp4` or the bible text independently. | Direct trace of `qa_vision.py`'s `_load_reference_image()` / `vision_qa()` logic (Round 5/6) | High |

## SEVENTH — Per-beat classification (Round 5's FAIL/REVIEW beats)

A beat may have more than one applicable cause, per the task's instruction; I am not
forcing a single label where more than one genuinely applies.

| Beat | Classification(s) | Basis |
|---|---|---|
| ep003_beat_02 | REFERENCE/CANON DISCREPANCY + GENERATION/CONDITIONING MISMATCH | Vroom/Mom both mismatch `title_characters.png`; Vroom's look resembles `channel_intro.mp4` instead; prompt text omits the swoop/adult descriptors |
| ep003_beat_03 | GENERATION/CONDITIONING MISMATCH | Vroom hair mismatch; prompt text says "messy dark hair" |
| ep003_beat_06 | GENERATION/CONDITIONING MISMATCH | Same Vroom hair mismatch pattern; only 1 of 4 frames shows his face clearly |
| ep003_beat_07 | REFERENCE/CANON DISCREPANCY + GENERATION/CONDITIONING MISMATCH | Vroom + Mom both mismatch; Mom's child-like proportions have no textual explanation in the short prompt (no age descriptor at all) — CANON MISMATCH is also plausible here since nothing in the available evidence explains why an "adult" became a "child" beyond the missing age descriptor, which is itself a conditioning/prompt-authoring gap |
| ep003_beat_08 | REFERENCE/CANON DISCREPANCY + GENERATION/CONDITIONING MISMATCH | Most severe Mom mismatch (unambiguously child-like); same missing-age-descriptor explanation applies |
| ep003_beat_09 | GENERATION/CONDITIONING MISMATCH | Vroom hair mismatch in clear frames; one frame INSUFFICIENT EVIDENCE (motion blur) |
| ep003_beat_10 | REFERENCE/CANON DISCREPANCY + GENERATION/CONDITIONING MISMATCH | Same Mom + Vroom pattern as beat_07/08 |
| ep003_beat_13 | REFERENCE/CANON DISCREPANCY + GENERATION/CONDITIONING MISMATCH | Same pattern; Zoom-Bot partially obscured in these frames (INSUFFICIENT EVIDENCE for the robot specifically) |
| ep003_beat_16 | REFERENCE/CANON DISCREPANCY + GENERATION/CONDITIONING MISMATCH + CONTINUITY ISSUE | Same Mom/Vroom pattern; Zoom-Bot's 4th distinct design this episode is a CONTINUITY ISSUE independent of the Mom/Vroom finding |
| ep003_beat_05 (REVIEW) | INSUFFICIENT EVIDENCE + UNKNOWN | No photo reference exists for Zoom-Bot; Round 5 correctly declined to force a FAIL verdict; this round doesn't change that — still genuinely uncertain |

I am not classifying any beat as a pure CANON MISMATCH (i.e., "the character bible
itself is wrong/self-contradictory") — the bible and the reference image agree with
each other cleanly (SECOND, above). What looks like it could be a canon problem at
first glance is better explained by the pre-existing asset inconsistency (SIXTH) and
the lossy generation prompt (FOURTH) — both of which are upstream of the bible, not
inside it.

## EIGHTH — Safety rule acknowledgment

No recommendation is made in this report to change the canon, the reference image,
`qa_vision.py`, or any generated footage. This is a diagnosis-only round, and it
stops at diagnosis. If you want my read stated plainly for your own planning
purposes (not as an instruction to act): the two most concrete, evidence-backed
technical facts are (1) the short `kling_prompt` text used at generation time drops
specific canon descriptors (Vroom's swoop hairstyle, Mom's adult age) that would
otherwise disambiguate the character even if image conditioning under-performed, and
(2) `channel_intro.mp4` — an asset already treated as permanent/never-modified in
every episode — visually disagrees with `title_characters.png`, the one file
`qa_vision.py` treats as ground truth. Both are facts about the current state of the
project's files, not recommendations.

## NINTH — Final state confirmation

- **Zero files modified.** Every file this round was opened read-only (`Read`,
  `device_list_dir`, `device_stage_files` for local read-only staging, `ffmpeg`
  frame extraction to new scratch files only).
- **Zero queue statuses modified.** No `queue/approved/*.json` file was written to.
- **Zero videos regenerated.** No render, no assembly, no re-encode of any source
  clip.
- **Zero Kling calls.**
- **Zero credits spent.**
- **Zero API calls** — Anthropic or otherwise. No `anthropic` package installed, no
  key added, no network request made to any generation service.
- **Zero canon changes** — `character_bible.json` untouched.
- **Zero screenplay changes** — `beats.json`, `master_script.json`,
  `master_script_v1_backup.json` all untouched (confirmed by re-checking size/mtime
  against the device immediately before writing this report — all identical to
  their state at the start of this round).
- **Zero QA-rule changes** — `qa_vision.py` untouched.

---

**STOP. This is the complete Round 6 forensic report. No engineering, no fixes, no
canon or code changes were performed or recommended as actions to take.**

# Daily Gus Asks Why Shorts (10 a day, free GitHub Actions)

Update 5 Dec 2026: goal cut to 3 a day (shorts/daily/run_daily.py CAP, enforced by tests/test_daily.py): 10/day hit upload and Gemini limits and risks repetitive-content demonetization. Earlier: owner's ask (Vijay, 30 Nov 2026): 10 Shorts every day, made well; 1 Dec 2026: keep it at 10, upload until YouTube's limit, leftovers first next day. Shorts that pass every check go public on
Gus Asks Why without waiting for him; he reviews live videos and asks for changes. **Fail closed:** if any check
fails, errors or is skipped, the Short is uploaded PRIVATE (or not at all) and listed in the day's report.
Never on his Oracle VM. Free tools only (Gemini free tier via secret GEMINI_API_KEY, Kokoro TTS, cairo).

## Flow (one workflow run per day, `daily_shorts.yml`)
1. `shorts/daily/topics.py` — Gemini (with Google Search grounding) proposes candidate "why/how" topics
   across rotating categories, skipping anything in `channel/topics_done.json`. Each candidate: question,
   short answer, place (or null), 5-8 facts, each with an authoritative source URL (.gov, .edu, museum, zoo,
   NASA/NOAA/NPS/USGS, Britannica, peer-reviewed).
2. `shorts/daily/factcheck.py` — fetches every source URL itself and asks Gemini, claim by claim, whether the
   fetched page text supports it (must quote the supporting sentence; the quote must really appear in the page
   text, checked by code). Unsupported facts are dropped; a topic with fewer than 4 supported facts is dropped.
3. `shorts/daily/write.py` — Gemini writes the script JSON (schema below) using ONLY supported facts.
4. `shorts/daily/lint.py` — code checks: schema, every number/year in narration and on-screen text appears in
   a supported fact, rule 21 (place spoken in the hook or first scene after opener, locator scene present),
   opener right after the hook, narration length fits 30-58 s, text length limits, title names the place,
   description = answer + "Sources: ..." + "Animated with code. Narration is an AI voice.", no banned claims.
5. Render with `make_short.py` (module `generic`). The generic painters register every text/art box; any
   text-on-text overlap, anything off-frame, or anything important in the Shorts UI zones (right 15% between
   55-85% height, bottom 20%) raises → render fails.
6. `shorts/daily/review.py` — code QC (duration < 60 s, audio over full length with no gap > 1 s, no
   black/frozen frames, loudness) + Gemini vision review on frames and the narration: facts vs supported facts,
   interest meter per ~10 s window (all ≥ 8), first-time viewer ≥ 9 (incl. "where is this?"), render QC ≥ 8,
   tone ≥ 8. Any missing/errored score = fail.
7. Upload (existing `upload_short.py`, PRIVATE, AI-generated disclosure on, not made for kids) ONLY the Shorts
   that passed every check, up to 10 per run (daily/cap.json logs each day; if YouTube stops us below 10, the next day aims for what went through, then back to 10): first the backlog (old requests in `channel/uploads/` with no
   upload record, e.g. s007 and s010, then `daily/pending.json` on `shorts-output`), then today's; `plan` makes
   fewer new Shorts when a backlog is waiting. Failed Shorts are never uploaded; their mp4, qc and review stay
   on `shorts-output` under `daily/<day>/<id>/`. On YouTube's upload limit (`uploadLimitExceeded`, 403
   `quotaExceeded`) the run stops uploading and queues the rest in `daily/pending.json` for the next run.
   Passing daily Shorts then get `status.publishAt` (`shorts/schedule_publish.py`), spread 10:00-19:30 US
   Eastern. Record `daily/<day>/report.json` + `report.md` on `shorts-output`, add the topics to
   `channel/topics_done.json`. Code: `shorts/daily/run_daily.py`; workflow `.github/workflows/daily_shorts.yml`.

## Script schema (module "generic")
Same top-level keys as the hand-made scripts (id, module="generic", title, description, tags, sources,
place) plus:
- `theme`: one of sky, ocean, desert, forest, night, lab, city, snow (background palette + particles)
- `place`: null, or {"name","spoken"} and then a `locator` scene with a `map` block (see geo.locator).
Scenes (each has `lines` = narration sentences, optional `hi` = highlighted caption words):
- `g_hook`: {"emoji": subject, "question": "WHY ORANGE?"} — subject bounces in, Gus with question marks.
- `opener` (brand, unchanged), `locator` (map, unchanged), `end` (unchanged; `next` = next topic teaser).
- `g_labels`: {"emoji", "labels": [2-3 short labels]} — subject in centre, labels pop in with leader lines.
- `g_stat`: {"emoji", "value": number, "prefix", "suffix", "label"} — number counts up on a card.
- `g_compare`: {"left": {"emoji","label"}, "right": {"emoji","label"}, "verdict"} — two sides slide in.
- `g_chain`: {"steps": [2-4 {"emoji","label"}]} — cause → effect steps appear one by one with arrows.
- `g_myth`: {"myth", "fact", "emoji"} — myth shown, stamped NOPE, fact slides in.
- `g_timeline`: {"events": [2-4 {"year","emoji","label"}]} — line draws, events drop in.
- `g_scale`: {"small": {"emoji","label"}, "big": {"emoji","label"}, "note"} — zoom from small to big.
- `g_gag`: {"emoji", "stamp"} — a light Gus gag (never states false science).
- `g_payoff`: {"emoji", "answer"} — the answer in one short line, Gus thumbs up.
Labels/answers: UPPERCASE, ≤ 22 characters (answer ≤ 40); emoji = one Twemoji character (CC BY 4.0,
credited in the description: "Emoji graphics: Twemoji, CC BY 4.0").

## Renderer limits (module "generic"; the render fails closed if a script breaks them)
- `theme` must be one of the 8 above; scene types must be g_*, opener, locator or end.
- Every g_ scene needs `lines`. Leave `cap_y` out (g_ scenes default to 0.15; the layout is built around it).
- Counts: g_labels 1-3 labels, g_chain 2-4 steps, g_timeline 2-4 events; g_compare exactly `left` + `right`.
- Text sizes shrink to fit, but keep: labels ≤ 22 chars (chain labels with 4 steps ≤ 16), hook question
  ≤ 28 (wraps to 2 lines), answer / myth / fact / verdict ≤ 40 (wraps to 2 lines), stamp ≤ 14, year ≤ 6.
  Write all of them UPPERCASE.
- g_stat `value` must be a number (int or float); `prefix`/`suffix` a few characters (" M", "%", "$").
- Each emoji is one Twemoji character or sequence; one that isn't in Twemoji stops the render
  (downloaded on demand into TWEMOJI_DIR, default ~/.cache/twemoji).
- A layout checker runs on every frame: text or emoji overlapping other text/emoji/Gus, leaving the frame,
  entering the Shorts UI zones (right 15% at 55-85% height, bottom 20%) or the caption band raises
  LayoutError naming the scene and time. Shorten the text rather than working around it.
- The description must end with the credit line "Emoji graphics: Twemoji, CC BY 4.0."


## Goal engine (code: shorts/daily/goal.py, tests: tests/test_goal.py)
Target: YouTube Partner Program ad revenue for Shorts — 1,000 subscribers + 10M public Shorts views in 90 days.
Every daily run, in code, not by a person:
1. `daily.learn fetch` pulls views (90-day per-day analytics) and subscribers, writes `analytics/goal.json`
   (daily history) and `analytics/goal.md`; the publish job saves them on shorts-output.
2. Milestone ladder M1 50 subs / 25k views → M2 200 / 250k → M3 500 / 3M → M4 1,000 / 10M; each report shows
   the next rung, views per day needed and views per day now (✅ on pace / ❌ behind).
3. Double down: a public Short 2+ days old with ≥100 views and ≥5x the channel median is a winner; the topic
   researcher must make half its proposals close cousins of winners, and at least 2 of the day's 3 Shorts come
   from a winner's category (`goal.steer`).
4. Stop losers: a category with 4+ mature public Shorts all under 50 views is dropped before fact checking.
5. 3 Shorts a day (run_daily.CAP), never mass output.

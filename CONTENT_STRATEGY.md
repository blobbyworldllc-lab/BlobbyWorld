> **5 Dec 2026, owner:** fully automatic. No approvals. Daily workflow, 3 Shorts a day, goal engine
> (shorts/daily/goal.py) and rival-editor debate (shorts/daily/debate.py). Copyright-safe and YouTube-allowed only.

# Gus Asks Why: content strategy (from the owner, Dec 2 2026)

Read this before planning, writing or publishing any Gus Asks Why Short. It sits beside `VIDEO_RULES.md`
(global video rules) and `channel/DAILY_PIPELINE.md` (how the pipeline runs). Where they differ, the newer
owner direction here wins. Update the "Tests and results" section as numbers come in.

## Goal

Most views through content quality. A few winners beat many average Shorts.

## Rules (Dec 2 2026)

1. **Quality over count.** 2 to 3 new Shorts a day at most, and only ideas that score at the top of the
   interest meter. The older 10-a-day goal is off.
2. **Interest meter.** Every idea is scored 1-10 on surprise, curiosity gap in the first 2 seconds, visual
   payoff and title click pull (total out of 40). Only 8+ on each and a high total get made (the Dec 2 batch
   used a floor of 34/40). Code: `shorts/daily/topics.py` (`interest_total`), floor in `channel/batch_settings.json`.
3. **Trend research first.** Before picking topics, check what fact, curiosity and "why" Shorts are pulling
   views on YouTube over the last day, week and month (views per hour since upload). Use it as a signal of
   what people want, never to copy a title. Code: `shorts/daily/trends.py`; the table is saved with each
   batch on shorts-output (`daily/<day>/trends.md`).
4. **Rare facts, two sources each.** Little-known, surprising and true. Every fact is backed by two
   different websites (encyclopedias, .gov, .edu, museums, official sites; Wikipedia itself is not a source).
   Code: `shorts/daily/factcheck.py` two-source mode.
5. **What works so far.** The lighthouse Short ("Why is every North Carolina lighthouse dressed
   differently?", 1.1k views by Dec 2) and port/starboard: a place or everyday thing with a visible oddity and
   a clever practical reason. Find more like these.
6. **Skip famous world landmarks.** The Statue of Liberty and Eiffel Tower Shorts did not work. No Eiffel
   Tower, Statue of Liberty, Golden Gate, Pentagon, Mount Rushmore, Empire State Building or similar icons
   everyone already knows. The Eiffel re-render is held.
7. **No background music.** No constant music bed in any Short (owner, Dec 1).
8. **Logic check on every script.** Each line must make sense on its own and follow from the one before.
9. **Natural voice.** The woman's voice (Kokoro af_heart) is the default; it scored highest by ear. A male
   voice (edge-tts en-US-AndrewNeural, best of 7 male candidates) is being tested on 2 Shorts per batch.
   The voice with better views, average view duration and swipe-away rate becomes the default.
10. **Every Short stands alone.** No "Part 1/2/3", "last time" or "next video" in titles, scripts or on screen.
    The feed serves Shorts in random order.
11. **Humor.** Gus has a running gag: he confidently blurts one obviously silly wrong guess, then "Nope," then
    the real answer. Plus one light joke (the gag scene). Kid-safe, and a joke never bends a fact.
12. **Binge flow.** First 1-2 seconds are a hard question hook. Every scene leaves a small open question.
    Each new Short's description links "Watch next" to another Short, and new Shorts go in the public playlist
    "Gus Asks Why: rare facts". (YouTube's Related video link can only be set in Studio, not by the API.)
13. **Stagger publishing.** Use YouTube's scheduled publish, 2 a day (12 PM and 7 PM ET). Never publish a
    batch in the same minute: on Nov 30, 9 went public at once and only the first got the feed test.
14. **No automated schedules** (no cron workflows, routines or recurring jobs) without the owner's word
    (owner, Dec 1: "stop all automated jobs"). One-off GitHub runs are fine.
15. **Keep Claude credit use low.** The heavy work (research, writing, review) runs on GitHub with Gemini and
    free tools; Claude only steers.
16. **No work for the owner.** Publish without waiting on him; he reviews live Shorts and asks for changes.
17. **Pictures land with their words (owner, Dec 3).** On-screen text and its picture appear when the narration
    says that word, never before; every text must be said in its own scene. Checked automatically before
    upload (VIDEO_RULES.md rule 23).

## Numbers (YouTube API, Dec 2 2026 ~21:10Z; percent watched lags 1-3 days)

| Short | Public since | Views | Avg % watched |
|---|---|---|---|
| North Carolina lighthouses dressed differently | Nov 30 | 1,343 | 41.7% |
| Wombats poop in cubes | Dec 2 03:45Z | 1,127 | not yet |
| Port and starboard | Dec 2 02:45Z | 806 | not yet |
| Golden Gate orange, not gold | Dec 2 17:00Z | 11 | not yet |
| Eiffel Tower repainting (old version) | Nov 30 | 3 | not yet |

Pattern: a strange thing people can picture (cube poop, striped lighthouses) or an everyday word or custom,
answered by a clever practical reason, wins. Famous-landmark trivia does not.

## Trending in our lane (English fact and why Shorts, Dec 2 2026, by views per hour)

Everyday engineering whys (airplane doors that will not open in flight, why sea water does not come in
through a ship's hole, hydroelectric dams, bicycle gears), body whys (leg shaking, the brain rewiring itself),
odd history (how Romans "cleaned" clothes, soldiers in animal disguises, how everyday things were invented),
and weird animals (a bug that vanishes in a blink). Full tables: shorts-output `daily/<day>/trends.md`.

## Animal-story format (owner said yes Dec 5 2026; 2 private tests first)

Why: the recent Shorts got few views. A prairie-dog chase story got 65k views on a 655-subscriber channel by
telling one small drama in one picture that keeps changing. Owner asked about cat and dog facts; we picked
animal stories instead (predator vs prey, weird animal tricks, animal engineering). Cats and dogs only when
the fact is a real surprise.

- Topic: one animal does something surprising to survive or win. Title is a chase question that names both
  animals' roles ("Why do toads throw up this beetle?").
- One growing scene (`g_stage` in shorts/topics/stage.py): the same stage all the way through; each beat adds
  or changes something (an animal enters, strikes, jumps, gets swallowed, a note pops) on the word that says it.
- Beats: "But ... / So ..." turns about every 8 seconds; Gus's wrong first guess, then "Nope".
- Name tags are said out loud when they appear; every number on screen is said with its digits.
- Last line answers the title in its own words so the end loops back into the hook. Planned 70 to 110 s;
  the two tests came out at 60 s and 57 s (the voice reads faster than the estimate). QC allows up to 110 s.
- Standing rules stay: no background music, woman's voice (Kokoro af_heart), channel opener after the hook,
  picture check and word-timing check block upload, no Part 1/2/3. Since 5 Dec 2026 (owner): no approvals; Shorts
  that pass every gate go public on their own via the daily workflow.
- Fact check without Gemini (its free allowance ran out): facts are researched before the script and kept in
  `channel/scripts/<id>.facts.json` with exact quotes; `shorts/daily/verify_facts.py` fetches every page on
  the runner and needs two different websites per fact, plus every spoken number in a checked fact. The
  render stops if any fact fails. Extra accepted sources are in `channel/source_allowlist.json`.
- Picture check: two `g_stage` scenes may look alike (same stage on purpose); each must add a beat.

## Tests and results

| Test | Variants | Measure | Status |
|---|---|---|---|
| Voice | woman af_heart vs man AndrewNeural (2 per batch) | views, avg view %, swipe-away | running from the Dec 2 batch (first publish Dec 6) |
| Ending | end card "Follow. Next up" vs loop (ends on the payoff, cuts back into the hook) | avg view %, rewatches, swipe-away | running from the Dec 2 batch |
| Running gag | Shorts with Gus's wrong first guess vs older Shorts without | avg view duration | running from the Dec 2 batch |
| Animal-story format | s012 toad vs bombardier beetle, s013 rattlesnake vs kangaroo rat, vs the place/why style (lighthouse 1,343 and wombat 1,127 views best so far) | views in 48 h, avg % viewed, swipe-away | uploaded private Dec 5: s012 QyPVo5PbCjU, s013 8qkCqbiPXk4; public Dec 6 about 8:30 AM ET on the owner's yes; read 48-hour numbers Dec 8 |

Why the ending test: an end card can invite a swipe before the Short ends, and a tease for another question
can miss when the feed serves something else next. A clean loop can lift percent viewed and rewatches. The
winner becomes the default. Swipe-away rate is only in YouTube Studio; the API gives views, average view
duration and average percent viewed.

## History

- Nov 30: 9 Shorts made public at once; lighthouse took off (998, then 1.1k by Dec 2), the rest stalled.
- Dec 1: background music removed from all Shorts; 10 re-renders scheduled 2 a day through Dec 5 ET.
- Dec 2: owner direction above. Batch workflow `.github/workflows/owner_batch.yml` (one-off, push of
  `channel/owner_batch_request.json`, no schedule).
- Dec 5: owner said views were low and asked about cat and dog facts. Switched to animal stories (above);
  79 old render files deleted from GitHub storage; two private test Shorts built.

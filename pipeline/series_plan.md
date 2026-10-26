# Bedtime-routine series plan (rewritten 2026-10-26)

Grounded ONLY in what wins on YouTube for our target searches
(`pipeline/benchmarks/`, fetched 2026-10-26, top 25 per query). Our own view
counts are NOT benchmarks: the 465 views on "Don't Kill Bugs, Herpet!" came
from the owner sharing it with friends and relatives, and the other episodes
got 13–59 organic views — too small and too contaminated to plan from
(`episode_registry.json` views_note, `channel_learnings.json`).

Status: episode 7 "Brush Your Teeth, Flamewelp!" has a gated screenplay
(story editor pass, laughs 10, prompt QA pass) but is NOT built yet — the
Muse render on the laptop is the next production step.

## What the winners do (pipeline/benchmarks/)

- **Length, routine songs:** top results cluster at 110–200 s — medians:
  brush teeth 144 s, getting dressed 171 s, wash hands 172 s, clean up
  181 s, potty 193 s. Winners: Super Simple Songs "Brush Your Teeth" 135 s
  / 161M views; "This Is The Way We Get Dressed" 115 s / 2.07B; ELF "Clean
  Up Song" 139 s / 160M; Hooray "Wash your hands" 160 s / 554M.
- **Length, bedtime:** long-form dominates — median top result 2 302 s
  (~38 min), Q3 7 435 s (Super Simple 38-min mix 103M views, Ms Rachel
  31-min bedtime routine 120M). Matches the CoComelon analysis that 30+ min
  uploads carried 56 % of its 2020 views.
- **Titles:** 0 of 150 top results use a "<Instruction>, <Character>!"
  shape. Every winner leads with the plain parent search phrase:
  "Brush Your Teeth | Kids Songs | Super Simple Songs",
  "Clean Up Song | Kids Song for Tidying Up | Super Simple Songs",
  "Potty Training Song | CoComelon Can Help! | CoComelon".
  Pattern: `<Search phrase> | <plain descriptor> | <Brand>`.
- **Compilations reuse the same songs:** Super Simple ranks twice per query
  (the 2-min song and a 15–60 min mix of the same songs).

## Decisions (from the winners, not from our channel)

1. **Default episode length: 130–200 s, target ~150 s** (benchmark medians
   144–193 s; the single biggest routine-song hits are 115–160 s).
2. **Title = search phrase first, brand last:**
   `<Parent search phrase> | <plain descriptor> | Blobby World`.
   A character name may appear in the descriptor, never before the search
   phrase. (Ep7's upload title should follow this too: e.g. "Brush Your
   Teeth | Flamewelp's Toothbrush Song | Blobby World".)
3. **One upload a day** — same-day bursts of 4–6 uploads got 0–4 views each
   (`channel_learnings.json`, 17 Shorts).
4. **Each Short is a complete 15–30 s song hook**, not a mid-episode cut.
5. **Compilation is part of the plan, not an afterthought:** after 5
   bedtime-series episodes exist, cut a 30+ min compilation (the format that
   wins the "bedtime song for toddlers" search, median 38 min) from the same
   songs, like the winners do.
6. **Vary stories inside the series** (YouTube July 2025 inauthentic-content
   rule): different lead, problem and setting each episode; only the routine
   frame repeats.

## The series (after ep7 is built and uploaded)

Topics are the benchmark queries themselves (proven search demand,
5.1M–37M median views for top results). Leads rotate; adjacent episodes
share no theme (idea gate). Each idea still goes through
`run_pipeline.py --idea auto` — this is the intended order, not a bypass.

| # | Search phrase (title opener) | Story (varies) | Lead |
|---|------------------------------|----------------|------|
| ep8 | Time for Bed / bedtime song | Viv pops out of bed for one more thing; count-down lullaby | Viv |
| ep9 | Wash Your Hands | muddy garden hands vs the birthday cookies; 20-second scrub | Viv |
| ep10 | Put On Your Pajamas / get dressed | Astrid's pajamas end up on everyone but her | Astrid |
| ep11 | Clean Up Song | Herpet's toys hide at tidy-up time (no robot vacuum) | Herpet |
| ep12 | Go to Sleep / lullaby | Flamewelp's glow won't dim; the Blobbies hum it down | Flamewelp |

Then: re-run `python pipeline/benchmark.py --report`, and once ep8–ep12 are
up, cut the 30+ min bedtime compilation (decision 5).

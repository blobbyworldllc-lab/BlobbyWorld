# Bedtime-routine series plan (written 2026-10-25)

Every claim here quotes its number. Sources: `pipeline/analytics/` (28d/7d
snapshots of 2026-10-26), `pipeline/episode_registry.json` (views of
2026-10-24), `pipeline/benchmarks/` (fetched 2026-10-26),
`pipeline/channel_learnings.json`.

## What the data says

- Our only reach: "Don't Kill Bugs, Herpet!" 465 views (135 s, 50.8 % avg
  viewed). The 4 robot-vacuum/vehicle premises got 13–59 views each. The
  title shape "<Instruction>, <Character>!" is the one that worked for us.
- Benchmarks: top routine-song results are 110–200 s (medians: brush teeth
  144 s, wash hands 172 s, getting dressed 171 s, clean up 181 s, potty
  193 s) and their titles lead with the plain parent search phrase ("Brush
  Your Teeth | Kids Songs | <Brand>"). Zero top titles use a named-character
  shape — so the search phrase must open the title; the character comes after.
- Bedtime search is different: median top-result length 2 302 s (~38 min),
  Q3 7 435 s — long compilations and lullaby mixes dominate (matches the
  CoComelon claim that 30+ min uploads carried 56 % of its 2020 views).

## Decisions

1. **Default episode length: 130–200 s** (target ~150 s). Our best video is
   135 s at 50.8 % avg viewed; benchmark medians are 144–193 s.
2. **Title shape: "<Parent search phrase>, <Character>! <plain lesson> |
   Blobby World"** — the search phrase opens the title (benchmarks) and the
   character call-out stays (our 465-view title). Example: ep7 "Brush Your
   Teeth, Flamewelp!".
3. **One upload a day**, episodes and Shorts never bursted
   (`channel_learnings.json`: 17 Shorts posted 3–6 at a time got 0–4 views).
4. **Each Short is a complete 15–30 s song hook**, not a mid-episode cut.
5. **Compilation later:** once 5+ bedtime-series episodes exist, cut a 30+
   min compilation for the "bedtime song for toddlers" search, where long
   uploads dominate (median 38 min).
6. **Vary stories inside the series** (YouTube's July 2025 inauthentic-content
   rule targets mass-produced repetition): different lead, different problem,
   different setting each episode; only the routine frame repeats.

## The series (after ep7 "Brush Your Teeth, Flamewelp!")

Leads rotate and adjacent episodes share no theme (idea gate: no theme from
the last 3 episodes). All leads are bible characters; every topic is a
parent-searched routine (a benchmark query or a `channel_learnings.json`
idea). Each goes through `run_pipeline.py --idea auto` / the idea gate as
usual — this list is the intended order, not a bypass.

| # | Working title | Search phrase | Lead |
|---|---------------|---------------|------|
| ep8 | Time for Bed, Viv! | bedtime song for toddlers | Viv |
| ep9 | Wash Your Hands, Viv! | wash your hands song for kids | Viv (muddy garden hands) |
| ep10 | Put On Your Pajamas, Astrid! | getting dressed song for kids | Astrid |
| ep11 | Clean Up Your Toys, Herpet! | clean up song for kids | Herpet (no robot vacuum) |
| ep12 | Go to Sleep, Flamewelp! | bedtime song for toddlers (lullaby) | Flamewelp |

Then re-run `python pipeline/benchmark.py --report` and revisit: if the
bedtime episodes hold viewers (avg % viewed at or above the 50.8 % of our
best video), cut the compilation (decision 5).

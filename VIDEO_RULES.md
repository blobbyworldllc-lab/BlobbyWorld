# Video rules (global, from the owner, 29 Nov 2026)

Every video this pipeline makes follows these rules. The writer writes to them; the fact reviewer and the
director score the script against them, the render QC agent checks the finished file (rule 14), and a video
that breaks one does not pass.

1. **No work for the owner.** No creative or review work is handed to him; at most an occasional approve.
2. **Faceless.** A natural AI voice explains; no presenter, no face.
3. **Free tools first, high quality.** Free and open tools and public-domain or CC BY footage; nothing paid
   without the owner's yes. Quality is not traded away for free.
4. **Clean, modern 2026 motion.** Realistic Earth, sky and space; motion in every shot. No static images held
   on screen and no plain graphs: charts grow in, planets spin, cameras move, real footage plays.
5. **Multi-agent debate and review.** Agents debate the plan; a fact reviewer and a director (a top 2026 space
   documentary director and videographer) must both pass the screenplay and the finished video.
6. **Research first.** Before writing, study what the top-viewed videos in the category do (see
   channel/playbook.md) and build the screenplay from what works.
7. **The screenplay is the key.** Right animation for each line, right timing, a calm background music bed with
   cues that fit the beats.
8. **Informal and fun.** Casual, like a smart friend talking to "you"; light humor that earns a smirk or a laugh
   here and there. Never sloppy with facts, never forced.
9. **A unique channel hook.** Something only this channel has, that people want to show family, kids and
   adults alike (the signature device in channel/playbook.md). Not one more in the wave.
10. **Plays like a movie.** An emotional arc with goosebumps moments, awesome reveals, brain-engaging moments
    and share-worthy moments, all earned by the story, never announced or forced.
11. **True and checkable.** Every fact has a source; every number from live data is checked by code before
    upload; illustrations and imagined scenes are labelled; footage carries its credit on screen.
12. **Accuracy is life or death.** One "this info is wrong" comment kills a video. Every factual claim, including
    any fact inside a joke, a break-room line or a blooper, is verified against a primary source (NASA, ESA,
    ESO, JPL, the NASA Exoplanet Archive or a peer-reviewed paper) listed in the script's sources. The fact
    reviewer fails the script on any claim it cannot tie to such a source. Jokes and bloopers may be made up,
    but they never state false science as fact; anything invented is clearly played as a gag.
13. **Bloopers at the end.** Each long video ends with a short run of made-up outtakes (about 20 to 40 seconds),
    labelled as outtakes: genuinely funny, the right amount, never forced, never overboard, and true to rule 12.
14. **Render QC on the finished file.** After every render, a render QC agent checks the finished mp4, not the
    script. Code (`explainer/qc.py`) measures: black, frozen or blank frames; clipping, true peak (-1 dBFS or
    lower) and loudness (-20 to -12 LUFS); the voice at least 10 dB above the music; silent gaps the screenplay
    didn't ask for; speech under every caption and captions long enough to read; where each beat-map moment
    lands; first break before 2:00; outtakes 20 to 40 seconds. The agent then looks at a frame every 3 seconds,
    both sides of every cut, and every break-room and outtake scene each second: no glitched, cut-off or
    unreadable text, nothing off-screen, cuts land, break and blooper timing works, captions match the voice.
    It scores pictures, text, sound, sync, cuts, breaks and bloopers, and captions; any score under 8 fails the
    video, the fixes are made, and it is rendered again until it passes. Nothing goes to the owner before then.
15. **One story, not a pile of facts.** The whole video makes sense as one story with a clean, cohesive flow.
    One central question is set up in the opening; every section answers a piece of it, so the viewer always
    knows why we are at this stop; a spoken bridge leads into each new world and follows from what we just
    learned (a chapter card alone is not a bridge); the ending answers the opening question in words and
    closes every open loop; nothing could be skipped without losing the thread, and breaks and outtakes echo
    the story. The director scores this as "story flow"; under 8 fails the screenplay.

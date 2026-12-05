# Video rules (global, from the owner, 29 Nov 2026)

For Gus Asks Why Shorts, also read `CONTENT_STRATEGY.md` (owner direction, Dec 2 2026); it wins where the two differ.

Every video this pipeline makes follows these rules. The writer writes to them; the fact reviewer and the
director score the script against them, the render QC agent checks the finished file (rule 14), and a video
that breaks one does not pass.

1. **No work for the owner.** No creative or review work is handed to him, and no approvals (owner, 5 Dec 2026:
   "I'm not going to be interrupting every day"). Shorts that pass every gate go public automatically; the
   gates are the quality bar: copyright-safe, YouTube-allowed, rival-editor debate (shorts/daily/debate.py),
   fact check, picture check, Gemini video review.
2. **Faceless.** A natural AI voice explains; no presenter, no face.
3. **Free tools first, high quality.** Free and open tools and public-domain or CC BY footage; nothing paid
   without the owner's yes (money only). Quality is not traded away for free.
4. **Clean, modern 2026 motion.** Realistic Earth, sky and space; motion in every shot. No static images held
   on screen and no plain graphs: charts grow in, planets spin, cameras move, real footage plays.
5. **Multi-agent debate and review.** Agents debate the plan; a fact reviewer and a director (a top 2026 space
   documentary director and videographer) must both pass the screenplay and the finished video.
6. **Research first.** Before writing, study what the top-viewed videos in the category do (see
   channel/playbook.md) and build the screenplay from what works.
7. **The screenplay is the key.** Right animation for each line, right timing, sound cues that fit the beats.
   Shorts have no background music at all (owner's rule, Dec 2 2026): narration and sound effects only.
   Long videos keep a calm music bed.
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
16. **Interest meter, every 30 seconds.** An interest-meter agent splits the finished video into 30-second
    windows and predicts, for each one, how interested a viewer is: is it interesting, does it get to the point,
    is something new happening, would a viewer click away here. It scores every window 1-10 with a reason. Any
    window under 8 fails the video: that stretch is rewritten (a sharper line, a cut, a new picture or a
    reorder, every fact still true), rendered again, and render QC and story flow are run again. Nothing goes to
    the owner, and nothing is uploaded, until every window is 8 or higher. The owner's report shows the
    per-window table.
17. **Story flow near-perfect, checked by a first-time viewer.** Story flow must score 9 or higher (not 8).
    A first-time-viewer agent who knows nothing about the channel watches the finished video cold and lists
    every point where it got lost: how the score works, why each world gets its score part by part, why we move
    to the next world, any term used before it is explained, who is talking, and where the place is (rule 21). Every confusion is fixed in the
    script before the next render; the video passes only when the cold viewer lists none.
18. **Channel opener and subscribe beat in every video.** Right after the cold-open hook (never before it, so
    it can't cost the first 10 seconds), a 4 to 6 second channel opener from the shared template: the channel
    name, the premise in one line, and the same sting music and look every episode. At the very end, after the
    outtakes, one short subscribe beat in the channel's own voice, tied to the next world. Both come from
    `channel/brand.json` so every video matches; change the brand there, once.

19. **No clutter, no overlap.** Drop "illustration"-type labels wherever they aren't needed. Some notes are
    needed: a required footage credit, an "imagined view", or "our score, not NASA's". Those go small, in one
    fixed top corner, and never touch captions, cards or other text. Render QC fails the video for any text
    overlapping other text.
20. **3D first.** Planets, orbits, comparisons and score scenes are drawn as lit 3D objects with depth and a
    moving camera, not flat 2D diagrams. The director picks which shots get upgraded in each episode. Only use
    free tools, rendered on GitHub Actions.
21. **Say where it is, show where it is (owner, 30 Nov 2026).** Every video about a place, Shorts and full
    episodes alike, on Earth or in space: (a) the title names the place wherever it fits ("Why is every North
    Carolina lighthouse dressed differently?"), (b) the narration names it plainly within the first 5 seconds
    of the story (state or country for Earth, e.g. "the Outer Banks of North Carolina, on the Atlantic"; for
    space, the star or system and how far from us), and (c) a locator map shows it on screen early: start wide
    enough to recognise (the country or state, or the sky around the Sun), drop a pin with the place's name,
    then zoom in. In a long video each new place gets its own spoken name and locator when we arrive. The
    first-time-viewer agent answers "where is this?" from the video alone, never the title or description;
    if it can't, or isn't sure, the video fails and is fixed before it goes to the owner.

22. **Every picture shows what is said (owner, 2 Dec 2026).** The roller coaster Short talked about loops and
    riders upside down while the screen showed a face. Never again: (a) every story scene's script carries a
    `shows` line, what the picture must show, in words that match the scene's own lines; (b) no scene's only
    art may be a face emoji or an abstract symbol (arrows, marks), and no two story scenes reuse the same main
    picture; when no emoji shows the subject, draw it (as `g_loop` draws the coaster). (c) After every render,
    the picture check (`shorts/daily/picture_check.py`) takes frames from each scene and scores them with a
    free image-text model (OpenCLIP, on the GitHub runner, no API) against what is said and against "wrong
    picture" texts (a face, a symbol, an empty sky, Gus alone). A scene that doesn't clearly win fails the
    Short; review.py runs it before Gemini and fails closed, so a failed or unrun check blocks upload.
    Exception (owner's animal-story format, Dec 5 2026): `g_stage` scenes keep one growing stage on purpose, so
    they may share their animals; each must add a new beat (render refuses one that doesn't).

23. **Pictures land with their words, never ahead of them (owner, 3 Dec 2026).** In the wrinkly fingers
    Short, "30 MIN", the tire and "YOUR NERVES DO IT" appeared before the narration said them. Now: (a) every
    on-screen text (hook question, labels, stat number, compare sides and verdict, chain steps, myth and fact,
    timeline years, scale labels, gag stamp, payoff answer) must use a word, or the number, that its own
    scene says out loud; lint (`shorts/sync.py`) rejects a script that breaks this, so the writer rewrites it.
    (b) The painters time each text from the voice track: it appears when its word is spoken (at most 0.15 s
    ahead, for the pop-in), and a scene's main picture comes with its text. (c) Every render writes
    `sync.json` (each text: when shown, when said); review.py and one_short.py refuse to upload a Short whose
    record is missing or shows any text early or never said.

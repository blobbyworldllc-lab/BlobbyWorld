# EP003 REBUILD — "MESS ATTACK! THE GREAT ROOM RESCUE"
### Story concept, screenplay, shot plan, generation prompts, QA checklist

Produced 2026-08-23. **Planning deliverable only — no Kling call, no credits spent,
no file on the device modified.** Ends at the Phase 5 checkpoint, per your
instruction: first shot proposed and ready, not generated.

---

## Two things found while assembling this that you should know before generating

1. **Budget is not actually tight.** `pipeline/token_ledger.json`'s only entry is
   dated `"month": "2026-07"`, `spent: 1440`. `token_qa_gate.py`'s own
   `load_ledger()` resets to `spent: 0` the moment the calendar month no longer
   matches the ledger's stored month — and the real device clock reads `2026-08`
   today. So the July spend does not carry over: this month's Kling/Gemini budget
   is the full `3000` tokens (`config.json → kling.monthly_token_limit`) =
   **25 generations at 120 tokens each**, not the ~13 you'd get if July's spend
   carried forward. I'm flagging this because it changes how many shots we can
   reasonably afford below — verified from the code's own reset logic and the
   ledger file's actual content, not assumed.

2. **The existing song audio says "Zumba," not "Zoom-Bot."** I read
   `pipeline/episodes/ep003_song_transcript.json` (the actual line-by-line
   transcript of the already-produced `zoom_around_the_room.mp3`) to get real
   timestamps for this shot plan, and every chorus line transcribes as *"Go, go,
   Zumba, zoom round the room..."* — the sung vocal is a mispronunciation/mishear
   of "Zoom-Bot." This is a pre-existing defect in the audio asset itself, not
   something this round touches or fixes. I'm building the shot plan against the
   song's real timestamps as-is (I am not re-generating audio — that's outside
   this round's scope and you didn't ask for it), and noting this so it doesn't
   surprise you later: on-screen action and captions will say "Zoom-Bot," the sung
   audio will still say "Zumba" until someone decides to re-record the song.

Also: while tracing the old generation path for a separate task this round, I found
that `pipeline/timeline_parser.py`'s character-lookup function does not know about
the Vroom canon migration's alias (`"Herpet"` → `"vroom"` bible key) and would
silently drop Vroom's visual descriptor entirely if the existing screenplay/pipeline
scripts were run again unmodified. I have **not** touched that file — per your
explicit "do not modify unless separate explicit approval" list — but I did not
rely on it for anything below either: every prompt in this plan is hand-written
directly from `character_bible.json`'s full canonical text, so this plan is
unaffected by that bug either way. Worth fixing before anyone runs
`timeline_parser.py` again, but that's a separate, small, already-scoped fix, not
part of this deliverable.

---

## PHASE 1 — Retention design

**The hook (0:05–0:09, the first 4 seconds of song after the 5s channel intro):**
Vroom reaches for his favorite toy dinosaur on a high shelf, wobbles it loose, and
the ENTIRE shelf avalanches — toys cascade everywhere in one continuous take,
ending on his and Mom's synchronized "uh-oh" faces. This is visual, wordless-until-
the-lyric-lands, and answers "why keep watching" in the first 4 seconds: something
just went wrong, fast, and it's funny, not scary.

**The stakes (introduced 0:09–0:13, the instrumental gap before Zoom-Bot's line):**
Vroom spots a phone on the shelf blinking with an incoming video call —
**Grandma calls in 3 minutes.** This replaces "let's clean up because chores" with
a visible ticking clock a 4-year-old viewer can track without any dialogue dump: a
countdown badge appears in-frame (a glowing sparkle-clock prop) and reappears at
each escalation point. It's diegetic, not narrated.

**Escalating structure:** each verse becomes a "mission stage" with a visible
progress element — a jar that fills with golden sparkles as messes get cleared,
readable at a glance, payer at the freeze-dance "surprise inspection" beat, and
fully lit at the ending high-five. This gives every one of the song's existing
verses a reason to exist rather than being back-to-back cleaning montage shots.

**Pattern interrupts used throughout:** the bear-in-a-lampshade disguise gag, the
mirror-floor vanity gag, the dust-bunny chase, the trick-shot block basketball, the
crayon-parade march, and the freeze-dance bridge are all kept from the existing
master script — they were already good ideas — but each is now cut shorter, given
a clear button (a specific visual payoff, not just motion), and separated by quick
reaction inserts instead of held in one long take.

**No long static dialogue, no repeated identical compositions:** every reused
chorus (verse 2's chorus repeat, verse 3's chorus repeat) gets a NEW 1–2 second
cutaway insert cut into it — a Blobby reaction, a sparkle-jar level-up, a clock
countdown tick — so the same generated clip never appears on screen edited
identically twice in a row.

---

## PHASE 2 — Screenplay (scene/shot table)

Song starts at 0:05 (after the unchanged 5s channel intro). All timestamps below
are `intro-offset + song-transcript-time`, taken directly from
`ep003_song_transcript.json`, not invented.

| # | Time | Purpose | Characters | Action | Dialogue (sung) | Visual gag / event | Camera | Environment | Transition | Duration | Retention purpose |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 0:00–0:05 | Brand | Mom, Vroom, Blobbies | Channel intro (unchanged asset) | — | — | as-is | as-is | hard cut | 5s | brand recognition |
| 2 | 0:05–0:09 | HOOK | Vroom, Mom | Vroom reaches for a toy dinosaur on a high shelf; the whole shelf avalanches; both freeze mid-reaction | "Look at the floor, it's a toy tornado" | full-room toy avalanche, comic dust cloud | wide static → snap zoom to both faces on the last beat | messy-becoming-messier playroom | hard cut on the zoom | 4s | immediate visual chaos, wordless comedy |
| 3 | 0:09–0:13 | STAKES | Vroom, Mom | Vroom spots the blinking phone; sparkle-clock countdown badge appears: "3:00" | (instrumental) | countdown badge introduced | push-in on the phone, whip-pan to Vroom's panicked face | same room | whip-pan | 4s | plants the ticking clock, no exposition needed |
| 4 | 0:13–0:17 | CALL TO ACTION | Vroom, Zoom-Bot | Vroom drumrolls on Zoom-Bot's dome; its LED eyes blink awake one at a time | "Don't worry Mom, Zoom-Bot is ready to go" | eyes-blink-awake beat, puppy-stretch | close on dome → pull back | charging corner | match cut on Zoom-Bot's motion | 4s | cute payoff, introduces the helper |
| 5 | 0:17–0:21 | LAUNCH | Vroom, Zoom-Bot, Mom | Big button slam; countdown 3-2-1; blue light flare; sparkle-jar (empty) appears on the shelf | "Three, two, one, power up" | sparkle-jar introduced at 0% | low angle on the button, flare whites the frame | same corner | flash cut | 4s | escalation device introduced, high energy |
| 6 | 0:21–0:25 | GAG A | Blobbies | Camera glides past blocks/book; teddy bear "hiding" in a lampshade; 3 Blobbies stacked pretending to be a lamp, wobbling | "There are blocks on the rug / and a book on the floor" | bad-hiding-spot sight gag | low toy-level dolly, pause on the disguise | playroom floor | smash cut | 4s | deadpan visual comedy, no character dialogue needed |
| 7 | 0:25–0:29 | GAG A payoff | Blobbies | Stacked Blobbies wobble and topple into a giggling pile | "And a big stuffed bear / hiding right by the door" | pratfall payoff | same, snap to the topple | playroom floor | hard cut | 4s | payoff for gag A, keeps the wordless comedy going |
| 8 | 0:29–0:33 | GAG B | Zoom-Bot | Zoom-Bot rolls into a sunbeam, polishes a spot so shiny it mirrors, winks at its own reflection | "But we have a helper / who is shiny and bright" | vain-hero wink | slow heroic orbit ending on the wink | sunbeam spot on floor | hard cut | 4s | character personality beat (vanity = funny), sparkle-jar ticks to 15% |
| 9 | 0:33–0:37 | GAG B cont. | Zoom-Bot | Green wheels spin, blue laser sweeps ahead, sparkles kick up | "With a spinning green wheel / and a blue laser light" | — | tracking alongside the robot | same | hard cut | 4s | visual novelty (color, light) |
| 10 | 0:37–0:41 | CHASE | Zoom-Bot | Zoom-Bot chases a bouncing dust-bunny like a rabbit, skids around a corner, dust-bunny dives under the couch | "He rolls to the left / and he spins to the right / he chases the dust with a robotic might" | chase energy, comedic skid | fast tracking chase, whip-pan on the skid | open floor | whip-pan | 7s | fastest-paced beat of the first act, pure motion comedy |
| 11 | 0:41–0:46 | RACE | Vroom, Zoom-Bot, Mom | Vroom slams the button again; a Blobby drops a tiny checkered flag; Zoom-Bot rockets off; Vroom's hair blows back; Mom cheers | "Just press the big button / to start up the race / and watch how he puts a big smile on my face" | launch + reaction | low angle button slam → whip-pan following launch | open floor | whip-pan | 5s | escalation, character reaction reads clearly (this is a Vroom identity-critical shot — see Phase 4) |
| 12 | 0:46–0:54 | CHORUS A | Zoom-Bot, Vroom, Mom | Conga-line sweep: Zoom-Bot leads, Vroom and Mom dance-sweep behind, toys pop into bins on the beat; sparkle-jar hits 35% | "Go, go, Zumba, zoom 'round the room / wearing and sweeping just like a big broom" | toys self-tidy on-beat | joyful wide shot, bounce to the beat | transforming playroom | hard cut | 8s | first full-cast group shot, establishes the "team" feeling |
| 13 | 0:54–0:62 | CHORUS A cont. | Vroom, Mom, Zoom-Bot | Mom tosses a plush across the room; Vroom headers it into the bin soccer-style; Zoom-Bot spins in confetti; all three strike a pose | "Pick up the pieces, it's easy to see / cleaning our home makes us glad the floor shine" | alley-oop trick shot | arc following the toy's flight, snap to the pose | same | snap-pose freeze | 8s | sports-highlight energy, big visible payoff |
| 14 | 0:62–0:66 | CHORUS A payoff | Blobbies, Zoom-Bot | Floor now mirror-shiny; Blobbies "ice skate" across it; Zoom-Bot figure-eights; sparkle-jar hits 50% | "Everything's tidy and everything's fine" | ice-rink sight gag | low reflective-floor shot | same | hard cut | 4s | visual novelty payoff for all the sweeping |
| 15 | 0:66–0:73 | GAG C | Vroom, Blobbies | Behind-the-back trick shot with a block, bounce off Zoom-Bot's dome into the toy box; Blobbies hold up "10" score cards; confetti pop | "Now where do the blocks go, let's figure it out / in the big plastic box with a cheer and a shout" | game-show trick shot | sports-broadcast arc | toy corner | hard cut | 7s | comedy + skill beat, keeps Vroom active and expressive (identity-critical) |
| 16 | 0:73–0:79 | GAG D | Mom, Vroom | Mom "conducts" crayons marching themselves onto the shelf like tiny soldiers; Vroom salutes; the last crayon trips and hops back into line | "And where do the crayons and coloring sheets / on the shelf in the corner so tidy and neat" | marching-crayons gag | tilt following the march | corner shelf | hard cut | 6s | whimsical precision, different comedic rhythm than the chase/race beats |
| 17 | 0:79–0:86 | GAG E | Zoom-Bot, Vroom, Mom | Zoom-Bot traces a zigzag then a heart around Vroom and Mom's feet; Vroom hugs it, its LED eyes turn heart-shaped; sparkle-jar hits 70% | "He moves in a zigzag, he moves in a line / he's my best robot buddy and doing just fine" | heart-reveal | overhead for the heart, close for the hug | open floor | hard cut | 7s | emotional beat — the one quiet, warm moment before the finale sprint |
| 18 | 0:86–0:94 | CHORUS B (reuse of #12 base, NEW insert) | Zoom-Bot, Vroom, Mom + cutaway | Reuse the conga-line clip, but cut in a 1.5s NEW insert of the sparkle-jar visibly rising to 80% mid-chorus | "Go, go, Zumba, zoom 'round the room / wearing and sweeping just like a big broom" | jar-level insert | (reuse) + insert: close on the jar | (reuse) + insert: shelf | hard cut into and out of insert | 8s | avoids showing the identical shot twice with nothing new — the insert is the pattern interrupt |
| 19 | 0:94–0:106 | CHORUS B cont. (reuse of #13/#14, NEW insert) | Vroom, Mom, Zoom-Bot, Blobbies + cutaway | Reuse alley-oop + ice-rink clips; cut in a 1.5s NEW insert of the countdown badge ticking "1:00" | "Pick up the pieces... everything's tidy and everything's fine" | countdown insert | (reuse) + insert: close on the clock badge | (reuse) + insert: shelf | hard cut | 12s | reintroduces the stakes clock right before the bridge, raises tension |
| 20 | 0:106–0:113 | BRIDGE part 1 | Zoom-Bot, Vroom, Mom, Blobbies | "Surprise inspection" freeze: Zoom-Bot beeps like a referee, everyone freezes mid-move — Vroom on one leg, Mom mid-twirl with ponytail still swinging, one Blobby stuck mid-air | "Beep boop, detecting dust, time to dance / when Zumba says beep you must freeze in your tracks / stand still like a statue, relax your back" | freeze-game, play-along beat | locked wide shot | center of the half-tidy room | hold | 7s | the episode's built-in participation moment — kids at home play along |
| 21 | 0:113–0:120 | BRIDGE part 2 | Vroom, Mom, Zoom-Bot | Vroom spins like a vacuum till dizzy, Mom hops like a mop, Zoom-Bot bounces along; all three land a ta-da pose; sparkle-jar fills to 100% and bursts into a golden shower | "Now spin like a vacuum and hop like a mop / we dance to the left and then we stop, we did it" | jar bursts — full escalation payoff | locked wide, high energy | same | hard cut on the sparkle-burst | 7s | the payoff of the entire episode-long progress device lands exactly here |
| 22 | 0:120–0:140 | CHORUS C (reuse, NEW inserts, condensed) | full cast + cutaways | Reuse conga-line + alley-oop + ice-rink clips one more time, but this repeat is intercut with 2 short NEW inserts: the countdown badge hitting "0:05," and Vroom glancing at the phone | "Go, go, Zumba... everything's tidy and everything's fine" | final stakes payoff building | (reuse) + 2 inserts | (reuse) + inserts | hard cuts | 20s | last use of the reused footage — every repeat has now had a distinct reason to exist |
| 23 | 0:140–0:147 | ENDING | Vroom, Mom, Zoom-Bot | Phone rings — Grandma's call connecting; Vroom and Mom high-five so hard they wobble; Zoom-Bot backs onto its dock, parking perfectly on the third try, eyes drooping sleepy; Vroom tucks a tiny blanket over it | "Look at that, the whole room is spotless / high five mom, we are the best team ever / task complete, powering down, beep boop" | full stakes payoff — call connects on a spotless room | warm wide shot, settle | spotless glowing room | slow settle | 7s | earns the "satisfying resolution" — the clock we planted at 0:09 pays off here, not off-screen |
| 24 | 0:147–0:149.5 | BUTTON | Vroom | Vroom waves bye-bye straight at camera, Mom's arm around him | "Bye-bye, Zumba" | direct-address wave | static | same | fade | 2.5s | classic kids-content sign-off, direct rapport with viewer |
| 25 | 0:149.5–0:151.5 | END CARD | — | Freeze last frame, fade to logo | — | — | still | — | fade | 2s | brand recall |

---

## PHASE 3 — Animation direction (summary; full detail folded into Phase 4's
per-shot prompts so it isn't duplicated twice)

Variety actually used across the 25 units above, not just listed as an option:
wide reveal (#2), whip-pan (#3, #11), match cut (#4), low-angle flare (#5), toy-level
dolly (#6), smash/hard cuts throughout, slow heroic orbit (#8), fast tracking chase
(#10), sports-arc (#13, #15), overhead reveal (#17), locked wide for the two
play-along beats (#20, #21), and a warm settling wide for the ending (#23). No two
consecutive shots share the same camera move. Every character-present shot has at
least one specified gesture/reaction (drumroll, wink, salute, hug, high-five,
freeze-pose) rather than a static stand-and-talk pose. Secondary motion (sparkle
particles, the rising sparkle-jar, the countdown badge, dust clouds, confetti) is
specified per-shot so backgrounds are never inert.

---

## PHASE 4 — Shot-level generation plan

18 of the 25 table rows above are **new Kling/Gemini generation units** (rows 2,
3, 4, 5, 6, 7, 8+9 combined into one 8s unit, 10, 11, 12, 13, 14 combined into one
unit, 15, 16, 17, 20, 21, plus the 3 short cutaway inserts for rows 18/19/22).
Rows 1 and 25 are existing assets (unchanged). Rows 18, 19, 22's *base* footage
reuses units already generated for 12/13/14; only their small inserts are new.

Full per-shot detail for the first 6 units (through the launch of the race, i.e.
through the end of the hook + stakes + call-to-action arc) is below. I stopped at 6
because Phase 5/6 only need ONE shot ready to go, and you may want to redirect the
story before I write out all 18 in this level of detail — happy to produce the rest
in the same format the moment you approve the direction.

Every Mom/Vroom prompt below uses the FULL canonical `visual` text from
`character_bible.json` verbatim (not the shortened `visual_short`, and not the old
lossy paraphrase that caused the original mismatch) — this is a deliberate choice
for shots 2, 3, 5, 11 which are the ones Round 5 would treat as identity-critical
(both characters clearly on screen, non-blurry, non-distant).

---

### SHOT 01 — corresponds to table row 2 (the hook)

- **CHARACTERS**: Vroom, Mom
- **CANON REFERENCE**: `branding/title_characters.png` — image-to-video
  conditioning is REQUIRED for this shot (see Phase 5 gate below; this is the
  viewer's very first look at both characters' faces this episode)
- **ACTION**: Vroom stretches up on tiptoe to reach a toy dinosaur on a high
  shelf; his fingertip nudges it loose and the entire shelf avalanches — toys,
  books, and stuffed animals cascade down in one continuous chaotic tumble; Vroom
  and Mom (who has just stepped into the doorway) both freeze and turn to camera
  with wide "uh-oh" grins as one last toy bounces off Vroom's head
- **CAMERA**: static wide shot so the avalanche reads clearly, tiny push-in
  landing on both grins at the very end
- **LIGHTING**: warm morning light through the window, golden-hour pastel per the
  world's `visual_anchor`
- **ENVIRONMENT**: the playroom, shelf along the back wall, toys mid-fall
- **DIALOGUE**: none spoken; song lyric "Look at the floor, it's a toy tornado"
  plays under the action, not lip-synced
- **ANIMATION**: squash-and-stretch on the falling toys for comic timing;
  anticipation (Vroom's stretch) → action (the avalanche) → reaction (both grins)
- **TRANSITION**: hard cut out on the reaction beat
- **GENERATION PROMPT**:
  > "Vroom (the exact boy from the Blobby World title image: 6 years old, warm
  > tan skin, rosy cheeks, enormous sparkling brown eyes, huge joyful smile with
  > visible teeth, thick chestnut-brown hair swooped to the side, dark-green
  > shirt with no added badge or graphic, khaki-tan pants), Mom (the exact
  > mother from the Blobby World title image: adult woman in her early 30s,
  > warm tan-brown skin, thick dark eyebrows, large warm brown eyes, gentle
  > smile, dark brown hair swept back into a low side ponytail over one
  > shoulder, deep-green t-shirt with a light-green outlined smiley face),
  > Vroom stretches on tiptoe reaching for a toy dinosaur on a high shelf, his
  > fingertip nudges it and the entire shelf avalanches — toys and stuffed
  > animals cascade down in one continuous tumble, Mom appears in the doorway
  > just as it happens, both freeze and turn to camera with wide comic 'uh-oh'
  > grins as one last toy bounces off Vroom's head, setting: bright cozy
  > playroom with a tall shelf against the back wall, warm morning light
  > through the window, camera: static wide shot for the avalanche, tiny push-in
  > on the grins at the end, mood: explosive slapstick opener, comedic timing,
  > original 3D cartoon animation, soft rounded shapes, warm dreamy pastel
  > lighting, floating magic sparkle particles, layered depth of field
  > background, gentle constant motion, cinematic, 4K, kid-friendly"
- **EXPECTED QA CRITERIA**: presence (both characters clearly in frame by the
  final beat) — identity (Vroom's hair/shirt/face and Mom's ponytail/shirt/age
  must match `title_characters.png`, high confidence required since this is the
  episode's first character shot) — no morphing during the avalanche's fast
  motion — readable "uh-oh" expression on both faces — dream-world lighting
  standard met.

### SHOT 02 — corresponds to table row 3 (the stakes)

- **CHARACTERS**: Vroom, Mom
- **CANON REFERENCE**: `branding/title_characters.png`, or — if the previous-frame
  chaining mechanism is actually available and verified (see Phase 5) — the last
  frame of SHOT 01, since this is the very next continuous moment
- **ACTION**: Vroom spots a phone on the shelf blinking with an incoming video
  call labeled "Grandma," his eyes go wide; a small glowing sparkle-clock badge
  pops into the corner of frame reading "3:00" and starts ticking down; Mom looks
  at the badge, then at Vroom, eyebrows raised
- **CAMERA**: push-in on the phone, whip-pan to Vroom's face on the reaction
- **LIGHTING**: same warm morning light, plus a soft blue glow from the phone
  screen
- **ENVIRONMENT**: same playroom, shelf
- **DIALOGUE**: none (instrumental gap in the song at this timestamp)
- **ANIMATION**: quick take (classic surprised double-take), badge materializes
  with a small sparkle-pop
- **TRANSITION**: whip-pan out
- **GENERATION PROMPT**:
  > "Vroom (the exact boy from the Blobby World title image: 6 years old, warm
  > tan skin, rosy cheeks, enormous sparkling brown eyes, huge joyful smile with
  > visible teeth, thick chestnut-brown hair swooped to the side, dark-green
  > shirt with no added badge or graphic, khaki-tan pants), Mom (the exact
  > mother from the Blobby World title image: adult woman in her early 30s,
  > warm tan-brown skin, thick dark eyebrows, large warm brown eyes, gentle
  > smile, dark brown hair swept back into a low side ponytail over one
  > shoulder, deep-green t-shirt with a light-green outlined smiley face),
  > Vroom notices a phone on the shelf blinking with an incoming video call, his
  > eyes go wide in a surprised double-take, a small glowing sparkle clock badge
  > pops into the corner of frame with a soft sparkle and starts ticking down
  > from three minutes, Mom glances at the badge then at Vroom with raised
  > eyebrows, setting: same messy playroom, shelf with the blinking phone,
  > camera: push-in on the phone then whip-pan to Vroom's face, mood: sudden
  > urgency, comic double-take, original 3D cartoon animation, soft rounded
  > shapes, warm dreamy pastel lighting, floating magic sparkle particles,
  > layered depth of field background, gentle constant motion, cinematic, 4K,
  > kid-friendly"
- **EXPECTED QA CRITERIA**: same identity checks as Shot 01 — this is the second
  of two consecutive Mom/Vroom shots, continuity check applies (clothing/hair/
  proportions must match Shot 01, not just the reference image).

### SHOT 03 — corresponds to table row 4 (call to action)

- **CHARACTERS**: Vroom, Zoom-Bot
- **CANON REFERENCE**: `branding/title_characters.png` for Vroom; Zoom-Bot has no
  photo reference (Round 6 finding) so its prompt relies on the full bible text
  only
- **ACTION**: Vroom drumrolls his hands on Zoom-Bot's dome like a tiny drummer;
  the robot's LED eyes blink awake one at a time; it stretches side to side like
  a yawning puppy
- **CAMERA**: close on the dome drumroll, pull back as it wakes
- **LIGHTING**: warm, same room
- **ENVIRONMENT**: charging corner
- **DIALOGUE**: "Don't worry Mom, Zoom-Bot is ready to go" (song)
- **ANIMATION**: eyes blink on one at a time (anticipation), puppy-stretch
  (action), settled "ready" pose (reaction)
- **TRANSITION**: match cut on Zoom-Bot's motion into Shot 04
- **GENERATION PROMPT**:
  > "Vroom (the exact boy from the Blobby World title image: 6 years old, warm
  > tan skin, rosy cheeks, enormous sparkling brown eyes, huge joyful smile with
  > visible teeth, thick chestnut-brown hair swooped to the side, dark-green
  > shirt with no added badge or graphic, khaki-tan pants), Zoom-Bot (cute round
  > robot vacuum, shiny white and mint body, spinning green wheel accents,
  > glowing blue laser light strip, big friendly LED eyes on its dome, one big
  > glowing start button on top), Vroom drumrolls his hands on Zoom-Bot's dome
  > like a tiny drummer, the robot's LED eyes blink awake one at a time, it
  > stretches side to side like a yawning puppy, setting: playroom corner where
  > the robot sits on its charging dock, camera: close on the dome drumroll,
  > pull back as it wakes, mood: anticipation, puppy-cute, original 3D cartoon
  > animation, soft rounded shapes, warm dreamy pastel lighting, floating magic
  > sparkle particles, layered depth of field background, gentle constant
  > motion, cinematic, 4K, kid-friendly"
- **EXPECTED QA CRITERIA**: Vroom identity check against reference (high
  confidence required); Zoom-Bot self-consistency against its own prior
  appearance is not yet applicable (first appearance this episode) — but its
  design here becomes the locked reference for every later Zoom-Bot shot, so this
  round's continuity axis starts here.

### SHOT 04 — corresponds to table row 5 (launch)

- **CHARACTERS**: Vroom, Zoom-Bot, Mom
- **CANON REFERENCE**: `title_characters.png`; previous-frame chain from Shot 03
  if available
- **ACTION**: Vroom slams the big glowing button; a 3-2-1 countdown flashes; blue
  light flares; an empty glass sparkle-jar appears on the shelf in the
  background, established at 0% full
- **CAMERA**: low angle on the button slam, flash-white on the flare
- **LIGHTING**: blue flare washes the frame briefly
- **ENVIRONMENT**: same corner
- **DIALOGUE**: "Three, two, one, power up" (song)
- **ANIMATION**: big anticipatory press, flash, settle
- **TRANSITION**: flash cut
- **GENERATION PROMPT**:
  > "Vroom (the exact boy from the Blobby World title image: 6 years old, warm
  > tan skin, rosy cheeks, enormous sparkling brown eyes, huge joyful smile with
  > visible teeth, thick chestnut-brown hair swooped to the side, dark-green
  > shirt with no added badge or graphic, khaki-tan pants), Mom (the exact
  > mother from the Blobby World title image: adult woman in her early 30s,
  > warm tan-brown skin, thick dark eyebrows, large warm brown eyes, gentle
  > smile, dark brown hair swept back into a low side ponytail over one
  > shoulder, deep-green t-shirt with a light-green outlined smiley face),
  > Zoom-Bot (cute round robot vacuum, shiny white and mint body, spinning green
  > wheel accents, glowing blue laser light strip, big friendly LED eyes on its
  > dome, one big glowing start button on top), Vroom slams the big glowing
  > button on Zoom-Bot's dome, a 3-2-1 countdown flashes, blue light flares
  > across the room, an empty glass jar appears on the shelf in the background
  > ready to fill with sparkles, setting: charging corner of the playroom,
  > camera: low heroic angle on the button slam, brief white flash, mood: launch
  > energy, anticipation, original 3D cartoon animation, soft rounded shapes,
  > warm dreamy pastel lighting, floating magic sparkle particles, layered depth
  > of field background, gentle constant motion, cinematic, 4K, kid-friendly"
- **EXPECTED QA CRITERIA**: identity check on both Vroom and Mom (three-character
  shot, all identity-critical); continuity check on Vroom vs Shots 01-03 and Mom
  vs Shots 01-02; Zoom-Bot continuity vs Shot 03.

I've stopped the full per-shot write-up here (through Shot 04 / table row 5). The
remaining 14 new units follow the exact same format — I'll write them out in full
the moment you confirm this story direction and pacing are right, rather than
producing all 18 before you've had a chance to redirect anything.

---

## QA CHECKLIST (used per shot, Phase 7/8)

Reusing the existing rubric axes from `qa_vision.py` (traced in Round 5/6, not
reinvented) plus the animation/cinematography/story/retention axes this round's
instructions added:

**Character identity** — presence, identity_correct against `title_characters.png`
for Mom/Vroom specifically, and the six named traits (`hair, clothing,
clothing_colors, body_proportions, facial_characteristics, distinctive_features`)
— exactly `qa_vision.py`'s existing schema, applied here as a manual visual check
since this round's instructions say not to call the Anthropic API for QA either.

**Animation** — natural motion, readable expression, no broken limbs, no morphing,
no disappearing objects, no impossible physics, no frozen character, no
distracting artifacts.

**Cinematography** — composition works, action is readable, camera movement is
intentional, focal point is clear.

**Continuity** — clothing, hair, proportions, props, environment, character
positions, lighting, previous-shot state (this is `qa_vision.py`'s Phase 7
continuity function, built but not pipeline-wired per Round 2/5 — applying it here
as a manual per-shot check since it's not automated).

**Story** — shot communicates its intended beat, pacing feels energetic, no dead
time, comedy/emotion lands, viewer understands what's happening.

**Retention** — "would this shot make a viewer want to see the next shot?"
judged on clarity, pacing, novelty, satisfaction — not on any claimed algorithm
knowledge.

**Verdict per shot**: PASS / REGENERATE / NEEDS REVIEW. A shot that's technically
clean but boring is NEEDS REVIEW (revise the shot design), never a silent PASS —
same fail-closed principle as the existing `qa_vision.py` rollup logic.

---

## Estimates

- **Total generation units for the full 25-row plan**: **18 new Kling/Gemini
  generations** + 3 very short cutaway inserts (which are themselves small
  generation units, so realistically **18-21 total**, depending on whether the
  3 inserts are generated separately or achieved by re-using still frames /
  simple crop-ins from existing footage, which is cheaper and I'd lean toward
  recommending once we're actually at that stage).
- **Estimated credit exposure**: at 120 tokens/generation, 18 units = **2,160
  tokens**; 21 units (if all 3 inserts are full generations) = **2,520 tokens**.
  Both fit inside this month's confirmed-fresh 3,000-token budget (see the budget
  note at the top), with 480-840 tokens of headroom for retries.
- **Retry headroom**: `config.json → qa.max_regeneration_attempts = 2`, so budget
  a realistic worst case of some shots needing one retry — the 480-840 token
  headroom covers roughly 4-7 retries across the whole episode, which is
  reasonable for an 18-21 shot episode.

## Exact first shot ready for generation

**SHOT 01** (table row 2, the hook) is fully specified above with a complete
generation prompt, canon reference, and QA criteria. It is the natural first shot
both narratively (it's the opening beat) and diagnostically (it's the very first
Mom/Vroom shot, so its QA result tells us immediately whether prompt fidelity
alone fixed the identity problem, before any other credits are spent).

**Per Phase 5's gate, before Shot 01 can actually generate, one item is
unresolved and needs your input, not my assumption:** the existing "browser-based
Gemini/Veo generation" step (per `master_script.json`'s own production notes) is a
manual/Claude-in-Chrome-driven process with no code-level mechanism to attach
`branding/title_characters.png` automatically or to confirm it was attached — this
was Round 6's finding and remains true; I have not built anything to change that
this round, since Step 3 of the previous round's instructions said to stop and
report rather than invent one. **Whoever runs the actual generation (browser
session) needs to manually attach `branding/title_characters.png` as the
conditioning image for Shot 01, and there is no automated way for me to verify
after the fact that they did** — that verification would have to be a visual QA
check on the resulting footage, same as every round so far.

---

**STOP at this checkpoint, as instructed. No Kling call made. No video generated.
No credits spent. Waiting for your review of the story direction and explicit
approval before writing out the remaining 14 shots in full and/or generating
Shot 01.**

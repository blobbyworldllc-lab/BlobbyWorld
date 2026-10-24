# Blobby World — Workspace Guidelines, Architecture & Strategic Plan

## Project Overview
Blobby World is a high-retention 3D animated children's channel combining lovable recurring characters, educational music, and Pixar-tier visuals engineered for YouTube Shorts (1M+ view velocity) and long-form episodes.

---

## 1. Core Production Strategy: Music-First, Animation-Second (HARD RULE)
Every successful children's entertainment hit (CoComelon, Super Simple Songs, Baby Shark) is designed **music-first**:
1. **The Song Dictates the Narrative**: High-energy, peppy original songs with clear lyrical actions (e.g. *"Zoom around the room"*, *"Pick up the pieces"*, *"Blue laser scanning"*, *"Robot dance"*).
2. **Musical Downbeat Cuts**: Visual scenes transition strictly on lyrical punchlines and musical downbeats, never on arbitrary fixed timers.
3. **No Recycled Patchworks**: Animations are generated natively for the specific song actions rather than slicing existing finished videos with unrelated motions.

---

## 1.1 Multi-Agent Screenplay Collaboration & Toddler Comedy Gate (HARD RULE)
To prevent boring repetitions, generic dancing walls, and lyrical mismatches, all scripts and prompts MUST pass through peer agent collaboration (`animation_showrunner`):
1. **1:1 Audio-Lyric Action Synchronization**:
   - If the lyrics sing an action (*"Steer the wheel left! Steer the wheel right!"*, *"STOP AND FREEZE!"*, *"Spray the hose"*, *"Brushes are spinning"*), the animation prompt MUST command that exact physical action at that exact timestamp. Never permit passive generic dancing over action lyrics.
2. **Mandatory 5-7s Dopamine Gags (Zero Boring Walls)**:
   - Every 15-20s sequence must contain a slapstick visual surprise or comedy gag (e.g., bouncy gelatin bubble helmets, dizzy drone loops, wobbly one-foot freezes, trampoline blob hops, water puddle splashes with squeaky wipers).
   - Standing, repetitive dancing loops, and passive straight driving stretches are strictly forbidden.
3. **STUNT JOY & MIRROR-NEURON MANDATE (ZERO BORED/ANGRY FACES - HARD RULE)**:
   - Characters must **NEVER** look bored, angry, serious, deadpan, stoic, or neutral during bumper bumps, collisions, or jumps.
   - For ages 2–6, toddler mirror neurons require **rollercoaster euphoria**: every bumper collision and airborne jump MUST command wide open D-shaped laughing mouths, eyes crinkled with delight, hands in the air shouting *"WOOHOO!"*, cheek-pinching giggles, and ecstatic celebration.
   - Any screenplay or prompt with bored or serious reactions during stunts is rejected immediately.
4. **Vehicles & High-Tech Focus**:
   - Maximize chunky toy vehicle driving (fire engines, ambulances, cartoon racecars) and flying drone gadgets (rotors, holographic cyan laser scans), which drive the highest toddler view-duration on YouTube.
5. **Permanent Peer-Agent Verification**:
   - The primary agent must collaborate with the dedicated `animation_showrunner` subagent to cross-audit prompts before presenting them to the user.

---

## 2. YouTube Shorts 1M+ Formula Standards
- **Aspect Ratio**: 9:16 Vertical (`1080x1920`).
- **Target Duration**: 15–20 seconds (engineered for >100% loop retention).
- **The 1.2s Snappy Brand Hook (`intro_snappy_hook.mp4`)**:
  - Starts at `0:00` with the explosive, snappy logo burst and character wave from Video #1.
  - Zero slow-motion lag, zero motion blur. Instant thumb-stopping hook.
- **ANTI-ABRUPT HOOK & MUSICAL CONTEXT GATE (HARD RULE)**:
  - **Zero Mid-Bar / High-Intensity Audio Slams**: Slicing arbitrarily into the middle of a high-energy bar or loud vocal waveform without context is strictly prohibited.
  - **Musical Downbeat & Phrase Alignment**: Every Short body cut MUST start strictly at the natural downbeat of a lyrical sentence or musical phrase (e.g. verse opening, game callout).
  - **Seamless Audio Ingress**: Audio must utilize a 0.25s `acrossfade` with the 1.2s brand hook plus a 0.25s `afade=t=in` micro-fade to eliminate any sudden volume pop or jarring shock for toddlers.
  - **Contextual On-Screen Banner (0:00 – 2:30)**: The opening 2–2.5 seconds must feature a bold, high-contrast hook banner (e.g. *"CAN YOU STEER?"*, *"STOP & FREEZE!"*, *"ZOOMBOT DRONE POWER!"*) to immediately give toddlers and parents the game/action context before the high-energy dance kicks off.
  - **Gentle Tail Resolution**: Master Shorts must terminate with a 0.6s gentle audio/video fade-out (`afade=t=out, fade=t=out`) rather than cutting off abruptly mid-word or mid-chord.
- **Lower-Third Viral Karaoke Subtitles**:
  - Yellow high-contrast text (`PrimaryColour=&H003CFFFF`) with clean black outline (`BorderStyle=1, Outline=3, Shadow=2`).
  - Placed strictly in the lower third (`MarginV=260` to `360`), completely clear of character faces and YouTube Shorts UI controls.
  - Zero dark or opaque rectangular blocking boxes over character faces.
  - Zero raw unicode emoji strings that trigger missing font boxes in video rendering filters.
- **Zero Debug Text Policy**: Never render internal prompt strings, bounding boxes, or debug banners onto video frames.

---

## 3. Strict Character & Visual Continuity (HARD RULE)
All scenes and generation requests must maintain strict 1:1 continuity anchored against `Blobby World.png`:
- **MANDATORY REFERENCE ANCHOR IN GENERATION (ZERO EXCEPTIONS)**:
  - Whenever calling `generate_image`, the agent **MUST ALWAYS** pass `ImagePaths: ["c:\\Users\\movov\\Videos\\BlobbyWorld\\Blobby World.png"]` as the direct visual reference.
  - Generating characters purely from text descriptions without passing the anchor image is strictly prohibited.
- **Mom**: Loving South Asian mother, dark sleek ponytail, signature emerald-green shirt (`#0D7B5F`), blue jeans, warm tan skin, large warm brown eyes, identical face to `Blobby World.png`.
- **Viv**: 4-year-old South Asian boy, matching emerald-green t-shirt with smiley emblem, neat parted dark hair, warm tan skin, large dark brown animated eyes, identical face to `Blobby World.png`.
- **Zoombot**: Cute Pixar-style rounded white/silver companion robot with friendly neon cyan/blue laser scanning sensor eyes.
- **Pastel Blobs**: Exact kawaii pastel jelly creatures from `Blobby World.png` (Pink `#FFB7B2`, Mint `#B5EAD7`, Yellow `#FFF1B5`, Blue `#C7CEEA`) with dot eyes and smiles.
- **Astrid**: Cute, friendly, winged baby blue dragon with light belly, horns, and big expressive dark eyes.
- **Flamewelp**: Spunky, cute, winged baby red dragon with cream belly, golden horns, and friendly playful personality (NEVER call Turbo; official canonical name is strictly Flamewelp, with 'Flamewhelp' as legacy alias).
- **Grumplesnort**: Chubby, lovable purple villain dragon with small wings, orange horns, big belly, who learns good sportsmanship.
- **ZERO CHARACTER DUPLICATION POLICY (HARD RULE)**:
  - There is strictly **ONE Mom** and **ONE Viv** in the scene.
  - Video models frequently hallucinate duplicate clone characters during multi-character ensemble dances (e.g. two Moms clapping, second toddler appearing in background).
  - Every clip audit MUST verify character head-counts across all sampled keyframes.
  - If a clone/duplicate appears (e.g., Shot D @ 16-20s), the corrupted tail must be trimmed off or rejected immediately before reaching the final timeline assembly.
- **CONTINUOUS COMPETITOR ROOMBAS DURING RACE (HARD RULE)**:
  - Once the main race begins, the background of EVERY racetrack scene MUST feature the pack of colorful competitor racing roombas (green, yellow, orange, blue, pink, purple) zooming, drafting, and racing along the dirt speedway.
  - Racetrack scenes must never become an empty, lonely road once the grand race is underway. Competitor roombas maintain visual momentum, high stakes, and logical race consistency throughout Act 2.

---

## 4. Three-Tier Quality, Continuity & Comedy Gate (`blobby_pipeline/quality_gate.py`)
### Tier 1: Pre-Flight Safety, Copyright & Continuity Screen (`precheck_prompt_or_fail`)
- Blocks safety violations (violence, dark, scary, weapons, crying).
- Blocks third-party commercial IP (Wall-E, Roomba, CoComelon, Disney).
- Enforces wholesome kids habits (teamwork, tidying up, sharing, dancing).
- Automatically enriches prompts with canonical physical continuity tokens.

### Tier 2: Pre-Flight Preschool Engagement, Stunt Joy & Comedy Gate (`precheck_screenplay_or_fail`)
- **State-Change Interval Gate ($\le 5.0\text{s}$)**: Fails any screenplay or scene containing passive driving, walking, or dancing without a physical slapstick surprise or gag within 5 seconds.
- **Banned Expression Gate**: Automatically FAILS any prompt or scene describing characters as `bored`, `angry`, `serious`, `deadpan`, `stoic`, `unmoved`, `frowning`, `furrowed`, or `neutral`.
- **Stunt Joy Mandatory Gate**: Bumping into bumpers or launching airborne MUST explicitly command laughing, giggling, cheering, or "WOOHOO!" rollercoaster arms. Stunts with flat reactions fail automatically.
- **Physical Slapstick Gag Requirement**: Every 15-20s block must contain dynamic props/actions (`splash`, `wipers`, `arm-wrestle`, `bonk`, `jump`, `trampoline`, `brushes`, `drone`, `helicopter`, `sparks`, `smoke`, `spin`, `balloons`, `confetti`, `trophy`).
- **Contagious Mirror Neurons**: Characters MUST laugh, smile, giggle, or wink (`laugh`, `giggle`, `grin`, `smile`, `wink`, `surprised`, `ecstatic`, `woohoo`).
- **Triumphant Climax & Closure Gate**: Final scene must feature a celebratory climax (`soar`, `fly`, `sunset clouds`, `confetti`, `victory`). Fails flat endings.

### Tier 3: Post-Flight Visual, Motion & Kinetic Excitement Audit (`postcheck_video_or_fail`)
- **Visual Palette Audit**: OpenCV analyzes key frames against `Blobby World.png` to prevent skin/shirt hue drift, blank frames, and low contrast.
- **Anti-Freeze Continuity Gate (`audit_clip_motion_continuity`)**: Scans consecutive frames; automatically fails or trims any static clone holds ($> 12$ frames, `diff < 0.5`).
- **Toddler Motion Safety Gate (`audit_toddler_motion_safety`)**: Scans for severe camera wobble or parallax jitter ($> 45.0$ diff). Fails dizzying 3D tumbling.
- **Kinetic Excitement Audit (`audit_video_excitement_and_comedy`)**: Evaluates rolling motion variance ($\text{std} \ge 3.0$); fails videos with monotonous flat movement. Verifies gentle fade-to-black resolution on final tail ($\le 45.0$).


---

## 5. Ephemeral Cloud Execution: GitHub Actions (Zero Local Disk/RAM Load)
- **Primary Account**: `05vijayjio-stack/BlobbyWorld` (`05vijayjio@gmail.com`).
- **Workflow**: [`.github/workflows/render_video.yml`](.github/workflows/render_video.yml).
- **Architecture**:
  - Headless cloud Ubuntu runners execute FFmpeg compositing, audio synchronization, and subtitle burn-in.
  - Zero disk storage consumed on local user VM (preserves the 48 GB local free space).
  - Automatically uploads finished MP4s, thumbnails, and metadata as downloadable artifacts.
- **Secrets Configured**:
  - `GEMINI_API_KEY`: Google Gemini API key for prompt generation.
  - `TELEGRAM_BOT_TOKEN` & `TELEGRAM_CHAT_ID`: Instant notification of draft videos.

---

## 6. Full Automation Lifecycle & Quality Verification Architecture

### Complete Pipeline Operations & Pre/Post Checks

| Stage | Process & Command | Pre-Condition Checks | Post-Execution Checks & Verification | Automation & Recovery Actions |
| :--- | :--- | :--- | :--- | :--- |
| **1. Identity & Isolation** | Environment config (`.env`) | Git remote is `05vijayjio-stack/BlobbyWorld` (`05vijayjio@gmail.com`). YouTube target is `blobbyworldllc@gmail.com`. | Verified no overlap with trading/personal VM resources. | Strict blast-shield directory and profile isolation. |
| **2. Music & Audio Synthesis** | Master Audio Sync (`assemble_ep003.py`) | Trademark intro asset exists (`blobby_pipeline/assets/intro_master.mp4`). Song audio exists (`zoom_around_the_room.mp3`). | Probe `full_soundtrack.wav` with `ffprobe` to ensure audio stream length matches total video frames (154.6s). Intro theme must NOT be muted. | Automatic WAV decoding and clean filter-complex concat. Falls back to graceful offset if master theme missing. |
| **3. Video Assembly & Stitching** | Headless FFmpeg render (`assemble_ep003.py --render`) | 11 approved beat clips present in `pipeline/downloads/`. Intro video present (`branding/channel_intro.mp4`). | Video duration matches audio within ±0.05s. Resolution is exactly `1920x1080` @ 30fps. SAR=1:1, DAR=16:9. | Uses `--skip-qa` flag when compiling pre-approved reference cuts. Auto-normalizes mismatched clip scales. |
| **4. Multi-Shorts Extraction** | Viral vertical cuts (`shorts_engine.py`, `build_ep00*_shorts.py`) | Full master episode MP4 rendered. Clean lyrical phrase downbeat and minimum 15-second kinetic moments tagged. | Rendered clips are vertical `1080x1920` (9:16). Captions burned in lower-third (`MarginV=360`), clear of faces/UI. Opening 0–2.5s hook context banner present. Audio acrossfade (0.25s) and micro fade-in active. | Automatically center-crops or applies dynamic kinetic zoompan. Smooths audio transitions and prevents abrupt mid-sentence cuts. |
| **5. YouTube Publishing** | OAuth2 Publishing (`upload_youtube.py`, `upload_all_shorts.py`) | Valid `token.json` with YouTube scope. `client_secrets.json` present. `upload_package.json` UTF-8 without BOM. | YouTube video ID generated. API returns HTTP 200 with video URL. Made-for-Kids flag enabled (`selfDeclaredMadeForKids: True`). | Auto-binds port 0 for OAuth flow. Retries failed HTTP requests with exponential backoff. Auto-deletes outdated or muted duplicate cuts. |
| **6. Continuous Playlist Loop** | Auto-play curation (YouTube API) | All channel videos published and public. | Playlist `Blobby World Songs & Freeze Dances for Kids` contains all long-form episodes in sequence. | Boosts session duration algorithmically for toddler autoplay loops. |
| **7. Telegram Bot Alerts** | Dedicated Telegram notification (`bot.py`) | Valid `TELEGRAM_BOT_TOKEN` for `@blobby_world_bot`. Valid `TELEGRAM_CHAT_ID` (`8776642470`). | HTTP 200 response from `api.telegram.org`. Clickable links delivered to user Telegram app. | Automatically posts real-time publish URLs and thumbnail previews to private Telegram chat. |
| **8. Git Remote Sync** | Mandatory commit & push (`git push origin main`) | Working tree clean. Branch tracks `origin/main`. | `git status` returns `nothing to commit, working tree clean`. Remote GitHub branch up to date. | Mandatory rule executed before turn ends; zero uncommitted state left behind. |

---

## 7. Zero-Copyright Policy (HARD RULE)
- **100% Original Music**: Mathematical synthetic BGM (`music_engine.py`) or verified original songs generated by Gemini (e.g. `zoom_around_the_room.mp4`).
- **Zero Content ID Risk**: No third-party melody adaptations or commercial nursery rhymes.

---

## 8. Dedicated Telegram Channel Isolation Policy (HARD RULE)
All pipeline notifications, review drafts, and YouTube live publish alerts MUST route strictly to the official **Blobby World** chat (`@blobby_world_bot`) and NEVER cross-contaminate trading or agentic-AI bots:
1. **Mandatory `.env` Override (`override=True`)**:
   - In any Python script loading environment variables (`bot.py`, `upload_youtube.py`, `upload_all_shorts.py`, etc.), always call `load_dotenv(dotenv_path=env_path, override=True)`.
   - Never allow system-level or user-level environment variables (e.g. Robinhood/trading bot tokens) to override `blobby_pipeline/.env`.
2. **Dedicated Destination Bot**:
   - Bot Token: `8678330941:AAG8gzg0Niek1RoBdHOuYUL9YRGo7uv4VgA` (`@blobby_world_bot`).
   - Chat ID: `8776642470`.
3. **Automated Publishing Alerts**:
   - Every YouTube video publish (long-form episode or vertical Short) must automatically dispatch a clickable link with formatted title to `@blobby_world_bot` immediately via `telegram_notify.py`.

---

## 9. Master Timeline Assembly & Pacing Standards (HARD RULE)
1. **Zero Ending Lag & Zero Frozen Frame Holds**:
   - Video storytelling must remain active and kinetic through the final musical downbeat.
   - Using `tpad=stop_mode=clone` to pad timelines with frozen frames is strictly prohibited.
   - Master cuts must terminate cleanly with an active character gesture (e.g. group wave goodbye) followed by a gentle 2.0s audio-video fade-to-black.
2. **Shorts Promotional Triad**:
   - Every published master episode must immediately have 3 vertical 9:16 Shorts extracted:
     1. High-kinetic Action / Vehicle Driving Gag.
     2. Musical Freeze Dance Challenge (dead-silence freeze).
     3. Companion Gadget / Drone Loop Stunt.
   - Each Short must include the 1.2s snappy hook, lower-third yellow karaoke subtitles, and a direct link to the full YouTube episode.

---

## 10. Mandatory Intro, Anti-Freeze Pre/Post-Checks & 2026 Smooth Transition Architecture (HARD RULE)
1. **Mandatory Official Channel Intro (ZERO EXCEPTIONS)**:
   - Every episode MUST open with the official Blobby World intro (`blobby_pipeline/assets/intro_master.mp4`), featuring Mom, Viv, Zoombot, and the pastel blobs waving hello with the trademark logo and theme chime.
   - The intro must bridge smoothly into Scene 01 via a warm 2026 optical transition (Sunlight Flare / Iris Reveal).
2. **Anti-Freeze & Zero-Lag Gate (`audit_clip_motion_continuity`)**:
   - Automated pre-flight inspection runs on every raw generated clip to detect any static/cloned frame holds (`cv2.absdiff < 0.5`).
   - If a clip contains padded clone frames (e.g. the generator stopping early and holding a frame), the pipeline automatically identifies and trims the frozen tail before timeline assembly.
3. **Anti-Abrupt Jump Cuts & Varied 2026 Transitions (`blobby_pipeline/transition_engine.py`)**:
   - Raw hard cuts between narrative scenes are strictly prohibited.
   - Every transition must use a distinct 2026 motion-aligned style from the transition library:
     - `whip_pan` (horizontal motion blur)
     - `comic_pop` (bounded 1.12x punch zoom)
     - `directional_slide` (kinetic color streak wipe)
     - `sunlight_flare` (optical bloom)
     - `speed_blur_whip` (velocity blur)
     - `radial_iris` (cartoon circle reveal)
     - `ice_shimmer` (frosty crystal blend)
     - `golden_impact_shockwave` (metallic impact pulse)
     - `confetti_victory_flash` (finish line sparkle)
     - `donut_spin_blur` (rotational swirl)
     - `sky_boost_launch` (upward kinetic takeoff)
   - **Zero-Identical-Transition Rule**: No two adjacent transitions in any episode can share the same style.
4. **Toddler Comfort & Zero-Parallax Gate (`audit_toddler_motion_safety`)**:
   - Severe camera wobble, rapid parallax jitter, and disorienting 3D shake are strictly forbidden to ensure visual comfort and prevent motion sickness in toddlers (ages 2–7).
   - All camera movements must remain smooth, grounded, and readable.
5. **Joyous Climax & Clean Closure Gate**:
   - Children's episodes must NEVER terminate with sad, disappointed, sleepy, or abandoned characters.
   - The finale must deliver a celebratory, triumphant climax (e.g. soaring into the sunset with glittering confetti).
   - Terminate with an active joyful gesture followed by a gentle 1.5–2.0s cinematic audio/video fade-out to black on the final fading musical note.

---

## 11. Episode 5 Downbeat Alignment Matrix & Assembly Standards (`pipeline/assemble_ep005_true_director_cut.py`)
- **Song:** *"Oops, We Won"* (`152.87s` / `02:32.87`).
- **Official Intro:** Prepend 5.04s `intro_master.mp4` with 0.5s `acrossfade`. Total master: 157.417s (3,778 frames @ 24fps).
- **Master Cut: "True Director's Cut" 14-Scene Snappy Downbeat Synchronization**:
  1. `0:00 - 0:05` (Video: `0.00s - 5.04s`, 121f): **Official Channel Intro** (`intro_master.mp4`). Trademark brand chime, Mom, Viv, Zoombot wave hello.
  2. `0:05 - 0:18` (Video: `4.71s - 17.71s`, 312f): **Stunt 04: Carwash Bubble Bath & Wiper Wink** (`stunt4-carwash-locked.mp4`). Carwash FIRST before race kicks off (*"Driving a car that's shining and bright"*).
  3. `0:17 - 0:27` (Video: `17.38s - 26.71s`, 224f): **Stunt 11: Arena Entry & Starting Grid Lineup** (`fast-track-10s-stunt11-arena-locked.mp4`). Enters race arena with cheering pastel crowds, pulls up to starting grid next to competitor cars, steering wheel playful squabble (*"Out on the speedway not in a home... They're driving a car that's shining and bright"*).
  4. `0:26 - 0:36` (Video: `26.38s - 35.71s`, 224f): **Stunt 12: Race Launch, Green Lights, Helmet Blow-Off Gag & WOOHOO Acceleration** (`fast-track-10s-stunt12-launch-locked.mp4`). Overhead lights turn green, tire smoke roar, race launch, Bot 54 helmet blows off in wind and replaced, Roombas throw hands in air shouting "WOOHOO!" laughing with wide open mouths into the lead (*"Vroom vroom goes the engine, we're ready to roll! Winning this race is our ultimate goal!"*).
  5. `0:35 - 0:48` (Video: `35.38s - 48.00s`, 303f): **Stunt 01: Monster Truck Backflip & Smoking Broken Truck Gag** (`stunt1-backflip-v3-locked.mp4`). Obstacle dodge, backflip over monster truck, smoking truck on side with detached wheel, Roombas shout "WOOHOO!" (*"Dodging and weaving, taking the lead"*).
  6. `0:48 - 0:57` (Video: `47.67s - 57.33s`, 232f): **Stunt 02: Lowrider Hydraulic Tilt & Pogo Cone Jump (1s Porsche Mismatch Removed)** (`stunt2-lowrider-locked.mp4`, start at 1.0s). Started at 1.0s to eliminate the 1s round Porsche bumper; cuts straight to grinning lowrider with Roomba high-five (*"Bouncing and bopping and spinning around!"*).
  7. `0:57 - 1:05` (Video: `57.00s - 65.33s`, 200f): **Stunt 03: Marshmallow Barrier Squish & Spring Bounce** (`fast-track-15s-stunt3-marshmallow-locked.mp4`). Squishy marshmallow bumper collision, laughing spring recoil (*"Hee-hee! Ow! See us go fast"*).
  8. `1:05 - 1:21` (Video: `65.00s - 81.00s`, 384f): **Pastel Blobs Roadblock & Full Mint Blob Trampoline Launch Airborne** (`scene04-v2.mp4`, 4.0-20.0s). Full sequence restored! 5 pastel blobs roadblock; Mint blob cushions car and launches it soaring high into the bright blue sky above the clouds with balloons, Roombas shouting "WOOHOO!" (*"Here come the blobs they're round and they're wide... We give 'em a nudge and we give 'em a bump, Sending them over a big giant jump!"*).
  9. `1:21 - 1:33` (Video: `80.67s - 92.67s`, 288f): **Stunt 05: Water Puddle Splash, Duck on Bot's Head & Laughing Roomba Gag** (`stunt5-puddle-locked.mp4`). Massive puddle splash, yellow duck lands on Bot 45's head, Bot 54 points and roars laughing (*"Water and ice on the turn up ahead"*).
  10. `1:32 - 1:44` (Video: `92.33s - 104.33s`, 288f): **Stunt 06: Ice Turn Drift, Rotary Vacuum Brushes Cleaning Track** (`stunt6-icespin-locked.mp4`). Slick ice 360 drift, undercarriage rotary vacuum brushes deploy and clean track, high grip rush (*"Spinning in circles... That's just how a clever vacuum bot goes, Brushes are spinning and cleaning the track"*).
  11. `1:44 - 1:54` (Video: `104.00s - 114.00s`, 240f): **Stunt 07: Finish Line Crossing & Giant Gold Trophy Dome Crash (1:1 Lyrical Sync @ 112.67s / 113.00s)** (`fast-track-15s-stunt7-trophydome-locked.mp4`). Checkered finish line crossing, collision with trophy podium + comic bronze gong chime on impact at EXACTLY 112.67s on lyrics (*"Wait where's the finish? Oh look at that cup! We crashed right into it, we picked it right up! With a shiny gold trophy all over our face!"*).
  12. `1:54 - 2:09` (Video: `113.67s - 128.92s`, 366f): **Stunt 09: Trophy Dome Reveal, Laughing Victory Celebration & Parade** (`fast-track-15s-stunt9-trophyreveal-locked.mp4`, full 15s). Roombas pop out laughing hysterically under the cup, mount gold trophy on car hood, high-five, and parade down victory lane in 'Wheel Buddy Racing' with cheering crowds (*"The crowd is all cheering... Won without even using our brain"*).
  13. `2:08 - 2:23` (Video: `128.58s - 142.58s`, 336f): **Stunt 10: Puzzled Judges, TV Cameraman & Blobs Scratching Heads Then Cheering** (`fast-track-20s-stunt10-winnerscircle-v2-locked.mp4`, 0-14s). Head Judge drops jaw in shock, referee scratches head looking at photo-finish screen, TV cameraman with spiral dizzy eyes, pastel blobs scratching heads in confusion then erupting into laughter, cheering, and waving victory flags! Replaces the old depressed red-tires shot (*"We won without even using our brain! It's a total surprise! Look at the giant gold cup in our eyes!"*).
  14. `2:22 - 2:37` (Video: `142.25s - 157.42s`, 364f): **Stunt 08: THE ONE AND ONLY TAKEOFF — Pop-Out Wings, Rocket Thrusters & Sunset Cloud Flight Finale** (`fast-track-15s-stunt8-sunset-locked.mp4`). Strictly the single and definitive takeoff in the episode. Pop-out wings and jet thrusters deploy, car takes flight over the stadium, Bot 54 winks and waves at camera, Bot 45 cheers as they soar into the golden pink sunset clouds. Definitive final resolution with gentle 1.8s audio/video fade-out (*"Vroom vroom zip zap zooming away into bright day!"*).

### Official Live YouTube Releases
- **Full Master Episode 5**: [https://youtu.be/q5CPPyLpKfU](https://youtu.be/q5CPPyLpKfU)
- **Short 1 (Race Launch & Backflip)**: [https://youtube.com/shorts/V_a2zt72ix4](https://youtube.com/shorts/V_a2zt72ix4)
- **Short 2 (Trophy Dome Crash)**: [https://youtube.com/shorts/lg6kicZ-BqI](https://youtube.com/shorts/lg6kicZ-BqI)
- **Short 3 (Flying Rocket Race Car)**: [https://youtube.com/shorts/CwMfvVnIdTQ](https://youtube.com/shorts/CwMfvVnIdTQ)
- **Official Channel Playlist**: `Blobby World Songs & Freeze Dances for Kids` (`PLfzRdkqjvvw0`)
---

## 12. Muse Video Prompt Architecture & Absolute Preservation Mandate (HARD RULE)
1. **Never Re-Describe Established Visual Entities**:
   - When generating from reference images or prior video generations, NEVER re-describe body specs, car colors, skin tones, or textures. Redundant descriptions cause model hallucination, color drift, and inconsistency.
   - Use clean, locked reference names (e.g., "the car with roombas", "the roombas", "Mom", "Viv").
2. **Mandatory Locking Prefix (ZERO EXCEPTIONS)**:
   - Every single Muse prompt MUST start with:
     `Keep the same [primary entity with key finish/texture], and keep the [secondary entity] exactly the same from all angles, 100% unchanged as shown in the picture or from previous video generated above. Then generate this:`
   - For Roombas / Racecar:
     `Keep the same silver Roomba with the matte finish, and keep the car and the other Roomba exactly the same from all angles, 100% unchanged as shown in the picture or from previous video generated above. Then generate this:`
   - For Mom & Viv:
     `Keep Mom, Viv, and Zoombot exactly the same from all angles, 100% unchanged as shown in the picture or from previous video generated above. Then generate this:`
3. **Pure Action, Slapstick & Mirror-Neuron Focus**:
   - Devote 100% of the prompt text to physical stunts (hydraulics, jumps, backflips, barrier squishes), comedic cause-and-effect props (bubble carwash, wipers, rubber duckies), and contagious toddler facial expressions (wide D-shaped laughing open mouths, closed joyful eyes, eye crinkles, winks, hands in the air shouting "WOOHOO!").

---

### 12.1 Muse Bridge Pipeline Architecture (`pipeline/muse_bridge.py`)
- **Protocol**: Writes job JSONs to `inbox/<job_id>.json`. Muse's worker generates up to 6 clips every 15 minutes, writes `outbox/<job_id>/<name>.mp4` plus `result.json`, and records a `snapshot_id` per clip.
- **Continuity & Chaining**: Submits one shot at a time in story order. Passes previous clip's `snapshot_id` as `resume_from_snapshot_id` to maintain character and set geometry.
- **Client Bug Workaround**: Resolves the bug in Muse's reference `client.py` (which exits prematurely on `"status": "partial"`) by polling until status is strictly `"done"` or `"failed"`.
- **Take Management & QA Order**: Downloads all takes to `pipeline/downloads/` first before evaluating QA. Evaluates technical check, character traits check, and continuity check sequentially.
- **Automated Take Selection**: If Take 1 is unclear (`needs_manual_review`) but Take 2 passes cleanly (`qa_passed`), Take 2 is automatically selected. Manual review is only requested when no take passes and at least one is unclear.
- **Pro Plan Execution & Zero Extra Charge (`pipeline/llm.py`)**:
  - Script writing and Vision/Continuity QA run through Claude Code CLI (`claude -p` with `--tools ""`) using your Pro plan subscription.
  - Automatically strips `ANTHROPIC_API_KEY` from subprocess environment to prevent accidental pay-per-token API charges.
  - Handles Pro usage limit pauses gracefully (`check_deferred`): downloaded takes are preserved and re-evaluated upon re-run without regenerating.
- **CLI Commands**:
  - `python pipeline/muse_bridge.py --episode <ep>` (runs automated bridge loop)
  - `python pipeline/muse_bridge.py approve <shot_id> --take <N>` (approves specific take & chains snapshot)
  - `python pipeline/muse_bridge.py reject <shot_id>` (rejects shot and triggers prompt retry)
  - `python pipeline/muse_bridge.py status --episode <ep>` (displays shot QA and snapshot chain table)
- **Compile Gate Protection**: `run_pipeline.py --episode <ep> --compile` strictly refuses to compile unless all shots are `qa_passed`.

---

## 13. Episode 6 Downbeat Alignment Matrix & Assembly Standards (`pipeline/assemble_ep006_supercool.py`)
- **Master Video Output**: `output/Episode 6/BlobbyWorld_Episode6_SuperCool_DirectorsCut_1080p.mp4` (155.62s / 2:35.62 @ 24fps 1080p stereo).
- **Saved Baseline Cut**: `output/Episode 6/BlobbyWorld_Episode6_SuperCool_DirectorsCut_1080p_v7_ALMOST_PERFECT_SAVED.mp4` (151.62s).
- **100% 16:9 Widescreen Mandate**: Full-bleed edge-to-edge 16:9 (`1920x1080`) with zero letterboxing or pillarboxing across all 21 micro-beats.
- **Narrative Logic & Character Improvements (v8 Director's Cut)**:
  1. **Breakfast Marshmallow Burn Precursor (0:24–0:29)**: Spliced `scene_flamewelp_burns_marshmallow_5s.mp4` (5.0s). Flamewhelp eagerly tries to help Viv toast his fluffy white marshmallow, puffs cheeks and blows fire (*WHOOSH!*), accidentally charring the marshmallow pitch black with grey smoke; Viv blinks in comical shock, and Flamewhelp clamps both paws over his mouth with a bashful apologetic giggle. Leads seamlessly into Viv tasting it and saying "bleh!" (`06-marshmallow-bleh.mp4`).
  2. **White Convertible Practice Escort (0:43–0:48)**: Mom, Viv, Astrid, and Flamewhelp drive alongside Roombas 54 & 45 in the white convertible smiling and waving as they practice on the speedway, before splashing into the mud puddle.
  3. **Single Clean Race Start (1:11–1:20)**: Eliminated confusing duplicate/false race starts. One single clean race launch (`race-begin.mp4`, 8.5s) where dozens of colorful competitor roombas (Green 88, Orange 07, Yellow 23, Blue 99, Purple 12) line the starting grid and surge forward together kicking up dust, before Turbo 54 and Bolt 45 take the lead alongside Purple 12.
  4. **3-Way Speedway Battle (1:20–1:25)**: Out in front of the pack, Purple 12 swerves aggressively to push 54 & 45 into the hay bales, but 54 & 45 skillfully dodge and draft past him laughing (`scene_battle_dodge_10s.mp4`, 5.0s).
  5. **Comical Villain Sabotage Fizzle (1:25–1:29)**: Grumplesnort leaps onto the speedway to sabotage the leaders, puffs balloon cheeks to blow fire, but only gets air and sparkles, comically fizzling (`villain -2.mp4`, 4.5s).
  6. **Astrid Giant Bubble Trap Bridge (1:29–1:34)**: Astrid swoops in and blows a giant iridescent bubble that envelops Grumplesnort in mid-air over the speedway (`scene_astrid_blows_bubble_trap_10s.mp4`, 5.0s). Grumple looks comically baffled inside the bubble floating upward, with Astrid smiling alongside.
  7. **Bubble Transport, Pop & Haystack Landing (1:34–1:46)**: Astrid and Flamewhelp push the floating bubble toward the haystack (`bubble-trap-push-10s`), Flamewhelp pops it with flame (`bubble-haystack-drop-10s-v4`), and Grumplesnort drops into the soft hay sneezing straw (`bubble-haystack-drop-10s-v2`).
  8. **True Villain Redemption & Fair Play Lesson (1:46–1:56)**: Spliced `scene_haystack_redemption_lesson_10s.mp4` (10.0s). Stuck in the hay crying for help, Astrid and Flamewhelp rescue Grumple, teach him sportsmanship ("Racing is about having fun and playing fair!"), and Grumple wipes a tear and gives them a warm high-five, genuinely reformed.
  9. **Grand Speedway Finish Line with Competitor Pack (1:56–2:06)**: Spliced `scene_finish_line_pack_victory_10s.mp4` (10.0s). Roombas 54 and 45 cross the checkered line neck-and-neck in a photo-finish tie, with the entire pack of competitor roombas crossing right behind them under blasting confetti cannons and cheering stadium crowds.
- **Curated 21 Micro-Beats Manifest**:
  1. `0:00 - 0:05` (5.04s): **Official Channel Intro** (`intro_master.mp4`). Mom, Viv, Zoombot wave hello with brand chime.
  2. `0:05 - 0:14` (9.50s): **Act 1: Grumplesnort Morning Wake** (`grumple-intro-20s.mp4`). Wakes up yawning in the warm morning sun.
  3. `0:14 - 0:24` (9.50s): **Astrid & Flamewhelp Meadow Snuggle** (`01-bubble-hook.mp4`). Cute baby dragons wake up and snuggle.
  4. `0:24 - 0:29` (5.00s): **Breakfast Precursor: Accidental Marshmallow Charring** (`scene_flamewelp_burns_marshmallow_5s.mp4`). Flamewhelp blows fire, accidentally chars white marshmallow black; bashful giggle, Viv's shocked blink.
  5. `0:29 - 0:38` (9.50s): **Burnt Marshmallow Gag & Bleh Face** (`06-marshmallow-bleh.mp4`). Viv tastes charred marshmallow, says "bleh!", Astrid chuckles, Roombas offer fresh marshmallows.
  6. `0:38 - 0:48` (9.50s): **Pre-Race Practice Session Callout** (`practice-lap-10s-v5`). Roombas 54 & 45 weave through slalom cones.
  7. `0:48 - 0:53` (5.00s): **White Convertible Practice Escort** (`car-role-transport-10s-v2`). Mom, Viv, and dragons wave hi from convertible alongside practicing roombas.
  8. `0:53 - 1:02` (9.50s): **Mud Puddle Practice Splat** (`03-mud-splat.mp4`). Roombas slide through mud puddle.
  9. `1:02 - 1:11` (9.50s): **Pre-Race Carwash Clean Up** (`carwash-scene-v3`). Soapy bubbles and spinning brushes clean Roombas sparkling clean.
  10. `1:11 - 1:20` (9.50s): **Pre-Race Villain Scheme & Track Launch** (`villain -1.mp4`). Grumplesnort whispers secret orders to Roomba #12 with background pack warming up, single chuckle, Roomba #12 revs onto track.
  11. `1:20 - 1:29` (8.50s): **Act 2: Grand Speedway Race Blast-Off with Full Pack** (`race-begin.mp4`). Dozens of competitor roombas launch from grid together in kicking dust; Roombas 54 & 45 take the lead alongside Purple 12!
  12. `1:29 - 1:34` (5.00s): **3-Way Speedway Battle & Hay Bale Dodge** (`scene_battle_dodge_10s.mp4`). Roomba #12 tries to veer Roombas into hay bales; 54 & 45 dodge cleanly on track.
  13. `1:34 - 1:38` (4.50s): **Villain Sabotage Attempt & Comical Fizzle** (`villain -2.mp4`). Grumplesnort tries fire sabotage behind roombas on track, gets only air/sparkles, comically fizzles!
  14. `1:38 - 1:43` (5.00s): **Astrid Giant Bubble Trap** (`scene_astrid_blows_bubble_trap_10s.mp4`). Astrid swoops in and blows giant iridescent bubble, trapping Grumple floating upward over the speedway!
  15. `1:43 - 1:47` (4.00s): **Bubble Trap & Speedway Push** (`bubble-trap-push-10s`). Astrid and Flamewhelp push floating bubble toward haystack.
  16. `1:47 - 1:50` (2.50s): **Bubble Over Haystack & Fire Pop** (`bubble-haystack-drop-10s-v4`). Inside bubble over hay, Flamewhelp pops it with flame!
  17. `1:50 - 1:55` (5.50s): **Haystack Drop & Sneeze Gag** (`bubble-haystack-drop-10s-v2`). Drops into soft hay, sneezes straw, dragons laugh.
  18. `1:55 - 2:05` (10.00s): **Act 3: Haystack Rescue & Fair Play Lesson** (`scene_haystack_redemption_lesson_10s.mp4`). Stuck Grumple calls for help, dragons rescue him, teach fair play, Grumple reforms warmly!
  19. `2:05 - 2:15` (10.00s): **Grand Speedway Finish Line Victory with Pack** (`scene_finish_line_pack_victory_10s.mp4`). 54 and 45 cross together in photo-finish tie, full competitor pack right behind, confetti cannons & cheering crowd!
  20. `2:15 - 2:25` (9.50s): **"We All Win" Celebratory Finale** (`12-we-all-win.mp4`). Joyous dance, bubbles, and balloons.
  21. `2:25 - 2:35` (9.50s): **Scenic Drive Home** (`ending.mp4`). Mom, Viv, and dragons cruising home with gentle 1.5s outro fade-to-black.

---

## 14. Episode 6 True Final Master Cut with Synchronized Gemini Soundtrack & Dialogue Pauses (`output/Episode 6/BlobbyWorld_Episode6_True_Final_Master_1080p.mp4`)
- **Official Gemini Soundtrack**: `Blobby World Speedway` (`output/Episode 6/ep006_official_gemini_soundtrack.wav`), generated via Gemini's "Create music" model from user link `https://share.gemini.google/xn1adFaohcTE`.
  - **Album**: *Trophies and Candy Canes* | **Genre**: Kids Pop / Disney Musical Theatre.
  - **Cover Art**: Embedded 1024x1024 retro cartoon album cover featuring Astrid, pastel blobs, roombas, and rainbow speedway.
- **Master Video Specifications**:
  - **File**: `output/Episode 6/BlobbyWorld_Episode6_True_Final_Master_1080p.mp4` (210.24 MB).
  - **Duration**: `00:02:35.58` (155.58s / 3,734 frames @ 24fps).
  - **Resolution & Aspect**: Full-bleed edge-to-edge `1920x1080` (16:9 widescreen).
  - **Codec & Pixel Format**: `libx264` High Profile Level 4.1, `yuv420p` progressive (universal Windows Media Player, iOS, Android, and YouTube playback).
  - **Audio Format**: AAC-LC stereo, 48,000 Hz @ 248 kb/s.
- **Narrative Audio Synchronization & Dialogue Stems**:
  1. `0:00 - 0:05`: Official brand hook chime (`intro_master.mp4`).
  2. `0:05 - 0:29`: Song Part 1 begins with morning wake-up and baby dragon snuggles.
  3. `0:29 - 0:34`: Marshmallow taste test, song ducks smoothly for Viv's comedic *"Bleh!"* dialogue.
  4. `0:38 - 0:72`: Roombas revving, slalom practice, convertible escort, mud puddle splat, and soapy carwash.
  5. `1:12 - 1:21` (71.0s - 81.5s): **Villain Scheme Dialogue Bed**: The continuous song smoothly dips down into a low background cushion (-16.5 dB) so Grumplesnort's scheming whisper and laugh (*"Over there, that's our target! Hehehe..."*) are crystal clear without interrupting the musical momentum.
  6. `1:22` (81.54s): **Speedway Blast-Off Swell**: Song naturally swells back to full volume as the overhead starting lights turn green and the competitor pack roars across the dirt speedway.
  7. `1:29 - 1:55`: 3-way speedway battle, villain fizzle, Astrid bubble trap, bubble transport, pop, and haystack drop with straw sneeze.
  8. `1:56 - 2:06` (115.5s - 126.0s): **Haystack Redemption Lesson**: Continuous song smoothly cushions down (-15 dB) so Grumplesnort's cry for help, dragons' rescue, and fair play lesson are intimate and intelligible, then swells into the finish line triumph.
  9. `2:06 - 2:16`: Finish line triumph with competitor pack crossing under confetti cannons (*"Wave the chequered flag high up in the air! Victory is sweet when we're playing so fair!"*).
  10. `2:16 - 2:35.58`: "We All Win" celebration and scenic drive home into the sunset, with gentle 2.0s audio/video fade-to-black resolution.
- **Pipeline Script**: [`assemble_ep006_continuous_ducking.py`](assemble_ep006_continuous_ducking.py).

---

## 15. Episode 6 Disney World-Class Master Cut with Native Sung Dialogues (`BlobbyWorld_Episode6_DisneyMaster_1080p.mp4`)
- **Official All-In-One Musical Soundtrack**: `ep006_gemini_track3_musical.wav` (155.55s / 02:35.55 @ 48kHz stereo, -11.1 LUFS), generated via Gemini's musical creation engine from user shared link `https://share.gemini.google/bUUgPPkb2mqx`.
  - **Musical Format**: Disney / Pixar theatrical musical where dialogues are natively sung in key (Grumplesnort whispering orders to Roomba 12, Viv's "Bleh!", Astrid's bubble callout, haystack rescue lesson).
  - **Zero Dropouts / Continuous Flow**: Continuous audio stream across all 155.55s with zero artificial step ducking or volume dropouts.
- **Master Video Specifications**:
  - **Local Laptop Master**: `C:\Users\movov\Videos\BlobbyWorld\output\Episode 6\BlobbyWorld_Episode6_DisneyMaster_1080p.mp4` (197.94 MB).
  - **Chat Preview (720p)**: `C:\Users\movov\.gemini\antigravity\brain\f1e4ec37-170a-4a1a-b822-0cf6071ddfe5\BlobbyWorld_Episode6_Master_Preview.mp4` (55.25 MB).
  - **Duration**: `00:02:35.55` (155.55s / 3,733 frames @ 24fps).
  - **Resolution**: Edge-to-edge full-bleed `1920x1080` (16:9 widescreen).
  - **Codec**: `libx264` High Profile Level 4.1, `yuv420p` progressive.
- **Disney Audio Mixing Hierarchy**:
  - **Hero Musical Soundtrack**: Full volume (weight 1.0, volume 0.95) with crystal-clear vocal intelligibility.
  - **Ambient Visual Sound Effects**: Native video track sound effects (marshmallow flame sizzle, bubble pop, straw sneeze, tire squeaks, confetti) tucked gently underneath at -16.5 dB (weight 0.2, volume 0.15) to heighten physical comedy without competing with the musical song.
  - **Ending Resolution**: Smooth 2.0s audio/video cinematic fade-to-black resolution from 153.5s to 155.5s on the fading final chord.
- **Pipeline Script**: [`pipeline/assemble_ep006_disney_master.py`](pipeline/assemble_ep006_disney_master.py).
- **Official Live YouTube Release**: [https://youtu.be/R9zIf2NyD1U](https://youtu.be/R9zIf2NyD1U)
- **Official Channel Playlist**: Added to `Blobby World Songs & Freeze Dances for Kids` (`PLfzRdkqjvvw0`).
- **Official Episode 6 Promotional Shorts Triad (Live)**:
  1. **Short 1 (Race Surge & Launch)**: [https://youtube.com/shorts/sJwQHnAQlEk](https://youtube.com/shorts/sJwQHnAQlEk)
  2. **Short 2 (Giant Bubble Trap Challenge)**: [https://youtube.com/shorts/kHfOkllm01U](https://youtube.com/shorts/kHfOkllm01U)
  3. **Short 3 (Marshmallow Fire Gag & Bleh!)**: [https://youtube.com/shorts/HHHgxgszPyA](https://youtube.com/shorts/HHHgxgszPyA)
- **Automated Shorts Extraction Script**: [`pipeline/build_and_upload_ep006_shorts.py`](pipeline/build_and_upload_ep006_shorts.py) (auto-triggered by [`pipeline/upload_ep006_master.py`](pipeline/upload_ep006_master.py)).

---

## 16. Universal 1M+ Views Formula: Disney-Grade Production & Fast-Launch Blueprint (HARD MANDATE)

### 16.1 The Core Revelation: Music-First Theatrical Formulations
1. **Never Separate Dialogues From Songs in Children's Musical Episodes**:
   - Applying artificial digital ducking (cutting down track volume by 13 dB or pausing BGM for dialogue) creates jarring silence gaps and breaks toddler attention retention.
   - **The Musical-In-Key Rule**: All character dialogues (villain whispers, comedic reactions like "Bleh!", hero dragon shouts, redemption lessons) MUST be integrated natively into the song composition as sung lines or rhythmically synchronized speech in key.
   - **Continuous High-Energy Wall**: Songs must play continuously from second 0 to second 155 with zero dropouts, powering toddler mirror neurons and physical dancing loops.

### 16.2 1:1 Micro-Beat Downbeat Synchronization Standards
Visual cuts and physical stunts must occur strictly on musical downbeats and lyrical action punchlines:
- **0:00 - 0:05**: Official channel brand chime & wave hello.
- **0:05 - 0:24**: Morning wake-up chord & cute dragon cuddle establishing peaceful status quo.
- **0:24 - 0:38**: First 5-second slapstick surprise (Flamewhelp marshmallow flame burn -> comical "Bleh!" taste test).
- **0:38 - 1:11**: High-energy vehicle training (slalom cones, convertible escort, mud puddle splat, bubbly carwash).
- **1:11 - 1:21**: Villain scheme beat in minor key (Grumplesnort whispering orders to Roomba #12 with competitor pack warming up).
- **1:22**: "3, 2, 1, LET'S GO!" major chord drum blast (Grand speedway starting grid launch with full colorful competitor pack).
- **1:30 - 1:38**: Mid-race conflict & comedic sabotage fizzle (3-way battle down straightaway, villain fire sneeze fizzle).
- **1:38 - 1:55**: Hero stunt & physical comedy (giant iridescent bubble trap, bubble transport, flame pop, haystack drop, straw sneeze).
- **1:56 - 2:06**: Moral redemption arc (stuck dragon rescue, fair-play sportsmanship lesson, sincere high-five).
- **2:07 - 2:16**: Finish line triumph (photo-finish tie under exploding confetti cannons and cheering stadium pack).
- **2:16 - 2:35**: Celebratory dance finale ("We All Win") and scenic sunset cruise home with gentle 2.0s cinematic audio/video fade-out.

### 16.3 The Disney Sound Mixing Hierarchy
- **Level 1 (The Hero): Original Musical Soundtrack**:
  - Normalized to **-11.0 to -14.0 LUFS** (radio/streaming broadcast target).
  - Mixed at **volume 0.95 (weight 1.0)** with zero step-ducking.
- **Level 2 (Tactile Under-Bed): Ambient Visual Sound Effects**:
  - Mixed gently at **-16.5 dB (volume 0.15, weight 0.2)**.
  - Heightens cartoon realism (marshmallow flame sizzle, bubble pop, straw sneeze, tire screeches, finish line confetti) without masking vocals.
- **Level 3 (Cinematic Resolution)**:
  - Both audio and video conclude with an aligned 2.0s fade-to-black resolution on the fading musical chord.

### 16.4 Rapid YouTube Launch Protocol (1M+ Target)
1. **Thumbnail Formula**:
   - 1080p high-contrast shot with vibrant colors, expressive cartoon eyes, and dramatic action (e.g. `thumbnail_starting_grid.jpg` showing the rainbow Roomba pack surging forward).
   - Zero low-contrast dark frames, zero blurry movement.
2. **Title & SEO Metadata**:
   - Structure: `[Action Hook Emoji] [Core Vehicle/Toy Topic] + [Secondary Magic Stunt] | Blobby World Ep #`
   - Include full lyrical chapter timestamps in the YouTube description for algorithmic search indexing.
   - Categorization: Category `27` (Education), `selfDeclaredMadeForKids: True`.
3. **The Shorts Promotional Triad**:
   - Extract 3 vertical 9:16 Shorts immediately upon master release:
     1. High-Kinetic Vehicle Action Gag (Starting grid surge & 3-way battle).
     2. Musical Freeze Dance / Bubble Trap Challenge (Astrid giant bubble trap).
     3. Toddler Slapstick Comedy (Flamewhelp marshmallow toast & Viv "Bleh!").



---

## 17. Generalized Packaging & YouTube Publishing Pipeline (`pipeline/package_episode.py`, `pipeline/publish_episode.py`)
1. **Shot Times Tracking (`shot_times.json`)**:
   - During `stage_compile`, clip durations and start/end timestamps are recorded into `pipeline/episodes/<ep>/shot_times.json` via ffprobe duration probing without invoking `subprocess.run` multiple times.
2. **YouTube Chapter Architecture**:
   - Chapter 1 MUST start strictly at `00:00`.
   - Minimum of 3 indexed chapters with at least 10-second intervals between successive markers.
   - Formatted into episode description under `CHAPTERS:` for YouTube indexing.
3. **AI-Driven High-CTR Thumbnail Engine**:
   - Extracts 3 candidate frames from compiled episode.
   - Prompts Claude Code Pro (`llm.call_llm`) with candidate frame image paths to pick the most expressive frame and choose text placement (`"top"` or `"bottom"`) so character faces are never obscured.
   - Renders 1280x720 JPEG with bold yellow typography (`#FFE600`), thick black stroke (stroke width 6), strictly under YouTube's 2MB limit.
4. **Vertical Shorts Engine (Zero-Cropping Blurred Backdrop & Timebase Normalization)**:
   - Produces 3 vertical 9:16 Shorts (1080x1920) under 60 seconds with 1.2s snappy hook (`intro_snappy_hook.mp4`).
   - Zero cropping: combines blurred background layer (`boxblur=20:20`) with centered uncropped 16:9 foreground.
   - Enforces matching framerate and timebase (`fps=30,settb=AVTB`) before crossfade to eliminate FFmpeg timebase mismatch errors.
5. **Publishing Safeguards & Step Idempotency (`publish_episode.py`)**:
   - Telegram approval gate dispatches interactive review message with thumbnail and `[🚀 GO - Publish]` / `[🗑️ Discard]` buttons; only `TELEGRAM_CHAT_ID` authorized.
   - Step-by-step state persisted in `publish_state.json` allowing clean resume and crash recovery without duplicate video uploads.
   - YouTube declarations: `selfDeclaredMadeForKids: True` and `containsSyntheticMedia: True` (Education Category 27).
   - Custom thumbnail upload tolerance: gracefully catches unverified channel restrictions without failing the video release.
   - Channel playlist loop: automatically adds published episode to `Blobby World Songs & Freeze Dances for Kids`.
   - Daily Shorts release: schedules 3 Shorts spaced 24 hours apart.
6. **Test Coverage**: 181/181 passing tests across full regression and unit test suites.

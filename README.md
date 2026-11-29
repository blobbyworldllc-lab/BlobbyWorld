# Faceless explainer channel (space and astronomy)

Videos are written, reviewed, made and checked by code and AI agents. No one records, draws or edits.

| Step | What does it | Free? |
|---|---|---|
| Topic | Writer agent proposes 8 ideas; reviewer agent rejects anything close to the last 30 videos and picks one | Gemini API free tier |
| Script | Writer researches with web search, writes scenes with a source for every claim | same |
| Review | Separate reviewer scores 7 rubric items (accuracy, hook, structure, originality, visuals, policy, language); below 8 on any, or under 8.5 average, it lists fixes and the writer rewrites (up to 4 rounds); never passing means no video that week | same |
| Fact gate | Every number taken from live data is re-tested in code against the NASA Exoplanet Archive before rendering | free, no key |
| Voice | Kokoro-82M, open model (Apache-2.0), runs on the CPU | free |
| Pictures | NASA Image and Video Library (photos and clips, credited), charts drawn from live NASA data, code-drawn diagrams, number and chapter cards | free, no key |
| Music | Ambient pad made by code | free |
| Video | ffmpeg on GitHub Actions: 1920x1080 long video + 1080x1920 Short, burned-in captions, chapters, sources and picture credits in the description | free minutes |
| Final check | Reviewer looks at a sheet of 16 frames + stats; must pass before upload | free tier |
| Upload | Private only, marked as containing AI material; needs the channel's sign-in secret | free |

Run one script: `python explainer/make_video.py build --script channel/scripts/ep001.json --out out`
Weekly run: `.github/workflows/weekly.yml` (off until repo variable `EXPLAINER_ENABLED=true`).
Secrets: `GEMINI_API_KEY` (or `ANTHROPIC_API_KEY` + variable `CLAUDE_MODEL`), `EXPLAINER_YT_TOKEN_JSON` once the channel exists.

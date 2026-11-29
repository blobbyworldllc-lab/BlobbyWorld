# Weekly YouTube batch (GitHub Actions)

Every Sunday at 6 AM New York time a GitHub Actions runner builds that week's batch from finished songs and
uploads it to YouTube **private, made for kids**. Nothing goes public until the owner
approves the week and runs `release`.

## How it fits together

| Where | What it does |
|---|---|
| Laptop | Makes new songs (Muse, Claude CLI, ChatGPT bridge), then `python pipeline/push_media.py song <slug> <master.mp4>` |
| GitHub release `media` | Holds the finished files (private repo) |
| `weekly_batch_gha.yml` | Sunday 6 AM ET on a GitHub-hosted runner (nothing runs on the Oracle VM): downloads the media release, renders, uploads private, saves `state/`; by hand: `status`, `dry-run`, `run`, or `release`; posts the output as an issue |

## One-time setup

1. The YouTube sign-in is the repo secret `YT_TOKEN_JSON` (or `YOUTUBE_TOKEN_JSON`, which the
   analytics workflow uses, when `YT_TOKEN_JSON` is not set). If YouTube ever says the sign-in
   expired, on the laptop:

   ```
   cd C:\Users\movov\Videos\BlobbyWorld
   python blobby_pipeline\auth_youtube.py
   gh secret set YT_TOKEN_JSON -R blobbyworldllc-lab/BlobbyWorld < blobby_pipeline\token.json
   gh secret set YOUTUBE_TOKEN_JSON -R blobbyworldllc-lab/BlobbyWorld < blobby_pipeline\token.json
   ```

2. Telegram report: repo secrets `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` (the issue is posted either way).
3. Push the finished songs once (slugs are in `pipeline/weekly_plan.json`), for example:

   ```
   python pipeline\push_media.py song zoom-around-the-room "output\Episode 3\master.mp4"
   python pipeline\push_media.py list
   ```

## Length: 25 to 40 minutes

Each compilation plays the week's songs, each one sung and then as a sing-along with the
words on screen. If that comes to less than 25 minutes, more songs are added from the week's
`fill` list in `pipeline/weekly_plan.json`, then from the rest of the library, then the new
song once more. Nothing is added past 40 minutes, and a later week's new song is never used
early. With about 2 minutes a song, 6 songs sung plus sing-along is about 24 minutes, so most
weeks add one or two songs.

The sing-along words are heard from each song the first time it is used (faster-whisper on
the VM, free) and kept as `song--<slug>.auto.srt`. To fix a song's words, push a corrected
file and it wins over the automatic one:

```
python pipeline\push_media.py song zoom-around-the-room zoom-around-the-room.srt
```

## Releasing a week

After checking the private videos in YouTube Studio, run **VM weekly batch** with
`action=release`, the week number and `approved_by`. Only then do that week's videos go public.

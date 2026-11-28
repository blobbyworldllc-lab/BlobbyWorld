# Weekly YouTube batch on the VM

Every Sunday at 6 AM New York time the VM builds that week's batch from finished songs and
uploads it to YouTube **private, made for kids**. Nothing goes public until the owner
approves the week and runs `release`.

## How it fits together

| Where | What it does |
|---|---|
| Laptop | Makes new songs (Muse, Claude CLI, ChatGPT bridge), then `python pipeline/push_media.py song <slug> <master.mp4>` |
| GitHub release `media` | Holds the finished files (private repo) |
| `deploy_vm.yml` | On push to main and every Saturday: deploys the code, copies new media to the VM, installs the cron job |
| VM cron `50-blobbyworld.cron` | Sunday 6 AM ET: `pipeline/weekly_run.py run` |
| `weekly_run.py` | Picks the week from `pipeline/weekly_plan.json`, uploads the new song, its Shorts and a compilation, all private, writes `reports/week<N>.md` and sends it to Telegram |
| `vm_weekly_batch.yml` | By hand: `status`, `dry-run`, `run`, or `release` an approved week; posts the output as an issue |

## One-time setup

1. Repo secrets (Settings > Secrets and variables > Actions), same values as the other VM repos:
   `VIJAY_VM_HOST`, `VIJAY_VM_SSH_KEY`.
2. `YOUTUBE_TOKEN_JSON` is already set (the analytics workflow uses it). The first deploy copies
   it to the VM. If YouTube ever says the sign-in expired, on the laptop:

   ```
   cd C:\Users\movov\Videos\BlobbyWorld
   python blobby_pipeline\auth_youtube.py
   gh secret set YOUTUBE_TOKEN_JSON -R blobbyworldllc-lab/BlobbyWorld < blobby_pipeline\token.json
   ```

   then run **Deploy weekly run to the VM** with `replace_token` ticked.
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

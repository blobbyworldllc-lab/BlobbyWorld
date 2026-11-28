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

## Releasing a week

After checking the private videos in YouTube Studio, run **VM weekly batch** with
`action=release`, the week number and `approved_by`. Only then do that week's videos go public.

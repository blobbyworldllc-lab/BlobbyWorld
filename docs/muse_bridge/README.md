# Muse Bridge Reference Specification & Architecture

This folder stores Muse's original bridge protocol files, schemas, and notes.

## Protocol Summary
1. **Inbox / Outbox Contract**:
   - The pipeline submits jobs to `inbox/<job_id>.json`.
   - Muse's background worker wakes up every 15 minutes, processes up to 6 clips per cycle, and writes generated video files and `result.json` to `outbox/<job_id>/`.
2. **Result Schema**:
   ```json
   {
     "status": "partial" | "done" | "failed",
     "clips": [
       {
         "name": "take_1",
         "file": "take_1.mp4",
         "snapshot_id": "snap_987654321",
         "error": null
       }
     ]
   }
   ```
3. **Known Bug in Muse's `client.py`**:
   - Muse's original `client.py` exits `wait()` as soon as `result.json` exists on disk.
   - For multi-take jobs or multi-shot runs that span multiple 15-minute cycles, `result.json` is initially written with `"status": "partial"`.
   - The Blobby World bridge driver (`pipeline/muse_bridge.py`) patches this by waiting until status is strictly `"done"` or `"failed"`.

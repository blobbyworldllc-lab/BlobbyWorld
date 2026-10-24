#!/usr/bin/env python3
"""Client for the Muse video bridge.

Submit a job to the queue and poll for its result.

Usage:
    python3 client.py submit --prompt "A robot waves hello" --name scene1
    python3 client.py submit --job job.json
    python3 client.py wait <job_id> [--timeout 1800]

The queue lives in BRIDGE_DIR (default: ~/workspace/video-bridge).
If your code runs on another machine, sync inbox/ and outbox/ to that
machine (rsync / git) and point BRIDGE_DIR at the synced copy.
"""
import argparse
import json
import os
import sys
import time
import uuid

BRIDGE_DIR = os.environ.get(
    "VIDEO_BRIDGE_DIR",
    os.path.expanduser("~/workspace/video-bridge"),
)


def _job_id():
    return "job-" + uuid.uuid4().hex[:12]


def submit(prompt=None, name="scene1", images=None, job_file=None,
           character_bible=None):
    inbox = os.path.join(BRIDGE_DIR, "inbox")
    os.makedirs(inbox, exist_ok=True)
    if job_file:
        with open(job_file) as f:
            job = json.load(f)
        job_id = job.get("job_id") or _job_id()
        job["job_id"] = job_id
    else:
        job_id = _job_id()
        job = {
            "job_id": job_id,
            "clips": [{"name": name, "prompt": prompt,
                       "images": images or [],
                       "resume_from_snapshot_id": None}],
        }
        if character_bible:
            job["character_bible"] = character_bible
    path = os.path.join(inbox, job_id + ".json")
    with open(path, "w") as f:
        json.dump(job, f, indent=2)
    print(job_id)
    return job_id


def wait(job_id, timeout=1800, interval=30):
    result_path = os.path.join(BRIDGE_DIR, "outbox", job_id, "result.json")
    deadline = time.time() + timeout
    while time.time() < deadline:
        if os.path.exists(result_path):
            with open(result_path) as f:
                result = json.load(f)
            print(json.dumps(result, indent=2))
            return result
        time.sleep(interval)
    print(f"timed out waiting for {job_id}", file=sys.stderr)
    return None


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("submit")
    s.add_argument("--prompt")
    s.add_argument("--name", default="scene1")
    s.add_argument("--images", nargs="*", default=[])
    s.add_argument("--job")
    s.add_argument("--character-bible")

    w = sub.add_parser("wait")
    w.add_argument("job_id")
    w.add_argument("--timeout", type=int, default=1800)

    args = ap.parse_args()
    if args.cmd == "submit":
        submit(prompt=args.prompt, name=args.name, images=args.images,
               job_file=args.job, character_bible=args.character_bible)
    else:
        wait(args.job_id, timeout=args.timeout)


if __name__ == "__main__":
    main()

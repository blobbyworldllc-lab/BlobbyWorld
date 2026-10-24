import time
import subprocess
from pathlib import Path

token_path = Path(__file__).resolve().parent.parent / "blobby_pipeline" / "token.json"
old_mtime = token_path.stat().st_mtime if token_path.exists() else 0

print("Waiting indefinitely for YouTube OAuth authorization to complete...", flush=True)

# Poll continuously for token update (checks every 2 seconds)
while True:
    if token_path.exists():
        new_mtime = token_path.stat().st_mtime
        if new_mtime > old_mtime:
            print("[+] New token detected! Launching YouTube upload...", flush=True)
            time.sleep(1)
            res = subprocess.run(["python", "-u", r"pipeline\upload_ep006_master.py"])
            print(f"[+] Upload process completed with exit code {res.returncode}", flush=True)
            break
    time.sleep(2)

"""
Muse AI Video Generation Bridge Client (Original Version from Muse)

NOTE: This is Muse's original reference client code preserved for reference.
KNOWN BUG: In `wait()`, the code checks `result_file.exists()` and immediately
reads and returns the result dictionary. However, when a job spans multiple 15-minute
worker runs, the worker writes `result.json` with `"status": "partial"`.
This client returns immediately on "partial", causing premature termination.

Our pipeline driver in `pipeline/muse_bridge.py` fixes this by polling until
the job status is definitively "done" or "failed".
"""

import json
import time
from pathlib import Path


class MuseClient:
    def __init__(self, bridge_dir: str | Path):
        self.bridge_dir = Path(bridge_dir)
        self.inbox_dir = self.bridge_dir / "inbox"
        self.outbox_dir = self.bridge_dir / "outbox"
        self.inbox_dir.mkdir(parents=True, exist_ok=True)
        self.outbox_dir.mkdir(parents=True, exist_ok=True)

    def submit(self, job_id: str, payload: dict) -> Path:
        """Submit a job JSON to inbox/."""
        job_file = self.inbox_dir / f"{job_id}.json"
        job_file.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return job_file

    def wait(self, job_id: str, poll_interval: float = 10.0, timeout: float = 3600.0) -> dict:
        """
        Poll outbox/<job_id>/result.json until it appears.

        [BUG RECORDED HERE]:
        This returns the instant result.json appears, even if data["status"] == "partial".
        """
        job_outbox = self.outbox_dir / job_id
        result_file = job_outbox / "result.json"
        deadline = time.time() + timeout

        while time.time() < deadline:
            if result_file.exists():
                try:
                    data = json.loads(result_file.read_text(encoding="utf-8"))
                    # BUG: Returns immediately, ignoring status == "partial"!
                    return data
                except json.JSONDecodeError:
                    pass
            time.sleep(poll_interval)

        raise TimeoutError(f"Job {job_id} timed out waiting for results after {timeout}s")

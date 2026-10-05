"""
budget_guard.py — Permanent Budget & Credit Protection Guard
Enforces a 100% Free-Tier Architecture, prevents accidental credit burn,
and sets hard daily execution ceilings.
"""

import os
import json
import datetime
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
TRACKER_FILE = SCRIPT_DIR / "workspace" / "budget_tracker.json"

# Budget Constraints
DEFAULT_DAILY_JOB_CAP = 10       # Max automated video generations per day
MAX_SCENES_PER_EPISODE = 4       # Hard ceiling on scenes per episode
FREE_TIER_COST_PER_JOB = 0.00    # Always $0 under the Free Architecture

def _load_tracker() -> dict:
    today_str = datetime.date.today().isoformat()
    if TRACKER_FILE.exists():
        try:
            with open(TRACKER_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if data.get("date") == today_str:
                    return data
        except Exception:
            pass
    return {"date": today_str, "jobs_count": 0, "total_cost_usd": 0.0}

def _save_tracker(data: dict):
    TRACKER_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(TRACKER_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)

def check_budget_preflight(max_daily_jobs: int = DEFAULT_DAILY_JOB_CAP):
    """
    Mandatory pre-flight check before any generation starts.
    Verifies that the daily generation budget has not been exceeded.
    """
    tracker = _load_tracker()
    jobs_today = tracker["jobs_count"]

    print("\n💰 Running Permanent Budget & Credit Pre-Flight Check...")
    print(f"   Architecture Mode : 100% FREE / ZERO-COST ($0.00)")
    print(f"   Jobs Run Today    : {jobs_today}/{max_daily_jobs}")
    print(f"   Est. Daily Cost   : ${tracker.get('total_cost_usd', 0.0):.2f}")

    if jobs_today >= max_daily_jobs:
        raise RuntimeError(
            f"⛔ BUDGET GUARD TRIGGERED: Daily job cap ({max_daily_jobs}) reached for today ({tracker['date']}). "
            f"Generation stopped to prevent quota starvation. Resets tomorrow."
        )

    print("✅ Budget Check PASSED — Safe to proceed with $0 cost.\n")
    return True

def record_job_completion():
    """Records a completed job in the daily budget ledger."""
    tracker = _load_tracker()
    tracker["jobs_count"] += 1
    tracker["total_cost_usd"] += FREE_TIER_COST_PER_JOB
    _save_tracker(tracker)
    print(f"📊 Budget Ledger Updated: {tracker['jobs_count']} jobs completed today.")

def get_budget_status() -> dict:
    return _load_tracker()

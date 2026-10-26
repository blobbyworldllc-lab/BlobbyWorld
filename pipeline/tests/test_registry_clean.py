"""The tracked Muse account registry must be the owner's real setup, never test debris."""

import json
import sys
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

TEMP_MARKERS = ("\\temp\\", "/tmp/", "muse_bridge_", "pytest-of-", "tmpdir")


class TestRegistryIsReal(unittest.TestCase):
    def test_no_account_points_at_a_temp_folder(self):
        # ep007, 2026-10-26: a committed registry of test accounts (temp dirs) made the bridge switch
        # to an account nobody serves; the run waited 180 minutes for a job that could never finish.
        registry = BASE / "muse_accounts.json"
        if not registry.exists():
            return
        for acct in json.loads(registry.read_text(encoding="utf-8-sig")).get("accounts", []):
            where = acct["bridge_dir"].lower()
            self.assertFalse(any(m in where for m in TEMP_MARKERS),
                             f"account {acct['name']!r} points at a temp folder: {acct['bridge_dir']}")


if __name__ == "__main__":
    unittest.main()

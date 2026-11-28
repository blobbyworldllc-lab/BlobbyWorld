"""muse_accounts.py: several Muse accounts, switched by usage."""

import json
import os
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))

import muse_accounts as ma  # noqa: E402


def register(*rows, switch_at=90):
    ma.REGISTRY.write_text(json.dumps({"switch_at_percent": switch_at, "accounts": list(rows)}))


def acct(name, **kw):
    return {"name": name, "bridge_dir": f"/tmp/bridge-{name}", **kw}


class TestAccounts(unittest.TestCase):
    def setUp(self):
        self._env = mock.patch.dict(os.environ)
        self._env.start()
        os.environ.pop("VIDEO_BRIDGE_DIR", None)
        self.addCleanup(self._env.stop)

    def test_nothing_registered_keeps_the_one_bridge_the_config_always_had(self):
        names = [a.name for a in ma.accounts()]
        self.assertEqual(names, ["main"])
        self.assertEqual(ma.choose().name, "main")

    def test_video_bridge_dir_pins_one_bridge_and_switching_is_off(self):
        register(acct("a"), acct("b"))
        os.environ["VIDEO_BRIDGE_DIR"] = "/tmp/pinned"
        self.assertEqual([a.name for a in ma.accounts()], ["env"])

    def test_keeps_the_current_account_until_it_reaches_the_switch_point(self):
        register(acct("a", takes_limit=10), acct("b", takes_limit=10))
        self.assertEqual(ma.choose().name, "a")
        ma.record_takes("a", 8)                       # 80%
        self.assertEqual(ma.choose().name, "a")
        ma.record_takes("a", 1)                       # 90%
        self.assertEqual(ma.choose().name, "b")
        self.assertEqual(ma.current_name(), "b")
        self.assertEqual(ma.choose().name, "b", "sticky once switched")

    def test_switches_to_the_least_used_other_account(self):
        register(acct("a", takes_limit=10), acct("b", takes_limit=10), acct("c", takes_limit=10))
        ma.record_takes("a", 10)
        ma.record_takes("b", 6)
        ma.record_takes("c", 2)
        self.assertEqual(ma.choose().name, "c")

    def test_muse_own_report_counts_and_the_higher_number_wins(self):
        register(acct("a", takes_limit=100), acct("b"))
        ma.record_takes("a", 10)                                   # our count: 10%
        ma.record_report("a", {"percent_used": 91, "remaining": "9 credits"})
        self.assertEqual(ma.percent_used(ma.get("a")), 91.0)
        self.assertEqual(ma.choose().name, "b")

    def test_a_stale_report_is_ignored(self):
        register(acct("a"))
        ma.record_report("a", {"percent_used": 95})
        later = datetime.now(timezone.utc) + timedelta(hours=ma.REPORT_FRESH_HOURS + 1)
        self.assertIsNone(ma.percent_used(ma.get("a"), later))

    def test_nonsense_reports_are_ignored(self):
        register(acct("a"))
        for bad in (None, "lots", {"percent_used": "n/a"}, {}):
            self.assertIsNone(ma.record_report("a", bad))
        self.assertIsNone(ma.percent_used(ma.get("a")), "no information is shown as unknown")

    def test_unknown_usage_keeps_working_and_is_labelled(self):
        register(acct("a"), acct("b"))
        self.assertEqual(ma.choose().name, "a")

    def test_quota_error_marks_the_account_full_until_its_reset(self):
        register(acct("a"), acct("b"))
        ma.mark_exhausted("a", "usage limit reached")
        self.assertEqual(ma.percent_used(ma.get("a")), 100.0)
        self.assertEqual(ma.choose().name, "b")
        reset = datetime.now(timezone.utc) + timedelta(days=2)
        ma.record_report("a", {"percent_used": 100, "resets_at": reset.isoformat()})
        ma.mark_exhausted("a", "again")
        self.assertEqual(ma.percent_used(ma.get("a"), reset - timedelta(hours=1)), 100.0)

    def test_every_account_full_says_which_and_what_to_do(self):
        register(acct("a", takes_limit=10), acct("b", takes_limit=10))
        ma.record_takes("a", 9)
        ma.record_takes("b", 10)
        with self.assertRaises(ma.AllAccountsFull) as cm:
            ma.choose()
        self.assertIn("a 90%", str(cm.exception))
        self.assertIn("muse_accounts.py add", str(cm.exception))

    def test_a_disabled_account_is_never_chosen(self):
        register(acct("a", enabled=False), acct("b"))
        self.assertEqual(ma.choose().name, "b")

    def test_usage_starts_over_when_the_period_ends(self):
        register(acct("a", takes_limit=10, period_days=7))
        ma.record_takes("a", 10)
        st = json.loads(ma.USAGE.read_text())
        st["accounts"]["a"]["period_start"] = (datetime.now(timezone.utc) - timedelta(days=8)).isoformat()
        ma.USAGE.write_text(json.dumps(st))
        self.assertEqual(ma.percent_used(ma.get("a")), 0.0)

    def test_quota_messages_are_recognised_and_ordinary_errors_are_not(self):
        for msg in ("Usage limit reached for your plan", "You are out of credits", "Daily generation limit exceeded",
                    "insufficient credits", "quota exceeded"):
            with self.subTest(msg):
                self.assertTrue(ma.looks_exhausted({"status": "failed", "clips": [{"name": "x", "error": msg}]}))
        for msg in ("generation failed", "timeout while rendering", "clip rejected by checker"):
            with self.subTest(msg):
                self.assertIsNone(ma.looks_exhausted({"clips": [{"name": "x", "error": msg}]}))
        self.assertTrue(ma.looks_exhausted({"error": "Credit limit reached"}))


    def test_usage_is_read_from_whatever_muse_shows(self):
        register(acct("a", token_limit=1_000_000), acct("b"))
        shapes = [({"percent_used": 42}, 42.0), ({"used_percent": "42"}, 42.0),
                  ({"tokens_used": 420_000, "tokens_limit": 1_000_000}, 42.0),
                  ({"tokens_used": 420_000}, 42.0),                      # limit from the account's token_limit
                  ({"tokens_remaining": 580_000}, 42.0),
                  ({"percent_used": 140}, 100.0), ({"percent_used": -3}, 0.0)]
        for usage, want in shapes:
            with self.subTest(usage):
                self.assertEqual(ma.usage_percent(usage, 1_000_000), want)
        self.assertIsNone(ma.usage_percent({"tokens_used": 5}, None), "no limit anywhere: no percentage")
        self.assertIsNone(ma.usage_percent({"remaining": "plenty"}))

    def test_the_free_plan_allowance_in_the_config_is_the_default_token_limit(self):
        register(acct("a"))
        self.assertEqual(ma.get("a").token_limit, ma._config_muse().get("weekly_token_allowance"))

    def test_the_cost_of_a_take_is_learned_and_moves_usage_between_reports(self):
        register(acct("a"), acct("b"))
        ma.record_report("a", {"percent_used": 10})
        ma.record_takes("a", 10)
        ma.record_report("a", {"percent_used": 30})            # 20 points / 10 takes = 2 per take
        self.assertEqual(ma.per_take(ma._state()["accounts"]["a"]), 2.0)
        self.assertEqual(ma.percent_used(ma.get("a")), 30.0)
        ma.record_takes("a", 20)                                # 20 more takes, no new report
        self.assertEqual(ma.percent_used(ma.get("a")), 70.0)
        self.assertEqual(ma.choose(prefer="a").name, "a")
        ma.record_takes("a", 10)                                # 90: switch without waiting for Muse
        self.assertEqual(ma.choose().name, "b")

    def test_takes_left_before_the_switch_point(self):
        register(acct("a"))
        ma.record_report("a", {"percent_used": 10})
        ma.record_takes("a", 10)
        ma.record_report("a", {"percent_used": 30})
        self.assertEqual(ma.takes_left(ma.get("a")), 30)       # (90-30)/2
        self.assertIn("~30 takes to the switch point", ma._describe(ma.get("a"), datetime.now(timezone.utc)))

    def test_one_odd_report_cannot_skew_the_cost_per_take(self):
        register(acct("a"))
        for pct, takes in ((10, 0), (12, 1), (14, 1), (16, 1), (60, 1), (62, 1)):
            ma.record_takes("a", takes)
            ma.record_report("a", {"percent_used": pct})
        self.assertEqual(ma.per_take(ma._state()["accounts"]["a"]), 2.0)

    def test_the_request_asks_for_tokens_and_a_percentage(self):
        self.assertIn("tokens_used", ma.USAGE_REQUEST)
        self.assertIn("percent_used", ma.USAGE_REQUEST)

    def test_muse_reset_date_ends_the_period_and_frees_a_full_account(self):
        register(acct("a"), acct("b"))
        reset_date = (ma._now() + timedelta(days=2)).replace(microsecond=0)
        ma.record_report("a", {"percent_used": 95, "resets_at": reset_date.isoformat()})
        self.assertEqual(ma._parse_date(reset_date.isoformat()).tzinfo, timezone.utc)
        self.assertEqual(ma.percent_used(ma.get("a")), 95.0)
        later = reset_date + timedelta(days=1)
        self.assertIsNone(ma.percent_used(ma.get("a"), later), "past Muse's reset date the usage starts again")

    def test_expiry_under_other_names_and_unreadable_dates(self):
        register(acct("a"))
        ma.record_report("a", {"percent_used": 10, "expires_at": "2026-12-05T00:00:00Z"})
        self.assertEqual(ma._state()["accounts"]["a"]["resets_at"][:10], "2026-12-05")
        ma.record_report("a", {"percent_used": 11, "resets_at": "next Tuesday"})
        self.assertIsNone(ma._state()["accounts"]["a"]["resets_at"])

    def test_add_command_registers_the_old_bridge_as_main_and_the_new_account(self):
        folder = BASE.parent / "output" / "_test_muse_account_folder"
        with mock.patch.object(sys, "argv", ["muse_accounts.py", "add", "second", "--email", "x@y.z",
                                             "--bridge-dir", str(folder), "--takes-limit", "50"]):
            try:
                ma.main()
            finally:
                if folder.exists():
                    folder.rmdir()
        names = [a["name"] for a in json.loads(ma.REGISTRY.read_text())["accounts"]]
        self.assertEqual(names, ["main", "second"])
        self.assertEqual(ma.get("second").takes_limit, 50)


class TestRealAccountFilesAreClean(unittest.TestCase):
    """Tests once wrote fake results into tracked data files; the real account
    files must never hold a test account or test takes."""

    def test_real_registry_and_usage_hold_no_test_data(self):
        reg = BASE / "muse_accounts.json"
        if reg.exists():
            names = [a["name"] for a in json.loads(reg.read_text())["accounts"]]
            self.assertNotIn("env", names)
            self.assertFalse(any(n.startswith(("a", "b")) and len(n) == 1 for n in names), names)
        usage = BASE / "muse_usage.json"
        if usage.exists():
            self.assertNotIn("env", json.loads(usage.read_text()).get("accounts", {}),
                             "a test wrote into pipeline/muse_usage.json")


if __name__ == "__main__":
    unittest.main()

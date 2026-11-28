"""Owner's rule (2026-11-28): every YouTube upload is private and made for kids;
only an approved weekly batch is made public (weekly_run.py release)."""

import re
import unittest
from pathlib import Path

import upload_policy

ROOT = Path(__file__).resolve().parents[2]
# privacyStatus set to "public" (dict literal, keyword or update call) or publishAt
PUBLIC = re.compile(r"""privacyStatus['"]?\s*[:=]\s*['"]public['"]""")
SCHEDULED = re.compile(r"""['"]publishAt['"]|publishAt\s*=""")
MADE_FOR_KIDS_OFF = re.compile(r"""selfDeclaredMadeForKids['"]?\s*[:=]\s*(False|0\b|[a-z_]+\b(?<!True))""")


def scripts():
    for p in ROOT.rglob("*.py"):
        parts = set(p.relative_to(ROOT).parts)
        if parts & {".git", ".venv", "venv", "tests", "node_modules"}:
            continue
        yield p


class TestUploadPolicy(unittest.TestCase):
    def test_upload_status_is_private_made_for_kids_never_scheduled(self):
        st = upload_policy.upload_status()
        self.assertEqual(st["privacyStatus"], "private")
        self.assertTrue(st["selfDeclaredMadeForKids"])
        self.assertNotIn("publishAt", st)
        self.assertEqual(upload_policy.playlist_status()["privacyStatus"], "private")

    def test_release_needs_the_approver(self):
        for who in ("", "   ", None):
            with self.assertRaises(ValueError):
                upload_policy.release_status(who)
        self.assertEqual(upload_policy.release_status("vijay")["privacyStatus"], "public")

    def test_no_script_uploads_public_or_scheduled(self):
        bad = []
        for p in scripts():
            if p.name == "upload_policy.py":
                continue
            for n, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                code = line.split("#", 1)[0]
                if PUBLIC.search(code) or SCHEDULED.search(code):
                    bad.append(f"{p.relative_to(ROOT)}:{n}: {line.strip()}")
        self.assertEqual(bad, [], "uploads must go through pipeline/upload_policy.py (private, "
                                  "no publishAt); found:\n" + "\n".join(bad))

    def test_no_script_turns_made_for_kids_off(self):
        bad = []
        for p in scripts():
            for n, line in enumerate(p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                code = line.split("#", 1)[0]
                if "selfDeclaredMadeForKids" in code and MADE_FOR_KIDS_OFF.search(code):
                    bad.append(f"{p.relative_to(ROOT)}:{n}: {line.strip()}")
        self.assertEqual(bad, [], "every upload is made for kids; found:\n" + "\n".join(bad))

    def test_config_says_private(self):
        import json
        cfg = json.loads((ROOT / "pipeline" / "config.json").read_text(encoding="utf-8-sig"))
        self.assertEqual(cfg["publish"]["privacy"], "private")


if __name__ == "__main__":
    unittest.main()

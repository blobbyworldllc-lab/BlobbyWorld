"""
Tests for Episode 6 Path Portability, Asset Naming, and Character Alias Resolution
(pipeline/tests/test_ep006_portability_and_aliases.py)

Covers:
- Relative path portability across all Episode 6 assembly scripts (no hardcoded laptop paths)
- Asset naming: scene_flamewelp_burns_marshmallow_5s.mp4 in assemble_ep006_supercool.py
- Existence of renamed marshmallow video file in output/Episode 6/
- Character bible canonical entry for Flamewelp with Flamewhelp legacy alias
- Character resolution and descriptor lookup for both canonical and alias forms
"""

import json
import re
import sys
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
REPO_ROOT = BASE.parent
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import muse_bridge
import qa_vision


class TestEp006PortabilityAndAliases(unittest.TestCase):
    def test_01_flamewelp_character_bible_entry_and_aliases(self):
        bible = json.loads((BASE / "character_bible.json").read_text(encoding="utf-8-sig"))
        chars = bible.get("characters", {})
        self.assertIn("flamewelp", chars)
        entry = chars["flamewelp"]
        self.assertEqual(entry["name"], "Flamewelp")
        self.assertIn("Flamewhelp", entry.get("aliases", []))

    def test_02_flamewhelp_alias_resolves_to_flamewelp(self):
        resolved = qa_vision._resolve_expected_characters(["Flamewhelp"])
        self.assertEqual(len(resolved), 1)
        self.assertEqual(resolved[0]["name"], "Flamewelp")

    def test_03_flamewelp_canonical_name_resolves(self):
        resolved = qa_vision._resolve_expected_characters(["Flamewelp"])
        self.assertEqual(len(resolved), 1)
        self.assertEqual(resolved[0]["name"], "Flamewelp")

    def test_04_assemble_ep006_supercool_no_hardcoded_user_paths(self):
        content = (BASE / "assemble_ep006_supercool.py").read_text(encoding="utf-8")
        self.assertNotRegex(content, r"[cC]:[\\/]Users[\\/]movov")

    def test_05_assemble_ep006_disney_master_no_hardcoded_user_paths(self):
        content = (BASE / "assemble_ep006_disney_master.py").read_text(encoding="utf-8")
        self.assertNotRegex(content, r"[cC]:[\\/]Users[\\/]movov")

    def test_06_prepare_ep006_youtube_package_no_hardcoded_user_paths(self):
        content = (BASE / "prepare_ep006_youtube_package.py").read_text(encoding="utf-8")
        self.assertNotRegex(content, r"[cC]:[\\/]Users[\\/]movov")

    def test_07_produce_ep006_final_gemini_master_no_hardcoded_user_paths(self):
        content = (REPO_ROOT / "produce_ep006_final_gemini_master.py").read_text(encoding="utf-8")
        self.assertNotRegex(content, r"[cC]:[\\/]Users[\\/]movov")

    def test_08_ep006_marshmallow_scene_filename_is_flamewelp(self):
        content = (BASE / "assemble_ep006_supercool.py").read_text(encoding="utf-8")
        self.assertIn("scene_flamewelp_burns_marshmallow_5s.mp4", content)
        self.assertNotIn("scene_flamewhelp_burns_marshmallow_5s.mp4", content)

    def test_09_marshmallow_video_file_exists(self):
        vid = REPO_ROOT / "output" / "Episode 6" / "scene_flamewelp_burns_marshmallow_5s.mp4"
        self.assertTrue(vid.exists(), f"Expected video file missing at {vid}")
        self.assertGreater(vid.stat().st_size, 0)

    def test_10_no_hardcoded_user_paths_in_active_pipeline_scripts(self):
        scripts = [
            BASE / "build_and_upload_ep006_shorts.py",
            BASE / "wait_and_upload.py",
            REPO_ROOT / "assemble_ep006_continuous_ducking.py",
        ]
        for s in scripts:
            if s.exists():
                content = s.read_text(encoding="utf-8")
                self.assertNotRegex(content, r"[cC]:[\\/]Users[\\/]movov", f"Found hardcoded path in {s.name}")

    def test_11_descriptor_flamewelp(self):
        desc = muse_bridge.get_character_descriptor("Flamewelp")
        self.assertIn("Flamewelp", desc)

    def test_12_descriptor_flamewhelp_alias(self):
        # Even when querying legacy spelling 'Flamewhelp', resolves canonical Flamewelp descriptor
        desc = muse_bridge.get_character_descriptor("Flamewhelp")
        self.assertIn("Flamewelp", desc)

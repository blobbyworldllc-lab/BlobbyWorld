"""The full test suite does not run on the Windows laptop unless the owner opts in."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from conftest import local_tests_blocked  # noqa: E402


class TestLocalTestsBlocked(unittest.TestCase):
    def test_windows_without_ci_or_opt_in_is_blocked(self):
        self.assertTrue(local_tests_blocked("nt", {}))

    def test_ci_the_cloud_and_the_owner_override_are_not(self):
        self.assertFalse(local_tests_blocked("nt", {"CI": "true"}))
        self.assertFalse(local_tests_blocked("nt", {"BLOBBY_LOCAL_TESTS": "1"}))
        self.assertFalse(local_tests_blocked("posix", {}))


if __name__ == "__main__":
    unittest.main()

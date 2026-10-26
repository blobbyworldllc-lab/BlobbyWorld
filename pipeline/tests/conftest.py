"""Every test runs against throw-away copies of the pipeline's learning data.

Tests have twice written fake results into real tracked files
(muse_capabilities.json, episode_registry.json, muse_prompt_log.jsonl).
Patching each test by hand is easy to forget, so it's done here for all of
them; test_learning_data_is_real checks the real files stay clean.
"""

import os
import sys
from pathlib import Path

import pytest

PIPELINE = str(Path(__file__).resolve().parent.parent)
if PIPELINE not in sys.path:  # so a single test file runs on its own too
    sys.path.insert(0, PIPELINE)
import headless_env  # noqa: F401


@pytest.fixture(autouse=True)
def _isolated_learning_data(tmp_path, monkeypatch):
    import llm
    import muse_accounts
    import muse_capabilities
    import prompt_learning
    monkeypatch.setattr(muse_capabilities, "FILE", tmp_path / "muse_capabilities.json")
    monkeypatch.setattr(prompt_learning, "LOG", tmp_path / "muse_prompt_log.jsonl")
    monkeypatch.setattr(llm, "FALLBACK_LOG", tmp_path / "llm_fallbacks.jsonl")
    monkeypatch.setattr(muse_accounts, "REGISTRY", tmp_path / "muse_accounts.json")
    monkeypatch.setattr(muse_accounts, "USAGE", tmp_path / "muse_usage.json")
    yield


@pytest.fixture(autouse=True)
def _assembler_tests_do_not_need_a_story_review(request, monkeypatch):
    """The assembler tests build tiny synthetic clips; the real gate (a passing
    episode_review.json for these exact clips) is tested in test_episode_review.py."""
    if request.module.__name__.endswith("test_episode_review"):
        return
    import episode_review
    monkeypatch.setattr(episode_review, "require_passed", lambda *a, **k: None)


@pytest.fixture(autouse=True)
def _no_model_call_in_the_story_gate(request, monkeypatch):
    """run_pipeline's gate would ask Claude to read the screenplay; test_world_model.py covers the engine."""
    if request.module.__name__.endswith("test_world_model"):
        return
    import world_model
    monkeypatch.setattr(world_model, "errors_for", lambda *a, **k: [])


@pytest.fixture(autouse=True)
def _fresh_speed_budget():
    import speed_budget
    speed_budget.reset()
    yield
    speed_budget.reset()


def local_tests_blocked(os_name: str, env: dict) -> bool:
    """The full suite runs in GitHub Actions on every push and in cloud sessions, not on the Windows laptop:
    there it launched hundreds of console windows and kept the laptop busy for minutes."""
    return os_name == "nt" and not env.get("CI") and not env.get("BLOBBY_LOCAL_TESTS")


def pytest_configure(config):
    if local_tests_blocked(os.name, os.environ):
        pytest.exit("The test suite is not run on the laptop. GitHub Actions runs it on every push and pull "
                    "request; wait for that result. (Owner override: set BLOBBY_LOCAL_TESTS=1.)", returncode=5)

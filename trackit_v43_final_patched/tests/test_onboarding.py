"""
tests/test_onboarding.py — tests for core.onboarding's first-run
detection and step content. Pure logic, no Tk dependency, matching the
precedent set by tests/test_theme.py and tests/test_app_navigation.py.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.onboarding import _STEPS, is_first_run_ever


def test_first_run_ever_true_when_no_data_json(tmp_path):
    assert is_first_run_ever(tmp_path) is True


def test_first_run_ever_false_when_data_json_exists(tmp_path):
    (tmp_path / "data.json").write_text("{}", encoding="utf-8")
    assert is_first_run_ever(tmp_path) is False


def test_first_run_ever_ignores_other_files(tmp_path):
    (tmp_path / "sessions.json").write_text("[]", encoding="utf-8")
    (tmp_path / "license.dat").write_text("x", encoding="utf-8")
    assert is_first_run_ever(tmp_path) is True


def test_steps_non_empty():
    assert len(_STEPS) >= 1


def test_every_step_has_title_and_message():
    for step in _STEPS:
        assert isinstance(step.get("title"), str) and step["title"].strip()
        assert isinstance(step.get("message"), str) and step["message"].strip()


def test_step_titles_are_unique():
    titles = [step["title"] for step in _STEPS]
    assert len(titles) == len(set(titles))

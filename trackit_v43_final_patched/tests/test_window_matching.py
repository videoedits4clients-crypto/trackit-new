"""
tests/test_window_matching.py — tests for core.shared.window's project-
matching logic (_kw_matches_extracted, extract_project_name,
match_project). Pure logic, no Tk/win32 dependency, matching the
precedent set by tests/test_theme.py.

Regression coverage for a real reported bug: a genuinely different file
("...Van Design Final.ai") was auto-tracked as the same project as
"...Van Design.ai" because the shared leading phrase's high prefix
coverage (>= 60%) alone was enough to match, regardless of the extra
trailing word.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.shared.window import _kw_matches_extracted, extract_project_name, match_project

_ILLUSTRATOR = "illustrator.exe"


def _ai_title(filename_stem: str) -> str:
    return f"{filename_stem}.ai @ 4.17% (cmyk/preview)"


def test_extra_trailing_word_does_not_match_despite_high_coverage():
    """The exact reported bug: 'Van Design' vs 'Van Design Final'."""
    original = extract_project_name(_ai_title("apple-hospital_van_design"), _ILLUSTRATOR)
    final = extract_project_name(_ai_title("apple-hospital_van_design_final"), _ILLUSTRATOR)
    kw = original.lower()
    assert len(kw) / len(final.lower()) >= 0.60, "test setup must reproduce the high-coverage condition"
    assert _kw_matches_extracted(kw, final) is False


def test_match_project_keeps_the_two_files_as_separate_projects():
    original_title = _ai_title("apple-hospital_van_design")
    final_title = _ai_title("apple-hospital_van_design_final")
    kw = extract_project_name(original_title, _ILLUSTRATOR).lower()
    projects = [{
        "name": "Apple Hospital Van Design",
        "apps": [_ILLUSTRATOR],
        "title_keywords": [kw],
    }]
    assert match_project(projects, _ILLUSTRATOR, final_title) is None
    assert match_project(projects, _ILLUSTRATOR, original_title) is not None


def test_other_common_suffix_words_also_rejected():
    original = extract_project_name(_ai_title("client_logo"), _ILLUSTRATOR)
    kw = original.lower()
    for suffix in ("_v2", "_draft", "_copy", "_revised"):
        variant = extract_project_name(_ai_title(f"client_logo{suffix}"), _ILLUSTRATOR)
        assert _kw_matches_extracted(kw, variant) is False, suffix


def test_exact_match_still_true():
    assert _kw_matches_extracted("apple hospital van design", "apple hospital van design") is True


def test_documented_teast_fix_still_rejected():
    """README-documented fix: 'teast' must not match 'teast track'."""
    assert _kw_matches_extracted("teast", "teast track") is False


def test_mid_or_suffix_occurrence_still_allowed():
    assert _kw_matches_extracted("akshay@", "inbox akshay@gmail") is True


def test_word_internal_prefix_continuation_unaffected_by_this_fix():
    """'untitled-2' immediately continuing as 'untitled-2asdasdasda' (no
    space) is a different code path from the word-boundary case this fix
    targets -- confirm this fix didn't change its outcome either way."""
    before_and_after_behavior = _kw_matches_extracted("untitled-2", "untitled-2asdasdasda")
    assert before_and_after_behavior is False  # coverage 50% < 60%, unchanged by this fix

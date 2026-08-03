"""
tests/test_icons.py — tests for core.shared.icons' font-selection logic.

`_pick_font()` is pure (no Tk dependency) and worth testing directly;
`icon_font()`/`icon()` themselves need a live Tk interpreter to call
`tkinter.font.families()` and construct a Label, so they're verified via
manual visual smoke test instead, matching this codebase's existing
precedent (see tests/test_color.py's docstring) rather than introducing
a new, unprecedented Tk-widget test pattern.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.shared.icons import _pick_font, glyph


def test_pick_font_prefers_the_first_available_candidate():
    available = {"Segoe Fluent Icons", "Segoe MDL2 Assets", "Segoe UI"}
    assert _pick_font(available, ("Segoe Fluent Icons", "Segoe MDL2 Assets")) == "Segoe Fluent Icons"


def test_pick_font_falls_back_to_the_second_candidate():
    # Segoe Fluent Icons not installed (e.g. Windows 10) -- MDL2 Assets used instead.
    available = {"Segoe MDL2 Assets", "Segoe UI"}
    assert _pick_font(available, ("Segoe Fluent Icons", "Segoe MDL2 Assets")) == "Segoe MDL2 Assets"


def test_pick_font_returns_none_if_nothing_matches():
    available = {"Segoe UI", "Consolas"}
    assert _pick_font(available, ("Segoe Fluent Icons", "Segoe MDL2 Assets")) is None


def test_pick_font_respects_preference_order_even_if_both_available():
    # Order matters: Fluent Icons is listed first and must win even
    # though both are present.
    available = {"Segoe MDL2 Assets", "Segoe Fluent Icons"}
    assert _pick_font(available, ("Segoe Fluent Icons", "Segoe MDL2 Assets")) == "Segoe Fluent Icons"


def test_glyph_returns_none_for_an_unknown_name():
    assert glyph("not_a_real_icon") is None


def test_glyph_returns_a_single_character_for_every_known_icon():
    for name in ("settings", "warning", "check", "close", "chevron_down",
                 "chevron_up", "chevron_right", "lock", "sync", "add", "remove", "info"):
        g = glyph(name)
        assert g is not None, f"expected a glyph for {name!r}"
        assert len(g) == 1

"""
tests/test_color.py — tests for core.shared.color.blend(), the one pure,
non-Tkinter piece of the new design-system primitives (M1). Everything
else in core.shared.surface/motion renders real Tk widgets and has no
precedent for automated testing in this codebase (the existing desktop
test suite covers core.licensing/core.license_client logic only, never
Tkinter widget construction) — this file covers exactly the one function
that's pure math and worth testing.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import pytest

from core.shared.color import blend, hover_shade, luminance


def test_blend_at_t_zero_returns_first_color():
    assert blend("#000000", "#FFFFFF", 0.0) == "#000000"


def test_blend_at_t_one_returns_second_color():
    assert blend("#000000", "#FFFFFF", 1.0) == "#FFFFFF"


def test_blend_at_t_half_is_the_midpoint():
    assert blend("#000000", "#FFFFFF", 0.5) == "#808080"


def test_blend_clamps_t_below_zero():
    assert blend("#000000", "#FFFFFF", -5.0) == "#000000"


def test_blend_clamps_t_above_one():
    assert blend("#000000", "#FFFFFF", 5.0) == "#FFFFFF"


def test_blend_handles_real_theme_colors():
    # Dark theme's BG -> ACCENT — a real pairing this app actually uses.
    result = blend("#0D0D0F", "#C8F135", 0.2)
    assert result.startswith("#")
    assert len(result) == 7


def test_blend_is_symmetric_at_the_midpoint():
    assert blend("#0D0D0F", "#C8F135", 0.5) == blend("#C8F135", "#0D0D0F", 0.5)


def test_blend_rejects_malformed_hex():
    with pytest.raises(ValueError):
        blend("not-a-color", "#FFFFFF", 0.5)


def test_blend_rejects_short_hex():
    with pytest.raises(ValueError):
        blend("#FFF", "#000000", 0.5)


def test_luminance_black_is_zero():
    assert luminance("#000000") == 0.0


def test_luminance_white_is_max():
    assert luminance("#FFFFFF") == pytest.approx(255.0)


def test_luminance_dark_theme_bg_reads_as_dark():
    # This app's actual dark-theme BG — must fall below the "dark backdrop"
    # threshold core.shared.surface uses to pick a shadow tint.
    assert luminance("#0D0D0F") < 128


def test_luminance_light_theme_bg_reads_as_light():
    assert luminance("#F5F5F7") >= 128


def test_hover_shade_on_dark_theme_bg3_gets_lighter():
    # BG3 (#1E1E23) is dark -- hover_shade must lighten it, not darken it.
    base = "#1E1E23"
    shaded = hover_shade(base)
    assert luminance(shaded) > luminance(base)


def test_hover_shade_on_light_theme_bg3_gets_darker():
    # Light theme's BG3 (#E8E8EC) is light -- hover_shade must darken it.
    base = "#E8E8EC"
    shaded = hover_shade(base)
    assert luminance(shaded) < luminance(base)


def test_hover_shade_amount_zero_is_a_no_op():
    assert hover_shade("#1E1E23", amount=0.0) == "#1E1E23"


def test_hover_shade_matches_surface_pys_shadow_tint_choice():
    # The exact rule core.shared.surface relies on for shadow tint --
    # picking black on a light backdrop, white on a dark one -- expressed
    # here as a direct assertion so a future change to one is caught
    # against the other.
    assert hover_shade("#FFFFFF", 1.0) == "#000000"
    assert hover_shade("#000000", 1.0) == "#FFFFFF"

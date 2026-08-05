"""
tests/test_theme.py — tests for core.shared.theme's typography tokens
(FONTS/FONT()). Pure logic, no Tk dependency, matching the precedent set
by tests/test_color.py and tests/test_icons.py.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.shared.theme import FONT, FONTS

_MONO_ROLES = {"mono", "mono_data", "mono_lg", "mono_data_lg"}


def test_every_role_returns_a_three_tuple():
    for role in FONTS:
        value = FONT(role)
        assert isinstance(value, tuple)
        assert len(value) == 3


def test_unknown_role_falls_back_to_body():
    assert FONT("not_a_real_role") == FONTS["body"]


def test_mono_roles_use_consolas():
    for role in _MONO_ROLES:
        family, _, _ = FONT(role)
        assert family == "Consolas", f"{role!r} should use Consolas"


def test_non_mono_roles_use_segoe_ui():
    for role in FONTS:
        if role in _MONO_ROLES:
            continue
        family, _, _ = FONT(role)
        assert family == "Segoe UI", f"{role!r} should use Segoe UI"


def test_weight_is_always_normal_or_bold():
    for role in FONTS:
        _, _, weight = FONT(role)
        assert weight in ("normal", "bold")

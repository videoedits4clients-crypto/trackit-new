"""
tests/test_app_navigation.py — tests for core.app's M5 window-geometry
validation (_validate_geometry()). Pure logic, no Tk dependency, matching
the precedent set by tests/test_theme.py and tests/test_clock_witness.py.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.app import _validate_geometry

SCREEN_W, SCREEN_H = 1920, 1080


def test_valid_geometry_on_screen():
    assert _validate_geometry("800x600+100+100", SCREEN_W, SCREEN_H) is True


def test_valid_geometry_at_origin():
    assert _validate_geometry("500x680+0+0", SCREEN_W, SCREEN_H) is True


def test_malformed_string_rejected():
    for bad in ["", "not a geometry", "800x600", "800x600+100", "800x600x100+100"]:
        assert _validate_geometry(bad, SCREEN_W, SCREEN_H) is False


def test_non_string_input_rejected():
    assert _validate_geometry(None, SCREEN_W, SCREEN_H) is False
    assert _validate_geometry(12345, SCREEN_W, SCREEN_H) is False


def test_absurd_width_or_height_rejected():
    assert _validate_geometry("50x50+100+100", SCREEN_W, SCREEN_H) is False
    assert _validate_geometry("999999x999999+100+100", SCREEN_W, SCREEN_H) is False


def test_disconnected_monitor_position_rejected():
    # Entirely to the right of / below the current screen -- a monitor
    # that was connected when saved but isn't anymore.
    assert _validate_geometry("800x600+5000+100", SCREEN_W, SCREEN_H) is False
    assert _validate_geometry("800x600+100+5000", SCREEN_W, SCREEN_H) is False
    # Entirely to the left of / above the current screen (negative enough
    # that no part of the window would be reachable). Tk's own geometry
    # strings use the delimiter itself as the sign ("-400", not "+-400").
    assert _validate_geometry("800x600-900+100", SCREEN_W, SCREEN_H) is False
    assert _validate_geometry("800x600+100-700", SCREEN_W, SCREEN_H) is False


def test_partially_off_screen_position_accepted():
    # Multi-monitor placements are legitimately partly off the *primary*
    # screen's bounds -- only a window with NO part reachable should fail.
    assert _validate_geometry("800x600-400+100", SCREEN_W, SCREEN_H) is True
    assert _validate_geometry("800x600+1800+100", SCREEN_W, SCREEN_H) is True


def test_negative_position_within_screen_accepted():
    assert _validate_geometry("800x600-10-10", SCREEN_W, SCREEN_H) is True

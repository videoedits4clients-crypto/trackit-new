"""
tests/test_dpi_scaling.py — tests for core.app's M8 DPI-scaling
conversion (_compute_tk_scaling()). Pure logic, no Tk dependency,
matching the precedent set by tests/test_app_navigation.py.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.app import _compute_tk_scaling


def test_100_percent_scale_yields_default_tk_scaling():
    # 96 DPI is Windows' un-scaled baseline; Tk's own default scaling
    # factor at 96 DPI is 96/72.
    assert _compute_tk_scaling(96.0) == 96.0 / 72.0


def test_125_percent_scale():
    assert _compute_tk_scaling(120.0) == 120.0 / 72.0


def test_150_percent_scale():
    assert _compute_tk_scaling(144.0) == 2.0


def test_200_percent_scale():
    assert _compute_tk_scaling(192.0) == 192.0 / 72.0


def test_scaling_increases_monotonically_with_dpi():
    values = [_compute_tk_scaling(dpi) for dpi in (96.0, 120.0, 144.0, 192.0)]
    assert values == sorted(values)
    assert len(set(values)) == len(values)

"""
tests/test_clock_witness.py — tests for `is_clock_plausible`, the pure
comparison behind the registry-backed clock-tamper witness.

No registry, no I/O -- the actual read/write helpers
(core.shared.helpers.read_clock_witness/write_clock_witness) are plain
winreg wrappers with no interesting logic of their own (same category as
the existing is_startup_enabled()/set_startup(), which also have no
dedicated unit tests in this codebase); this file is purely about the
comparison `LicenseManager._clock_rolled_back` relies on.
"""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.license_client.clock_witness import is_clock_plausible


def test_no_prior_observation_is_always_plausible():
    now = datetime(2026, 1, 15, tzinfo=timezone.utc)
    assert is_clock_plausible(None, now) is True


def test_now_after_prior_observation_is_plausible():
    prior = datetime(2026, 1, 10, tzinfo=timezone.utc)
    now = datetime(2026, 1, 15, tzinfo=timezone.utc)
    assert is_clock_plausible(prior, now) is True


def test_now_before_prior_observation_is_implausible():
    prior = datetime(2026, 1, 20, tzinfo=timezone.utc)
    now = datetime(2026, 1, 15, tzinfo=timezone.utc)
    assert is_clock_plausible(prior, now) is False


def test_exactly_equal_timestamps_are_plausible():
    t = datetime(2026, 1, 15, 12, 0, 0, tzinfo=timezone.utc)
    assert is_clock_plausible(t, t) is True


def test_one_second_before_is_implausible():
    prior = datetime(2026, 1, 15, 12, 0, 1, tzinfo=timezone.utc)
    now = datetime(2026, 1, 15, 12, 0, 0, tzinfo=timezone.utc)
    assert is_clock_plausible(prior, now) is False


def test_one_second_after_is_plausible():
    prior = datetime(2026, 1, 15, 12, 0, 0, tzinfo=timezone.utc)
    now = prior + timedelta(seconds=1)
    assert is_clock_plausible(prior, now) is True

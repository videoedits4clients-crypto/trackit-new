"""
tests/test_backoff.py — tests for `BackoffPolicy`, a pure attempt-count ->
delay function. No I/O, no threads -- `rng` is injected so exact delays
are deterministic instead of merely "in range".
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.license_client.backoff import BackoffPolicy


def _policy(rng_value: float = 0.5, **overrides) -> BackoffPolicy:
    # rng_value=0.5 -> offset of exactly 0 (the midpoint of [-span, +span])
    return BackoffPolicy(rng=lambda: rng_value, **overrides)


def test_first_attempt_is_the_base_delay():
    policy = _policy(base_delay=60.0)
    assert policy.delay_for(1) == pytest.approx(60.0)


def test_delay_grows_exponentially_with_attempt():
    policy = _policy(base_delay=60.0, multiplier=2.0, max_delay=10_000.0)
    assert policy.delay_for(1) == pytest.approx(60.0)
    assert policy.delay_for(2) == pytest.approx(120.0)
    assert policy.delay_for(3) == pytest.approx(240.0)
    assert policy.delay_for(4) == pytest.approx(480.0)


def test_delay_is_capped_at_max_delay():
    policy = _policy(base_delay=60.0, multiplier=2.0, max_delay=300.0)
    # Uncapped this would be 60 * 2^9 = 30720 -- must clamp to 300.
    assert policy.delay_for(10) == pytest.approx(300.0)


def test_attempt_below_one_is_treated_as_one():
    policy = _policy(base_delay=60.0)
    assert policy.delay_for(0) == pytest.approx(60.0)
    assert policy.delay_for(-5) == pytest.approx(60.0)


def test_jitter_is_bounded_by_the_configured_fraction():
    # rng() always returns 1.0 -> the maximum positive offset (+jitter_span).
    policy = BackoffPolicy(base_delay=100.0, multiplier=1.0, max_delay=1000.0, jitter=0.2, rng=lambda: 1.0)
    assert policy.delay_for(1) == pytest.approx(120.0)

    # rng() always returns 0.0 -> the maximum negative offset (-jitter_span).
    policy = BackoffPolicy(base_delay=100.0, multiplier=1.0, max_delay=1000.0, jitter=0.2, rng=lambda: 0.0)
    assert policy.delay_for(1) == pytest.approx(80.0)


def test_delay_never_goes_negative():
    # An extreme jitter fraction combined with the minimum rng() value must
    # still clamp at zero, not go negative.
    policy = BackoffPolicy(base_delay=10.0, multiplier=1.0, max_delay=10.0, jitter=5.0, rng=lambda: 0.0)
    assert policy.delay_for(1) >= 0.0


def test_default_rng_produces_varying_delays():
    # Sanity check that the real (non-injected) default isn't secretly a
    # constant -- exercises the dataclass default field, not just fakes.
    policy = BackoffPolicy(base_delay=10.0, multiplier=1.0, max_delay=10.0, jitter=0.5)
    samples = {policy.delay_for(1) for _ in range(20)}
    assert len(samples) > 1

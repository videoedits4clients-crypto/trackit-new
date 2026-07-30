"""
tests/test_validation_scheduler.py — tests for `ValidationScheduler`, a
`BackgroundServices` job that decides *when* to call
`LicenseManager.revalidate()` and drives `BackoffPolicy` off the
`EffectiveState.network_ok` field the revalidation returns.

Entirely against a fake `LicenseManager` -- `LicenseManager`'s own logic
already has its own dedicated test file. This file is about scheduling:
is_due()/run() cadence and the backoff-vs-normal-interval decision.
"""
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.license_client.backoff import BackoffPolicy
from core.license_client.manager import EffectiveState
from core.license_client.validation_scheduler import ValidationScheduler


@dataclass
class FakeClock:
    now: datetime

    def __call__(self):
        return self.now


class FakeLicenseManager:
    def __init__(self, states):
        self._states = list(states)
        self.revalidate_calls = 0

    def revalidate(self):
        self.revalidate_calls += 1
        return self._states.pop(0)


def _state(network_ok, tier="pro", source="cache"):
    return EffectiveState(tier=tier, is_activated=True, source=source, network_ok=network_ok)


def _fixed_backoff(delay_seconds=30.0):
    return BackoffPolicy(base_delay=delay_seconds, multiplier=1.0, jitter=0.0, rng=lambda: 0.5)


def test_is_due_on_first_tick_before_any_run():
    clock = FakeClock(datetime(2026, 1, 1, tzinfo=timezone.utc))
    scheduler = ValidationScheduler(FakeLicenseManager([]), clock=clock)
    assert scheduler.is_due() is True


def test_run_delegates_to_license_manager_and_returns_its_result():
    clock = FakeClock(datetime(2026, 1, 1, tzinfo=timezone.utc))
    manager = FakeLicenseManager([_state(network_ok=True)])
    scheduler = ValidationScheduler(manager, clock=clock)

    state = scheduler.run()

    assert manager.revalidate_calls == 1
    assert state.tier == "pro"


def test_successful_run_schedules_next_check_at_normal_interval():
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    clock = FakeClock(now)
    manager = FakeLicenseManager([_state(network_ok=True)])
    scheduler = ValidationScheduler(manager, interval=timedelta(hours=12), clock=clock)

    scheduler.run()
    assert scheduler.is_due() is False

    clock.now = now + timedelta(hours=11)
    assert scheduler.is_due() is False

    clock.now = now + timedelta(hours=12)
    assert scheduler.is_due() is True


def test_skip_network_run_also_resumes_normal_interval():
    # network_ok=None (soft-grace skip) must be treated the same as
    # network_ok=True for scheduling purposes -- neither is a failure.
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    clock = FakeClock(now)
    manager = FakeLicenseManager([_state(network_ok=None)])
    scheduler = ValidationScheduler(manager, interval=timedelta(hours=12), clock=clock)

    scheduler.run()
    clock.now = now + timedelta(hours=12)
    assert scheduler.is_due() is True


def test_network_failure_backs_off_instead_of_using_normal_interval():
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    clock = FakeClock(now)
    manager = FakeLicenseManager([_state(network_ok=False)])
    scheduler = ValidationScheduler(
        manager, interval=timedelta(hours=12), backoff=_fixed_backoff(30.0), clock=clock
    )

    scheduler.run()

    clock.now = now + timedelta(seconds=29)
    assert scheduler.is_due() is False
    clock.now = now + timedelta(seconds=30)
    assert scheduler.is_due() is True


def test_consecutive_failures_grow_the_backoff_delay():
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    clock = FakeClock(now)
    manager = FakeLicenseManager([_state(network_ok=False), _state(network_ok=False)])
    backoff = BackoffPolicy(base_delay=10.0, multiplier=2.0, jitter=0.0, rng=lambda: 0.5)
    scheduler = ValidationScheduler(manager, backoff=backoff, clock=clock)

    scheduler.run()  # 1st failure -> delay_for(1) == 10s
    assert scheduler.is_due() is False
    clock.now = now + timedelta(seconds=10)
    assert scheduler.is_due() is True

    scheduler.run()  # 2nd consecutive failure -> delay_for(2) == 20s
    clock.now = now + timedelta(seconds=10 + 10)  # 10s after the 2nd run started
    assert scheduler.is_due() is False
    clock.now = now + timedelta(seconds=10 + 20)
    assert scheduler.is_due() is True


def test_success_after_failure_resets_the_backoff_counter():
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    clock = FakeClock(now)
    manager = FakeLicenseManager([_state(network_ok=False), _state(network_ok=True)])
    backoff = BackoffPolicy(base_delay=10.0, multiplier=2.0, jitter=0.0, rng=lambda: 0.5)
    scheduler = ValidationScheduler(manager, interval=timedelta(hours=12), backoff=backoff, clock=clock)

    scheduler.run()  # failure -> next due in 10s
    clock.now = now + timedelta(seconds=10)
    scheduler.run()  # success -> counter resets, next due in 12h (not 20s)

    clock.now = clock.now + timedelta(seconds=20)
    assert scheduler.is_due() is False  # would be due if backoff had kept growing from here

    clock.now = now + timedelta(seconds=10) + timedelta(hours=12)
    assert scheduler.is_due() is True

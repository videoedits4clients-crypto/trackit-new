"""
ValidationScheduler -- decides *when* a license revalidation should
happen, then delegates the actual decision-work to
`LicenseManager.revalidate()`. Contains no licensing business logic of
its own (principle 1: `LicenseManager` is the only orchestration layer) --
this is purely a `BackgroundServices` job, duck-typing `is_due()` / `run()`.

Cadence uses `EffectiveState.network_ok` (added to `LicenseManager` as
part of this milestone) to tell a genuine transient network failure apart
from a successful round trip or a skip-network cache hit:

- `network_ok is False` -- `revalidate()` hit a real `NetworkError` and
  fell back to the cache. Back off per `BackoffPolicy`, growing with
  consecutive failures, rather than hammering an unreachable backend
  every tick.
- `network_ok is True` or `None` -- a live call succeeded (including an
  authoritative business rejection -- that's not transient, it's real),
  or the call was skipped because the cache was still within its soft
  grace window. Either way there's no reason to back off: reset the
  failure counter and resume the normal interval.
"""
import logging
from datetime import datetime, timedelta, timezone
from typing import Callable

from core.license_client.backoff import BackoffPolicy
from core.license_client.manager import EffectiveState, LicenseManager

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ValidationScheduler:
    """A `BackgroundServices` job: `is_due()` / `run()`."""

    def __init__(
        self,
        license_manager: LicenseManager,
        interval: timedelta = timedelta(hours=12),
        backoff: BackoffPolicy | None = None,
        clock: Callable[[], datetime] = _utcnow,
    ) -> None:
        self._license_manager = license_manager
        self._interval = interval
        self._backoff = backoff or BackoffPolicy()
        self._clock = clock
        self._next_due_at = self._clock()  # due on the first tick
        self._consecutive_failures = 0

    def is_due(self) -> bool:
        """True once `interval` has elapsed since the last `run()` (or since construction, for the first tick)."""
        return self._clock() >= self._next_due_at

    def run(self) -> EffectiveState:
        """
        Delegate to `LicenseManager.revalidate()` and reschedule based on
        its result: a real network failure (`network_ok is False`) backs
        off per `BackoffPolicy`; anything else (success, or a skip because
        the cache was still fresh) resets the failure count and resumes
        the normal `interval`.
        """
        state = self._license_manager.revalidate()
        now = self._clock()

        if state.network_ok is False:
            self._consecutive_failures += 1
            delay = self._backoff.delay_for(self._consecutive_failures)
            logger.info(
                "License revalidation network failure (consecutive=%d); retrying in %.0fs",
                self._consecutive_failures,
                delay,
            )
            self._next_due_at = now + timedelta(seconds=delay)
        else:
            self._consecutive_failures = 0
            self._next_due_at = now + self._interval

        return state

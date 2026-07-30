"""
UpdateChecker -- periodic (daily, by default) check against
`ActivationClient.check_latest_version()`. Decides mandatory / optional /
none by comparing the running app version against the backend's
`minimum_supported` and `version` (latest) fields. A `BackgroundServices`
job, same shape as `ValidationScheduler`: `is_due()` / `run()`, no
scheduling logic lives in `BackgroundServices` itself.

Version comparison gotcha (architecture doc §7, confirmed against
`builds/*.json`): the app's actual version string today is a bare integer
("43"), not semver -- naive string comparison is actively wrong
("43" < "9" lexicographically). `_parse_version` tuple-parses
"MAJOR[.MINOR[.PATCH]]", treating a bare integer as `(N, 0, 0)` so legacy
and future semver-formatted strings compare correctly against each other
through the transition.

Network failures are swallowed here, not propagated -- an unreachable
backend during an update check is not urgent (there's no revenue-
protection angle the way there is for license revalidation) and must
never crash `BackgroundServices`' loop.
"""
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable

from core.license_client.activation_client import ActivationClient, VersionInfo
from core.license_client.errors import ActivationError, NetworkError

logger = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _parse_version(value: str) -> tuple[int, ...]:
    try:
        return tuple(int(p) for p in value.strip().split("."))
    except ValueError:
        logger.warning("Unparseable version string %r, treating as 0", value)
        return (0,)


def _compare(a: tuple[int, ...], b: tuple[int, ...]) -> int:
    """-1 if a<b, 0 if equal, 1 if a>b -- pads the shorter tuple with zeros."""
    length = max(len(a), len(b))
    a = a + (0,) * (length - len(a))
    b = b + (0,) * (length - len(b))
    return (a > b) - (a < b)


@dataclass
class UpdateStatus:
    """Result of one `UpdateChecker.run()` -- `kind` is what the UI (not yet built) would act on; `latest` is the raw backend response, if any."""

    kind: str  # "none" | "optional" | "mandatory"
    latest: VersionInfo | None = None


class UpdateChecker:
    """A `BackgroundServices` job: `is_due()` / `run()`."""

    def __init__(
        self,
        activation_client: ActivationClient,
        current_version: str,
        interval: timedelta = timedelta(days=1),
        clock: Callable[[], datetime] = _utcnow,
    ) -> None:
        self._activation_client = activation_client
        self._current_version = current_version
        self._interval = interval
        self._clock = clock
        self._next_due_at = self._clock()  # due on the first tick

    def is_due(self) -> bool:
        """True once `interval` has elapsed since the last `run()` (or since construction, for the first tick)."""
        return self._clock() >= self._next_due_at

    def run(self) -> UpdateStatus:
        """
        Check the backend's latest version and compare against
        `current_version`. Always reschedules the next check regardless of
        outcome, including a network failure -- an update check is never
        urgent enough to retry sooner than the normal interval (contrast
        with `ValidationScheduler`'s backoff).
        """
        self._next_due_at = self._clock() + self._interval

        try:
            info = self._activation_client.check_latest_version()
        except NetworkError as exc:
            logger.info("Update check failed (network): %s", exc)
            return UpdateStatus(kind="none")
        except ActivationError as exc:
            logger.warning("Update check rejected by backend: %s", exc)
            return UpdateStatus(kind="none")

        if info is None:
            return UpdateStatus(kind="none")

        current = _parse_version(self._current_version)

        if info.minimum_supported is not None:
            minimum = _parse_version(info.minimum_supported)
            if _compare(current, minimum) < 0:
                return UpdateStatus(kind="mandatory", latest=info)

        latest = _parse_version(info.version)
        if _compare(current, latest) < 0:
            return UpdateStatus(kind="optional", latest=info)

        return UpdateStatus(kind="none", latest=info)

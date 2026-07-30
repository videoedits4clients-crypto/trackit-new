"""
BackgroundServices -- the single daemon thread the app starts once.
`SmartTracker`-shaped: a plain `threading.Thread(daemon=True)`, a
`_running` flag, one loop. Runs whichever injected jobs
(`ValidationScheduler`, `UpdateChecker`, anything duck-typing
`is_due()` / `run()`) are due each tick.

Purely a scheduler -- contains no licensing or update-comparison logic of
its own. It decides *when* to poll each job, never *what* the outcome
means; that stays in the job (and, for licensing, ultimately in
`LicenseManager`, per principle 1).

One thread rather than one-per-job: matches the existing `SmartTracker`
precedent, halves the shutdown/cancellation surface (one `_running` flag,
one `join()`), and keeps things simple -- jobs run one at a time on this
single thread, so nothing here needs its own locking.

A job's exception is caught and logged, never allowed to stop the loop or
block the remaining jobs' turn this tick -- the same "isolate handler
failures" principle the existing event bus already applies to its own
listeners.

Uses `threading.Event().wait(timeout=...)` rather than plain
`time.sleep()` for the tick sleep -- a deliberate, documented deviation
from `SmartTracker`'s simpler `time.sleep()`. `SmartTracker`'s intervals
are short enough that blocking briefly at shutdown doesn't matter; this
loop's tick interval is much longer, and `stop()` must be able to
interrupt an in-progress wait immediately rather than block shutdown for
up to a full tick.
"""
import logging
import threading
from typing import Protocol

logger = logging.getLogger(__name__)


class Job(Protocol):
    """
    Duck-typed contract for anything `BackgroundServices` can schedule --
    `ValidationScheduler` and `UpdateChecker` both implement this, and
    neither knows the other, or `BackgroundServices` itself, exists.
    """

    def is_due(self) -> bool:
        """True if this job should run on the current tick."""
        ...

    def run(self) -> object:
        """Do the job's work. Return value is job-specific and ignored by `BackgroundServices`."""
        ...


class BackgroundServices:
    """The single daemon thread the app starts once; see the module docstring for the full design rationale."""

    def __init__(self, jobs: list[Job], tick_interval: float = 60.0) -> None:
        self._jobs = jobs
        self._tick_interval = tick_interval
        self._running = False
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()

    def start(self) -> None:
        """Start the daemon thread. Safe to call more than once -- a no-op if already running."""
        if self._running:
            return
        self._running = True
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="BackgroundServices")
        self._thread.start()

    def stop(self, timeout: float | None = 5.0) -> None:
        """
        Signal the loop to stop and wait up to `timeout` seconds for the
        thread to exit. The `stop_event` wakes an in-progress tick sleep
        immediately rather than waiting out the full `tick_interval`.
        """
        self._running = False
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)
            self._thread = None

    def _loop(self) -> None:
        while self._running:
            for job in self._jobs:
                if not self._running:
                    break
                try:
                    if job.is_due():
                        job.run()
                except Exception:
                    logger.exception("Background job %r raised; continuing", job)
            self._stop_event.wait(timeout=self._tick_interval)

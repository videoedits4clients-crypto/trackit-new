"""
tests/test_background_services.py — tests for `BackgroundServices`, the
single `SmartTracker`-shaped daemon thread that ticks whichever injected
jobs are due. Pure scheduling: no licensing/update logic of its own.
"""
import sys
import threading
import time
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.license_client.background import BackgroundServices
from core.license_client.manager import LicenseManager
from core.license_client.validation_scheduler import ValidationScheduler


class FakeJob:
    def __init__(self, due=True, raises=False):
        self._due = due
        self.raises = raises
        self.run_calls = 0
        self.run_event = threading.Event()

    def is_due(self):
        return self._due

    def run(self):
        self.run_calls += 1
        self.run_event.set()
        if self.raises:
            raise RuntimeError("job failed")


def test_due_job_runs_and_not_due_job_does_not():
    due_job = FakeJob(due=True)
    not_due_job = FakeJob(due=False)
    services = BackgroundServices([due_job, not_due_job], tick_interval=0.01)

    services.start()
    try:
        assert due_job.run_event.wait(timeout=1.0)
        time.sleep(0.05)
    finally:
        services.stop()

    assert due_job.run_calls >= 1
    assert not_due_job.run_calls == 0


def test_a_raising_job_does_not_stop_the_loop_or_block_the_next_job():
    failing_job = FakeJob(due=True, raises=True)
    healthy_job = FakeJob(due=True)
    services = BackgroundServices([failing_job, healthy_job], tick_interval=0.01)

    services.start()
    try:
        assert failing_job.run_event.wait(timeout=1.0)
        assert healthy_job.run_event.wait(timeout=1.0)
        time.sleep(0.05)
    finally:
        services.stop()

    assert failing_job.run_calls >= 1
    assert healthy_job.run_calls >= 1  # ran despite the earlier job's exception


def test_a_raising_job_does_not_stop_subsequent_ticks():
    failing_job = FakeJob(due=True, raises=True)
    services = BackgroundServices([failing_job], tick_interval=0.01)

    services.start()
    time.sleep(0.1)
    services.stop()

    assert failing_job.run_calls >= 2  # the loop kept ticking across multiple failures


def test_stop_terminates_promptly_even_mid_wait():
    job = FakeJob(due=False)  # never runs -- loop is just sleeping
    services = BackgroundServices([job], tick_interval=30.0)  # would sleep 30s without a prompt wakeup

    services.start()
    time.sleep(0.05)  # let the thread enter its wait()
    start = time.monotonic()
    services.stop(timeout=2.0)
    elapsed = time.monotonic() - start

    assert elapsed < 1.0  # interrupted immediately via the Event, not blocked for the full tick


def test_stop_before_start_is_a_noop():
    job = FakeJob(due=False)
    services = BackgroundServices([job], tick_interval=0.01)
    services.stop()  # must not raise
    assert job.run_calls == 0


def test_start_is_idempotent():
    job = FakeJob(due=False)
    services = BackgroundServices([job], tick_interval=0.01)
    services.start()
    try:
        thread_first = services._thread
        services.start()  # must not spawn a second thread
        assert services._thread is thread_first
    finally:
        services.stop()


# ---------------------------------------------------------------------
# Integration: a background-scheduled revalidation and a manually-
# triggered one must not interleave and corrupt the cache. This is
# exactly the scenario LicenseManager's internal lock (Milestone B)
# exists for -- proving it here, at the point genuinely concurrent
# background-thread + main-thread callers first exist.
# ---------------------------------------------------------------------


class _FakeLicense:
    def __init__(self):
        self.is_valid = True
        self.tier = "pro"
        self.raw_key = "TRACKIT-fake.key"

    def activate(self, key, app_dir):
        return True, "ok"


class _FakeFingerprint:
    def get(self):
        from core.license_client.machine_fingerprint import FingerprintResult

        return FingerprintResult(value="fp-abc123", is_reliable=True)


class _SlowActivationClient:
    """Each call takes a deliberate, small amount of time so overlapping
    background-thread and main-thread calls are actually likely to race
    if LicenseManager's lock didn't serialize them."""

    def __init__(self):
        self.calls = 0
        self._count_lock = threading.Lock()

    def activate(self, *, license_key, machine_fingerprint):
        from core.license_client.activation_client import ActivationResult, LicenseState

        with self._count_lock:
            self.calls += 1
        time.sleep(0.01)
        return ActivationResult(
            activated=True,
            machine_id="11111111-1111-1111-1111-111111111111",
            license=LicenseState(tier="PRO", status="ACTIVE", max_devices=3, current_devices=1, expires_at=None),
        )

    def release(self, **kwargs):
        pass


class _FakeCache:
    """Deep-copies on save, same as test_license_manager.py's FakeCache --
    catches accidental in-place mutation / a torn write the same way a
    real encrypt/decrypt round trip to disk would."""

    def __init__(self):
        self._state = None
        self._lock = threading.Lock()

    def load(self):
        with self._lock:
            return self._state

    def save(self, state):
        import copy

        with self._lock:
            self._state = copy.deepcopy(state)

    def clear(self):
        with self._lock:
            self._state = None


def test_scheduled_and_manual_revalidation_do_not_interleave_or_corrupt_the_cache():
    client = _SlowActivationClient()
    cache = _FakeCache()
    manager = LicenseManager(
        license_=_FakeLicense(),
        activation_client=client,
        cache=cache,
        fingerprint=_FakeFingerprint(),
        app_dir=Path("C:/fake/appdata"),
        soft_grace=timedelta(seconds=0),  # always past soft grace -- always attempts the network
    )
    scheduler = ValidationScheduler(manager, interval=timedelta(seconds=0))
    services = BackgroundServices([scheduler], tick_interval=0.01)

    errors = []

    def manual_revalidate_loop():
        end = time.monotonic() + 0.2
        while time.monotonic() < end:
            try:
                manager.revalidate()
            except Exception as exc:  # would also fail the assertions below
                errors.append(exc)

    manual_thread = threading.Thread(target=manual_revalidate_loop)

    services.start()
    manual_thread.start()
    manual_thread.join()
    services.stop()

    assert errors == []
    # Whatever the final state is, it must be a single, whole, valid
    # CachedLicenseState -- never a half-written/mismatched record.
    final = cache.load()
    assert final is not None
    assert final.tier == "pro"
    assert final.status == "ACTIVE"
    assert client.calls >= 1

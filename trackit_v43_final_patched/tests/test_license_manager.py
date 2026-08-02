"""
tests/test_license_manager.py — tests for `LicenseManager`, the single
orchestration layer for licensing decisions.

Entirely against fakes for `core.licensing.License`, `ActivationClient`,
`LicenseCache`, and `MachineFingerprint` -- each of those already has its
own dedicated test file proving its real-world behavior (DPAPI, real WMI,
mocked HTTP). This file is about `LicenseManager`'s own logic: grace-period
math, clock-tamper handling, and the local/network split -- so a fake
clock and fake dependencies are exactly right here, not a compromise.
"""
import sys
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.license_client.activation_client import ActivationResult, DeviceInfo, LicenseState
from core.license_client.cache import SCHEMA_VERSION, CachedLicenseState
from core.license_client.errors import ActivationError, ActivationRequiresConnectivityError, NetworkError
from core.license_client.machine_fingerprint import FingerprintResult
from core.license_client.manager import LicenseManager


class FakeLicense:
    """Stands in for `core.licensing.License`."""

    def __init__(self, is_valid=True, tier="pro", raw_key="TRACKIT-fake.key"):
        self.is_valid = is_valid
        self.tier = tier
        self.raw_key = raw_key
        self.activate_calls = []
        self.activate_result = (True, "ok")

    def activate(self, key, app_dir):
        self.activate_calls.append((key, app_dir))
        if self.activate_result[0]:
            self.is_valid = True
            self.raw_key = key
        return self.activate_result


class FakeActivationClient:
    def __init__(self):
        self.activate_calls = []
        self.release_calls = []
        self.list_devices_calls = []
        self.release_device_calls = []
        self.activate_result = None
        self.activate_exception = None
        self.list_devices_result = []
        self.release_device_exception = None

    def activate(self, *, license_key, machine_fingerprint):
        self.activate_calls.append((license_key, machine_fingerprint))
        if self.activate_exception is not None:
            raise self.activate_exception
        return self.activate_result

    def release(self, *, license_key, machine_fingerprint):
        self.release_calls.append((license_key, machine_fingerprint))

    def list_devices(self, *, license_key, machine_fingerprint):
        self.list_devices_calls.append((license_key, machine_fingerprint))
        return self.list_devices_result

    def release_device(self, *, license_key, machine_id):
        self.release_device_calls.append((license_key, machine_id))
        if self.release_device_exception is not None:
            raise self.release_device_exception


class FakeCache:
    def __init__(self, initial=None):
        self._state = initial
        self.save_calls = []

    def load(self):
        return self._state

    def save(self, state):
        # dataclasses are mutable, so store a shallow copy to catch
        # accidental in-place mutation bugs the same way a real
        # encrypt/decrypt round trip would (each load/save is independent).
        import copy
        self._state = copy.deepcopy(state)
        self.save_calls.append(self._state)

    def clear(self):
        self._state = None


class FakeFingerprint:
    def __init__(self, value="fp-abc123", is_reliable=True):
        self._result = FingerprintResult(value=value, is_reliable=is_reliable)

    def get(self):
        return self._result


class FakeWitness:
    """Stands in for the registry-backed clock witness (core.shared.helpers.
    read_clock_witness/write_clock_witness) -- an in-memory box so tests
    never touch the real Windows registry. `None` initially, exactly like
    a fresh install with no registry value written yet."""

    def __init__(self, initial=None):
        self.value = initial

    def read(self):
        return self.value

    def write(self, iso_timestamp):
        self.value = iso_timestamp


@dataclass
class FakeClock:
    now: datetime

    def __call__(self):
        return self.now


def _result(tier="PRO", status="ACTIVE", max_devices=3, current_devices=1, expires_at=None):
    return ActivationResult(
        activated=True,
        machine_id="11111111-1111-1111-1111-111111111111",
        license=LicenseState(tier=tier, status=status, max_devices=max_devices, current_devices=current_devices, expires_at=expires_at),
    )


def _cached(now: datetime, **overrides) -> CachedLicenseState:
    defaults = dict(
        schema_version=SCHEMA_VERSION,
        tier="pro",
        status="ACTIVE",
        max_devices=3,
        current_devices=1,
        expires_at=None,
        machine_fingerprint="fp-abc123",
        last_validated_at=now.isoformat(),
        last_observed_at=now.isoformat(),
    )
    defaults.update(overrides)
    return CachedLicenseState(**defaults)


def _manager(license_=None, client=None, cache=None, fingerprint=None, now=None, witness=None, **kwargs):
    witness = witness or FakeWitness()
    kwargs.setdefault("witness_read", witness.read)
    kwargs.setdefault("witness_write", witness.write)
    return LicenseManager(
        license_=license_ or FakeLicense(),
        activation_client=client or FakeActivationClient(),
        cache=cache or FakeCache(),
        fingerprint=fingerprint or FakeFingerprint(),
        app_dir=Path("C:/fake/appdata"),
        clock=FakeClock(now or datetime(2026, 1, 15, tzinfo=timezone.utc)),
        **kwargs,
    )


# ---------------------------------------------------------------------
# activate()
# ---------------------------------------------------------------------


def test_activate_success(tmp_path):
    client = FakeActivationClient()
    client.activate_result = _result(tier="PRO", current_devices=1)
    manager = _manager(client=client)

    state = manager.activate("TRACKIT-real.key")

    assert state.tier == "pro"  # normalized to lowercase
    assert state.is_activated is True
    assert client.activate_calls == [("TRACKIT-real.key", "fp-abc123")]
    assert state.network_ok is True  # a live round trip just completed


def test_activate_does_not_call_network_if_local_signature_invalid():
    license_ = FakeLicense()
    license_.activate_result = (False, "Invalid license signature")
    client = FakeActivationClient()
    manager = _manager(license_=license_, client=client)

    with pytest.raises(ActivationError) as exc_info:
        manager.activate("TRACKIT-bad.key")

    assert exc_info.value.code == "invalid_local_signature"
    assert client.activate_calls == []  # never even attempted


def test_activate_offline_raises_activation_requires_connectivity():
    client = FakeActivationClient()
    client.activate_exception = NetworkError("network_error", "no connection")
    manager = _manager(client=client)

    with pytest.raises(ActivationRequiresConnectivityError):
        manager.activate("TRACKIT-real.key")


def test_activate_business_rejection_propagates_as_activation_error():
    client = FakeActivationClient()
    client.activate_exception = ActivationError("blacklisted", "This license has been blacklisted.", 403)
    manager = _manager(client=client)

    with pytest.raises(ActivationError) as exc_info:
        manager.activate("TRACKIT-real.key")
    assert exc_info.value.code == "blacklisted"


# ---------------------------------------------------------------------
# get_effective_state() -- pure local read, no network ever
# ---------------------------------------------------------------------


def test_effective_state_no_local_license():
    manager = _manager(license_=FakeLicense(is_valid=False))
    state = manager.get_effective_state()
    assert state.tier == "free"
    assert state.is_activated is False
    assert state.source == "no_local_license"


def test_effective_state_valid_license_no_cache_trusts_local_signature_only():
    manager = _manager(license_=FakeLicense(is_valid=True, tier="studio"), cache=FakeCache(None))
    state = manager.get_effective_state()
    assert state.tier == "studio"
    assert state.is_activated is True
    assert state.source == "local_only"


def test_effective_state_within_hard_limit_trusts_cache():
    now = datetime(2026, 1, 15, tzinfo=timezone.utc)
    cached = _cached(now - timedelta(days=20), tier="pro")  # within 30-day hard limit
    manager = _manager(cache=FakeCache(cached), now=now)
    state = manager.get_effective_state()
    assert state.tier == "pro"
    assert state.is_activated is True
    assert state.source == "cache"
    assert state.network_ok is None  # get_effective_state() never touches the network


def test_effective_state_past_hard_limit_falls_back_to_free():
    now = datetime(2026, 1, 15, tzinfo=timezone.utc)
    cached = _cached(now - timedelta(days=31))  # past the 30-day hard limit
    manager = _manager(cache=FakeCache(cached), now=now)
    state = manager.get_effective_state()
    assert state.tier == "free"
    assert state.is_activated is False
    assert state.source == "free_fallback"
    assert "grace period" in state.detail


def test_effective_state_clock_rollback_falls_back_to_free():
    now = datetime(2026, 1, 15, tzinfo=timezone.utc)
    cached = _cached(now, last_observed_at=(now + timedelta(days=5)).isoformat())  # "observed" a LATER time already
    manager = _manager(cache=FakeCache(cached), now=now)
    state = manager.get_effective_state()
    assert state.tier == "free"
    assert state.source == "free_fallback"
    assert "clock" in state.detail


# ---------------------------------------------------------------------
# revalidate()
# ---------------------------------------------------------------------


def test_revalidate_within_soft_grace_never_calls_the_network():
    now = datetime(2026, 1, 15, tzinfo=timezone.utc)
    cached = _cached(now - timedelta(days=3))  # within the 7-day soft grace
    client = FakeActivationClient()
    manager = _manager(cache=FakeCache(cached), client=client, now=now)

    state = manager.revalidate()

    assert client.activate_calls == []  # THE behavior that matters
    assert state.tier == "pro"
    assert state.source == "cache"
    assert state.network_ok is None  # no live attempt was made this call


def test_revalidate_past_soft_grace_calls_network_and_refreshes_cache():
    now = datetime(2026, 1, 15, tzinfo=timezone.utc)
    cached = _cached(now - timedelta(days=10))  # past 7-day soft grace, within 30-day hard limit
    client = FakeActivationClient()
    client.activate_result = _result(tier="STUDIO", current_devices=2)
    cache = FakeCache(cached)
    manager = _manager(cache=cache, client=client, now=now)

    state = manager.revalidate()

    assert len(client.activate_calls) == 1
    assert state.tier == "studio"  # fresh result, not the stale cached "pro"
    refreshed = cache.load()
    assert refreshed.last_validated_at == now.isoformat()
    assert state.network_ok is True  # a live call just succeeded


def test_revalidate_network_failure_within_hard_limit_trusts_stale_cache():
    now = datetime(2026, 1, 15, tzinfo=timezone.utc)
    cached = _cached(now - timedelta(days=25))  # past soft grace, within hard limit
    client = FakeActivationClient()
    client.activate_exception = NetworkError("network_error", "unreachable")
    manager = _manager(cache=FakeCache(cached), client=client, now=now)

    state = manager.revalidate()

    assert state.tier == "pro"
    assert state.is_activated is True
    assert state.source == "cache"
    assert state.network_ok is False  # a live attempt was made and it failed


def test_revalidate_network_failure_past_hard_limit_falls_back_to_free():
    now = datetime(2026, 1, 15, tzinfo=timezone.utc)
    cached = _cached(now - timedelta(days=31))  # past hard limit
    client = FakeActivationClient()
    client.activate_exception = NetworkError("network_error", "unreachable")
    manager = _manager(cache=FakeCache(cached), client=client, now=now)

    state = manager.revalidate()

    assert state.tier == "free"
    assert state.is_activated is False
    assert state.source == "free_fallback"
    assert state.network_ok is False


@pytest.mark.parametrize(
    "code,status_code",
    [("blacklisted", 403), ("license_status_invalid", 403), ("license_expired", 403), ("device_limit_reached", 409)],
)
def test_revalidate_business_rejection_falls_back_to_free_and_persists_the_reason(code, status_code):
    now = datetime(2026, 1, 15, tzinfo=timezone.utc)
    cached = _cached(now - timedelta(days=10))
    client = FakeActivationClient()
    client.activate_exception = ActivationError(code, "rejected", status_code)
    cache = FakeCache(cached)
    manager = _manager(cache=cache, client=client, now=now)

    state = manager.revalidate()

    assert state.tier == "free"
    assert state.is_activated is False
    assert state.source == "revoked"
    assert state.detail == code
    assert cache.load().status == code  # persisted, so a restart also sees "free"
    assert state.network_ok is True  # the round trip succeeded -- this is not a transient failure


def test_revalidate_clock_rollback_discards_cache_and_attempts_network():
    now = datetime(2026, 1, 15, tzinfo=timezone.utc)
    cached = _cached(now - timedelta(days=1), last_observed_at=(now + timedelta(days=5)).isoformat())
    client = FakeActivationClient()
    client.activate_result = _result(tier="PRO")
    manager = _manager(cache=FakeCache(cached), client=client, now=now)

    state = manager.revalidate()

    assert len(client.activate_calls) == 1  # NOT skipped via the (untrustworthy) soft-grace check
    assert state.source == "cache"  # succeeded, so back to a fresh cache-backed state


def test_revalidate_touches_last_observed_at_even_when_trusting_cache():
    now = datetime(2026, 1, 15, tzinfo=timezone.utc)
    earlier_observed = now - timedelta(days=3)
    cached = _cached(now - timedelta(days=3), last_observed_at=earlier_observed.isoformat())
    cache = FakeCache(cached)
    manager = _manager(cache=cache, now=now)

    manager.revalidate()

    assert cache.load().last_observed_at == now.isoformat()


def test_revalidate_no_local_license_is_a_pure_noop():
    client = FakeActivationClient()
    manager = _manager(license_=FakeLicense(is_valid=False), client=client)
    state = manager.revalidate()
    assert state.tier == "free"
    assert client.activate_calls == []


# ---------------------------------------------------------------------
# release()
# ---------------------------------------------------------------------


def test_release_calls_network_and_clears_cache():
    client = FakeActivationClient()
    cache = FakeCache(_cached(datetime(2026, 1, 1, tzinfo=timezone.utc)))
    license_ = FakeLicense(raw_key="TRACKIT-real.key")
    manager = _manager(license_=license_, client=client, cache=cache)

    manager.release()

    assert client.release_calls == [("TRACKIT-real.key", "fp-abc123")]
    assert cache.load() is None


def test_release_propagates_network_errors_and_does_not_clear_cache():
    client = FakeActivationClient()
    client.release = lambda **kwargs: (_ for _ in ()).throw(NetworkError("network_error", "unreachable"))
    cache = FakeCache(_cached(datetime(2026, 1, 1, tzinfo=timezone.utc)))
    manager = _manager(client=client, cache=cache)

    with pytest.raises(NetworkError):
        manager.release()

    assert cache.load() is not None  # not cleared -- we don't know the seat was actually freed


def test_release_on_no_local_license_is_a_noop():
    client = FakeActivationClient()
    manager = _manager(license_=FakeLicense(is_valid=False), client=client)
    manager.release()
    assert client.release_calls == []


# ---------------------------------------------------------------------
# list_devices() / release_device() -- self-service device management
# ---------------------------------------------------------------------


def test_list_devices_calls_network_with_own_key_and_fingerprint():
    client = FakeActivationClient()
    client.list_devices_result = [
        DeviceInfo("id-1", "OFFICE-PC", "10.0", "CPU", "43.0.0", "2026-01-01T00:00:00Z", True),
        DeviceInfo("id-2", "LAPTOP", None, None, None, "2026-01-02T00:00:00Z", False),
    ]
    license_ = FakeLicense(raw_key="TRACKIT-real.key")
    manager = _manager(license_=license_, client=client)

    devices = manager.list_devices()

    assert client.list_devices_calls == [("TRACKIT-real.key", "fp-abc123")]
    assert len(devices) == 2
    assert devices[0].is_current is True


def test_list_devices_on_no_local_license_raises_activation_error():
    manager = _manager(license_=FakeLicense(is_valid=False))
    with pytest.raises(ActivationError) as exc_info:
        manager.list_devices()
    assert exc_info.value.code == "no_local_license"


def test_release_device_current_clears_cache():
    client = FakeActivationClient()
    cache = FakeCache(_cached(datetime(2026, 1, 1, tzinfo=timezone.utc)))
    license_ = FakeLicense(raw_key="TRACKIT-real.key")
    manager = _manager(license_=license_, client=client, cache=cache)

    manager.release_device("id-1", is_current=True)

    assert client.release_device_calls == [("TRACKIT-real.key", "id-1")]
    assert cache.load() is None


def test_release_device_other_does_not_touch_cache():
    client = FakeActivationClient()
    cache = FakeCache(_cached(datetime(2026, 1, 1, tzinfo=timezone.utc)))
    manager = _manager(client=client, cache=cache)

    manager.release_device("id-2", is_current=False)

    assert client.release_device_calls == [("TRACKIT-fake.key", "id-2")]
    assert cache.load() is not None  # a different device was released -- our own state is untouched


def test_release_device_propagates_errors_and_does_not_clear_cache():
    client = FakeActivationClient()
    client.release_device_exception = ActivationError("machine_not_found", "not found", 404)
    cache = FakeCache(_cached(datetime(2026, 1, 1, tzinfo=timezone.utc)))
    manager = _manager(client=client, cache=cache)

    with pytest.raises(ActivationError):
        manager.release_device("id-1", is_current=True)

    assert cache.load() is not None  # release failed -- nothing locally changed


# ---------------------------------------------------------------------
# Locking -- concurrent activate()/revalidate() must not interleave
# ---------------------------------------------------------------------


def test_concurrent_calls_are_serialized_by_the_lock():
    """
    A slow fake network call, invoked from two threads at once, must not
    let a second call start its own network round trip while the first is
    still "in flight" -- proves the constructor's `threading.Lock()`
    actually serializes `activate()`/`revalidate()` rather than just
    existing unused.

    Uses `activate()` from both threads rather than `revalidate()`:
    `activate()` always calls the network unconditionally, so this test
    isn't sensitive to grace-period state. An earlier version of this test
    used two concurrent `revalidate()` calls and only observed one network
    call -- not a bug, but a genuinely correct and efficient property of
    `revalidate()`: the second call, after waiting for the lock, saw the
    cache the first call had just refreshed and correctly decided it was
    now within the soft-grace window, skipping its own network attempt.
    That's worth knowing, but it doesn't test what this test is actually
    for.
    """
    call_log = []
    lock_for_log = threading.Lock()

    class SlowActivationClient(FakeActivationClient):
        def activate(self, *, license_key, machine_fingerprint):
            with lock_for_log:
                call_log.append("start")
            time.sleep(0.05)
            with lock_for_log:
                call_log.append("end")
            return _result()

    manager = _manager(client=SlowActivationClient())

    threads = [
        threading.Thread(target=manager.activate, args=(f"TRACKIT-key-{i}.sig",)) for i in range(2)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    # If the lock works, each call's "start"/"end" pair is contiguous:
    # ["start", "end", "start", "end"] -- never interleaved as
    # ["start", "start", "end", "end"].
    assert call_log == ["start", "end", "start", "end"]


def test_concurrent_revalidate_calls_collapse_into_a_single_network_call():
    """
    The flip side of the lock test above: two concurrent `revalidate()`
    calls against a cache that's past soft grace should result in only
    ONE actual network call, not two. The first call refreshes the cache;
    the second, once it gets the lock, re-reads that now-fresh cache and
    correctly decides it's within soft grace, skipping its own network
    attempt entirely. This is a real, correct efficiency property of the
    lock-guarded read-then-write sequence, not an accident -- worth
    asserting explicitly rather than only discovering it once by surprise.
    """
    client = FakeActivationClient()
    client.activate_result = _result()
    original_activate = client.activate
    call_count = {"n": 0}

    def counting_activate(**kwargs):
        call_count["n"] += 1
        time.sleep(0.02)
        return original_activate(**kwargs)

    client.activate = counting_activate

    now = datetime(2026, 1, 15, tzinfo=timezone.utc)
    cached = _cached(now - timedelta(days=10))  # past soft grace
    manager = _manager(cache=FakeCache(cached), client=client, now=now)

    threads = [threading.Thread(target=manager.revalidate) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert call_count["n"] == 1


# ---------------------------------------------------------------------
# Clock-tamper witness -- the registry-backed second signal (Milestone E)
# ---------------------------------------------------------------------


def test_registry_witness_alone_detects_a_clock_rollback():
    """
    Even when the CACHE's own last_observed_at looks fine, a registry
    witness that recorded a LATER time than "now" must independently
    trigger the same "don't trust it" handling -- the whole point of a
    second, separate witness (architecture doc §4/§5).
    """
    now = datetime(2026, 1, 15, tzinfo=timezone.utc)
    cached = _cached(now - timedelta(days=1), last_observed_at=(now - timedelta(hours=1)).isoformat())
    witness = FakeWitness(initial=(now + timedelta(days=5)).isoformat())  # registry saw a LATER time already
    client = FakeActivationClient()
    client.activate_result = _result(tier="PRO")
    manager = _manager(cache=FakeCache(cached), client=client, witness=witness, now=now)

    state = manager.revalidate()

    assert len(client.activate_calls) == 1  # NOT skipped via the (untrustworthy) soft-grace check
    assert state.source == "cache"  # succeeded, so back to a fresh cache-backed state


def test_revalidate_writes_the_registry_witness_on_a_live_success():
    now = datetime(2026, 1, 15, tzinfo=timezone.utc)
    cached = _cached(now - timedelta(days=10))  # past soft grace -- forces a live call
    witness = FakeWitness()
    client = FakeActivationClient()
    client.activate_result = _result()
    manager = _manager(cache=FakeCache(cached), client=client, witness=witness, now=now)

    manager.revalidate()

    assert witness.value == now.isoformat()


def test_revalidate_within_soft_grace_still_touches_the_registry_witness():
    now = datetime(2026, 1, 15, tzinfo=timezone.utc)
    cached = _cached(now - timedelta(days=3))  # within soft grace -- skip-network path
    witness = FakeWitness()
    manager = _manager(cache=FakeCache(cached), witness=witness, now=now)

    manager.revalidate()

    assert witness.value == now.isoformat()


# ---------------------------------------------------------------------
# get_banner_state() -- the six banner buckets the Settings UI renders
# ---------------------------------------------------------------------


def test_banner_no_local_license_is_activation_required():
    manager = _manager(license_=FakeLicense(is_valid=False))
    banner = manager.get_banner_state()
    assert banner.level == "activation_required"


def test_banner_local_only_is_healthy():
    manager = _manager(license_=FakeLicense(is_valid=True, tier="pro"), cache=FakeCache(None))
    banner = manager.get_banner_state()
    assert banner.level == "healthy"


def test_banner_cache_within_soft_grace_is_healthy():
    now = datetime(2026, 1, 15, tzinfo=timezone.utc)
    cached = _cached(now - timedelta(days=2))  # within 7-day soft grace
    manager = _manager(cache=FakeCache(cached), now=now)
    banner = manager.get_banner_state()
    assert banner.level == "healthy"


def test_banner_past_soft_grace_with_no_recent_attempt_is_grace():
    """No revalidate() has run yet this session (network_ok defaults to
    None) -- just haven't checked recently, not a known failure."""
    now = datetime(2026, 1, 15, tzinfo=timezone.utc)
    cached = _cached(now - timedelta(days=10))  # past soft grace, within hard limit
    manager = _manager(cache=FakeCache(cached), now=now)
    banner = manager.get_banner_state()
    assert banner.level == "grace"
    assert "day" in banner.message


def test_banner_past_soft_grace_after_a_failed_attempt_is_offline_cached():
    now = datetime(2026, 1, 15, tzinfo=timezone.utc)
    cached = _cached(now - timedelta(days=10))
    client = FakeActivationClient()
    client.activate_exception = NetworkError("network_error", "unreachable")
    manager = _manager(cache=FakeCache(cached), client=client, now=now)

    manager.revalidate()  # sets _last_network_ok = False
    banner = manager.get_banner_state()

    assert banner.level == "offline_cached"


def test_banner_hard_limit_exceeded_is_expired():
    now = datetime(2026, 1, 15, tzinfo=timezone.utc)
    cached = _cached(now - timedelta(days=31))  # past 30-day hard limit
    manager = _manager(cache=FakeCache(cached), now=now)
    banner = manager.get_banner_state()
    assert banner.level == "expired"


def test_banner_clock_rollback_is_expired():
    now = datetime(2026, 1, 15, tzinfo=timezone.utc)
    cached = _cached(now, last_observed_at=(now + timedelta(days=5)).isoformat())
    manager = _manager(cache=FakeCache(cached), now=now)
    banner = manager.get_banner_state()
    assert banner.level == "expired"
    assert "clock" in banner.message.lower()


def test_banner_revoked_license_expired_code_is_expired():
    now = datetime(2026, 1, 15, tzinfo=timezone.utc)
    cached = _cached(now - timedelta(days=10))
    client = FakeActivationClient()
    client.activate_exception = ActivationError("license_expired", "rejected", 403)
    manager = _manager(cache=FakeCache(cached), client=client, now=now)

    manager.revalidate()
    banner = manager.get_banner_state()

    assert banner.level == "expired"


def test_banner_revoked_blacklisted_is_revoked():
    now = datetime(2026, 1, 15, tzinfo=timezone.utc)
    cached = _cached(now - timedelta(days=10))
    client = FakeActivationClient()
    client.activate_exception = ActivationError("blacklisted", "rejected", 403)
    manager = _manager(cache=FakeCache(cached), client=client, now=now)

    manager.revalidate()
    banner = manager.get_banner_state()

    assert banner.level == "revoked"


def test_banner_revoked_other_code_is_revoked():
    now = datetime(2026, 1, 15, tzinfo=timezone.utc)
    cached = _cached(now - timedelta(days=10))
    client = FakeActivationClient()
    client.activate_exception = ActivationError("device_limit_reached", "rejected", 409)
    manager = _manager(cache=FakeCache(cached), client=client, now=now)

    manager.revalidate()
    banner = manager.get_banner_state()

    assert banner.level == "revoked"
    assert "device_limit_reached" in banner.message

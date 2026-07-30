"""
tests/test_license_cache.py — tests for the encrypted local license
snapshot (`core.license_client.cache.LicenseCache`).

Uses the *real* `SecureStorage` (real DPAPI) against a temp file, same
reasoning as `test_secure_storage.py`: there's no meaningful way to fake
DPAPI that would prove anything about the actual corrupted/tampered-blob
behavior this module's graceful-fallback logic depends on.
"""
import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.license_client.cache import SCHEMA_VERSION, CachedLicenseState, LicenseCache
from core.license_client.secure_storage import SecureStorage


def _sample_state(**overrides) -> CachedLicenseState:
    defaults = dict(
        schema_version=SCHEMA_VERSION,
        tier="pro",
        status="ACTIVE",
        max_devices=3,
        current_devices=1,
        expires_at=None,
        machine_fingerprint="fp-abc123",
        last_validated_at="2026-01-01T00:00:00+00:00",
        last_observed_at="2026-01-01T00:00:00+00:00",
    )
    defaults.update(overrides)
    return CachedLicenseState(**defaults)


@pytest.fixture()
def cache(tmp_path):
    return LicenseCache(SecureStorage(), tmp_path / "license_cache.bin")


def test_load_returns_none_when_file_does_not_exist(cache):
    assert cache.load() is None


def test_save_then_load_round_trips(cache):
    state = _sample_state()
    cache.save(state)
    loaded = cache.load()
    assert loaded == state


def test_load_returns_none_for_corrupted_file(cache, tmp_path):
    cache.save(_sample_state())
    path = tmp_path / "license_cache.bin"
    original = path.read_bytes()
    path.write_bytes(original[:-4] + bytes(b ^ 0xFF for b in original[-4:]))

    assert cache.load() is None


def test_load_returns_none_for_schema_version_mismatch(cache):
    cache.save(_sample_state(schema_version=999))
    assert cache.load() is None


def test_clear_removes_the_file(cache, tmp_path):
    cache.save(_sample_state())
    assert (tmp_path / "license_cache.bin").exists()
    cache.clear()
    assert not (tmp_path / "license_cache.bin").exists()
    assert cache.load() is None


def test_clear_on_a_missing_file_does_not_raise(cache):
    cache.clear()  # never saved -- must be a no-op, not an error


def test_save_creates_parent_directory_if_missing(tmp_path):
    nested = tmp_path / "does" / "not" / "exist" / "license_cache.bin"
    cache = LicenseCache(SecureStorage(), nested)
    cache.save(_sample_state())
    assert cache.load() == _sample_state()

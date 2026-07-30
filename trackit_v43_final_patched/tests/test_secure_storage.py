"""
tests/test_secure_storage.py — tests for DPAPI-backed local encryption.

These run against the *real* Windows DPAPI, not a mock -- there's no
meaningful way to fake CryptProtectData/CryptUnprotectData that would
actually prove anything about the real behavior this module depends on
(confirmed once already, empirically, while building `secure_storage.py`:
a tampered blob genuinely fails to decrypt rather than silently returning
garbage). This requires running on Windows, which every other TrackIt
test already assumes (pywin32 is a hard dependency of the whole project).
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.license_client.errors import SecureStorageError
from core.license_client.secure_storage import SecureStorage


@pytest.fixture()
def storage():
    return SecureStorage()


def test_round_trip_returns_original_bytes(storage):
    original = b'{"tier": "PRO", "current_devices": 2}'
    encrypted = storage.encrypt(original)
    assert encrypted != original
    assert storage.decrypt(encrypted) == original


def test_empty_bytes_round_trip(storage):
    encrypted = storage.encrypt(b"")
    assert storage.decrypt(encrypted) == b""


def test_tampered_ciphertext_raises_secure_storage_error(storage):
    encrypted = storage.encrypt(b"some license cache payload")
    tampered = encrypted[:-4] + bytes(b ^ 0xFF for b in encrypted[-4:])
    with pytest.raises(SecureStorageError):
        storage.decrypt(tampered)


def test_truncated_ciphertext_raises_secure_storage_error(storage):
    encrypted = storage.encrypt(b"some license cache payload")
    with pytest.raises(SecureStorageError):
        storage.decrypt(encrypted[: len(encrypted) // 2])


def test_garbage_bytes_raise_secure_storage_error(storage):
    with pytest.raises(SecureStorageError):
        storage.decrypt(b"not a real dpapi blob at all")


def test_large_payload_round_trip(storage):
    original = b"x" * 100_000
    encrypted = storage.encrypt(original)
    assert storage.decrypt(encrypted) == original

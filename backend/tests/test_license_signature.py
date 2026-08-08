"""
tests/test_license_signature.py — direct unit tests for
app.core.license_signature.verify_license_key(), independent of the full
HTTP activation flow already covered by test_activations.py.

M9: proves the dual-trusted-key verification added for the signing-key
rotation. Every key used here is a throwaway, per-test Ed25519 keypair --
never the real production key.
"""
import base64
import json

import nacl.signing
import pytest

import app.core.license_signature as sigmod
from app.core.license_signature import InvalidLicenseSignatureError, verify_license_key


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _make_key(signing_key, *, tier="PRO", customer="Test Customer",
              issued="2026-01-01", version=1) -> str:
    payload = {"tier": tier, "customer": customer, "issued": issued, "version": version}
    payload_bytes = json.dumps(payload).encode("utf-8")
    signature = signing_key.sign(payload_bytes).signature
    return f"TRACKIT-{_b64e(payload_bytes)}.{_b64e(signature)}"


@pytest.fixture()
def two_keys(monkeypatch):
    """Two throwaway keypairs standing in for the real new/old signing
    keys, patched in as [new, old] -- mirroring the desktop's identical
    test setup in tests/test_licensing.py."""
    sk_new = nacl.signing.SigningKey.generate()
    sk_old = nacl.signing.SigningKey.generate()
    monkeypatch.setattr(
        sigmod, "_TRUSTED_PUBLIC_KEYS_B64",
        [_b64e(bytes(sk_new.verify_key)), _b64e(bytes(sk_old.verify_key))])
    return sk_new, sk_old


def test_new_key_verifies_when_listed_first(two_keys):
    sk_new, _sk_old = two_keys
    key = _make_key(sk_new, tier="PRO")
    payload = verify_license_key(key)
    assert payload["tier"] == "PRO"


def test_old_key_still_verifies_when_new_key_added(two_keys):
    _sk_new, sk_old = two_keys
    key = _make_key(sk_old, tier="STUDIO")
    payload = verify_license_key(key)
    assert payload["tier"] == "STUDIO"


def test_key_not_in_trusted_list_is_rejected(two_keys):
    untrusted = nacl.signing.SigningKey.generate()
    key = _make_key(untrusted, tier="PRO")
    with pytest.raises(InvalidLicenseSignatureError):
        verify_license_key(key)


def test_tampered_signature_rejected(two_keys):
    sk_new, _sk_old = two_keys
    key = _make_key(sk_new, tier="PRO")
    payload_b64 = key.split("-", 1)[1].rsplit(".", 1)[0]
    tampered = f"TRACKIT-{payload_b64}." + "A" * 86
    with pytest.raises(InvalidLicenseSignatureError):
        verify_license_key(tampered)

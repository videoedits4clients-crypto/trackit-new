"""
tests/test_license_signature.py — direct unit tests for
app.core.license_signature.verify_license_key(), independent of the full
HTTP activation flow already covered by test_activations.py.

M9 Phase 2: proves the dual-trusted-key verification added for the
signing-key rotation. M9 Phase 3: proves the signing half
(sign_license_payload / _load_signing_key) fails closed on a missing or
malformed key, signs correctly with a valid one, and produces output the
existing verifier (and, by construction, the desktop's own verifier)
accepts. Every key used here is a throwaway, per-test Ed25519 keypair --
never the real production key.
"""
import base64
import json

import nacl.signing
import pytest

import app.core.license_signature as sigmod
from app.core.config import get_settings
from app.core.license_signature import (
    InvalidLicenseSignatureError,
    InvalidSigningKeyConfigurationError,
    SigningKeyNotConfiguredError,
    sign_license_payload,
    verify_license_key,
)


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


class TestSignLicensePayload:
    """M9 Phase 3: sign_license_payload() / _load_signing_key() -- fails
    closed on a missing or malformed signing key, signs correctly with a
    valid one, and produces output the existing verifier (and, by
    construction, the desktop's own identical verifier) accepts without
    any desktop-side changes. Every key here is a throwaway, per-test
    Ed25519 keypair -- never the real production key."""

    _PAYLOAD = {"tier": "PRO", "customer": "Test", "issued": "2026-01-01", "version": 1}

    def test_missing_signing_key_fails_closed(self, monkeypatch):
        monkeypatch.setattr(get_settings(), "LICENSE_SIGNING_PRIVATE_KEY_B64", "")
        with pytest.raises(SigningKeyNotConfiguredError):
            sign_license_payload(self._PAYLOAD)

    def test_malformed_signing_key_rejected(self, monkeypatch):
        monkeypatch.setattr(get_settings(), "LICENSE_SIGNING_PRIVATE_KEY_B64", "!!!garbage!!!")
        with pytest.raises(InvalidSigningKeyConfigurationError):
            sign_license_payload(self._PAYLOAD)

    def test_wrong_length_signing_key_rejected(self, monkeypatch):
        # Valid base64, but decodes to the wrong byte count for an Ed25519 seed.
        too_short = _b64e(b"not-32-bytes")
        monkeypatch.setattr(get_settings(), "LICENSE_SIGNING_PRIVATE_KEY_B64", too_short)
        with pytest.raises(InvalidSigningKeyConfigurationError):
            sign_license_payload(self._PAYLOAD)

    def test_valid_signing_key_loads_and_signs(self, monkeypatch):
        sk = nacl.signing.SigningKey.generate()
        monkeypatch.setattr(get_settings(), "LICENSE_SIGNING_PRIVATE_KEY_B64", _b64e(bytes(sk)))
        key = sign_license_payload(self._PAYLOAD)
        assert key.startswith("TRACKIT-")
        assert key.count(".") == 1

    def test_signed_payload_verifies_with_matching_public_key(self, monkeypatch):
        """Verify independently via raw VerifyKey, decoupled from the
        trusted-keys list -- proves the signing routine is
        cryptographically correct, and uses the exact serialization
        (compact JSON, url-safe unpadded base64, TRACKIT- prefix) the
        desktop verifier expects."""
        sk = nacl.signing.SigningKey.generate()
        monkeypatch.setattr(get_settings(), "LICENSE_SIGNING_PRIVATE_KEY_B64", _b64e(bytes(sk)))
        key = sign_license_payload(self._PAYLOAD)

        payload_b64, sig_b64 = key.split("-", 1)[1].rsplit(".", 1)
        payload_bytes = sigmod._b64decode(payload_b64)
        sig_bytes = sigmod._b64decode(sig_b64)
        sk.verify_key.verify(payload_bytes, sig_bytes)  # raises BadSignatureError if invalid

        assert json.loads(payload_bytes.decode("utf-8")) == self._PAYLOAD
        assert json.dumps(self._PAYLOAD, separators=(",", ":")).encode("utf-8") == payload_bytes

    def test_signed_payload_verifies_through_verify_license_key(self, monkeypatch):
        """End-to-end: the signer's output is accepted by the existing
        verifier once its public key is trusted -- proves format
        compatibility without any desktop-side changes."""
        sk = nacl.signing.SigningKey.generate()
        monkeypatch.setattr(get_settings(), "LICENSE_SIGNING_PRIVATE_KEY_B64", _b64e(bytes(sk)))
        monkeypatch.setattr(sigmod, "_TRUSTED_PUBLIC_KEYS_B64", [_b64e(bytes(sk.verify_key))])

        key = sign_license_payload(self._PAYLOAD)
        payload = verify_license_key(key)
        assert payload == self._PAYLOAD

    def test_signing_key_error_messages_never_contain_key_material(self, monkeypatch):
        configured_value = _b64e(b"looks-like-a-secret-but-is-only-a-test-value!!")
        monkeypatch.setattr(get_settings(), "LICENSE_SIGNING_PRIVATE_KEY_B64", configured_value)
        with pytest.raises(InvalidSigningKeyConfigurationError) as exc_info:
            sign_license_payload(self._PAYLOAD)
        assert configured_value not in str(exc_info.value)

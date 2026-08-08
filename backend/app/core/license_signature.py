"""
Ed25519 license-key signature verification.

Ported byte-for-byte from the desktop app's actual source
(`trackit_v43_final_patched/core/licensing.py`, read directly rather than
reconstructed from a summary) -- same public key, same custom
`_b64decode`, same `TRACKIT-` prefix / `.`-`rsplit` parsing, same PyNaCl
`VerifyKey.verify()` call, same `version != 1` rejection. A key that
verifies on the desktop verifies identically here.

This is the one thing this backend did not do before Phase 4 -- Phase 2
deliberately left signature verification to the desktop app alone, since
at the time every endpoint was admin/Postman-only. `POST /activations` is
the first endpoint meant to be called by real customer installs over the
open internet, so verifying the key is genuine before ever touching the
database is the one cheap gate available before real authentication
exists.

Deliberately narrow: this only confirms the key is genuine and
structurally well-formed (right prefix, decodable, valid signature,
supported payload version). It does NOT check the payload's `tier`
against anything -- `License.tier`/`status` in this backend's database
remain the sole authority for business decisions (see
`app.services.license_service`), because an admin can retier or
re-status a license via `PATCH` without ever reissuing a new signed key.
Cross-checking the signed payload's tier against the DB would break every
future activation the moment an admin makes an ordinary tier change --
not something to introduce silently.

M9 Phase 3 adds the signing half (`sign_license_payload`) alongside the
verification half above -- this backend can now hold the production
private key (via `LICENSE_SIGNING_PRIVATE_KEY_B64`, see
`app.core.config.Settings`) and produce license keys itself. The output
format is deliberately byte-for-byte identical to what
`tools/generate_license.py` (the desktop app's existing offline license
generator) and the desktop's own verifier
(`core/licensing.py::License._verify_key`) already produce/expect: the
same compact JSON serialization (`separators=(",", ":")`), the same
URL-safe unpadded base64 encoding, the same `TRACKIT-<payload>.<sig>`
assembly. This is not a new format -- it is the existing one, just signed
from a new location. Signing does not change verification in any way;
`verify_license_key` and `_TRUSTED_PUBLIC_KEYS_B64` above are untouched.
"""
import base64
import json

from nacl.exceptions import BadSignatureError
from nacl.signing import SigningKey, VerifyKey

from app.core.config import get_settings

# M9: ordered list of trusted public keys, newest first -- see the
# identical constant and comment in the desktop's core/licensing.py for
# the full rationale. Both must verify during the key-rotation
# transition; public keys are not secrets, safe to hardcode.
_TRUSTED_PUBLIC_KEYS_B64 = [
    "IWCCKDsqBl6Fdrs2LZ8hqM7sAupsqXg3cNazKdMoILM",  # new (M9 rotation)
    "jxbHDL1W_8IbB4sZm8WYas-OUrrWuyHcUQQMOgBSoIY",  # old (original -- kept for existing licenses)
]
_KEY_PREFIX = "TRACKIT-"
_SUPPORTED_VERSION = 1


class InvalidLicenseSignatureError(Exception):
    """Raised when a license key fails structural or cryptographic verification."""


class SigningKeyNotConfiguredError(Exception):
    """Raised when LICENSE_SIGNING_PRIVATE_KEY_B64 is unset -- fails closed."""


class InvalidSigningKeyConfigurationError(Exception):
    """Raised when LICENSE_SIGNING_PRIVATE_KEY_B64 is set but malformed.

    Never includes the configured value itself -- only a generic
    description of what's wrong -- since this can end up in logs/error
    responses and the value may be (or resemble) real key material.
    """


def _b64decode(s: str) -> bytes:
    """URL-safe base64 decode, tolerant of missing padding -- identical to the desktop app's helper."""
    s = s.replace("-", "+").replace("_", "/")
    pad = 4 - len(s) % 4
    if pad != 4:
        s += "=" * pad
    return base64.b64decode(s)


def verify_license_key(key: str) -> dict:
    """
    Verify a TrackIt license key's Ed25519 signature and return its decoded
    payload dict. Raises `InvalidLicenseSignatureError` on any problem --
    wrong prefix, missing separator, undecodable base64, bad signature,
    unparseable JSON, or an unsupported payload version.
    """
    if not key.startswith(_KEY_PREFIX):
        raise InvalidLicenseSignatureError("Not a TrackIt license key")

    body = key[len(_KEY_PREFIX):]
    if "." not in body:
        raise InvalidLicenseSignatureError("Malformed license key (missing separator)")

    payload_b64, sig_b64 = body.rsplit(".", 1)

    try:
        payload_bytes = _b64decode(payload_b64)
        sig_bytes = _b64decode(sig_b64)
    except Exception as exc:
        raise InvalidLicenseSignatureError("Cannot decode license key (corrupted)") from exc

    # M9: try each trusted key in order (new first); a license verifies if
    # ANY of them accept it. Only raise once every key has failed.
    verified = False
    other_exc = None
    for pub_key_b64 in _TRUSTED_PUBLIC_KEYS_B64:
        try:
            verify_key = VerifyKey(_b64decode(pub_key_b64))
            verify_key.verify(payload_bytes, sig_bytes)
            verified = True
            break
        except BadSignatureError:
            continue
        except Exception as exc:
            # Matches the desktop source's fallback exactly: PyNaCl raises
            # its own ValueError (not BadSignatureError) for malformed-
            # length input -- e.g. a corrupted signature that decodes to
            # something other than 64 bytes. Found as a real bug during
            # live verification (a garbage key produced an unhandled 500
            # instead of a clean 403) -- the desktop's `except Exception
            # as exc: raise LicenseInvalidError(...)` fallback was dropped
            # in the initial port; this restores it.
            other_exc = exc
            continue
    if not verified:
        if other_exc is not None:
            raise InvalidLicenseSignatureError(
                f"Signature verification failed: {other_exc}"
            ) from other_exc
        raise InvalidLicenseSignatureError(
            "Invalid license signature -- key may be tampered or forged"
        )

    try:
        payload = json.loads(payload_bytes.decode("utf-8"))
    except Exception as exc:
        raise InvalidLicenseSignatureError("Cannot parse license payload") from exc

    version = payload.get("version", 0)
    if version != _SUPPORTED_VERSION:
        raise InvalidLicenseSignatureError(f"Unsupported license format version: {version}")

    return payload


def _b64encode(raw: bytes) -> str:
    """URL-safe base64 encode, no padding -- identical to `tools/generate_license.py`'s `_b64e` and the desktop's own helper."""
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _load_signing_key() -> SigningKey:
    """
    Load and validate the production Ed25519 private signing key from
    `LICENSE_SIGNING_PRIVATE_KEY_B64`. Fails closed: raises
    `SigningKeyNotConfiguredError` if unset, `InvalidSigningKeyConfigurationError`
    if set but malformed. Never logs or includes the configured value in
    any exception message.
    """
    key_b64 = get_settings().LICENSE_SIGNING_PRIVATE_KEY_B64
    if not key_b64:
        raise SigningKeyNotConfiguredError(
            "LICENSE_SIGNING_PRIVATE_KEY_B64 is not configured")

    try:
        seed = _b64decode(key_b64)
    except Exception as exc:
        raise InvalidSigningKeyConfigurationError(
            "LICENSE_SIGNING_PRIVATE_KEY_B64 is not valid base64"
        ) from exc

    if len(seed) != 32:
        raise InvalidSigningKeyConfigurationError(
            "LICENSE_SIGNING_PRIVATE_KEY_B64 must decode to a 32-byte Ed25519 seed"
        )

    try:
        return SigningKey(seed)
    except Exception as exc:
        raise InvalidSigningKeyConfigurationError(
            "LICENSE_SIGNING_PRIVATE_KEY_B64 is not a valid Ed25519 seed"
        ) from exc


def sign_license_payload(payload: dict) -> str:
    """
    Sign a license payload dict with the configured production private key
    and return a `TRACKIT-<payload>.<sig>` key string.

    Uses the exact serialization/encoding convention already established
    by `tools/generate_license.py` and consumed by `verify_license_key`
    above and the desktop's `core/licensing.py::License._verify_key` --
    compact JSON (`separators=(",", ":")`), URL-safe unpadded base64, same
    `TRACKIT-` prefix and `.` separator. A key produced here verifies on
    the desktop app with zero desktop-side changes.

    Fails closed via `_load_signing_key`: raises `SigningKeyNotConfiguredError`
    or `InvalidSigningKeyConfigurationError` if the signing key is missing
    or malformed.
    """
    signing_key = _load_signing_key()
    payload_bytes = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    signature = signing_key.sign(payload_bytes).signature
    return f"{_KEY_PREFIX}{_b64encode(payload_bytes)}.{_b64encode(signature)}"

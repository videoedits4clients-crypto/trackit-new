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
"""
import base64
import json

from nacl.exceptions import BadSignatureError
from nacl.signing import VerifyKey

_PUBLIC_KEY_B64 = "jxbHDL1W_8IbB4sZm8WYas-OUrrWuyHcUQQMOgBSoIY"
_KEY_PREFIX = "TRACKIT-"
_SUPPORTED_VERSION = 1


class InvalidLicenseSignatureError(Exception):
    """Raised when a license key fails structural or cryptographic verification."""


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

    try:
        verify_key = VerifyKey(_b64decode(_PUBLIC_KEY_B64))
        verify_key.verify(payload_bytes, sig_bytes)
    except BadSignatureError as exc:
        raise InvalidLicenseSignatureError(
            "Invalid license signature -- key may be tampered or forged"
        ) from exc
    except Exception as exc:
        # Matches the desktop source's fallback exactly: PyNaCl raises its
        # own ValueError (not BadSignatureError) for malformed-length
        # input -- e.g. a corrupted signature that decodes to something
        # other than 64 bytes. Found as a real bug during live verification
        # (a garbage key produced an unhandled 500 instead of a clean 403)
        # -- the desktop's `except Exception as exc: raise
        # LicenseInvalidError(...)` fallback was dropped in the initial
        # port; this restores it.
        raise InvalidLicenseSignatureError(f"Signature verification failed: {exc}") from exc

    try:
        payload = json.loads(payload_bytes.decode("utf-8"))
    except Exception as exc:
        raise InvalidLicenseSignatureError("Cannot parse license payload") from exc

    version = payload.get("version", 0)
    if version != _SUPPORTED_VERSION:
        raise InvalidLicenseSignatureError(f"Unsupported license format version: {version}")

    return payload

"""
core/licensing.py — Production offline licensing via Ed25519 signatures.

License keys are signed with a private key held only by the license generator.
TrackIt ships ONLY the public key and verifies signatures locally — no server,
no internet, no dependencies beyond PyNaCl.

Key format:
    TRACKIT-<base64url(payload_json)>.<base64url(ed25519_signature)>

Payload JSON:
    {"tier":"PRO","customer":"Akshay Jain","issued":"2026-06-22","version":1}

Backward compatibility:
    Missing / invalid / corrupt license  →  FREE tier, never crashes startup.
"""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
from typing import Optional

# ---------------------------------------------------------------------------
# Trusted public keys — baked in, newest first. Both must verify during the
# M9 key-rotation transition: the new key for licenses issued going forward,
# the old key so every already-issued license keeps working. Public keys are
# not secrets -- safe to hardcode exactly like the single key this replaces
# always was. The matching private keys are never stored in this repository;
# the new one lives only in the backend's secure configuration once M9 Phase
# 3 configures it (not yet, as of this list's introduction).
# ---------------------------------------------------------------------------
_TRUSTED_PUBLIC_KEYS_B64 = [
    "IWCCKDsqBl6Fdrs2LZ8hqM7sAupsqXg3cNazKdMoILM",  # new (M9 rotation)
    "jxbHDL1W_8IbB4sZm8WYas-OUrrWuyHcUQQMOgBSoIY",  # old (original -- kept for existing licenses)
]

# Tier → permitted module IDs
_TIER_MODULES: dict[str, list[str]] = {
    "free":   ["tracker", "history", "settings"],
    "studio": ["tracker", "history", "reports", "settings"],
    "pro":    ["tracker", "history", "reports", "exports", "invoices", "settings"],
}

LICENSE_FILE = "license.dat"
KEY_PREFIX   = "TRACKIT-"


def _app_dir() -> Path:
    """Return APP_DIR without importing core.app (avoids circular import)."""
    return Path(os.environ.get("APPDATA", ".")) / "TrackIt"


def _b64decode(s: str) -> bytes:
    """URL-safe base64 decode, tolerant of missing padding."""
    s = s.replace("-", "+").replace("_", "/")
    pad = 4 - len(s) % 4
    if pad != 4:
        s += "=" * pad
    return base64.b64decode(s)


class LicenseInvalidError(Exception):
    pass


class License:
    """
    Represents the active license for this installation.

    Public API (unchanged from stub so all modules keep working):
        license.has(module_id)          → bool
        license.filter_modules([...])   → list[str]
        license.tier                    → "free" | "studio" | "pro"
        license.is_valid                → bool

    New properties:
        license.customer                → str
        license.issued                  → str
    """

    def __init__(self) -> None:
        self._features: Optional[set[str]] = None
        self._tier:     str  = "free"
        self._valid:    bool = False
        self._customer: str  = ""
        self._issued:   str  = ""
        self._raw_key:  str  = ""

    # ── Startup ──────────────────────────────────────────────────────────

    def load(self, app_dir: Optional[Path] = None) -> None:
        """
        Load and verify license from <app_dir>/license.dat.
        Safe to call at startup — never raises, always falls back to FREE.
        """
        from core.shared.logging import log
        try:
            _dir = Path(app_dir) if app_dir else _app_dir()
            lic_file = _dir / LICENSE_FILE
            if not lic_file.exists():
                log("[license] no license file — FREE tier")
                self._set_free()
                return
            raw = lic_file.read_text(encoding="utf-8").strip()
            self._apply_key(raw)
        except Exception as exc:
            from core.shared.logging import log as _log
            _log(f"[license] load error (falling back to FREE): {exc}")
            self._set_free()

    # ── Activation / deactivation (called from Settings UI) ──────────────

    def activate(self, key: str,
                 app_dir: Optional[Path] = None) -> tuple[bool, str]:
        """
        Validate and persist a license key.
        Returns (success: bool, message: str).
        """
        from core.shared.logging import log
        key = key.strip()
        try:
            self._verify_key(key)          # raises LicenseInvalidError if bad
            _dir = Path(app_dir) if app_dir else _app_dir()
            (_dir / LICENSE_FILE).write_text(key, encoding="utf-8")
            self._apply_key(key)
            msg = f"License activated — {self._tier.upper()} edition"
            log(f"[license] {msg}")
            return True, msg
        except LicenseInvalidError as exc:
            return False, str(exc)
        except Exception as exc:
            log(f"[license] activate error: {exc}")
            return False, "Could not save license file"

    def deactivate(self, app_dir: Optional[Path] = None) -> None:
        """Remove license.dat and revert to FREE."""
        from core.shared.logging import log
        try:
            _dir = Path(app_dir) if app_dir else _app_dir()
            lic_file = _dir / LICENSE_FILE
            if lic_file.exists():
                lic_file.unlink()
            log("[license] license removed — reverted to FREE")
        except Exception as exc:
            log(f"[license] deactivate error: {exc}")
        self._set_free()

    # ── Public API (unchanged from stub) ─────────────────────────────────

    def has(self, module_id: str) -> bool:
        """True if this license permits the given module."""
        if self._features is None:
            return True          # unrestricted (legacy / test path)
        return module_id in self._features

    def restrict_to(self, features: list[str]) -> None:
        """Programmatically restrict to a feature set (used by tests)."""
        self._features = set(features)

    def filter_modules(self, module_ids: list[str]) -> list[str]:
        """Filter build module list down to what this license allows."""
        return [m for m in module_ids if self.has(m)]

    @property
    def tier(self) -> str:
        return self._tier

    @property
    def is_valid(self) -> bool:
        return self._valid

    @property
    def customer(self) -> str:
        return self._customer

    @property
    def issued(self) -> str:
        return self._issued

    @property
    def raw_key(self) -> str:
        return self._raw_key

    # ── Internal ─────────────────────────────────────────────────────────

    def _apply_key(self, key: str) -> None:
        """Parse, verify and apply a license key string. Raises on failure."""
        from core.shared.logging import log
        try:
            payload = self._verify_key(key)
            self._tier     = payload["tier"].lower()
            self._customer = payload["customer"]
            self._issued   = payload["issued"]
            self._valid    = True
            self._raw_key  = key
            self._features = set(
                _TIER_MODULES.get(self._tier, _TIER_MODULES["free"]))
            log(f"[license] {self._tier.upper()} — {self._customer}")
        except LicenseInvalidError:
            log(f"[license] invalid key — falling back to FREE")
            self._set_free()
        except Exception as exc:
            log(f"[license] corrupt key ({exc}) — falling back to FREE")
            self._set_free()

    @staticmethod
    def _verify_key(key: str) -> dict:
        """
        Verify Ed25519 signature and return the decoded payload dict.
        Raises LicenseInvalidError on any problem.
        """
        try:
            from nacl.signing import VerifyKey
            from nacl.exceptions import BadSignatureError
        except ImportError:
            raise LicenseInvalidError(
                "PyNaCl is not installed — cannot verify license key")

        if not key.startswith(KEY_PREFIX):
            raise LicenseInvalidError("Not a TrackIt license key")

        body = key[len(KEY_PREFIX):]
        if "." not in body:
            raise LicenseInvalidError("Malformed license key (missing separator)")

        payload_b64, sig_b64 = body.rsplit(".", 1)

        try:
            payload_bytes = _b64decode(payload_b64)
            sig_bytes     = _b64decode(sig_b64)
        except Exception:
            raise LicenseInvalidError("Cannot decode license key (corrupted)")

        # M9: try each trusted key in order (new first); a license verifies
        # if ANY of them accept it. Only raise once every key has failed.
        verified  = False
        other_exc = None
        for pub_key_b64 in _TRUSTED_PUBLIC_KEYS_B64:
            try:
                vk = VerifyKey(_b64decode(pub_key_b64))
                vk.verify(payload_bytes, sig_bytes)
                verified = True
                break
            except BadSignatureError:
                continue
            except Exception as exc:
                other_exc = exc
                continue
        if not verified:
            if other_exc is not None:
                raise LicenseInvalidError(f"Signature verification failed: {other_exc}")
            raise LicenseInvalidError(
                "Invalid license signature — key may be tampered or forged")

        try:
            payload = json.loads(payload_bytes.decode("utf-8"))
        except Exception:
            raise LicenseInvalidError("Cannot parse license payload")

        tier    = payload.get("tier", "").lower()
        version = payload.get("version", 0)

        if tier not in _TIER_MODULES:
            raise LicenseInvalidError(f"Unknown license tier: {tier!r}")
        if version != 1:
            raise LicenseInvalidError(
                f"Unsupported license format version: {version}")

        return payload

    def _set_free(self) -> None:
        self._tier     = "free"
        self._valid    = False
        self._customer = ""
        self._issued   = ""
        self._raw_key  = ""
        self._features = set(_TIER_MODULES["free"])


# Singleton — imported everywhere as:  from core.licensing import license
license = License()

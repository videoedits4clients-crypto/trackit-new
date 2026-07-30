"""
Encrypted local snapshot of the last known server-side license state.

There is no server-issued session token (confirmed against the actual
backend: `POST /activations` is a stateless per-call check, Phase 4). What
gets cached here is a *snapshot of the last server response*, plus two
timestamps that are the entire offline-trust mechanism (see
`LicenseManager` for how they're used):

- `last_validated_at` -- the last time a live call to the backend actually
  succeeded. Grace-period math is measured from this.
- `last_observed_at` -- updated on *every* check, online or offline. This
  is the clock-tamper witness: if a later check's system time is earlier
  than this stored value, the clock has moved backward.

`load()` returns `None` -- never raises -- on any failure: missing file,
DPAPI decrypt failure (wrong Windows user account, corrupted blob,
tampering -- see `secure_storage.py`), corrupt JSON, or a `schema_version`
mismatch (a future release changing this shape should not crash an old
cache, just treat it as absent, exactly the same "never crash, silently
fall back" philosophy `core/shared/database.py` already applies to
`data.json`).
"""
import json
import logging
from dataclasses import asdict, dataclass
from pathlib import Path

from core.license_client.errors import SecureStorageError
from core.license_client.secure_storage import SecureStorage

logger = logging.getLogger(__name__)

SCHEMA_VERSION = 1


@dataclass
class CachedLicenseState:
    """The last known-good server response, plus the two timestamps that back the offline-trust/clock-tamper logic (see module docstring)."""

    schema_version: int
    tier: str  # lowercase -- "free" | "studio" | "pro", matches core.licensing.License's existing convention
    status: str
    max_devices: int
    current_devices: int
    expires_at: str | None  # ISO-8601 or None
    machine_fingerprint: str
    last_validated_at: str  # ISO-8601, tz-aware
    last_observed_at: str  # ISO-8601, tz-aware


class LicenseCache:
    """Reads/writes the encrypted local snapshot of server-side license state."""

    def __init__(self, storage: SecureStorage, path: Path) -> None:
        self._storage = storage
        self._path = path

    def load(self) -> CachedLicenseState | None:
        """Returns `None` on any failure. Never raises."""
        if not self._path.exists():
            return None

        try:
            encrypted = self._path.read_bytes()
            decrypted = self._storage.decrypt(encrypted)
            data = json.loads(decrypted.decode("utf-8"))
        except (SecureStorageError, OSError, ValueError) as exc:
            logger.warning("License cache unreadable, treating as absent: %s", exc)
            return None

        if not isinstance(data, dict) or data.get("schema_version") != SCHEMA_VERSION:
            logger.info("License cache missing or schema mismatch, treating as absent")
            return None

        try:
            return CachedLicenseState(**data)
        except TypeError as exc:
            logger.warning("License cache has an unexpected shape, treating as absent: %s", exc)
            return None

    def save(self, state: CachedLicenseState) -> None:
        """Encrypt and persist `state`, creating the parent directory if needed."""
        payload = json.dumps(asdict(state)).encode("utf-8")
        encrypted = self._storage.encrypt(payload)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_bytes(encrypted)

    def clear(self) -> None:
        """Removes the cache file, if present. Used by `LicenseManager.release()`."""
        try:
            self._path.unlink(missing_ok=True)
        except OSError as exc:
            logger.warning("Could not remove license cache: %s", exc)

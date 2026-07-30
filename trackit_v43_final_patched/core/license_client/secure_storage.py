"""
DPAPI-backed local encryption for licensing data.

Uses `win32crypt.CryptProtectData`/`CryptUnprotectData` (part of `pywin32`,
already a project dependency -- no new package needed). Verified directly
against the real Windows API, not assumed: a tampered ciphertext blob
raises rather than silently decrypting to garbage ("The data is invalid."),
so DPAPI gives both confidentiality *and* a meaningful integrity signal for
free. Encryption is tied to the current Windows user account -- a blob
written by one user cannot be decrypted by another; this is expected
behavior for this use case, not a bug to work around.

`_ENTROPY` is a fixed, non-secret, app-specific constant mixed into the
DPAPI call. It is not a secret (it ships in the app) -- its only purpose is
scoping: without the matching entropy, some *other* DPAPI-using
application running as the same Windows user cannot decrypt this blob even
if it somehow obtained it, and vice versa. This is a scoping mechanism,
not a security boundary.
"""
import win32crypt

from core.license_client.errors import SecureStorageError

_ENTROPY = b"trackit-license-cache-v1"
_DESCRIPTION = "TrackIt license cache"


class SecureStorage:
    """Encrypts/decrypts bytes via Windows DPAPI, scoped to the current user account."""

    def encrypt(self, data: bytes) -> bytes:
        """Encrypt `data`. Never fails under normal conditions (DPAPI encryption is not expected to raise)."""
        try:
            return win32crypt.CryptProtectData(data, _DESCRIPTION, _ENTROPY, None, None, 0)
        except Exception as exc:  # pywin32 raises pywintypes.error, a plain Exception subclass
            raise SecureStorageError(f"Failed to encrypt local licensing data: {exc}") from exc

    def decrypt(self, blob: bytes) -> bytes:
        """
        Decrypt `blob`. Raises `SecureStorageError` -- never a raw
        `pywintypes.error` -- on any failure: wrong Windows user account,
        corrupted blob, or tampering (DPAPI itself detects this, see
        module docstring).
        """
        try:
            _description, data = win32crypt.CryptUnprotectData(blob, _ENTROPY, None, None, 0)
            return data
        except Exception as exc:
            raise SecureStorageError(f"Failed to decrypt local licensing data: {exc}") from exc

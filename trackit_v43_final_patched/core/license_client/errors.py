"""
Typed errors raised by the licensing client.

`ActivationError` carries the backend's own error `code` (e.g.
`"blacklisted"`, `"device_limit_reached"`, `"license_expired"`) verbatim,
alongside its HTTP status and message -- so callers (ultimately
`LicenseManager`, from Milestone B) branch on the same specific
vocabulary the backend documents, not a re-invented client-side one.

`NetworkError` is a distinct subclass for transport-level failures (no
connection, timeout, DNS failure, 5xx, 429) -- these are transient and
worth retrying; a real `ActivationError` for a business-logic rejection
(blacklisted, expired, wrong status, device limit) is not, since retrying
the identical request won't change the outcome. Keeping them as separate
types (rather than one error with a "is this retryable" flag) makes the
distinction impossible to miss at a call site.

`SecureStorageError` (raised by `secure_storage.py`) is unrelated to the
network and deliberately not a subclass of either of the above.
"""


class ActivationError(Exception):
    """A structured rejection from the licensing backend."""

    def __init__(self, code: str, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code

    def __str__(self) -> str:
        return f"[{self.code}] {self.message}"


class NetworkError(ActivationError):
    """A transient transport failure -- no connection, timeout, DNS failure, 5xx, or 429."""


class SecureStorageError(Exception):
    """Raised when encrypting/decrypting local licensing data fails (e.g. a corrupted or tampered blob)."""


class ActivationRequiresConnectivityError(Exception):
    """
    Raised by `LicenseManager.activate()` specifically -- a *first-time*
    activation has no prior cache to fall back to, so a `NetworkError`
    there means the operation genuinely cannot succeed right now, not
    "trust the cache instead" (which is what the same `NetworkError` means
    during a routine `revalidate()` call). Kept as a distinct type so a
    caller can't confuse "activation needs the internet" with "the
    backend rejected this key" (`ActivationError`) or a generic transient
    hiccup during an already-active session (`NetworkError`).
    """

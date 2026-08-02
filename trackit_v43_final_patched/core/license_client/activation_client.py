"""
Thin HTTP transport to the licensing backend.

Deliberately dumb: builds one request, parses one response, raises a typed
error on failure. No retry, no caching, no grace-period logic, and no
decision about whether/when to call any of this -- that's `LicenseManager`'s
job (Milestone B) and `BackgroundServices`' job (Milestone C). Keeping this
layer this thin is exactly what makes it trivially mockable in every other
component's tests.

Every call attaches a fresh `X-Request-ID` header (the same format the
backend already generates for its own correlation ids) and logs it
locally alongside the outcome, so a desktop log line and a backend log
line for the same request can be found by the same id.

Distinguishes `NetworkError` (transient: no connection, timeout, 5xx, 429
-- worth retrying) from a plain `ActivationError` (a real business-logic
rejection: blacklisted, expired, wrong status, device limit -- retrying
the identical request will not change the outcome) by response shape,
matching the backend's own documented behavior: business rejections come
back as 403/404/409 with a specific `error.code`; anything else that
still carries the `{"success": false, ...}` envelope (5xx, 429) is
transient.
"""
import logging
import uuid
from dataclasses import dataclass

import requests

from core.license_client.errors import ActivationError, NetworkError

logger = logging.getLogger(__name__)

_TRANSIENT_STATUS_CODES = {429}


@dataclass
class LicenseState:
    """The backend's own view of a license, verbatim from a `POST /activations` response."""

    tier: str
    status: str
    max_devices: int
    current_devices: int
    expires_at: str | None  # ISO-8601 string as received; parsing is LicenseManager's concern, not this layer's


@dataclass
class ActivationResult:
    """Successful `POST /activations` response -- whether this call created a new activation or was a repeat check-in."""

    activated: bool
    machine_id: str
    license: LicenseState


@dataclass
class DeviceInfo:
    """One active device on a license -- from `GET /activations/devices`. No raw fingerprint
    is ever included (matches the backend's own "don't return identifying secrets" convention)."""

    machine_id: str
    computer_name: str | None
    windows_version: str | None
    cpu_name: str | None
    app_version: str | None
    last_seen: str  # ISO-8601 string as received; parsing is the caller's concern
    is_current: bool


@dataclass
class VersionInfo:
    """A `GET /versions/latest` response -- the running app version is compared against this by `UpdateChecker`."""

    version: str
    minimum_supported: str | None
    download_url: str | None
    release_notes: str | None
    is_latest: bool


class ActivationClient:
    """Thin transport layer for the licensing backend's activation/version endpoints."""

    def __init__(self, base_url: str, timeout: float = 10.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout

    def activate(
        self,
        *,
        license_key: str,
        machine_fingerprint: str,
        computer_name: str | None = None,
        windows_version: str | None = None,
        cpu_name: str | None = None,
        motherboard: str | None = None,
        app_version: str | None = None,
    ) -> ActivationResult:
        """
        `POST /activations` -- used for both first-time activation and every
        repeat check-in (same request shape; the backend tells them apart
        internally). Raises `NetworkError` for anything transient (no
        connection, timeout, 5xx, 429) or `ActivationError` for a real
        business rejection (blacklisted, expired, wrong status, device
        limit) -- callers branch on which was raised, never on message text.
        """
        payload = {
            "license_key": license_key,
            "machine_fingerprint": machine_fingerprint,
            "computer_name": computer_name,
            "windows_version": windows_version,
            "cpu_name": cpu_name,
            "motherboard": motherboard,
            "app_version": app_version,
        }
        data = self._post("/api/v1/activations", payload)
        license_data = data["license"]
        return ActivationResult(
            activated=data["activated"],
            machine_id=data["machine_id"],
            license=LicenseState(
                tier=license_data["tier"],
                status=license_data["status"],
                max_devices=license_data["max_devices"],
                current_devices=license_data["current_devices"],
                expires_at=license_data["expires_at"],
            ),
        )

    def release(self, *, license_key: str, machine_fingerprint: str) -> None:
        """
        `POST /activations/release` -- frees this machine's device slot.
        Raises `NetworkError` (transient) or `ActivationError` (e.g.
        `machine_not_found`/`license_not_found` if it was already released)
        exactly like `activate()`.
        """
        self._post(
            "/api/v1/activations/release",
            {"license_key": license_key, "machine_fingerprint": machine_fingerprint},
        )

    def list_devices(self, *, license_key: str, machine_fingerprint: str) -> list[DeviceInfo]:
        """
        `POST /activations/devices` -- every active device on this license.
        `machine_fingerprint` is this caller's own, used only so the backend
        can mark which returned device is `is_current`; it does not filter
        the list. Raises `NetworkError`/`ActivationError` exactly like
        `activate()`.
        """
        data = self._post(
            "/api/v1/activations/devices",
            {"license_key": license_key, "machine_fingerprint": machine_fingerprint},
        )
        return [
            DeviceInfo(
                machine_id=d["machine_id"],
                computer_name=d["computer_name"],
                windows_version=d["windows_version"],
                cpu_name=d["cpu_name"],
                app_version=d["app_version"],
                last_seen=d["last_seen"],
                is_current=d["is_current"],
            )
            for d in data["devices"]
        ]

    def release_device(self, *, license_key: str, machine_id: str) -> None:
        """
        `POST /activations/devices/{machine_id}/release` -- releases a
        specific device other than (or including) the caller's own,
        identified by the opaque `machine_id` from `list_devices()`.
        Raises `NetworkError` (transient) or `ActivationError` (e.g.
        `machine_not_found` if it's already released, or belongs to a
        different license) exactly like `release()`.
        """
        self._post(f"/api/v1/activations/devices/{machine_id}/release", {"license_key": license_key})

    def check_latest_version(self) -> VersionInfo | None:
        """Returns `None` if the backend has no version currently marked latest (a 404)."""
        try:
            data = self._get("/api/v1/versions/latest")
        except ActivationError as exc:
            if exc.status_code == 404:
                return None
            raise
        return VersionInfo(
            version=data["version"],
            minimum_supported=data["minimum_supported"],
            download_url=data["download_url"],
            release_notes=data["release_notes"],
            is_latest=data["is_latest"],
        )

    def _post(self, path: str, payload: dict) -> dict:
        return self._request("POST", path, json=payload)

    def _get(self, path: str) -> dict:
        return self._request("GET", path)

    def _request(self, method: str, path: str, **kwargs) -> dict:
        request_id = uuid.uuid4().hex
        url = f"{self._base_url}{path}"
        headers = {"X-Request-ID": request_id}

        try:
            response = requests.request(method, url, headers=headers, timeout=self._timeout, **kwargs)
        except requests.exceptions.RequestException as exc:
            logger.warning("[%s] %s %s failed: %s", request_id, method, url, exc)
            raise NetworkError("network_error", str(exc)) from exc

        try:
            body = response.json()
        except ValueError as exc:
            logger.error("[%s] %s %s returned a non-JSON response", request_id, method, url)
            raise NetworkError("invalid_response", "Backend returned an unreadable response") from exc

        if not body.get("success", False):
            error = body.get("error", {})
            code = error.get("code", "unknown_error")
            message = error.get("message", "Unknown error")
            logger.info("[%s] %s %s rejected: %s", request_id, method, url, code)
            if response.status_code >= 500 or response.status_code in _TRANSIENT_STATUS_CODES:
                raise NetworkError(code, message, response.status_code)
            raise ActivationError(code, message, response.status_code)

        logger.debug("[%s] %s %s succeeded", request_id, method, url)
        return body.get("data")

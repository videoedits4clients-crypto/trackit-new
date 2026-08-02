"""
Activation service.

The orchestrator for the desktop-facing activation lifecycle: signature
verification, license lookup, blacklist/status/expiry checks, device
registration, atomic device-limit enforcement, activation-attempt
logging, and the audit events that go with all of it. This is the one new
piece of real business logic Phase 4 adds; `LicenseService` (admin-driven
field writes) is untouched and unaware of any of this -- both are
siblings over the same repositories, not layered on each other.

Validation order (each failure logs an `Activation` row against the real
license, then raises):

1. Ed25519 signature verification (`app.core.license_signature`) -- the
   one gate this backend can apply before real authentication exists,
   since this is the first public, unauthenticated, database-mutating
   endpoint in the project.
2. License lookup by key. Not found -> no `Activation` row is possible
   (no valid `license_id` to attach one to) -- this is the one rejection
   that's only visible in application logs.
3. A **read-only** lookup of any existing `Machine` for this
   `(license_id, fingerprint)` -- used to reference a real `machine_id` in
   subsequent failure logs when the device is already registered, without
   ever creating one for a fingerprint that's never been seen.
4. Blacklist / status / expiry checks, in that order.
5. If the machine already exists and is active: a routine check-in --
   refresh hardware fields, no new slot allocation (already holds one), no
   new event (would spam the log every heartbeat).
6. Otherwise: atomically try to allocate a device slot
   (`LicenseRepository.try_allocate_device_slot`) before creating or
   reactivating anything. Only on success does a `Machine` row get
   created/reactivated -- `Machine` rows represent real registered devices
   only, never a rejected attempt.

`actor` on emitted events is `"desktop_app"` for activation/release (the
device itself is the actor) and `"admin_api"` for the admin-triggered
deactivate/reset actions -- distinct from `LicenseService`'s
`"admin_api"`-only placeholder, since these two are genuinely different
callers. Both remain placeholders until real authentication exists.
"""
from dataclasses import dataclass
from typing import NoReturn
from uuid import UUID

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.core.license_signature import InvalidLicenseSignatureError, verify_license_key
from app.core.request_context import get_request_id
from app.models.activation import Activation
from app.models.enums import LicenseEventType, LicenseStatus
from app.models.license import License
from app.models.license_event import LicenseEvent
from app.models.machine import Machine
from app.repositories.activation_repository import ActivationRepository
from app.repositories.blacklist_repository import BlacklistRepository
from app.repositories.license_event_repository import LicenseEventRepository
from app.repositories.license_repository import LicenseRepository
from app.repositories.machine_repository import MachineRepository
from app.schemas.activation_flow import ActivationRequest
from app.utils.time import ensure_utc, utc_now

_DESKTOP_ACTOR = "desktop_app"
_ADMIN_ACTOR = "admin_api"


@dataclass
class ActivationOutcome:
    """
    Internal service-layer return type -- deliberately not a Pydantic
    schema. It carries a raw ORM `License` object; the endpoint converts
    this into the actual `ActivationResult` response schema. Keeping this
    distinction means the service never has to know or care what shape
    the HTTP response takes.
    """

    machine_id: UUID
    license: License


def _event_metadata(machine_fingerprint: str | None = None) -> dict | None:
    """`{"request_id": ..., "fingerprint": <truncated>}` -- never the full fingerprint (same "don't log identifying secrets" reasoning as `Machine.__repr__`)."""
    request_id = get_request_id()
    metadata: dict = {}
    if request_id is not None:
        metadata["request_id"] = request_id
    if machine_fingerprint is not None:
        metadata["fingerprint"] = machine_fingerprint[:12] + "..."
    return metadata or None


class ActivationService:
    """Orchestrates License/Machine/Activation/LicenseEvent/Blacklist repositories for device lifecycle."""

    def __init__(
        self,
        licenses: LicenseRepository,
        machines: MachineRepository,
        activations: ActivationRepository,
        events: LicenseEventRepository,
        blacklist: BlacklistRepository,
    ) -> None:
        self.licenses = licenses
        self.machines = machines
        self.activations = activations
        self.events = events
        self.blacklist = blacklist

    # ------------------------------------------------------------------
    # Activation (first-time and repeat check-in, same request shape)
    # ------------------------------------------------------------------

    def activate(self, data: ActivationRequest, *, ip_address: str | None) -> ActivationOutcome:
        """
        The one gate every desktop check-in goes through, first-time
        activation and every routine revalidation alike (identical request
        shape; `_record_checkin` vs. `_record_new_activation` is decided
        internally by whether this fingerprint already has an active
        `Machine` row). Checks run in order, each raising immediately on
        failure: Ed25519 signature -> license exists -> not blacklisted ->
        status is ACTIVE -> not expired -> (new device only) an atomic
        guarded `UPDATE` allocates a device slot, failing closed under
        concurrent activations rather than over-allocating.
        """
        try:
            verify_license_key(data.license_key)
        except InvalidLicenseSignatureError as exc:
            raise ForbiddenError(str(exc), error_code="invalid_signature") from exc

        license_ = self.licenses.get_by_key(data.license_key)
        if license_ is None:
            raise NotFoundError("License not found", error_code="license_not_found")

        existing_machine = self.machines.get_by_fingerprint(license_.id, data.machine_fingerprint)

        if self.blacklist.is_blacklisted(data.license_key):
            self._reject_attempt(
                license_,
                existing_machine,
                ip_address,
                exc_cls=ForbiddenError,
                message="This license has been blacklisted.",
                error_code="blacklisted",
                failure_reason="blacklisted",
            )

        if license_.status != LicenseStatus.ACTIVE:
            self._reject_attempt(
                license_,
                existing_machine,
                ip_address,
                exc_cls=ForbiddenError,
                message=f"License status is {license_.status.value}.",
                error_code="license_status_invalid",
                failure_reason=f"license status is {license_.status.value}",
            )

        if license_.expires_at is not None and ensure_utc(license_.expires_at) <= utc_now():
            self._reject_attempt(
                license_,
                existing_machine,
                ip_address,
                exc_cls=ForbiddenError,
                message="This license has expired.",
                error_code="license_expired",
                failure_reason="license expired",
            )

        if existing_machine is not None and existing_machine.active:
            return self._record_checkin(license_, existing_machine, data, ip_address)

        allocated = self.licenses.try_allocate_device_slot(license_)
        if not allocated:
            self._reject_attempt(
                license_,
                existing_machine,
                ip_address,
                exc_cls=ConflictError,
                message=f"Device limit reached ({license_.max_devices}/{license_.max_devices}).",
                error_code="device_limit_reached",
                failure_reason="device limit reached",
            )

        return self._record_new_activation(license_, existing_machine, data, ip_address)

    def _record_checkin(
        self, license_: License, machine: Machine, data: ActivationRequest, ip_address: str | None
    ) -> ActivationOutcome:
        self.machines.update(machine, **self._hardware_fields(data))
        self.licenses.update(license_, last_validation=utc_now())
        self.activations.create(
            Activation(license_id=license_.id, machine_id=machine.id, ip_address=ip_address, success=True)
        )
        return ActivationOutcome(machine_id=machine.id, license=license_)

    def _record_new_activation(
        self,
        license_: License,
        existing_machine: Machine | None,
        data: ActivationRequest,
        ip_address: str | None,
    ) -> ActivationOutcome:
        if existing_machine is not None:
            machine = existing_machine
            self.machines.update(machine, active=True, **self._hardware_fields(data))
        else:
            machine = self.machines.create(
                Machine(
                    license_id=license_.id,
                    machine_fingerprint=data.machine_fingerprint,
                    active=True,
                    **self._hardware_fields(data),
                )
            )

        self.licenses.update(license_, last_validation=utc_now())
        self.activations.create(
            Activation(license_id=license_.id, machine_id=machine.id, ip_address=ip_address, success=True)
        )
        self.events.create(
            LicenseEvent(
                license_id=license_.id,
                event_type=LicenseEventType.ACTIVATED,
                description="Device activated.",
                actor=_DESKTOP_ACTOR,
                event_metadata=_event_metadata(data.machine_fingerprint),
            )
        )
        return ActivationOutcome(machine_id=machine.id, license=license_)

    def _reject_attempt(
        self,
        license_: License,
        existing_machine: Machine | None,
        ip_address: str | None,
        *,
        exc_cls: type[ForbiddenError] | type[ConflictError],
        message: str,
        error_code: str,
        failure_reason: str,
    ) -> NoReturn:
        """
        Logs the failed attempt, then raises to signal the HTTP-level
        rejection.

        The `session.commit()` here is a deliberate, narrow exception to
        "services don't manage transaction boundaries" (`get_db` does) --
        found as a real bug during verification, not a design choice made
        up front: raising `exc_cls` propagates out of the request, and
        `get_db`'s `except Exception: db.rollback()` then undoes
        *everything* flushed in the request so far, including the
        `Activation` row this method just wrote. For every other
        `AppError` in this codebase, "the request failed, discard its
        writes" is exactly the right behavior -- but here, recording that
        the attempt happened *is* the successful outcome of processing a
        rejection; it must survive the very error that reports it.
        Committing immediately, before raising, is what makes it durable
        regardless of what the caller does with the exception.
        """
        self.activations.create(
            Activation(
                license_id=license_.id,
                machine_id=existing_machine.id if existing_machine is not None else None,
                ip_address=ip_address,
                success=False,
                failure_reason=failure_reason,
            )
        )
        self.activations.session.commit()
        raise exc_cls(message, error_code=error_code)

    @staticmethod
    def _hardware_fields(data: ActivationRequest) -> dict:
        return {
            "computer_name": data.computer_name,
            "windows_version": data.windows_version,
            "cpu_name": data.cpu_name,
            "motherboard": data.motherboard,
            "app_version": data.app_version,
            "last_seen": utc_now(),
        }

    # ------------------------------------------------------------------
    # Release / deactivate / reset ("release seat" / "deactivate" /
    # "reset device(s)" in the vocabulary this was originally discussed in)
    # ------------------------------------------------------------------

    def release(self, license_key: str, machine_fingerprint: str) -> None:
        """Desktop-facing self-service: release this machine's own seat."""
        try:
            verify_license_key(license_key)
        except InvalidLicenseSignatureError as exc:
            raise ForbiddenError(str(exc), error_code="invalid_signature") from exc

        license_ = self.licenses.get_by_key(license_key)
        if license_ is None:
            raise NotFoundError("License not found", error_code="license_not_found")

        machine = self.machines.get_by_fingerprint(license_.id, machine_fingerprint)
        if machine is None or not machine.active:
            raise NotFoundError(
                "No active device found for this fingerprint.", error_code="machine_not_found"
            )

        self._deactivate(
            machine, license_, actor=_DESKTOP_ACTOR, description="Device released by desktop app."
        )

    def list_devices(self, license_key: str, machine_fingerprint: str) -> tuple[License, list[Machine]]:
        """
        Self-service device list: every active device on this license.
        Returns the license too, purely so the endpoint can compute
        `is_current` per device against `machine_fingerprint` without a
        second lookup -- this method itself makes no `is_current`
        decision (that's a response-shaping concern, not business logic).
        """
        try:
            verify_license_key(license_key)
        except InvalidLicenseSignatureError as exc:
            raise ForbiddenError(str(exc), error_code="invalid_signature") from exc

        license_ = self.licenses.get_by_key(license_key)
        if license_ is None:
            raise NotFoundError("License not found", error_code="license_not_found")

        devices = self.machines.list_filtered(license_id=license_.id, active=True, limit=10_000)
        return license_, list(devices)

    def release_device(self, license_key: str, machine_id: UUID) -> None:
        """
        Self-service release of a specific device by backend `machine_id`,
        authorized by license key -- unlike `release()` above, this can
        target a device other than the caller's own, which is the entire
        point of this method (releasing a device you're not sitting at
        to free a slot for the one you are).

        The `machine.license_id == license_.id` check is the one thing
        that makes this safe: a valid key for License A must never be
        able to release a device under License B, even if that device's
        `machine_id` leaked from somewhere else. A mismatch is reported
        identically to "no such device" (`NotFoundError`), not
        `ForbiddenError` -- so this endpoint never confirms or denies
        that some other license owns a given `machine_id`.
        """
        try:
            verify_license_key(license_key)
        except InvalidLicenseSignatureError as exc:
            raise ForbiddenError(str(exc), error_code="invalid_signature") from exc

        license_ = self.licenses.get_by_key(license_key)
        if license_ is None:
            raise NotFoundError("License not found", error_code="license_not_found")

        machine = self.machines.get(machine_id)
        if machine is None or machine.license_id != license_.id or not machine.active:
            raise NotFoundError("No active device found for this id.", error_code="machine_not_found")

        self._deactivate(
            machine, license_, actor=_DESKTOP_ACTOR, description="Device released by desktop app (self-service)."
        )

    def deactivate_machine(self, machine: Machine) -> None:
        """Admin-facing: deactivate one specific device, freeing its slot."""
        if not machine.active:
            return  # already inactive -- idempotent, no-op
        license_ = self.licenses.get(machine.license_id)
        self._deactivate(
            machine, license_, actor=_ADMIN_ACTOR, description="Device deactivated by admin."
        )

    def reset_devices(self, license_: License) -> None:
        """Admin-facing: deactivate every device on this license and zero the counter."""
        active_machines = self.machines.list_filtered(
            license_id=license_.id, active=True, limit=10_000
        )
        for machine in active_machines:
            self.machines.update(machine, active=False)
        self.licenses.update(license_, current_devices=0)
        self.events.create(
            LicenseEvent(
                license_id=license_.id,
                event_type=LicenseEventType.DEVICE_RESET,
                description=f"Reset {len(active_machines)} device(s).",
                actor=_ADMIN_ACTOR,
                event_metadata=_event_metadata(),
            )
        )

    def _deactivate(self, machine: Machine, license_: License, *, actor: str, description: str) -> None:
        self.machines.update(machine, active=False)
        self.licenses.release_device_slot(license_)
        self.events.create(
            LicenseEvent(
                license_id=license_.id,
                event_type=LicenseEventType.DEACTIVATED,
                description=description,
                actor=actor,
                event_metadata=_event_metadata(machine.machine_fingerprint),
            )
        )

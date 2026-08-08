"""
License service.

The one piece of business logic License writes need beyond plain
persistence: recording a `LicenseEvent` whenever a license is created, or
its `status`/`tier` actually changes. Established in Phase 3 per an
explicit requirement to build the audit trail early, so later phases
(activation, desktop integration, payments) inherit a complete history
instead of retrofitting one.

Event-type mapping (see `_STATUS_EVENT`): `LicenseEventType` (from Phase 2)
doesn't have a dedicated value for every status. Transitions into `ACTIVE`,
`BLACKLISTED`, and `REFUNDED` map exactly; transitions into `DISABLED` or
`EXPIRED` fall back to `ADMIN_NOTE` with a descriptive message rather than
inventing new enum members this phase didn't ask for.

Field-only edits (`notes`, `max_devices`, `expires_at`) with no status/tier
change do not generate an event -- otherwise trivial edits would flood the
audit log with noise. `actor` is hardcoded to `"admin_api"`: there is no
authentication yet, so there is no real caller identity to record; this
should be replaced with the authenticated principal once auth exists.

Every event also carries the current request's correlation ID (see
`app.core.request_context`) in `event_metadata` -- no schema change was
needed for this since that column is already a generic JSON field.

M9 Phase 4 addendum: `issue()` is a second creation path alongside
`create()`. `create()` persists a license key generated *elsewhere*
(the desktop app's offline keygen tooling); `issue()` generates and
signs the key itself, via `app.core.license_signature.sign_license_payload`
(M9 Phase 3), using the exact payload shape `tools/generate_license.py`
already produces -- no new license format. Both paths converge on the
same `LICENSE_CREATED` event; the only difference is the event
description, so the audit trail always shows how a license came to
exist without needing a new event type.

Ed25519 signing is deterministic: the same {tier, customer, issued,
version} payload always produces the same signature, so issuing the
same tier for the same customer twice on the same calendar day produces
a byte-identical `license_key`, colliding with its unique DB constraint.
`issue()` treats this as a real, user-facing `ConflictError` rather than
silently retrying or mutating the license format to dodge it -- and
rolls the session back immediately so it stays usable for the rest of
the request (see the `except IntegrityError` block below).
"""
import hashlib
from datetime import date

from sqlalchemy.exc import IntegrityError

from app.core.exceptions import ConflictError, NotFoundError, ServiceUnavailableError
from app.core.license_signature import (
    InvalidSigningKeyConfigurationError,
    SigningKeyNotConfiguredError,
    sign_license_payload,
)
from app.core.request_context import get_request_id
from app.models.enums import LicenseEventType, LicenseStatus, LicenseTier
from app.models.license import License
from app.models.license_event import LicenseEvent
from app.repositories.customer_repository import CustomerRepository
from app.repositories.license_event_repository import LicenseEventRepository
from app.repositories.license_repository import LicenseRepository
from app.schemas.license import LicenseCreate, LicenseIssueRequest, LicenseUpdate

_ACTOR = "admin_api"

_TIER_RANK = {LicenseTier.FREE: 0, LicenseTier.STUDIO: 1, LicenseTier.PRO: 2}

_STATUS_EVENT = {
    LicenseStatus.ACTIVE: LicenseEventType.LICENSE_REACTIVATED,
    LicenseStatus.BLACKLISTED: LicenseEventType.LICENSE_BLACKLISTED,
    LicenseStatus.REFUNDED: LicenseEventType.REFUND,
}


def _event_metadata() -> dict | None:
    """`{"request_id": ...}` when called during a request, else None (e.g. a future script)."""
    request_id = get_request_id()
    return {"request_id": request_id} if request_id is not None else None


class LicenseService:
    """Orchestrates `LicenseRepository` + `LicenseEventRepository` for license writes."""

    def __init__(
        self,
        licenses: LicenseRepository,
        events: LicenseEventRepository,
        customers: CustomerRepository,
    ) -> None:
        self.licenses = licenses
        self.events = events
        self.customers = customers

    def create(self, data: LicenseCreate) -> License:
        if self.customers.get(data.customer_id) is None:
            raise NotFoundError("Customer not found")

        license_ = License(
            license_key=data.license_key,
            license_hash=data.license_hash,
            tier=data.tier,
            status=data.status,
            customer_id=data.customer_id,
            max_devices=data.max_devices,
            expires_at=data.expires_at,
            notes=data.notes,
        )
        if data.issued_at is not None:
            license_.issued_at = data.issued_at

        license_ = self.licenses.create(license_)
        self.events.create(
            LicenseEvent(
                license_id=license_.id,
                event_type=LicenseEventType.LICENSE_CREATED,
                description=f"License created ({license_.tier.value}, {license_.status.value}).",
                actor=_ACTOR,
                event_metadata=_event_metadata(),
            )
        )
        return license_

    def issue(self, data: LicenseIssueRequest) -> License:
        """
        Generate, sign, and persist a brand-new license using the production
        signing capability. See the module docstring for the deterministic-
        signature/duplicate-issuance rationale.
        """
        customer = self.customers.get(data.customer_id)
        if customer is None:
            raise NotFoundError("Customer not found")

        payload = {
            "tier": data.tier.value,
            "customer": customer.name,
            "issued": date.today().isoformat(),
            "version": 1,
        }
        try:
            license_key = sign_license_payload(payload)
        except (SigningKeyNotConfiguredError, InvalidSigningKeyConfigurationError) as exc:
            raise ServiceUnavailableError(
                "License signing is not currently configured on this server."
            ) from exc

        license_hash = hashlib.sha256(license_key.encode("utf-8")).hexdigest()

        license_ = License(
            license_key=license_key,
            license_hash=license_hash,
            tier=data.tier,
            status=LicenseStatus.ACTIVE,
            customer_id=data.customer_id,
            max_devices=data.max_devices,
            expires_at=data.expires_at,
            notes=data.notes,
        )

        try:
            license_ = self.licenses.create(license_)
        except IntegrityError as exc:
            # flush() (not commit()) raises this immediately, so the session
            # is rolled back here and now -- it stays usable for the rest of
            # this request/process rather than left pending-rollback until
            # whatever eventually calls session.rollback() next.
            self.licenses.session.rollback()
            raise ConflictError(
                "An identical license was already issued for this customer "
                "and tier today. License signing is deterministic -- issue "
                "tomorrow, or use a different tier, to get a distinct key.",
                error_code="duplicate_license_key",
            ) from exc

        self.events.create(
            LicenseEvent(
                license_id=license_.id,
                event_type=LicenseEventType.LICENSE_CREATED,
                description=f"License issued ({license_.tier.value}, {license_.status.value}) via signing API.",
                actor=_ACTOR,
                event_metadata=_event_metadata(),
            )
        )
        return license_

    def update(self, license_: License, data: LicenseUpdate) -> License:
        """
        Applies the given fields, then emits at most one event for a status
        transition and at most one for a tier transition (a single PATCH
        can change both).
        """
        fields = data.model_dump(exclude_unset=True)
        old_status, old_tier = license_.status, license_.tier

        self.licenses.update(license_, **fields)

        if "status" in fields and license_.status != old_status:
            self._log_status_change(license_, old_status)
        if "tier" in fields and license_.tier != old_tier:
            self._log_tier_change(license_, old_tier)

        return license_

    def _log_status_change(self, license_: License, old_status: LicenseStatus) -> None:
        event_type = _STATUS_EVENT.get(license_.status, LicenseEventType.ADMIN_NOTE)
        self.events.create(
            LicenseEvent(
                license_id=license_.id,
                event_type=event_type,
                description=f"Status changed from {old_status.value} to {license_.status.value}.",
                actor=_ACTOR,
                event_metadata=_event_metadata(),
            )
        )

    def _log_tier_change(self, license_: License, old_tier: LicenseTier) -> None:
        event_type = (
            LicenseEventType.LICENSE_UPGRADED
            if _TIER_RANK[license_.tier] > _TIER_RANK[old_tier]
            else LicenseEventType.LICENSE_DOWNGRADED
        )
        self.events.create(
            LicenseEvent(
                license_id=license_.id,
                event_type=event_type,
                description=f"Tier changed from {old_tier.value} to {license_.tier.value}.",
                actor=_ACTOR,
                event_metadata=_event_metadata(),
            )
        )

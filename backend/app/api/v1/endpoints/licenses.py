"""
License admin endpoints.

`GET` (list + by id) go straight through `LicenseRepository` -- no business
rule is involved in reading. `POST`/`PATCH` go through `LicenseService`,
which additionally records a `LicenseEvent` for creation and for any
status/tier change (see `app.services.license_service` for the exact
event-type mapping).

No `DELETE` endpoint: license lifecycle is managed via `status`
(ACTIVE/DISABLED/BLACKLISTED/REFUNDED/EXPIRED), never physical deletion.
`BaseRepository.delete()` is still inherited on `LicenseRepository` for any
future internal/admin tooling, but no route exposes it.

`current_devices` is included directly in `LicenseResponse` (a plain column,
not computed here) -- see `app.schemas.license`.
"""
from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.deps import (
    PaginationParams,
    get_activation_service,
    get_license_repository,
    get_license_service,
    get_pagination,
)
from app.core.exceptions import NotFoundError
from app.models.enums import LicenseStatus, LicenseTier
from app.repositories.license_repository import LicenseRepository
from app.schemas.common import Page, SuccessResponse
from app.schemas.license import LicenseCreate, LicenseIssueRequest, LicenseResponse, LicenseUpdate
from app.services.activation_service import ActivationService
from app.services.license_service import LicenseService

router = APIRouter()

LicenseSort = Literal[
    "issued_at", "-issued_at",
    "expires_at", "-expires_at",
    "created_at", "-created_at",
    "status", "-status",
    "tier", "-tier",
]


@router.get(
    "",
    response_model=SuccessResponse[Page[LicenseResponse]],
    summary="List licenses",
    description="Paginated, filterable list of licenses. Filter by tier, status, customer, "
    "or expiry range; search matches license key, customer name, or customer email.",
)
def list_licenses(
    tier: LicenseTier | None = Query(None),
    status: LicenseStatus | None = Query(None),
    customer_id: UUID | None = Query(None),
    expires_before: datetime | None = Query(None, description="Only licenses expiring at/before this time."),
    expires_after: datetime | None = Query(None, description="Only licenses expiring at/after this time."),
    search: str | None = Query(
        None, max_length=200, description="Matches license key, customer name, or customer email."
    ),
    sort: LicenseSort | None = Query(None, description="Sort field; prefix with '-' for descending."),
    pagination: PaginationParams = Depends(get_pagination),
    repo: LicenseRepository = Depends(get_license_repository),
) -> SuccessResponse[Page[LicenseResponse]]:
    filters = dict(
        tier=tier,
        status=status,
        customer_id=customer_id,
        expires_before=expires_before,
        expires_after=expires_after,
        search=search,
    )
    items = repo.list_filtered(**filters, sort=sort, limit=pagination.limit, offset=pagination.offset)
    total = repo.count_filtered(**filters)
    page = Page.create(
        [LicenseResponse.model_validate(lic) for lic in items],
        total,
        page=pagination.page,
        page_size=pagination.page_size,
    )
    return SuccessResponse(data=page)


@router.get(
    "/{license_id}",
    response_model=SuccessResponse[LicenseResponse],
    summary="Get a license",
    responses={404: {"description": "License not found"}},
)
def get_license(
    license_id: UUID, repo: LicenseRepository = Depends(get_license_repository)
) -> SuccessResponse[LicenseResponse]:
    license_ = repo.get(license_id)
    if license_ is None:
        raise NotFoundError("License not found")
    return SuccessResponse(data=LicenseResponse.model_validate(license_))


@router.post(
    "",
    response_model=SuccessResponse[LicenseResponse],
    status_code=201,
    summary="Record a newly issued license",
    description="Persists a license record. Does NOT generate `license_key`/`license_hash` -- "
    "those come from the desktop app's existing Ed25519 keygen tooling. Emits a "
    "`LICENSE_CREATED` audit event.",
    responses={404: {"description": "Customer not found"}},
)
def create_license(
    payload: LicenseCreate, service: LicenseService = Depends(get_license_service)
) -> SuccessResponse[LicenseResponse]:
    license_ = service.create(payload)
    return SuccessResponse(data=LicenseResponse.model_validate(license_))


@router.post(
    "/issue",
    response_model=SuccessResponse[LicenseResponse],
    status_code=201,
    summary="Issue a new signed license",
    description="Generates a fresh Ed25519-signed TrackIt license key using the production "
    "signing key (see `app.core.license_signature`), persists it, and emits a "
    "`LICENSE_CREATED` audit event. Unlike `POST /licenses`, the caller does not supply "
    "`license_key`/`license_hash` -- both are computed here.",
    responses={
        404: {"description": "Customer not found"},
        409: {"description": "An identical license was already issued today (signing is deterministic)"},
        503: {"description": "License signing is not configured on this server"},
    },
)
def issue_license(
    payload: LicenseIssueRequest, service: LicenseService = Depends(get_license_service)
) -> SuccessResponse[LicenseResponse]:
    license_ = service.issue(payload)
    return SuccessResponse(data=LicenseResponse.model_validate(license_))


@router.patch(
    "/{license_id}",
    response_model=SuccessResponse[LicenseResponse],
    summary="Update a license",
    description="Updates lifecycle/administrative fields. A `status` or `tier` change emits "
    "a matching audit event (see `app.services.license_service`).",
    responses={404: {"description": "License not found"}},
)
def update_license(
    license_id: UUID,
    payload: LicenseUpdate,
    service: LicenseService = Depends(get_license_service),
) -> SuccessResponse[LicenseResponse]:
    license_ = service.licenses.get(license_id)
    if license_ is None:
        raise NotFoundError("License not found")
    service.update(license_, payload)
    return SuccessResponse(data=LicenseResponse.model_validate(license_))


@router.post(
    "/{license_id}/reset-devices",
    response_model=SuccessResponse[LicenseResponse],
    summary="Reset all devices on a license",
    description="Admin-facing bulk reset: deactivates every device on this license, zeroes "
    "current_devices, and emits a single DEVICE_RESET audit event (not one per device).",
    responses={404: {"description": "License not found"}},
)
def reset_license_devices(
    license_id: UUID,
    repo: LicenseRepository = Depends(get_license_repository),
    service: ActivationService = Depends(get_activation_service),
) -> SuccessResponse[LicenseResponse]:
    license_ = repo.get(license_id)
    if license_ is None:
        raise NotFoundError("License not found")
    service.reset_devices(license_)
    return SuccessResponse(data=LicenseResponse.model_validate(license_))

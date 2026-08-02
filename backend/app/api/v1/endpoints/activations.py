"""
Activation endpoints.

`POST /activations` and `POST /activations/release` are desktop-facing --
the first two endpoints in this project meant to be called by a real
customer install over the open internet, not just Postman/admin tooling.
Both go through `ActivationService`, which verifies the Ed25519 signature
before doing anything else (see `app.core.license_signature`).

`GET` (list + by id) are admin-facing, read-only, and immutable --
mirroring `license-events` exactly: no `PATCH`/`DELETE` routes exist at
all, and `ActivationRepository` already behaves this way by convention
(append-only, `create()` is the only write path anything routine uses).

Milestone H: the two `GET` routes require `require_admin_auth`, applied
per-route (not for the whole router, via `app.api.v1.router`) precisely
because the two `POST` routes above must stay reachable without it --
those are the desktop's own calls, gated by Ed25519 signature verification
instead (`ActivationService.activate()`), not the admin API key.

Self-service device management: `POST /devices` and `POST
/devices/{machine_id}/release` are desktop-facing too, same as
`activate`/`release` above -- gated by the license key's Ed25519
signature, not the admin key. These exist so a device that hits
`device_limit_reached` can list its license's other active devices and
release one itself, without needing an admin. `machine_id` here is
opaque to the desktop (only ever obtained from this list endpoint's own
response); it targets a device other than the caller's own, which
`POST /release` above cannot do (that one only knows its own fingerprint).
"""
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from app.api.deps import PaginationParams, get_activation_repository, get_activation_service, get_pagination
from app.core.exceptions import NotFoundError
from app.core.security import require_admin_auth
from app.repositories.activation_repository import ActivationRepository
from app.schemas.activation import ActivationResponse
from app.schemas.activation_flow import (
    ActivationRequest,
    ActivationResult,
    DeviceInfo,
    DeviceListRequest,
    DeviceListResult,
    DeviceReleaseRequest,
    LicenseSummary,
    ReleaseRequest,
)
from app.schemas.common import Page, SuccessResponse
from app.services.activation_service import ActivationService

router = APIRouter()


def _client_ip(request: Request) -> str | None:
    """
    Prefers `X-Forwarded-For` (the original client, when behind a reverse
    proxy like Railway's) over `request.client.host` (which would show the
    proxy's own address in production, not the real caller).
    """
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else None


@router.post(
    "",
    response_model=SuccessResponse[ActivationResult],
    summary="Activate or check in a device",
    description="Called by the desktop app on first activation and on every subsequent "
    "check-in -- same request shape either way. Verifies the license key's Ed25519 "
    "signature before any database lookup.",
    responses={
        403: {"description": "Invalid signature, blacklisted, wrong status, or expired"},
        404: {"description": "License not found"},
        409: {"description": "Device limit reached"},
    },
)
def activate(
    payload: ActivationRequest,
    request: Request,
    service: ActivationService = Depends(get_activation_service),
) -> SuccessResponse[ActivationResult]:
    outcome = service.activate(payload, ip_address=_client_ip(request))
    return SuccessResponse(
        data=ActivationResult(
            activated=True,
            machine_id=outcome.machine_id,
            license=LicenseSummary.model_validate(outcome.license),
        )
    )


@router.post(
    "/release",
    response_model=SuccessResponse[None],
    summary="Release this device's seat",
    description="Desktop-facing self-service: identifies the machine by license key + "
    "fingerprint (the desktop app has no backend machine_id).",
    responses={404: {"description": "License or active device not found"}},
)
def release(
    payload: ReleaseRequest, service: ActivationService = Depends(get_activation_service)
) -> SuccessResponse[None]:
    service.release(payload.license_key, payload.machine_fingerprint)
    return SuccessResponse(data=None)


@router.post(
    "/devices",
    response_model=SuccessResponse[DeviceListResult],
    summary="List this license's active devices (self-service)",
    description="Desktop-facing self-service: every active device on this license, so a "
    "device that hit the device limit can pick one to release without an admin. "
    "`machine_fingerprint` identifies the caller only to mark `is_current` -- it does not "
    "filter the list. Raw fingerprints are never returned.",
    responses={404: {"description": "License not found"}},
)
def list_devices(
    payload: DeviceListRequest, service: ActivationService = Depends(get_activation_service)
) -> SuccessResponse[DeviceListResult]:
    _license, devices = service.list_devices(payload.license_key, payload.machine_fingerprint)
    return SuccessResponse(
        data=DeviceListResult(
            devices=[
                DeviceInfo(
                    machine_id=m.id,
                    computer_name=m.computer_name,
                    windows_version=m.windows_version,
                    cpu_name=m.cpu_name,
                    app_version=m.app_version,
                    last_seen=m.last_seen,
                    is_current=m.machine_fingerprint == payload.machine_fingerprint,
                )
                for m in devices
            ]
        )
    )


@router.post(
    "/devices/{machine_id}/release",
    response_model=SuccessResponse[None],
    summary="Release a specific device (self-service)",
    description="Desktop-facing self-service: releases a device other than the caller's own "
    "(identified by backend `machine_id`, from the /devices list above), authorized by "
    "license key. A `machine_id` belonging to a different license is reported identically "
    "to 'not found.'",
    responses={404: {"description": "License not found, or no active device with this id on this license"}},
)
def release_device(
    machine_id: UUID,
    payload: DeviceReleaseRequest,
    service: ActivationService = Depends(get_activation_service),
) -> SuccessResponse[None]:
    service.release_device(payload.license_key, machine_id)
    return SuccessResponse(data=None)


@router.get(
    "",
    response_model=SuccessResponse[Page[ActivationResponse]],
    summary="List activation attempts",
    description="Paginated, filterable, read-only audit trail of every activation attempt "
    "(success or failure). Filter by license, machine, or success.",
    dependencies=[Depends(require_admin_auth)],
)
def list_activations(
    license_id: UUID | None = Query(None),
    machine_id: UUID | None = Query(None),
    success: bool | None = Query(None),
    pagination: PaginationParams = Depends(get_pagination),
    repo: ActivationRepository = Depends(get_activation_repository),
) -> SuccessResponse[Page[ActivationResponse]]:
    filters = dict(license_id=license_id, machine_id=machine_id, success=success)
    items = repo.list_filtered(**filters, limit=pagination.limit, offset=pagination.offset)
    total = repo.count_filtered(**filters)
    page = Page.create(
        [ActivationResponse.model_validate(a) for a in items],
        total,
        page=pagination.page,
        page_size=pagination.page_size,
    )
    return SuccessResponse(data=page)


@router.get(
    "/{activation_id}",
    response_model=SuccessResponse[ActivationResponse],
    summary="Get an activation attempt",
    responses={404: {"description": "Activation not found"}},
    dependencies=[Depends(require_admin_auth)],
)
def get_activation(
    activation_id: UUID, repo: ActivationRepository = Depends(get_activation_repository)
) -> SuccessResponse[ActivationResponse]:
    activation = repo.get(activation_id)
    if activation is None:
        raise NotFoundError("Activation not found")
    return SuccessResponse(data=ActivationResponse.model_validate(activation))

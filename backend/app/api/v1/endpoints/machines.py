"""
Machine admin endpoints.

Plain CRUD straight through `MachineRepository` -- no business rule exists
for reading/editing a machine's own fields, so no service sits between
those routes and the repository.

No `POST`: machines are created by the activation flow (`POST
/activations`), not by admins directly. No `DELETE`: commercial licensing
systems essentially never physically delete a device record. Device
lifecycle (Phase 4) is `POST /{id}/deactivate` -- unlike the plain field
edits above, this changes two tables together (the machine's `active` flag
and the license's `current_devices` counter) plus an audit event, so it
goes through `ActivationService`, not the repository directly.
"""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.deps import (
    PaginationParams,
    get_activation_service,
    get_machine_repository,
    get_pagination,
)
from app.core.exceptions import NotFoundError
from app.repositories.machine_repository import MachineRepository
from app.schemas.common import Page, SuccessResponse
from app.schemas.machine import MachineResponse, MachineUpdate
from app.services.activation_service import ActivationService

router = APIRouter()

MachineSort = Literal[
    "first_seen", "-first_seen",
    "last_seen", "-last_seen",
    "computer_name", "-computer_name",
]


@router.get(
    "",
    response_model=SuccessResponse[Page[MachineResponse]],
    summary="List machines",
    description="Paginated, filterable list of machines. Filter by license, active state, "
    "app version, computer name (substring), or exact machine fingerprint.",
)
def list_machines(
    license_id: UUID | None = Query(None),
    active: bool | None = Query(None),
    app_version: str | None = Query(None, max_length=50),
    computer_name: str | None = Query(None, max_length=255, description="Case-insensitive substring match."),
    machine_fingerprint: str | None = Query(None, max_length=255, description="Exact match."),
    sort: MachineSort | None = Query(None, description="Sort field; prefix with '-' for descending."),
    pagination: PaginationParams = Depends(get_pagination),
    repo: MachineRepository = Depends(get_machine_repository),
) -> SuccessResponse[Page[MachineResponse]]:
    filters = dict(
        license_id=license_id,
        active=active,
        app_version=app_version,
        computer_name=computer_name,
        machine_fingerprint=machine_fingerprint,
    )
    items = repo.list_filtered(**filters, sort=sort, limit=pagination.limit, offset=pagination.offset)
    total = repo.count_filtered(**filters)
    page = Page.create(
        [MachineResponse.model_validate(m) for m in items],
        total,
        page=pagination.page,
        page_size=pagination.page_size,
    )
    return SuccessResponse(data=page)


@router.get(
    "/{machine_id}",
    response_model=SuccessResponse[MachineResponse],
    summary="Get a machine",
    responses={404: {"description": "Machine not found"}},
)
def get_machine(
    machine_id: UUID, repo: MachineRepository = Depends(get_machine_repository)
) -> SuccessResponse[MachineResponse]:
    machine = repo.get(machine_id)
    if machine is None:
        raise NotFoundError("Machine not found")
    return SuccessResponse(data=MachineResponse.model_validate(machine))


@router.patch(
    "/{machine_id}",
    response_model=SuccessResponse[MachineResponse],
    summary="Update a machine",
    responses={404: {"description": "Machine not found"}},
)
def update_machine(
    machine_id: UUID,
    payload: MachineUpdate,
    repo: MachineRepository = Depends(get_machine_repository),
) -> SuccessResponse[MachineResponse]:
    machine = repo.get(machine_id)
    if machine is None:
        raise NotFoundError("Machine not found")
    repo.update(machine, **payload.model_dump(exclude_unset=True))
    return SuccessResponse(data=MachineResponse.model_validate(machine))


@router.post(
    "/{machine_id}/deactivate",
    response_model=SuccessResponse[MachineResponse],
    summary="Deactivate a device",
    description="Admin-facing single-device deactivation: frees its slot on the license "
    "(current_devices), marks it inactive, and emits a DEACTIVATED audit event. Idempotent "
    "-- deactivating an already-inactive machine is a no-op.",
    responses={404: {"description": "Machine not found"}},
)
def deactivate_machine(
    machine_id: UUID,
    repo: MachineRepository = Depends(get_machine_repository),
    service: ActivationService = Depends(get_activation_service),
) -> SuccessResponse[MachineResponse]:
    machine = repo.get(machine_id)
    if machine is None:
        raise NotFoundError("Machine not found")
    service.deactivate_machine(machine)
    return SuccessResponse(data=MachineResponse.model_validate(machine))

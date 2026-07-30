"""
License Events admin endpoints.

Read-only, deliberately: only `GET` (list + by id) are registered here.
`license_events` is an immutable audit ledger (see `app.models.license_event`
and `app.repositories.license_event_repository`, whose `update()`/`delete()`
raise `NotImplementedError`) -- immutability is enforced at two levels: the
repository can't be made to mutate a row, and this module simply never
defines a PATCH or DELETE route for a client to call in the first place.

No `sort` query param -- always newest-first (see
`LicenseEventRepository.list_filtered`).
"""
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.api.deps import PaginationParams, get_license_event_repository, get_pagination
from app.core.exceptions import NotFoundError
from app.models.enums import LicenseEventType
from app.repositories.license_event_repository import LicenseEventRepository
from app.schemas.common import Page, SuccessResponse
from app.schemas.license_event import LicenseEventResponse

router = APIRouter()


@router.get(
    "",
    response_model=SuccessResponse[Page[LicenseEventResponse]],
    summary="List license events",
    description="Paginated, filterable audit trail. Filter by license, event type, or a "
    "created_at date range. Always newest-first; read-only.",
)
def list_license_events(
    license_id: UUID | None = Query(None),
    event_type: LicenseEventType | None = Query(None),
    date_from: datetime | None = Query(None, description="Only events at/after this time."),
    date_to: datetime | None = Query(None, description="Only events at/before this time."),
    pagination: PaginationParams = Depends(get_pagination),
    repo: LicenseEventRepository = Depends(get_license_event_repository),
) -> SuccessResponse[Page[LicenseEventResponse]]:
    filters = dict(
        license_id=license_id, event_type=event_type, date_from=date_from, date_to=date_to
    )
    items = repo.list_filtered(**filters, limit=pagination.limit, offset=pagination.offset)
    total = repo.count_filtered(**filters)
    page = Page.create(
        [LicenseEventResponse.model_validate(event) for event in items],
        total,
        page=pagination.page,
        page_size=pagination.page_size,
    )
    return SuccessResponse(data=page)


@router.get(
    "/{event_id}",
    response_model=SuccessResponse[LicenseEventResponse],
    summary="Get a license event",
    responses={404: {"description": "Event not found"}},
)
def get_license_event(
    event_id: UUID, repo: LicenseEventRepository = Depends(get_license_event_repository)
) -> SuccessResponse[LicenseEventResponse]:
    event = repo.get(event_id)
    if event is None:
        raise NotFoundError("Event not found")
    return SuccessResponse(data=LicenseEventResponse.model_validate(event))

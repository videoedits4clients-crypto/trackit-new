"""
Blacklist admin endpoints.

Plain CRUD straight through `BlacklistRepository` -- no business rule is
wired up in this phase. Notably, this does NOT automatically flip a
matching `License.status` to `BLACKLISTED` (even though `LicenseStatus`
and `LicenseEventType` both already have a dedicated `BLACKLISTED` value
from Phase 2) -- that would be genuine cross-resource orchestration with
open questions this phase doesn't answer (does un-blacklisting via DELETE
revert the license? what if no License row matches this key at all, which
is exactly the scenario the no-FK design in `app.models.blacklisted_license`
exists to allow?). Left as plain CRUD rather than guessed at; a
`BlacklistService` can be introduced later if that orchestration is wanted.

No `PATCH`: `BlacklistedLicenseUpdate` exists (Phase 2, `reason`-only) but
this phase's endpoint list doesn't call for exposing it.
"""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import PaginationParams, get_blacklist_repository, get_pagination
from app.core.exceptions import NotFoundError
from app.models.blacklisted_license import BlacklistedLicense
from app.repositories.blacklist_repository import BlacklistRepository
from app.schemas.blacklisted_license import BlacklistedLicenseCreate, BlacklistedLicenseResponse
from app.schemas.common import Page, SuccessResponse

router = APIRouter()

BlacklistSort = Literal["license_key", "-license_key", "created_at", "-created_at"]


@router.get(
    "",
    response_model=SuccessResponse[Page[BlacklistedLicenseResponse]],
    summary="List blacklisted license keys",
    description="Paginated, searchable list. Search matches license key or reason.",
)
def list_blacklist_entries(
    search: str | None = Query(
        None, max_length=200, description="Case-insensitive match against license key or reason."
    ),
    sort: BlacklistSort | None = Query(None, description="Sort field; prefix with '-' for descending."),
    pagination: PaginationParams = Depends(get_pagination),
    repo: BlacklistRepository = Depends(get_blacklist_repository),
) -> SuccessResponse[Page[BlacklistedLicenseResponse]]:
    items = repo.list_filtered(
        search=search, sort=sort, limit=pagination.limit, offset=pagination.offset
    )
    total = repo.count_filtered(search=search)
    page = Page.create(
        [BlacklistedLicenseResponse.model_validate(entry) for entry in items],
        total,
        page=pagination.page,
        page_size=pagination.page_size,
    )
    return SuccessResponse(data=page)


@router.post(
    "",
    response_model=SuccessResponse[BlacklistedLicenseResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Add a license key to the blacklist",
    description="Not unique-constrained by design (see `app.models.blacklisted_license`): "
    "the same key can be blacklisted more than once across its history.",
)
def create_blacklist_entry(
    payload: BlacklistedLicenseCreate, repo: BlacklistRepository = Depends(get_blacklist_repository)
) -> SuccessResponse[BlacklistedLicenseResponse]:
    entry = repo.create(BlacklistedLicense(**payload.model_dump()))
    return SuccessResponse(data=BlacklistedLicenseResponse.model_validate(entry))


@router.delete(
    "/{entry_id}",
    response_model=SuccessResponse[BlacklistedLicenseResponse],
    summary="Remove a blacklist entry",
    responses={404: {"description": "Blacklist entry not found"}},
)
def delete_blacklist_entry(
    entry_id: UUID, repo: BlacklistRepository = Depends(get_blacklist_repository)
) -> SuccessResponse[BlacklistedLicenseResponse]:
    entry = repo.get(entry_id)
    if entry is None:
        raise NotFoundError("Blacklist entry not found")
    deleted = BlacklistedLicenseResponse.model_validate(entry)
    repo.delete(entry)
    return SuccessResponse(data=deleted)

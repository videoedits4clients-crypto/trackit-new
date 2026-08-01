"""
AppVersion admin endpoints.

`GET` (list + `/latest`) go straight through `AppVersionRepository` -- no
business rule is involved in reading. `POST`/`PATCH` go through
`AppVersionService`, which enforces the single `is_latest=True` invariant
and returns a clean 409 on a duplicate `version` instead of a raw DB error.
`DELETE` has no business rule and goes straight through the repository
(see `app.services.app_version_service` for why).

`/latest` is registered before `/{version_id}`-shaped routes as a matter of
convention (no route collision actually exists yet, since there is no
`GET /{version_id}` this phase -- flagged so a future addition of one
doesn't accidentally shadow `/latest`).

Milestone H: every route except `GET /latest` requires `require_admin_auth`,
applied per-route (not for the whole router, via `app.api.v1.router`)
precisely because `GET /latest` must stay reachable without it -- it's
called daily by every desktop install's `UpdateChecker`, not admin tooling.
"""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import (
    PaginationParams,
    get_app_version_repository,
    get_app_version_service,
    get_pagination,
)
from app.core.exceptions import NotFoundError
from app.core.security import require_admin_auth
from app.repositories.app_version_repository import AppVersionRepository
from app.schemas.app_version import AppVersionCreate, AppVersionResponse, AppVersionUpdate
from app.schemas.common import Page, SuccessResponse
from app.services.app_version_service import AppVersionService

router = APIRouter()

AppVersionSort = Literal["version", "-version", "published_at", "-published_at"]


@router.get(
    "",
    response_model=SuccessResponse[Page[AppVersionResponse]],
    summary="List app versions",
    description="Paginated, sortable list of published releases.",
    dependencies=[Depends(require_admin_auth)],
)
def list_app_versions(
    sort: AppVersionSort | None = Query(None, description="Sort field; prefix with '-' for descending."),
    pagination: PaginationParams = Depends(get_pagination),
    repo: AppVersionRepository = Depends(get_app_version_repository),
) -> SuccessResponse[Page[AppVersionResponse]]:
    items = repo.list_filtered(sort=sort, limit=pagination.limit, offset=pagination.offset)
    total = repo.count_filtered()
    page = Page.create(
        [AppVersionResponse.model_validate(v) for v in items],
        total,
        page=pagination.page,
        page_size=pagination.page_size,
    )
    return SuccessResponse(data=page)


@router.get(
    "/latest",
    response_model=SuccessResponse[AppVersionResponse],
    summary="Get the current latest version",
    description="The row flagged `is_latest=true`. Intended for the future desktop auto-updater.",
    responses={404: {"description": "No version is currently marked as latest"}},
)
def get_latest_app_version(
    repo: AppVersionRepository = Depends(get_app_version_repository),
) -> SuccessResponse[AppVersionResponse]:
    version_ = repo.get_latest()
    if version_ is None:
        raise NotFoundError("No version is currently marked as latest")
    return SuccessResponse(data=AppVersionResponse.model_validate(version_))


@router.post(
    "",
    response_model=SuccessResponse[AppVersionResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Publish a new version",
    description="If `is_latest=true`, automatically unsets whichever version previously held it.",
    responses={409: {"description": "Version already exists"}},
    dependencies=[Depends(require_admin_auth)],
)
def create_app_version(
    payload: AppVersionCreate, service: AppVersionService = Depends(get_app_version_service)
) -> SuccessResponse[AppVersionResponse]:
    version_ = service.create(payload)
    return SuccessResponse(data=AppVersionResponse.model_validate(version_))


@router.patch(
    "/{version_id}",
    response_model=SuccessResponse[AppVersionResponse],
    summary="Update a version",
    description="Setting `is_latest=true` automatically unsets whichever other version previously held it.",
    responses={404: {"description": "Version not found"}, 409: {"description": "Version already exists"}},
    dependencies=[Depends(require_admin_auth)],
)
def update_app_version(
    version_id: UUID,
    payload: AppVersionUpdate,
    service: AppVersionService = Depends(get_app_version_service),
) -> SuccessResponse[AppVersionResponse]:
    version_ = service.versions.get(version_id)
    if version_ is None:
        raise NotFoundError("Version not found")
    service.update(version_, payload)
    return SuccessResponse(data=AppVersionResponse.model_validate(version_))


@router.delete(
    "/{version_id}",
    response_model=SuccessResponse[AppVersionResponse],
    summary="Delete a version",
    description="A hard delete -- no business rule applies. Deleting the current latest version "
    "simply leaves none flagged latest until a new one is published.",
    responses={404: {"description": "Version not found"}},
    dependencies=[Depends(require_admin_auth)],
)
def delete_app_version(
    version_id: UUID, repo: AppVersionRepository = Depends(get_app_version_repository)
) -> SuccessResponse[AppVersionResponse]:
    version_ = repo.get(version_id)
    if version_ is None:
        raise NotFoundError("Version not found")
    # Snapshot before deleting -- reading attributes off an object after
    # session.delete()+flush() isn't something to rely on rather than verify.
    deleted = AppVersionResponse.model_validate(version_)
    repo.delete(version_)
    return SuccessResponse(data=deleted)

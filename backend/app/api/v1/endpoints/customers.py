"""
Customer admin endpoints.

Plain CRUD straight through `CustomerRepository` -- no business rule exists
for customers this phase, so no service sits between this and the
repository (see `app.services` for when one is/isn't warranted).
`DELETE` performs the existing soft delete (`CustomerRepository.soft_delete`),
never a hard delete: the list endpoint excludes soft-deleted rows, but
`GET /{id}` still returns one directly, since an admin looking a customer up
by id should still see it.
"""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import PaginationParams, get_customer_repository, get_pagination
from app.core.exceptions import NotFoundError
from app.models.customer import Customer
from app.repositories.customer_repository import CustomerRepository
from app.schemas.common import Page, SuccessResponse
from app.schemas.customer import CustomerCreate, CustomerResponse, CustomerUpdate

router = APIRouter()

CustomerSort = Literal["name", "-name", "email", "-email", "created_at", "-created_at"]


@router.get(
    "",
    response_model=SuccessResponse[Page[CustomerResponse]],
    summary="List customers",
    description="Paginated, searchable list of active (non-deleted) customers.",
)
def list_customers(
    search: str | None = Query(
        None, max_length=200, description="Case-insensitive match against name or email."
    ),
    sort: CustomerSort | None = Query(None, description="Sort field; prefix with '-' for descending."),
    pagination: PaginationParams = Depends(get_pagination),
    repo: CustomerRepository = Depends(get_customer_repository),
) -> SuccessResponse[Page[CustomerResponse]]:
    items = repo.list_filtered(
        search=search, sort=sort, limit=pagination.limit, offset=pagination.offset
    )
    total = repo.count_filtered(search=search)
    page = Page.create(
        [CustomerResponse.model_validate(c) for c in items],
        total,
        page=pagination.page,
        page_size=pagination.page_size,
    )
    return SuccessResponse(data=page)


@router.get(
    "/{customer_id}",
    response_model=SuccessResponse[CustomerResponse],
    summary="Get a customer",
    responses={404: {"description": "Customer not found"}},
)
def get_customer(
    customer_id: UUID, repo: CustomerRepository = Depends(get_customer_repository)
) -> SuccessResponse[CustomerResponse]:
    customer = repo.get(customer_id)
    if customer is None:
        raise NotFoundError("Customer not found")
    return SuccessResponse(data=CustomerResponse.model_validate(customer))


@router.post(
    "",
    response_model=SuccessResponse[CustomerResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Create a customer",
)
def create_customer(
    payload: CustomerCreate, repo: CustomerRepository = Depends(get_customer_repository)
) -> SuccessResponse[CustomerResponse]:
    customer = repo.create(Customer(**payload.model_dump()))
    return SuccessResponse(data=CustomerResponse.model_validate(customer))


@router.patch(
    "/{customer_id}",
    response_model=SuccessResponse[CustomerResponse],
    summary="Update a customer",
    responses={404: {"description": "Customer not found"}},
)
def update_customer(
    customer_id: UUID,
    payload: CustomerUpdate,
    repo: CustomerRepository = Depends(get_customer_repository),
) -> SuccessResponse[CustomerResponse]:
    customer = repo.get(customer_id)
    if customer is None:
        raise NotFoundError("Customer not found")
    repo.update(customer, **payload.model_dump(exclude_unset=True))
    return SuccessResponse(data=CustomerResponse.model_validate(customer))


@router.delete(
    "/{customer_id}",
    response_model=SuccessResponse[CustomerResponse],
    summary="Soft-delete a customer",
    description="Sets `deleted_at`; never a hard delete (see `app.models.customer`).",
    responses={404: {"description": "Customer not found"}},
)
def delete_customer(
    customer_id: UUID, repo: CustomerRepository = Depends(get_customer_repository)
) -> SuccessResponse[CustomerResponse]:
    customer = repo.get(customer_id)
    if customer is None:
        raise NotFoundError("Customer not found")
    repo.soft_delete(customer)
    return SuccessResponse(data=CustomerResponse.model_validate(customer))

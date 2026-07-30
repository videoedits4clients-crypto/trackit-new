"""
Generic response envelope and pagination wrapper shared by every endpoint.

`SuccessResponse[T]` / `Page[T]` are Pydantic generics so each endpoint can
declare an exact `response_model=SuccessResponse[CustomerResponse]` (or
`SuccessResponse[Page[CustomerResponse]]` for a list) and still get an
accurate, per-endpoint OpenAPI schema. A response-wrapping middleware would
give the same envelope at runtime, but every endpoint's documented response
would collapse to one opaque "any JSON" shape in Swagger -- this keeps
`/docs` accurate instead.
"""
from typing import Generic, TypeVar

from pydantic import BaseModel

DataT = TypeVar("DataT")


class SuccessResponse(BaseModel, Generic[DataT]):
    success: bool = True
    data: DataT


class Page(BaseModel, Generic[DataT]):
    """A paginated slice of results, with enough metadata to build pager UI."""

    items: list[DataT]
    total: int
    page: int
    page_size: int
    total_pages: int

    @classmethod
    def create(cls, items: list[DataT], total: int, *, page: int, page_size: int) -> "Page[DataT]":
        total_pages = (total + page_size - 1) // page_size if page_size else 0
        return cls(items=items, total=total, page=page, page_size=page_size, total_pages=total_pages)

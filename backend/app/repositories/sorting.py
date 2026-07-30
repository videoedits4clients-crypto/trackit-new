"""
Reusable sort-application helper for repository list queries.

`columns` is an explicit allow-list mapping public sort keys to the actual
mapped column for that resource. Endpoints type their `sort` query param as
a `Literal[...]` of exactly the allowed keys (optionally `-`-prefixed for
descending), so FastAPI/Pydantic rejects anything else with the existing
`RequestValidationError` path before this function ever runs -- it never
builds a column reference from unvalidated input.
"""
from sqlalchemy import ColumnElement
from sqlalchemy.sql import Select


def apply_sort(
    stmt: Select,
    sort: str | None,
    columns: dict[str, ColumnElement],
    default: ColumnElement,
) -> Select:
    """
    Apply `sort` (a validated key from `columns`, optionally `-`-prefixed
    for descending) to `stmt`, or `default` (a full order-by clause, e.g.
    `Model.created_at.desc()`) when `sort` is None.
    """
    if not sort:
        return stmt.order_by(default)

    descending = sort.startswith("-")
    key = sort[1:] if descending else sort
    column = columns.get(key)
    if column is None:
        return stmt.order_by(default)
    return stmt.order_by(column.desc() if descending else column.asc())

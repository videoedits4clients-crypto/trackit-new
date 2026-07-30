"""Repository for the `Customer` model."""
from collections.abc import Sequence

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from sqlalchemy.sql import Select

from app.models.customer import Customer
from app.repositories.base import BaseRepository
from app.repositories.sorting import apply_sort
from app.utils.time import utc_now

_SORT_COLUMNS = {
    "name": Customer.name,
    "email": Customer.email,
    "created_at": Customer.created_at,
}


class CustomerRepository(BaseRepository[Customer]):
    """Data access for customers, including the soft-delete lifecycle."""

    def __init__(self, session: Session) -> None:
        super().__init__(session, Customer)

    def get_by_email(self, email: str) -> Customer | None:
        stmt = select(Customer).where(Customer.email == email)
        return self.session.execute(stmt).scalar_one_or_none()

    def list_active(self, *, limit: int = 100, offset: int = 0) -> Sequence[Customer]:
        """Rows with `deleted_at IS NULL`, newest first."""
        return self.list_filtered(limit=limit, offset=offset)

    def list_filtered(
        self,
        *,
        search: str | None = None,
        sort: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> Sequence[Customer]:
        """Active (non-soft-deleted) customers, optionally searched and sorted."""
        stmt = self._filtered_stmt(search=search)
        stmt = apply_sort(stmt, sort, _SORT_COLUMNS, default=Customer.created_at.desc())
        stmt = stmt.offset(offset).limit(limit)
        return self.session.execute(stmt).scalars().all()

    def count_filtered(self, *, search: str | None = None) -> int:
        """Count matching `list_filtered`'s filters (ignoring sort/pagination)."""
        stmt = select(func.count()).select_from(self._filtered_stmt(search=search).subquery())
        return self.session.execute(stmt).scalar_one()

    def _filtered_stmt(self, *, search: str | None) -> Select:
        stmt = select(Customer).where(Customer.deleted_at.is_(None))
        if search:
            pattern = f"%{search.lower()}%"
            stmt = stmt.where(
                or_(
                    func.lower(Customer.name).like(pattern),
                    func.lower(Customer.email).like(pattern),
                )
            )
        return stmt

    def soft_delete(self, customer: Customer) -> Customer:
        """
        Mark a customer as removed without deleting the row.

        Preferred over `delete()` -- see `app.models.customer`: the FK from
        `licenses.customer_id` is `ondelete="RESTRICT"`, so a hard delete
        would fail anyway while license rows exist for this customer.
        """
        customer.deleted_at = utc_now()
        self.session.flush()
        return customer

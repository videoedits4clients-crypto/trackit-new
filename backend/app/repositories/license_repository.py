"""Repository for the `License` model."""
from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session
from sqlalchemy.sql import Select

from app.models.customer import Customer
from app.models.enums import LicenseStatus, LicenseTier
from app.models.license import License
from app.repositories.base import BaseRepository
from app.repositories.sorting import apply_sort

_SORT_COLUMNS = {
    "issued_at": License.issued_at,
    "expires_at": License.expires_at,
    "created_at": License.created_at,
    "status": License.status,
    "tier": License.tier,
}


class LicenseRepository(BaseRepository[License]):
    """Data access for licenses."""

    def __init__(self, session: Session) -> None:
        super().__init__(session, License)

    def list_filtered(
        self,
        *,
        tier: LicenseTier | None = None,
        status: LicenseStatus | None = None,
        customer_id: UUID | None = None,
        expires_before: datetime | None = None,
        expires_after: datetime | None = None,
        search: str | None = None,
        sort: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> Sequence[License]:
        stmt = self._filtered_stmt(
            tier=tier,
            status=status,
            customer_id=customer_id,
            expires_before=expires_before,
            expires_after=expires_after,
            search=search,
        )
        stmt = apply_sort(stmt, sort, _SORT_COLUMNS, default=License.created_at.desc())
        stmt = stmt.offset(offset).limit(limit)
        return self.session.execute(stmt).scalars().all()

    def count_filtered(
        self,
        *,
        tier: LicenseTier | None = None,
        status: LicenseStatus | None = None,
        customer_id: UUID | None = None,
        expires_before: datetime | None = None,
        expires_after: datetime | None = None,
        search: str | None = None,
    ) -> int:
        stmt = self._filtered_stmt(
            tier=tier,
            status=status,
            customer_id=customer_id,
            expires_before=expires_before,
            expires_after=expires_after,
            search=search,
        )
        count_stmt = select(func.count()).select_from(stmt.subquery())
        return self.session.execute(count_stmt).scalar_one()

    def _filtered_stmt(
        self,
        *,
        tier: LicenseTier | None,
        status: LicenseStatus | None,
        customer_id: UUID | None,
        expires_before: datetime | None,
        expires_after: datetime | None,
        search: str | None,
    ) -> Select:
        stmt = select(License)
        if search:
            # Only join Customer when actually searching by name/email --
            # keeps the common (no-search) path a single-table query.
            pattern = f"%{search.lower()}%"
            stmt = stmt.join(Customer, License.customer_id == Customer.id).where(
                or_(
                    func.lower(License.license_key).like(pattern),
                    func.lower(Customer.name).like(pattern),
                    func.lower(Customer.email).like(pattern),
                )
            )
        if tier is not None:
            stmt = stmt.where(License.tier == tier)
        if status is not None:
            stmt = stmt.where(License.status == status)
        if customer_id is not None:
            stmt = stmt.where(License.customer_id == customer_id)
        if expires_before is not None:
            stmt = stmt.where(License.expires_at <= expires_before)
        if expires_after is not None:
            stmt = stmt.where(License.expires_at >= expires_after)
        return stmt

    def try_allocate_device_slot(self, license_: License) -> bool:
        """
        Atomically increments `current_devices` by 1 only if doing so would
        not exceed `max_devices`, in a single guarded `UPDATE` -- this is
        what actually closes the race between two concurrent activations
        for different new devices both reading "under the limit" before
        either writes. A plain read-check-then-write here would not be
        safe under concurrency; this is.

        Refreshes `license_` in place afterward (whether or not the slot
        was allocated) so its `current_devices` attribute reflects the
        database's actual current value rather than one read before this
        call -- this bypasses the ORM's normal attribute tracking, so
        without the refresh the caller's in-memory object would silently
        go stale.
        """
        stmt = (
            update(License)
            .where(License.id == license_.id, License.current_devices < License.max_devices)
            .values(current_devices=License.current_devices + 1)
        )
        result = self.session.execute(stmt)
        allocated = result.rowcount == 1
        self.session.refresh(license_)
        return allocated

    def release_device_slot(self, license_: License) -> None:
        """
        Atomically decrements `current_devices` by 1, floor-guarded at 0
        (a no-op if already 0 -- the DB's own
        `ck_licenses_current_devices_non_negative` CHECK constraint is a
        backstop; this guard just avoids ever attempting to violate it).
        Same refresh-in-place reasoning as `try_allocate_device_slot`.
        """
        stmt = (
            update(License)
            .where(License.id == license_.id, License.current_devices > 0)
            .values(current_devices=License.current_devices - 1)
        )
        self.session.execute(stmt)
        self.session.refresh(license_)

    def get_by_key(self, license_key: str) -> License | None:
        stmt = select(License).where(License.license_key == license_key)
        return self.session.execute(stmt).scalar_one_or_none()

    def get_by_hash(self, license_hash: str) -> License | None:
        stmt = select(License).where(License.license_hash == license_hash)
        return self.session.execute(stmt).scalar_one_or_none()

    def list_for_customer(
        self, customer_id: UUID, *, limit: int = 100, offset: int = 0
    ) -> Sequence[License]:
        stmt = (
            select(License).where(License.customer_id == customer_id).offset(offset).limit(limit)
        )
        return self.session.execute(stmt).scalars().all()

    def list_by_status(
        self, status: LicenseStatus, *, limit: int = 100, offset: int = 0
    ) -> Sequence[License]:
        stmt = select(License).where(License.status == status).offset(offset).limit(limit)
        return self.session.execute(stmt).scalars().all()

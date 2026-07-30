"""Repository for the `Machine` model."""
from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlalchemy.sql import Select

from app.models.machine import Machine
from app.repositories.base import BaseRepository
from app.repositories.sorting import apply_sort

_SORT_COLUMNS = {
    "first_seen": Machine.first_seen,
    "last_seen": Machine.last_seen,
    "computer_name": Machine.computer_name,
}


class MachineRepository(BaseRepository[Machine]):
    """Data access for machines."""

    def __init__(self, session: Session) -> None:
        super().__init__(session, Machine)

    def list_filtered(
        self,
        *,
        license_id: UUID | None = None,
        active: bool | None = None,
        app_version: str | None = None,
        computer_name: str | None = None,
        machine_fingerprint: str | None = None,
        sort: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> Sequence[Machine]:
        stmt = self._filtered_stmt(
            license_id=license_id,
            active=active,
            app_version=app_version,
            computer_name=computer_name,
            machine_fingerprint=machine_fingerprint,
        )
        stmt = apply_sort(stmt, sort, _SORT_COLUMNS, default=Machine.last_seen.desc())
        stmt = stmt.offset(offset).limit(limit)
        return self.session.execute(stmt).scalars().all()

    def count_filtered(
        self,
        *,
        license_id: UUID | None = None,
        active: bool | None = None,
        app_version: str | None = None,
        computer_name: str | None = None,
        machine_fingerprint: str | None = None,
    ) -> int:
        stmt = self._filtered_stmt(
            license_id=license_id,
            active=active,
            app_version=app_version,
            computer_name=computer_name,
            machine_fingerprint=machine_fingerprint,
        )
        count_stmt = select(func.count()).select_from(stmt.subquery())
        return self.session.execute(count_stmt).scalar_one()

    def _filtered_stmt(
        self,
        *,
        license_id: UUID | None,
        active: bool | None,
        app_version: str | None,
        computer_name: str | None,
        machine_fingerprint: str | None,
    ) -> Select:
        stmt = select(Machine)
        if license_id is not None:
            stmt = stmt.where(Machine.license_id == license_id)
        if active is not None:
            stmt = stmt.where(Machine.active.is_(active))
        if app_version is not None:
            stmt = stmt.where(Machine.app_version == app_version)
        if computer_name is not None:
            stmt = stmt.where(func.lower(Machine.computer_name).like(f"%{computer_name.lower()}%"))
        if machine_fingerprint is not None:
            stmt = stmt.where(Machine.machine_fingerprint == machine_fingerprint)
        return stmt

    def get_by_fingerprint(self, license_id: UUID, machine_fingerprint: str) -> Machine | None:
        stmt = select(Machine).where(
            Machine.license_id == license_id,
            Machine.machine_fingerprint == machine_fingerprint,
        )
        return self.session.execute(stmt).scalar_one_or_none()

    def list_for_license(
        self, license_id: UUID, *, limit: int = 100, offset: int = 0
    ) -> Sequence[Machine]:
        stmt = select(Machine).where(Machine.license_id == license_id).offset(offset).limit(limit)
        return self.session.execute(stmt).scalars().all()

    def count_active_for_license(self, license_id: UUID) -> int:
        """
        Count of `active=True` machines for a license.

        A pure read: it reports the number, it does not decide whether that
        number should block a new activation -- comparing it against
        `max_devices` is business logic for a future service layer.
        """
        stmt = (
            select(func.count())
            .select_from(Machine)
            .where(Machine.license_id == license_id, Machine.active.is_(True))
        )
        return self.session.execute(stmt).scalar_one()

"""Repository for the `Activation` model."""
from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlalchemy.sql import Select

from app.models.activation import Activation
from app.repositories.base import BaseRepository


class ActivationRepository(BaseRepository[Activation]):
    """
    Data access for activations.

    Activations are an append-only audit log: always `create()` a new row
    for each attempt. `update()`/`delete()` are inherited from
    `BaseRepository` for exceptional administrative correction only (see
    `app.schemas.activation.ActivationUpdate`) -- they are not part of the
    normal activation flow and should not be called from routine code paths.
    """

    def __init__(self, session: Session) -> None:
        super().__init__(session, Activation)

    def list_filtered(
        self,
        *,
        license_id: UUID | None = None,
        machine_id: UUID | None = None,
        success: bool | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> Sequence[Activation]:
        """No `sort` parameter -- always newest-first, same reasoning as `LicenseEventRepository`."""
        stmt = (
            self._filtered_stmt(license_id=license_id, machine_id=machine_id, success=success)
            .order_by(Activation.activated_at.desc())
            .offset(offset)
            .limit(limit)
        )
        return self.session.execute(stmt).scalars().all()

    def count_filtered(
        self,
        *,
        license_id: UUID | None = None,
        machine_id: UUID | None = None,
        success: bool | None = None,
    ) -> int:
        stmt = self._filtered_stmt(license_id=license_id, machine_id=machine_id, success=success)
        count_stmt = select(func.count()).select_from(stmt.subquery())
        return self.session.execute(count_stmt).scalar_one()

    def _filtered_stmt(
        self, *, license_id: UUID | None, machine_id: UUID | None, success: bool | None
    ) -> Select:
        stmt = select(Activation)
        if license_id is not None:
            stmt = stmt.where(Activation.license_id == license_id)
        if machine_id is not None:
            stmt = stmt.where(Activation.machine_id == machine_id)
        if success is not None:
            stmt = stmt.where(Activation.success.is_(success))
        return stmt

    def list_for_license(
        self, license_id: UUID, *, limit: int = 100, offset: int = 0
    ) -> Sequence[Activation]:
        stmt = (
            select(Activation)
            .where(Activation.license_id == license_id)
            .order_by(Activation.activated_at.desc())
            .offset(offset)
            .limit(limit)
        )
        return self.session.execute(stmt).scalars().all()

    def list_for_machine(
        self, machine_id: UUID, *, limit: int = 100, offset: int = 0
    ) -> Sequence[Activation]:
        stmt = (
            select(Activation)
            .where(Activation.machine_id == machine_id)
            .order_by(Activation.activated_at.desc())
            .offset(offset)
            .limit(limit)
        )
        return self.session.execute(stmt).scalars().all()

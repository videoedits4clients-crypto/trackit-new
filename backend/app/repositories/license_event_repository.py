"""
Repository for the `LicenseEvent` model.

Not one of the six repositories explicitly enumerated in this phase's
request (Customers, Licenses, Machines, Activations, Versions, Blacklist).
Added anyway: `license_events` is fully specified in the schema and the spec
states "every important action must create an event", but without some
data-access path the table would be unreachable from Python entirely. That
reads as an oversight rather than an intentional exclusion, and a pure-CRUD
repository doesn't introduce any business logic -- so it's included here for
consistency with the other audit-log repository (`ActivationRepository`).

Append-only, enforced rather than conventional: `update()`/`delete()` are
overridden to raise `NotImplementedError` instead of silently inheriting
`BaseRepository`'s generic versions. Previously this was "should never be
used" in a docstring only -- nothing stopped a future caller from actually
calling the inherited method. `create()` and `list_for_license()` are the
only supported ways to interact with this table.
"""
from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session
from sqlalchemy.sql import Select

from app.models.enums import LicenseEventType
from app.models.license_event import LicenseEvent
from app.repositories.base import BaseRepository


class LicenseEventRepository(BaseRepository[LicenseEvent]):
    def __init__(self, session: Session) -> None:
        super().__init__(session, LicenseEvent)

    def list_for_license(
        self, license_id: UUID, *, limit: int = 100, offset: int = 0
    ) -> Sequence[LicenseEvent]:
        stmt = (
            select(LicenseEvent)
            .where(LicenseEvent.license_id == license_id)
            .order_by(LicenseEvent.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        return self.session.execute(stmt).scalars().all()

    def list_filtered(
        self,
        *,
        license_id: UUID | None = None,
        event_type: LicenseEventType | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> Sequence[LicenseEvent]:
        """
        No `sort` parameter -- unlike other list_filtered methods, this one
        is always ordered `created_at desc`. Not requested for this
        read-only, immutable-log resource (see the milestone plan).
        """
        stmt = (
            self._filtered_stmt(
                license_id=license_id, event_type=event_type, date_from=date_from, date_to=date_to
            )
            .order_by(LicenseEvent.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        return self.session.execute(stmt).scalars().all()

    def count_filtered(
        self,
        *,
        license_id: UUID | None = None,
        event_type: LicenseEventType | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> int:
        stmt = self._filtered_stmt(
            license_id=license_id, event_type=event_type, date_from=date_from, date_to=date_to
        )
        count_stmt = select(func.count()).select_from(stmt.subquery())
        return self.session.execute(count_stmt).scalar_one()

    def _filtered_stmt(
        self,
        *,
        license_id: UUID | None,
        event_type: LicenseEventType | None,
        date_from: datetime | None,
        date_to: datetime | None,
    ) -> Select:
        stmt = select(LicenseEvent)
        if license_id is not None:
            stmt = stmt.where(LicenseEvent.license_id == license_id)
        if event_type is not None:
            stmt = stmt.where(LicenseEvent.event_type == event_type)
        if date_from is not None:
            stmt = stmt.where(LicenseEvent.created_at >= date_from)
        if date_to is not None:
            stmt = stmt.where(LicenseEvent.created_at <= date_to)
        return stmt

    def update(self, obj: LicenseEvent, **fields: object) -> LicenseEvent:
        raise NotImplementedError("License events are append-only.")

    def delete(self, obj: LicenseEvent) -> None:
        raise NotImplementedError("License events are append-only.")

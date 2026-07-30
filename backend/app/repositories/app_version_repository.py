"""Repository for the `AppVersion` model (the "Versions" repository)."""
from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.app_version import AppVersion
from app.repositories.base import BaseRepository
from app.repositories.sorting import apply_sort

_SORT_COLUMNS = {
    "version": AppVersion.version,
    "published_at": AppVersion.published_at,
}


class AppVersionRepository(BaseRepository[AppVersion]):
    def __init__(self, session: Session) -> None:
        super().__init__(session, AppVersion)

    def get_by_version(self, version: str) -> AppVersion | None:
        stmt = select(AppVersion).where(AppVersion.version == version)
        return self.session.execute(stmt).scalar_one_or_none()

    def list_filtered(
        self, *, sort: str | None = None, limit: int = 100, offset: int = 0
    ) -> Sequence[AppVersion]:
        """No filter fields this phase (see the milestone plan) -- sort + pagination only."""
        stmt = apply_sort(select(AppVersion), sort, _SORT_COLUMNS, default=AppVersion.published_at.desc())
        stmt = stmt.offset(offset).limit(limit)
        return self.session.execute(stmt).scalars().all()

    def count_filtered(self) -> int:
        return self.session.execute(select(func.count()).select_from(AppVersion)).scalar_one()

    def get_latest(self) -> AppVersion | None:
        """
        The row flagged `is_latest=True`, if any. Does not enforce that
        exactly one row carries that flag -- keeping that invariant true
        when a new version is published is business logic for a future
        service, not a repository concern.
        """
        stmt = select(AppVersion).where(AppVersion.is_latest.is_(True))
        return self.session.execute(stmt).scalars().first()

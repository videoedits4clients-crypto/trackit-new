"""Repository for the `BlacklistedLicense` model."""
from collections.abc import Sequence

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from sqlalchemy.sql import Select

from app.models.blacklisted_license import BlacklistedLicense
from app.repositories.base import BaseRepository
from app.repositories.sorting import apply_sort

_SORT_COLUMNS = {
    "license_key": BlacklistedLicense.license_key,
    "created_at": BlacklistedLicense.created_at,
}


class BlacklistRepository(BaseRepository[BlacklistedLicense]):
    def __init__(self, session: Session) -> None:
        super().__init__(session, BlacklistedLicense)

    def list_filtered(
        self,
        *,
        search: str | None = None,
        sort: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> Sequence[BlacklistedLicense]:
        stmt = self._filtered_stmt(search=search)
        stmt = apply_sort(stmt, sort, _SORT_COLUMNS, default=BlacklistedLicense.created_at.desc())
        stmt = stmt.offset(offset).limit(limit)
        return self.session.execute(stmt).scalars().all()

    def count_filtered(self, *, search: str | None = None) -> int:
        stmt = select(func.count()).select_from(self._filtered_stmt(search=search).subquery())
        return self.session.execute(stmt).scalar_one()

    def _filtered_stmt(self, *, search: str | None) -> Select:
        stmt = select(BlacklistedLicense)
        if search:
            pattern = f"%{search.lower()}%"
            stmt = stmt.where(
                or_(
                    func.lower(BlacklistedLicense.license_key).like(pattern),
                    func.lower(BlacklistedLicense.reason).like(pattern),
                )
            )
        return stmt

    def get_by_license_key(self, license_key: str) -> BlacklistedLicense | None:
        """
        Most recent blacklist entry for this key, if any. `license_key` is
        not unique-constrained on this table (see the model's docstring),
        so ordering by `created_at` descending makes this deterministic
        instead of returning an arbitrary matching row.
        """
        stmt = (
            select(BlacklistedLicense)
            .where(BlacklistedLicense.license_key == license_key)
            .order_by(BlacklistedLicense.created_at.desc())
        )
        return self.session.execute(stmt).scalars().first()

    def is_blacklisted(self, license_key: str) -> bool:
        """Pure existence check -- deciding what to do about it is out of scope here."""
        return self.get_by_license_key(license_key) is not None

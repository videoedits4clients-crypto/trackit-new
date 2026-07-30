"""
AppVersion ORM model.

A catalog of published TrackIt desktop releases, intended to back a future
auto-updater (see the "Auto-updater" item in the project's Pending list).
Unlike the audit-log tables, this one is an ordinary mutable catalog:
`release_notes`/`download_url` can be corrected, and `is_latest` gets
toggled as new versions are published -- deciding *which* row that should be
is application/business logic and out of scope here; this layer only stores
the flag.
"""
import uuid
from datetime import datetime

from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.utils.time import utc_now


class AppVersion(Base):
    """One published (or upcoming) TrackIt desktop release."""

    __tablename__ = "app_versions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    version: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    minimum_supported: Mapped[str | None] = mapped_column(String(50), nullable=True)
    download_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    release_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    is_latest: Mapped[bool] = mapped_column(nullable=False, default=False, index=True)

    def __repr__(self) -> str:
        return f"<AppVersion id={self.id} version={self.version!r} is_latest={self.is_latest}>"

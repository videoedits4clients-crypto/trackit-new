"""
Reusable column mixins for ORM models.

`TimestampMixin` is used only by the two models whose spec literally calls
for both a `created_at` and an `updated_at` (`Customer`, `License`). Tables
that are append-only logs (`Activation`, `LicenseEvent`, `BlacklistedLicense`)
use a single creation timestamp with a domain-meaningful name instead
(`activated_at`, `created_at`) and deliberately have no `updated_at` — they
are never edited in place, so a "last updated" column would misrepresent
them as mutable records.

Each timestamp uses a Python-side default (`utc_now`) layered with a
`server_default=func.now()` safety net:
- The Python default guarantees identical behavior on SQLite and PostgreSQL
  (their server-side "now" functions differ; Python's clock does not) and
  avoids a mandatory `session.refresh()` after every insert just to read
  back a server-computed value.
- `server_default` exists purely as a fallback for any row written outside
  the ORM (a manual SQL script, a future bulk import).
"""
from datetime import datetime

from sqlalchemy import DateTime, func
from sqlalchemy.orm import Mapped, mapped_column

from app.utils.time import utc_now


class TimestampMixin:
    """Adds `created_at` / `updated_at`, both timezone-aware."""

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
        nullable=False,
    )

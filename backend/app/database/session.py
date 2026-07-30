"""
Database engine and session management.

Builds a single, process-wide SQLAlchemy `Engine` from `DATABASE_URL` and
exposes `get_db`, a FastAPI dependency that yields one `Session` per request
and always closes it afterward (even if the request handler raises).

Design notes:
- Synchronous SQLAlchemy (not `asyncpg`/async engine) is used deliberately.
  This project has no models or high-concurrency query paths yet; sync
  SQLAlchemy is simpler to reason about, has zero async/await footguns, and
  Alembic's autogenerate story is more mature against it. Switching to an
  async engine later is a contained change to this file plus `get_db`'s
  callers — nothing about the API or service layer shape has to change.
- `pool_pre_ping=True` makes the pool test connections before handing them
  out, which matters on Railway/managed Postgres where idle connections can
  be silently dropped by the server.
- SQLite gets `check_same_thread=False` because FastAPI's dependency for a
  sync session may run on a worker thread different from the one that
  created it; this is a no-op for Postgres.

Phase 2 addendum: SQLite does NOT enforce foreign key constraints on new
connections unless `PRAGMA foreign_keys=ON` is run on each one -- without
it, the `ondelete="CASCADE"`/`RESTRICT` foreign keys added for the licensing
tables are silently ignored (verified: deleting a parent row left orphaned
children in place, and dropped a customer with active licenses with zero
error, until this listener was added). PostgreSQL always enforces FKs, so
this only affects local/dev SQLite and is a no-op there. Extracted into
`enable_sqlite_foreign_keys()` (rather than an inline listener only this
module can reach) so the test suite's separate in-memory engine
(`tests/conftest.py`) gets the exact same enforcement instead of a
second, drifting copy of this logic.

Phase 3 addendum: `get_db()` now commits on success and rolls back on
exception -- the standard request-scoped unit-of-work pattern. Nothing
before Phase 3 ever mutated data through a request (Phase 1's health check
is read-only; Phase 2's verification committed directly via its own
script), so this was a latent gap: every repository write would flush
mid-request and then be silently discarded when the session closed,
since flush is not commit.
"""
from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()

_connect_args = {"check_same_thread": False} if settings.DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=_connect_args,
    pool_pre_ping=True,
)


def enable_sqlite_foreign_keys(target_engine: Engine) -> None:
    """Register a connect-time `PRAGMA foreign_keys=ON` on the given engine."""

    @event.listens_for(target_engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection, connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


if settings.DATABASE_URL.startswith("sqlite"):
    enable_sqlite_foreign_keys(engine)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    """
    FastAPI dependency yielding a database session scoped to one request.

    Commits on successful completion of the request, rolls back if the
    endpoint (or a dependency) raised, and always closes. Repository methods
    only `flush()` (see `app.repositories.base`) -- this is the one place
    that decides the transaction actually completes.
    """
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()

"""
Generic repository base class.

Repositories are pure data access: build queries, add/flush/delete ORM
objects, return results. They must never contain business decisions (e.g.
"reject this activation because the license is expired") -- that belongs to
a future service layer built on top of these.

`create`/`update`/`delete` call `session.flush()`, not `session.commit()`.
Deciding transaction boundaries is the caller's responsibility (typically a
FastAPI request's `get_db` dependency, or a future service wrapping several
repository calls in one transaction). Flushing is enough to populate
generated fields (id, timestamps) so the returned object is fully formed
either way, without the repository silently committing work the caller
hasn't finished deciding about.
"""
from collections.abc import Sequence
from typing import Generic, TypeVar
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.base import Base

ModelT = TypeVar("ModelT", bound=Base)


class BaseRepository(Generic[ModelT]):
    """Common CRUD operations shared by every repository."""

    def __init__(self, session: Session, model: type[ModelT]) -> None:
        self.session = session
        self.model = model

    def get(self, id: UUID) -> ModelT | None:
        """Fetch one row by primary key, or None if it doesn't exist."""
        return self.session.get(self.model, id)

    def list(self, *, limit: int = 100, offset: int = 0) -> Sequence[ModelT]:
        """Fetch a page of rows."""
        stmt = select(self.model).offset(offset).limit(limit)
        return self.session.execute(stmt).scalars().all()

    def create(self, obj: ModelT) -> ModelT:
        """Persist a new row and flush so generated fields are populated."""
        self.session.add(obj)
        self.session.flush()
        return obj

    def update(self, obj: ModelT, **fields: object) -> ModelT:
        """Apply the given attribute values to an existing row and flush."""
        for key, value in fields.items():
            setattr(obj, key, value)
        self.session.flush()
        return obj

    def delete(self, obj: ModelT) -> None:
        """Hard-delete a row."""
        self.session.delete(obj)
        self.session.flush()

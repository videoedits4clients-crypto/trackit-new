"""
Declarative base for all ORM models.

A single shared `Base` so every model defined under `app/models/` registers
onto the same `MetaData`. It lives in its own module (rather than inside
`session.py`, or inside a models file) for one reason: `alembic/env.py`
needs to import `Base.metadata` as `target_metadata` without also importing
the engine/session machinery — keeping them separate avoids a circular
import between `app.models` (which will import `Base`) and `app.database`
(which would otherwise need to import models to build the engine).
"""
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class every SQLAlchemy ORM model in this project inherits from."""

    pass

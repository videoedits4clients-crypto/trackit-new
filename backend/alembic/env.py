"""
Alembic environment configuration.

Three deviations from the stock `alembic init` template, all deliberate:

1. The SQLAlchemy URL is pulled from the app's own `Settings`
   (`get_settings().DATABASE_URL`) instead of a hardcoded value in
   `alembic.ini`. Migrations then always target whatever `DATABASE_URL` the
   *current* environment provides — local SQLite, Railway Postgres, a CI
   database — with zero risk of `alembic.ini` drifting out of sync with the
   app's actual config.
2. `target_metadata` points at `app.database.base.Base.metadata`, and
   `import app.models` runs first so every ORM model is registered on that
   metadata before autogenerate inspects it.
3. `render_as_batch=True` is applied when (and only when) the connected
   dialect is SQLite. SQLite can't run `ALTER COLUMN` in place (e.g.
   dropping a NOT NULL constraint) -- Alembic's "batch mode" works around
   this by recreating the table. PostgreSQL handles the same ALTER
   natively and doesn't need this, so it's applied conditionally rather
   than unconditionally, to keep the common (non-SQLite) path a plain
   ALTER statement.
"""
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

import app.models  # noqa: F401  registers every model on Base.metadata
from app.core.config import get_settings
from app.database.base import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

config.set_main_option("sqlalchemy.url", get_settings().DATABASE_URL)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Emit SQL to stdout without a live DB connection (`alembic upgrade --sql`)."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=url.startswith("sqlite"),
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations against a live DB connection (the normal path)."""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=connection.dialect.name == "sqlite",
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

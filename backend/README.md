# TrackIt Licensing Backend

FastAPI backend foundation for TrackIt's future licensing service. This is
infrastructure only — **no licensing logic is implemented yet**. It exists so
licensing can be built on top of a working, tested, deployable base instead
of bootstrapping FastAPI + DB + config + deployment at the same time as the
actual feature.

## Stack

- Python 3.12+
- FastAPI
- SQLAlchemy 2.0 (sync)
- Alembic
- Pydantic v2 / pydantic-settings
- pytest + httpx

## Project layout

```
backend/
  app/
    api/            # HTTP layer: versioned routers + shared dependencies
      v1/
        endpoints/  # one module per resource (health.py today)
        router.py   # aggregates endpoint routers
      deps.py        # shared FastAPI dependencies (get_db, ...)
    core/           # cross-cutting concerns, no dependency on API/DB/models
      config.py       # typed Settings (env vars / .env)
      logging_config.py
      exceptions.py   # AppError hierarchy + global exception handlers
      security.py     # auth placeholder middleware (no-op for now)
    database/       # engine/session + declarative Base
    models/         # SQLAlchemy ORM models (empty — licensing not built yet)
    schemas/        # Pydantic request/response models
    services/       # business logic (empty — licensing not built yet)
    utils/          # small stateless helpers
    main.py         # composition root: builds the FastAPI app
  alembic/          # migrations (env.py wired to Settings.DATABASE_URL)
  tests/
  requirements.txt
  requirements-dev.txt
  .env.example
  railway.json
```

Every file has a module docstring explaining *why* it exists and *why* it's
structured the way it is — read those before extending a module.

## Local setup

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements-dev.txt
copy .env.example .env           # then edit if needed
```

Run the dev server:

```bash
uvicorn app.main:app --reload
```

- Docs: http://127.0.0.1:8000/docs
- Health: http://127.0.0.1:8000/api/v1/health

With no `.env` changes, the app uses a local SQLite file
(`trackit_dev.db`) — no external database required to get started.

## Configuration

All settings are read from environment variables (or `.env` locally) via
`app/core/config.py`. See `.env.example` for the full list. Key ones:

| Variable | Default | Purpose |
|---|---|---|
| `ENVIRONMENT` | `development` | free-form label, surfaced in `/` and `/api/v1/health` |
| `DEBUG` | `false` | enables verbose validation-error detail + SQL echo-level logging |
| `DATABASE_URL` | `sqlite:///./trackit_dev.db` | SQLAlchemy connection string |
| `ALLOWED_ORIGINS` | `*` | comma-separated CORS origins, or `*` |
| `LOG_LEVEL` | `INFO` | root logger level |
| `SECRET_KEY` | placeholder | reserved for the future auth/licensing scheme; unused today |

## Database migrations (Alembic)

`alembic/env.py` reads `DATABASE_URL` from the same `Settings` object the app
uses — there is nothing to keep in sync in `alembic.ini`.

```bash
# after adding/changing a model in app/models/
alembic revision --autogenerate -m "describe the change"
alembic upgrade head
```

There are no models yet, so there's nothing to autogenerate — this section
is here for when licensing models land.

## Tests

```bash
pytest
```

`tests/conftest.py` provides a `client` fixture wrapping the real `app.main.app`
so tests exercise the actual middleware and exception-handling stack, not a
mock of it.

## Error responses

Every error — validation failure, 404, unhandled exception — returns the
same JSON shape:

```json
{"error": {"code": "not_found", "message": "..."}}
```

See `app/core/exceptions.py` for the exception hierarchy (`AppError`,
`NotFoundError`, `ConflictError`) services can raise directly.

## Authentication

`app/core/security.py` currently ships a no-op `AuthPlaceholderMiddleware` —
it's wired into `app.main` in the right position but doesn't verify
anything yet. This is intentional: no auth/licensing scheme has been
designed. When one is, only `security.py` needs to change.

## Deploying to Railway

1. Push this repo (or the `backend/` subdirectory as its own repo) to
   GitHub and create a new Railway project from it.
2. Attach a Postgres plugin — Railway injects `DATABASE_URL` automatically.
3. Set the other environment variables from `.env.example` in the Railway
   service's Variables tab (`ENVIRONMENT=production`, `DEBUG=false`,
   `ALLOWED_ORIGINS=<your real origins>`, `LOG_LEVEL=INFO`, `SECRET_KEY=<generate one>`).
4. Railway auto-detects Python via Nixpacks (`.python-version` pins 3.12) and
   installs `requirements.txt`.
5. `railway.json` sets the deploy start command to run migrations and then
   start the server:
   ```
   alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT
   ```
6. Once deployed, confirm `https://<your-service>.up.railway.app/api/v1/health`
   returns `{"status": "ok", "database": "ok", ...}`.

## What's deliberately NOT here

- No licensing models, schemas, endpoints, or key generation/verification —
  out of scope for this change.
- No real authentication — `security.py` is a documented placeholder.
- No async DB engine — sync SQLAlchemy was chosen for simplicity; see the
  docstring in `app/database/session.py` for the tradeoff.

"""
Logging configuration.

Configures the entire application's logging via a single
`logging.config.dictConfig` call, run once at startup (`setup_logging()`,
called from `app.main` before the FastAPI app is constructed). Every other
module then just calls `logging.getLogger(__name__)` and automatically
inherits the same format, level, and handler — no per-module setup, and no
risk of a forgotten `basicConfig()` call producing inconsistent output.

The level is controlled by the `LOG_LEVEL` environment variable so it can be
turned up for debugging in any environment without a code change.

Phase 3 addendum: every log record now carries the current request's
correlation ID (`app.core.request_context.get_request_id()`), via a small
`logging.Filter` rather than by having each call site pass it explicitly.
Outside a request (startup/shutdown logging) it falls back to `"-"` so the
format string never breaks on a missing field.
"""
import logging
import logging.config

from app.core.config import get_settings
from app.core.request_context import get_request_id


class RequestIdLogFilter(logging.Filter):
    """Attaches the current request's correlation ID to every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = get_request_id() or "-"
        return True


def setup_logging() -> None:
    """Configure root and third-party loggers. Call once, at process startup."""
    settings = get_settings()
    level = settings.LOG_LEVEL.upper()

    logging_config = {
        "version": 1,
        "disable_existing_loggers": False,
        "filters": {
            "request_id": {"()": RequestIdLogFilter},
        },
        "formatters": {
            "default": {
                "format": "%(asctime)s | %(levelname)-8s | %(name)s | [%(request_id)s] | %(message)s",
                "datefmt": "%Y-%m-%d %H:%M:%S",
            },
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "formatter": "default",
                "filters": ["request_id"],
                "stream": "ext://sys.stdout",
            },
        },
        "root": {
            "level": level,
            "handlers": ["console"],
        },
        "loggers": {
            # Uvicorn's own loggers propagate to root by default in a way
            # that can double-print; being explicit here keeps output
            # predictable regardless of how uvicorn is invoked.
            "uvicorn": {"level": level, "handlers": ["console"], "propagate": False},
            "uvicorn.error": {"level": level, "handlers": ["console"], "propagate": False},
            "uvicorn.access": {"level": level, "handlers": ["console"], "propagate": False},
            # SQLAlchemy's engine logger is very verbose at INFO; only turn
            # it on when DEBUG is explicitly enabled.
            "sqlalchemy.engine": {
                "level": "INFO" if settings.DEBUG else "WARNING",
                "handlers": ["console"],
                "propagate": False,
            },
        },
    }

    logging.config.dictConfig(logging_config)

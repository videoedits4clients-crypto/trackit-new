"""
Time helpers shared across models/repositories.

`utc_now` exists so every timestamp default in the codebase goes through one
function instead of each model file calling `datetime.now(timezone.utc)`
independently — a single place to change if the time source ever needs to
change (e.g. for test freezing).

`ensure_utc` exists because of a real bug found in Phase 4: every
`DateTime(timezone=True)` column round-trips correctly through PostgreSQL
(returns tz-aware), but SQLite silently drops the tzinfo on read even
though a tz-aware value was written -- confirmed directly (insert a
tz-aware datetime, read it back, `tzinfo` is `None`). Nothing before
`ActivationService`'s expiry check ever did a Python-level comparison
against a value read back from the database (prior code either passed
timestamps straight through to JSON or used them as SQL filter bounds
evaluated by the database itself), so this was latent until now.
"""
from datetime import datetime, timezone


def utc_now() -> datetime:
    """Current time as a timezone-aware UTC `datetime`."""
    return datetime.now(timezone.utc)


def ensure_utc(value: datetime) -> datetime:
    """
    Returns `value` with UTC tzinfo attached if it's naive, unchanged if
    already aware. Every timestamp in this app is written as UTC
    (`utc_now`/`server_default=func.now()`), so a naive value read back
    (SQLite) is safely assumed to already be UTC -- this does not convert
    between zones, only restores the tzinfo SQLite dropped.
    """
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value

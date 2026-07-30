"""
core/shared/database.py — All file I/O in one place.

Every module reads and writes data through these functions.
No module should open APP_DIR files directly.

Files:
    data.json     — projects list + settings + never-ask list
    sessions.json — all tracked sessions
    invoices.json — invoice history log
"""
import json
import datetime
from pathlib import Path
from typing import Any

# Populated by init() at startup
_data_file:    Path | None = None
_sessions_file: Path | None = None
_invoices_file: Path | None = None

# ── mtime cache: data.json (avoids re-reading on every tracker tick) ─────────
_data_cache:       Any  = None
_data_cache_mtime: float = 0.0

# ── mtime cache: sessions.json (avoids re-reading on every History refresh) ──
_sessions_cache:       Any   = None
_sessions_cache_mtime: float = 0.0


def init(app_dir: Path) -> None:
    """Called once at startup by core/app.py."""
    global _data_file, _sessions_file, _invoices_file
    _data_file     = app_dir / "data.json"
    _sessions_file = app_dir / "sessions.json"
    _invoices_file = app_dir / "invoices.json"


# ── data.json ─────────────────────────────────────────────────────────────────

def load_data() -> dict:
    if _data_file and _data_file.exists():
        try:
            d = json.loads(_data_file.read_text(encoding="utf-8"))
            d.setdefault("clients", [])   # migrate data from pre-v41
            return d
        except Exception:
            pass
    return {"projects": [], "clients": [], "settings": {"auto_mode": True, "timeout": 30}}


def load_data_cached() -> dict:
    """Return data.json, re-reading only when the file has changed on disk.
    Used by the tracker background loop (~80 calls/min) to avoid disk I/O."""
    global _data_cache, _data_cache_mtime
    try:
        mtime = _data_file.stat().st_mtime if (_data_file and _data_file.exists()) else 0.0
    except OSError:
        mtime = 0.0
    if _data_cache is None or mtime != _data_cache_mtime:
        _data_cache       = load_data()
        _data_cache_mtime = mtime
    return _data_cache


def invalidate_data_cache() -> None:
    """Force next load_data_cached() call to re-read from disk."""
    global _data_cache_mtime
    _data_cache_mtime = 0.0


def save_data(data: dict) -> None:
    if _data_file:
        _data_file.write_text(json.dumps(data, indent=2), encoding="utf-8")
    invalidate_data_cache()


# ── sessions.json ─────────────────────────────────────────────────────────────

def load_sessions() -> list:
    if _sessions_file and _sessions_file.exists():
        try:
            return json.loads(_sessions_file.read_text(encoding="utf-8"))
        except Exception:
            pass
    return []


def load_sessions_cached() -> list:
    """Return sessions.json, re-reading only when the file has changed on disk.
    Safe to call frequently — disk I/O occurs only on actual file changes."""
    global _sessions_cache, _sessions_cache_mtime
    try:
        mtime = _sessions_file.stat().st_mtime if (
            _sessions_file and _sessions_file.exists()) else 0.0
    except OSError:
        mtime = 0.0
    if _sessions_cache is None or mtime != _sessions_cache_mtime:
        _sessions_cache       = load_sessions()
        _sessions_cache_mtime = mtime
    # Return a shallow copy so callers can reverse/filter without mutating cache
    return list(_sessions_cache)


def invalidate_sessions_cache() -> None:
    """Force next load_sessions_cached() call to re-read from disk."""
    global _sessions_cache_mtime
    _sessions_cache_mtime = 0.0


def save_sessions(sessions: list) -> None:
    if _sessions_file:
        _sessions_file.write_text(json.dumps(sessions, indent=2), encoding="utf-8")
    invalidate_sessions_cache()


def log_session(project_name: str, duration_seconds: float,
                note: str = "", auto: bool = False) -> None:
    """Append a completed session. Skips sessions under 2 seconds."""
    if duration_seconds < 2:
        return
    sessions = load_sessions()
    entry = {
        "project":   project_name,
        "date":      datetime.date.today().isoformat(),
        "duration":  round(duration_seconds),
        "timestamp": datetime.datetime.now().isoformat(),
        "note":      note,
        "auto":      auto,
    }
    sessions.append(entry)
    save_sessions(sessions)       # already calls invalidate_sessions_cache()
    # Notify other modules that a session was saved
    from core.shared.events import bus
    bus.emit("session.saved", session=entry)


def get_project_total(name: str) -> int:
    return sum(s["duration"] for s in load_sessions() if s["project"] == name)


def get_today_total(name: str) -> int:
    today = datetime.date.today().isoformat()
    return sum(s["duration"] for s in load_sessions()
               if s["project"] == name and s["date"] == today)


def make_session_id() -> str:
    return datetime.datetime.now().strftime("%Y%m%d%H%M%S%f")


# ── client helpers ───────────────────────────────────────────────────────────

def make_client_id() -> str:
    """Return a short unique ID for a new client."""
    import uuid
    return uuid.uuid4().hex[:10]


def get_client_by_id(client_id: str, clients: list) -> "dict | None":
    """Look up a client dict by id.  Returns None if not found or id is empty."""
    if not client_id:
        return None
    return next((c for c in clients if c.get("id") == client_id), None)


def get_client_name(client_id: str, clients: list) -> str:
    """Return client name or empty string."""
    c = get_client_by_id(client_id, clients)
    return c["name"] if c else ""


def peek_invoice_number() -> str:
    """Return what the NEXT invoice number WILL BE, without incrementing.
    Safe to call when opening a dialog — does not consume a number."""
    d = load_data()
    counter = d.get("invoice_counter", 0) + 1
    return f"INV-{counter:03d}"


def consume_invoice_number() -> str:
    """Increment the invoice counter and return the new number.
    Call this ONLY when the user actually saves an invoice — not on open."""
    d = load_data()
    counter = d.get("invoice_counter", 0) + 1
    d["invoice_counter"] = counter
    save_data(d)
    return f"INV-{counter:03d}"


# ── invoices.json ─────────────────────────────────────────────────────────────

def load_invoice_log() -> list:
    if _invoices_file and _invoices_file.exists():
        try:
            return json.loads(_invoices_file.read_text(encoding="utf-8"))
        except Exception:
            pass
    return []


def save_invoice_log(entries: list) -> None:
    if _invoices_file:
        _invoices_file.write_text(json.dumps(entries, indent=2), encoding="utf-8")

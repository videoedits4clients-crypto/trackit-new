"""
core/shared/logging.py — Debug logging shared service.

All modules import `log` from here instead of writing their own file logic.
"""
import datetime
from pathlib import Path
import os

_log_file: Path | None = None


def init(app_dir: Path) -> None:
    """Called once at startup by core/app.py."""
    global _log_file
    _log_file = app_dir / "debug.log"


def log(*args) -> None:
    """Write a timestamped line to debug.log. Silent on failure."""
    if _log_file is None:
        return
    try:
        line = datetime.datetime.now().strftime("%H:%M:%S.%f")[:-3]
        line += "  " + "  ".join(str(a) for a in args) + "\n"
        with open(_log_file, "a", encoding="utf-8") as f:
            f.write(line)
    except Exception:
        pass

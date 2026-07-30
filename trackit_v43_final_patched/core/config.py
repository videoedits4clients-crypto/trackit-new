"""
core/config.py — Build configuration loader.

Reads the active build config from builds/<build_name>.json.
The config determines which modules are loaded at runtime.

Build config format (builds/pro.json):
    {
        "name":    "pro",
        "label":   "TrackIt Pro",
        "version": "37",
        "modules": ["tracker", "history", "reports", "exports", "invoices"]
    }
"""
import json
import os
import sys
from pathlib import Path

if getattr(sys, "frozen", False):
    # Running as a PyInstaller bundle — files land in sys._MEIPASS
    BUILDS_DIR = Path(sys._MEIPASS) / "builds"
else:
    BUILDS_DIR = Path(__file__).parent.parent / "builds"

_active_config: dict = {}


def load(build_name: str = "pro") -> dict:
    """
    Load builds/<build_name>.json and cache it.
    Falls back to {'modules': ['tracker', 'history']} if file not found.
    """
    global _active_config
    config_file = BUILDS_DIR / f"{build_name}.json"
    if config_file.exists():
        try:
            _active_config = json.loads(config_file.read_text(encoding="utf-8"))
        except Exception:
            _active_config = _fallback()
    else:
        _active_config = _fallback()
    return _active_config


def get() -> dict:
    """Return the cached active config (call load() first)."""
    return _active_config or _fallback()


def enabled_modules() -> list[str]:
    """Return the list of module IDs to load for this build."""
    return get().get("modules", [])


def build_label() -> str:
    return get().get("label", "TrackIt")


def build_version() -> str:
    return get().get("version", "?")


def backend_base_url() -> str:
    """
    Base URL for the licensing backend API. Override via the
    TRACKIT_BACKEND_URL environment variable -- e.g. for local development
    against `uvicorn app.main:app` on localhost.

    The default below is a deliberate placeholder (a local loopback
    address, not a plausible-looking production domain): it fails loudly
    and obviously if left unconfigured in a real deployment, rather than
    silently pointing somewhere that looks real but isn't. Set
    TRACKIT_BACKEND_URL (or replace this default once the backend has a
    confirmed production URL) before shipping a build that depends on it.
    """
    return os.environ.get("TRACKIT_BACKEND_URL", "http://127.0.0.1:8000")


def backend_request_timeout() -> float:
    """HTTP request timeout, in seconds, for calls to the licensing backend."""
    return float(os.environ.get("TRACKIT_BACKEND_TIMEOUT", "10"))


def backend_max_retries() -> int:
    """Max retry attempts for transient failures when calling the licensing backend."""
    return int(os.environ.get("TRACKIT_BACKEND_MAX_RETRIES", "3"))


def detect_build_name() -> str:
    """
    Auto-detect which build config to use.
    Order of precedence:
        1. TRACKIT_BUILD environment variable
        2. Command-line --build=<name> argument
        3. Default: 'pro'
    """
    env = os.environ.get("TRACKIT_BUILD", "")
    if env:
        return env
    for arg in sys.argv[1:]:
        if arg.startswith("--build="):
            return arg.split("=", 1)[1]
    return "pro"


def _fallback() -> dict:
    return {
        "name":    "pro",
        "label":   "TrackIt Pro",
        "version": "37",
        "modules": ["tracker", "history", "reports", "exports", "invoices"],
    }

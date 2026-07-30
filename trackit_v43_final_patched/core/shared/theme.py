"""
core/shared/theme.py — Theme management shared service.

All UI modules import colour constants from here.
Call get() to retrieve the current palette dict.
Call set_theme(name) to switch theme and notify modules via event bus.
"""
from typing import Any

THEMES: dict[str, dict[str, str]] = {
    "dark": {
        "BG":     "#0D0D0F",
        "BG2":    "#161619",
        "BG3":    "#1E1E23",
        "BORDER": "#2A2A32",
        "ACCENT": "#C8F135",
        "TEXT":   "#F0F0F0",
        "MUTED":  "#6B6B7A",
        "RED":    "#FF4D6D",
        "AMBER":  "#E8A020",
    },
    "light": {
        "BG":     "#F5F5F7",
        "BG2":    "#FFFFFF",
        "BG3":    "#E8E8EC",
        "BORDER": "#CCCCDD",
        "ACCENT": "#4A8C00",
        "TEXT":   "#111111",
        "MUTED":  "#777788",
        "RED":    "#D4003A",
        "AMBER":  "#B86A00",
    },
}

_current: str = "dark"


def get() -> dict[str, str]:
    """Return the active theme palette dict."""
    return THEMES[_current]


def name() -> str:
    """Return the active theme name ('dark' or 'light')."""
    return _current


def set_theme(theme_name: str) -> None:
    """Switch to named theme and emit app.theme_changed event."""
    global _current
    if theme_name not in THEMES:
        return
    _current = theme_name
    from core.shared.events import bus
    bus.emit("app.theme_changed", theme_name=theme_name)


# Convenience shorthand — modules can do:
#   from core.shared.theme import T
#   bg = T["BG"]
# Note: T is a live reference that updates when theme changes,
# but only if you call T = theme.get() after each theme_changed event.
# For reactive UI, subscribe to app.theme_changed and rebuild widgets.
def T() -> dict[str, str]:
    """Alias for get(). Use as T()['ACCENT']."""
    return THEMES[_current]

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


# ── Typography tokens ─────────────────────────────────────────────────────────
#
# Semantic roles, not raw font tuples — a screen asks for what the text IS
# ("heading", "caption"), not what it looks like, so a future type-scale
# change happens here once instead of at every call site.
#
# "mono"/"mono_data"/"mono_lg"/"mono_data_lg" are the only roles using a
# monospace face (Consolas — ships on Windows since Vista) — reserved for
# genuinely tabular/code-like content (durations, invoice numbers, the
# license key field, technical identifiers), not general UI text. Every
# other role uses Segoe UI, which ships on every supported Windows version
# with no bundling required.
#
# "micro"/"badge" (M4) fill a gap the original 10-role scale left: the
# app's smallest hint/caption text and status-pill/filter-tab labels are
# genuinely 7pt in the wild, one size below "caption" — rounding them up
# to "caption" risked clipping inside fixed-width badge backgrounds.
#
# "mono_lg"/"mono_data_lg" (M4) cover prominent numeric readouts that must
# stay monospace (so digits don't jiggle as their count changes) but are
# too large for "mono_data": "mono_lg" for hero-scale values (a live
# timer, a daily total), "mono_data_lg" for card-prominent-but-not-hero
# values (an invoice grand total, a report summary stat).
FONTS: dict[str, tuple] = {
    "display":      ("Segoe UI", 22, "bold"),    # app wordmark, hero numbers
    "heading":      ("Segoe UI", 14, "bold"),    # section headings
    "subheading":   ("Segoe UI", 11, "bold"),    # card titles
    "body":         ("Segoe UI", 10, "normal"),  # default UI text
    "body_bold":    ("Segoe UI", 10, "bold"),
    "caption":      ("Segoe UI", 8,  "normal"),  # helper/fine-print text
    "micro":        ("Segoe UI", 7,  "normal"),  # smallest hints/annotations
    "badge":        ("Segoe UI", 7,  "bold"),    # status/filter/payment pills
    "button":       ("Segoe UI", 10, "bold"),
    "button_sm":    ("Segoe UI", 9,  "bold"),
    "mono":         ("Consolas", 9,  "normal"),  # inline code-ish text (license key)
    "mono_data":    ("Consolas", 10, "normal"),  # tabular: durations, invoice #s, money
    "mono_lg":      ("Consolas", 20, "bold"),    # hero numeric readouts (live timer, daily total)
    "mono_data_lg": ("Consolas", 14, "bold"),    # prominent numeric values (invoice totals, report stats)
}


def FONT(role: str) -> tuple:
    """Return the (family, size, weight) tuple for a semantic role, e.g.
    theme.FONT('heading'). An unknown role falls back to 'body' rather than
    raising — a typo'd role name should never crash a screen over text styling."""
    return FONTS.get(role, FONTS["body"])


# ── Spacing tokens ────────────────────────────────────────────────────────────
#
# A named 4px-based scale, so new layout code picks from a small fixed set
# instead of another arbitrary literal. Existing screens keep their current
# literals until they're intentionally migrated (see the design-system
# milestone plan) — this does not change any existing layout on its own.
SPACING: dict[str, int] = {
    "xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 24, "xxl": 32, "xxxl": 48,
}


def SPACE(key: str) -> int:
    """Return the pixel value for a spacing token, e.g. theme.SPACE('lg').
    An unknown key falls back to 'md', same defensive style as FONT()."""
    return SPACING.get(key, SPACING["md"])


# ── Radius & elevation tokens ─────────────────────────────────────────────────
#
# Consumed by core.shared.surface.rounded_frame() — not meant to be read
# directly by screens, which should ask for a radius/elevation by name and
# let that module resolve it.
RADIUS: dict[str, int] = {"none": 0, "sm": 6, "md": 10, "lg": 14}

ELEVATION: dict[str, dict] = {
    "flat":     {"blur": 0,  "offset": (0, 0), "opacity": 0.0},
    "raised":   {"blur": 6,  "offset": (0, 2), "opacity": 0.18},
    "floating": {"blur": 12, "offset": (0, 4), "opacity": 0.24},
}

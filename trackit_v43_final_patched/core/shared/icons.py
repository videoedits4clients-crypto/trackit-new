"""
core/shared/icons.py — icon(): a small, coherent icon system built on
Windows' own icon fonts, replacing the ad hoc Unicode/emoji characters
previously typed directly into label text throughout this app (e.g.
"⚡", "⚠", "✓", "×", "📄") with one consistent glyph language.

Zero new dependencies or bundled assets. Every glyph is addressed by
codepoint from a font Windows already ships — the exact same way this
codebase already uses "Courier"/"Segoe UI" by name, just with a font
whose characters happen to be icon shapes instead of letters:

  - "Segoe Fluent Icons" — ships on Windows 11.
  - "Segoe MDL2 Assets" — ships on every Windows 10 version, and Windows
    11 keeps it for backward compatibility. Fluent Icons reuses the same
    Private-Use-Area codepoints as MDL2 Assets for the shared subset,
    so one codepoint table below serves both fonts.

Which one is actually installed is detected once, lazily, the first
time an icon is drawn (see _resolve_font_family()) — not assumed from
the Windows version, which the codepoint table doesn't need to know.

Usage:

    from core.shared.icons import icon
    warn = icon(parent, "warning", size=16, color=t["AMBER"], bg=t["BG2"])
    warn.pack(side="left")

Returns a plain tk.Label — pack/grid/place it like any other widget.
`bg`/`color` are required, the same way every other Label constructor
in this codebase already takes an explicit bg/fg rather than guessing.

This module is a pure UI primitive: no import of licensing, business
logic, or any application module.
"""
import tkinter as tk
import tkinter.font as tkfont

# Segoe MDL2 Assets codepoints (see module docstring for why this one
# table covers both fonts). Populated with exactly the icons this
# milestone's components and the UX audit's findings actually need —
# add more only when a real screen needs a new one.
_GLYPHS = {
    "settings":      "",
    "warning":       "",
    "check":         "",
    "close":         "",
    "chevron_down":  "",
    "chevron_up":    "",
    "chevron_right": "",
    "lock":          "",
    "sync":          "",
    "add":           "",
    "remove":        "",
    "info":          "",
}

_FONT_PREFERENCE = ("Segoe Fluent Icons", "Segoe MDL2 Assets")

_resolved_font_family: str | None = None
_font_resolution_done = False


def icon(parent, name: str, *, size: int = 16, color: str, bg: str) -> tk.Label:
    """
    Render one named icon glyph as a tk.Label. `name` must be a key in
    the glyph table above — an unknown name falls back to a plain "?"
    rather than raising, matching this codebase's existing defensive
    style for bad lookups (theme.FONT()/SPACE() do the same).
    """
    family = icon_font(parent)
    text = glyph(name) or "?"
    return tk.Label(parent, text=text, font=(family or "Segoe UI", size), fg=color, bg=bg)


def glyph(name: str) -> str | None:
    """Return the raw glyph character for a named icon, or None if the
    name isn't in the table — exposed so callers that need the bare
    character (e.g. mk_btn's icon-only buttons) don't have to reach into
    this module's private glyph table directly."""
    return _GLYPHS.get(name)


def icon_font(widget) -> str | None:
    """
    Return the resolved icon font family name — whichever of
    _FONT_PREFERENCE is actually installed, checked once per process via
    `tkinter.font.families()` and cached (installed fonts don't change
    mid-run). Returns None if neither font is present (never expected on
    a real Windows 10/11 install; only a theoretical stripped-down
    environment), so callers can fall back to a plain-text substitute.
    """
    global _resolved_font_family, _font_resolution_done
    if not _font_resolution_done:
        available = set(tkfont.families(widget))
        _resolved_font_family = _pick_font(available, _FONT_PREFERENCE)
        _font_resolution_done = True
    return _resolved_font_family


def _pick_font(available: set, preference: tuple) -> str | None:
    """Pure selection logic, separated from the Tk font-list lookup above
    so it can be unit tested without a live Tk interpreter."""
    for candidate in preference:
        if candidate in available:
            return candidate
    return None

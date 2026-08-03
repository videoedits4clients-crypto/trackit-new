"""
core/shared/badge.py — badge(): a small, colored status/label pill.

Consolidates what were previously three independent hand-built patterns
in this codebase into one component: the header's AUTO indicator and
the Tracker tab's project status/payment labels (each a bespoke
tk.Label with its own font/color/click-binding, using a bare emoji
character for state — "●", "⏸", "✓", "💰"/"⚠"). None of those three call
sites are migrated to use this in this milestone — badge() is built and
verified in isolation first (see this milestone's PR for why).

Usage:

    from core.shared.badge import badge
    b = badge(parent, "PAID", tone="accent", icon="check", bg=t["BG2"])
    b.pack(side="left")

    # Clickable, matching the Tracker tab's existing status-cycling /
    # payment-toggling interaction style:
    b = badge(parent, "ONGOING", tone="accent", on_click=cycle_status)

Returns a plain tk.Label. `bg` defaults to whatever `parent` is already
sitting on (via core.shared.surface.backdrop_of), matching how the
existing AUTO/status/payment labels already just blend into their row
without a card of their own.

This module is a pure UI primitive: no import of licensing, business
logic, or any application module.
"""
import tkinter as tk

from core.shared.icons import glyph, icon_font
from core.shared.surface import backdrop_of
from core.shared.theme import FONT, SPACE, T

_TONE_KEYS = {
    "neutral": "MUTED",
    "accent":  "ACCENT",
    "warning": "AMBER",
    "danger":  "RED",
}


def badge(parent, text: str, *, tone: str = "neutral", icon: str | None = None,
          bg: str | None = None, on_click=None) -> tk.Label:
    """
    Build a themed status/label badge.

    tone: "neutral" (default, muted text) | "accent" | "warning" |
    "danger" — picks the text color from the current theme.

    icon, if given, is a name from core.shared.icons, prefixed to `text`
    with the resolved icon font — silently omitted (falling back to
    `text` alone) if no icon font is installed, same defensive style as
    every other icon-consuming component here.

    on_click, if given, makes the badge clickable: cursor="hand2" plus a
    <Button-1> binding calling on_click() with no arguments.
    """
    t = T()
    color = t.get(_TONE_KEYS.get(tone, "MUTED"), t["MUTED"])
    label_bg = bg if bg is not None else backdrop_of(parent)

    display_text = text
    g = glyph(icon) if icon else None
    if g and icon_font(parent):
        display_text = f"{g}  {text}"

    lbl = tk.Label(parent, text=display_text, bg=label_bg, fg=color,
                   font=FONT("caption"), padx=SPACE("xs"), pady=2)
    if on_click is not None:
        lbl.config(cursor="hand2")
        lbl.bind("<Button-1>", lambda e: on_click())
    return lbl

"""
core/shared/card.py — card(): the standard "section container" surface.

A thin, opinionated wrapper over core.shared.surface.rounded_frame()
with this app's card look baked in (BG2 fill, "raised" elevation by
default), so a screen asks for "a card" without re-deciding radius/
elevation/background every time — the same reason mk_btn() exists
instead of every screen hand-rolling its own button styling.

Usage — same `.body` pattern as rounded_frame() (see that module's
docstring for the full explanation):

    from core.shared.card import card
    c = card(parent)
    c.pack(fill="x", padx=SPACE("xl"), pady=(0, SPACE("sm")))
    tk.Label(c.body, text="Hello", bg=T()["BG2"]).pack(...)

This module is a pure UI primitive: no import of licensing, business
logic, or any application module.
"""
import tkinter as tk

from core.shared.surface import rounded_frame
from core.shared.theme import T


def card(parent, *, elevation: str = "raised", radius: str = "md") -> tk.Canvas:
    """
    Build a standard card surface — BG2 fill, "raised" elevation by
    default. Pass elevation="flat" for a non-elevated variant (e.g. a
    card nested inside another card, where a second shadow would look
    wrong) or radius="lg" for a more prominent container such as a
    dialog.
    """
    return rounded_frame(parent, bg=T()["BG2"], radius=radius, elevation=elevation)

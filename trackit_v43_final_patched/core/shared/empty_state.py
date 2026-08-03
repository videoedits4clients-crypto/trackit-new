"""
core/shared/empty_state.py — empty_state(): the standard "nothing here
yet" pattern — an icon, a message, and an optional single action to
resolve it.

The UX audit found four different quality levels of empty-state text
across this app: Invoices' ("No invoices saved yet.\nGenerate one from
the History tab.") names exactly what to do next; Tracker's similarly
names its own "+ New Project" button; History's ("No sessions yet.")
sits beside an Add button with no connecting affordance; Reports'
("No sessions in this period.") offers no suggestion at all. This
component gives every future empty screen one consistent shape, so it
can't regress to the bare, disconnected versions. None of those four
existing call sites are migrated to use this in this milestone — see
this milestone's PR for why.

Usage:

    from core.shared.empty_state import empty_state
    es = empty_state(parent, icon="info", message="No sessions yet.",
                      action_label="+ Add Session", on_action=self._add_session)
    es.pack(pady=SPACE("xxl"))

Returns a plain tk.Frame, background matched to whatever `parent` is
already sitting on (core.shared.surface.backdrop_of) — same convention
every other plain tk.Frame in this codebase already follows by taking
an explicit bg, just resolved automatically here since an empty state
has no card of its own to draw a background from.

This module is a pure UI primitive: no import of licensing, business
logic, or any application module.
"""
import tkinter as tk

from core.shared.helpers import mk_btn
from core.shared.icons import icon as icon_widget
from core.shared.surface import backdrop_of
from core.shared.theme import FONT, SPACE, T


def empty_state(parent, *, icon: str, message: str,
                 action_label: str | None = None, on_action=None) -> tk.Frame:
    """
    Build a standard empty-state block: a large icon, a message below
    it, and — if both `action_label` and `on_action` are given — an
    action button below that.
    """
    t = T()
    bg = backdrop_of(parent)

    frame = tk.Frame(parent, bg=bg)
    icon_widget(frame, icon, size=32, color=t["MUTED"], bg=bg).pack(pady=(0, SPACE("sm")))
    tk.Label(frame, text=message, bg=bg, fg=t["MUTED"], font=FONT("body"),
             justify="center").pack()
    if action_label and on_action is not None:
        mk_btn(frame, action_label, on_action, small=True).pack(pady=(SPACE("md"), 0))
    return frame

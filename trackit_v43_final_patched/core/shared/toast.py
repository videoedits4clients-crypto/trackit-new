"""
core/shared/toast.py — toast(): an in-app, self-dismissing notification,
queued so multiple toasts are never lost or replaced.

Distinct from core.shared.helpers.send_toast() — a *native* Windows
balloon notification, kept as-is for its two existing call sites (the
daily work-summary, the optional-update notice) since those must stay
visible even if the app is minimized or unfocused, which an in-app
widget can't do. This module is for transient feedback about something
the user is actively looking at happen right now (e.g. "Session
saved") — a capability this app's UI has never had before, not a
replacement for send_toast()'s existing two uses.

Together with core.shared.message_dialog's alert()/confirm()/prompt(),
this is part of the permanent public dialog/notification API — no
screen builds its own transient-notification widget.

At most one toast is visible at a time. Calling toast() while one is
already showing enqueues the new one (FIFO) rather than replacing or
dropping it — every toast fired eventually gets shown, in the order it
was requested, one after another.

Thread-safe: toast() is safe to call from any thread — the actual
widget and all queue bookkeeping happen on the Tk main thread only, via
root.after(0, ...), matching core.shared.message_dialog's convention
exactly (both take `root` explicitly; no separate init() step).

Built entirely from established design-system pieces:
core.shared.card (the surface), core.shared.icons (tone glyph),
core.shared.helpers.mk_btn (the optional inline action button), and
core.shared.motion.animate (the slide-in). No styling is duplicated
here that any of those already own.

Usage:

    from core.shared.toast import toast
    toast(root, "Session saved.")
    toast(root, "Invoice generated.", tone="accent", action_label="Open",
          on_action=lambda: os.startfile(path))
"""
import tkinter as tk

from core.shared.card import card
from core.shared.icons import icon as icon_widget
from core.shared.motion import animate
from core.shared.theme import FONT, SPACE, T

_queue: list[dict] = []
_current: tk.Widget | None = None
_dismiss_job: str | None = None

_TONE_ICON = {"neutral": "info", "accent": "check", "warning": "warning", "danger": "warning"}
_TONE_COLOR_KEY = {"neutral": "TEXT", "accent": "ACCENT", "warning": "AMBER", "danger": "RED"}


def toast(root, message: str, *, tone: str = "neutral", duration_ms: int = 4000,
          action_label: str | None = None, on_action=None) -> None:
    """
    Enqueue a toast notification. Shown immediately if nothing else is
    currently visible; otherwise queued, shown once every already-queued
    toast has had its turn.

    tone: "neutral" (default) | "accent" (success-ish) | "warning" | "danger".

    action_label/on_action, if both given, add one inline action button
    (e.g. "Open", "Undo") — clicking it dismisses the toast immediately
    (cancelling its remaining auto-dismiss time), then calls on_action(),
    then advances to the next queued toast (if any).
    """
    request = {
        "message": message, "tone": tone, "duration_ms": duration_ms,
        "action_label": action_label, "on_action": on_action,
    }
    root.after(0, lambda: _enqueue(root, request))


def _enqueue(root, request: dict) -> None:
    if not root.winfo_exists():
        return
    _queue.append(request)
    if _current is None:
        _show_next(root)


def _show_next(root) -> None:
    global _current, _dismiss_job
    if not root.winfo_exists():
        _queue.clear()
        _current = None
        return
    if not _queue:
        _current = None
        return

    request = _queue.pop(0)
    _current = _build_toast(root, request)

    def _advance():
        global _dismiss_job
        _dismiss_job = None
        _dismiss_current()
        _show_next(root)

    _dismiss_job = root.after(request["duration_ms"], _advance)


def _dismiss_current() -> None:
    global _current
    widget = _current
    _current = None
    if widget is None:
        return
    try:
        if widget.winfo_exists():
            widget.destroy()
    except Exception:
        pass


def _build_toast(root, request: dict) -> tk.Widget:
    t = T()
    icon_name = _TONE_ICON.get(request["tone"], "info")
    color = t.get(_TONE_COLOR_KEY.get(request["tone"], "TEXT"), t["TEXT"])

    surface = card(root, elevation="floating")
    final_y = -SPACE("xl")
    start_y = final_y + 40  # start lower, slide up into place
    surface.place(relx=1.0, rely=1.0, anchor="se", x=-SPACE("xl"), y=start_y)

    row = tk.Frame(surface.body, bg=t["BG2"])
    row.pack(padx=SPACE("md"), pady=SPACE("sm"))
    icon_widget(row, icon_name, size=16, color=color, bg=t["BG2"]).pack(side="left", padx=(0, SPACE("xs")))
    tk.Label(row, text=request["message"], bg=t["BG2"], fg=t["TEXT"], font=FONT("body")).pack(side="left")

    if request["action_label"] and request["on_action"]:
        def _act():
            global _dismiss_job
            if _dismiss_job is not None:
                try:
                    root.after_cancel(_dismiss_job)
                except Exception:
                    pass
                _dismiss_job = None
            _dismiss_current()
            request["on_action"]()
            _show_next(root)

        from core.shared.helpers import mk_btn
        mk_btn(row, request["action_label"], _act, variant="ghost", small=True).pack(
            side="left", padx=(SPACE("sm"), 0))

    def _slide(fraction: float) -> None:
        if not surface.winfo_exists():
            return
        y = start_y + (final_y - start_y) * fraction
        surface.place_configure(y=int(y))

    animate(surface, duration_ms=180, on_frame=_slide, easing="ease_out")
    return surface

"""
core/shared/spinner.py — spinner(): a small indeterminate rotating-arc
spinner.

Replaces the ad hoc "Releasing..." text-dot-cycler pattern
(modules/settings/ui.py's _animate_busy()) as the one busy-indicator
this app uses going forward — that module's own comment already noted
it existed only because "a first-ever ttk widget would need its own
theming plumbing for one indicator." core.shared.motion.animate() now
gives this app real animation without needing ttk at all. That existing
call site isn't migrated in this milestone — see this milestone's PR
for why.

Usage:

    from core.shared.spinner import spinner
    s = spinner(parent, size=20, color=t["ACCENT"], bg=t["BG2"])
    s.pack()
    # ... later, once the operation finishes:
    s.destroy()

The spinner animates for as long as it exists; destroying the widget is
how a caller stops it — core.shared.motion.animate()'s winfo_exists()
check means the animation loop ends itself on its next frame after
that, no separate "stop" call needed.

This module is a pure UI primitive: no import of licensing, business
logic, or any application module.
"""
import tkinter as tk

from core.shared.motion import animate
from core.shared.surface import backdrop_of
from core.shared.theme import T

_SPIN_DURATION_MS = 900


def spinner(parent, *, size: int = 20, color: str | None = None, bg: str | None = None) -> tk.Canvas:
    """
    Build a small rotating-arc spinner. Starts animating immediately and
    keeps going, looping forever, until the returned widget is
    destroyed.
    """
    t = T()
    fg = color if color is not None else t["ACCENT"]
    canvas_bg = bg if bg is not None else backdrop_of(parent)
    canvas = tk.Canvas(parent, width=size, height=size, bg=canvas_bg, highlightthickness=0)

    def _frame(elapsed_fraction: float) -> None:
        canvas.delete("arc")
        canvas.create_arc(
            2, 2, size - 2, size - 2,
            start=360 * elapsed_fraction, extent=270,
            style="arc", outline=fg, width=max(2, size // 10), tags="arc",
        )

    def _loop() -> None:
        animate(canvas, duration_ms=_SPIN_DURATION_MS, on_frame=_frame,
                on_done=_loop, easing="linear")

    _loop()
    return canvas

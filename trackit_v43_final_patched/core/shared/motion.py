"""
core/shared/motion.py — animate(): a tiny tween helper for the small,
tasteful motion this app uses (hover color transitions, fades, slides).

Not an animation framework — one function, driven by the same
root.after()-recursion pattern already used elsewhere in this codebase
(core.license_client.background.BackgroundServices's job loop,
modules.settings.ui's busy-dot indicator). No new threading or async
model is introduced.

Safe by construction:
- Cancellation: starting a new animate() call on a widget silently
  cancels whichever animation was already running on it (a generation
  counter, bumped per call and checked every frame) — required the
  moment two calls can race, e.g. a mouse leaving a button before its
  hover-in transition finished; without this the two would fight over
  the widget's color every frame.
- Dead widgets: every frame checks widget.winfo_exists() first and
  bails quietly if the widget is gone, instead of raising — the same
  defensive style already used everywhere in this codebase for Tk calls
  that might outlive their widget.

This module is a pure UI primitive: no import of licensing, business
logic, or any application module.
"""
import time
import tkinter as tk

_GEN_ATTR = "_trackit_anim_gen"
_FRAME_DELAY_MS = 16  # ~60fps


def linear(t: float) -> float:
    return t


def ease_out(t: float) -> float:
    """Cubic ease-out — starts fast, settles gently. The one non-linear
    curve this app uses; add another only once a real screen needs it."""
    return 1 - (1 - t) ** 3


_EASINGS = {"linear": linear, "ease_out": ease_out}


def animate(widget: tk.Widget, *, duration_ms: int = 150, on_frame, on_done=None, easing: str = "ease_out") -> None:
    """
    Call on_frame(eased_t) once per frame, for eased_t running from 0.0 to
    1.0 over duration_ms, then call on_done() (if given) exactly once.

    Starting a new animate() call on the same widget cancels whichever
    one was already running on it.
    """
    ease_fn = _EASINGS.get(easing, ease_out)
    gen = getattr(widget, _GEN_ATTR, 0) + 1
    setattr(widget, _GEN_ATTR, gen)
    start = time.time()

    def _tick():
        if not _alive(widget) or getattr(widget, _GEN_ATTR, None) != gen:
            return  # cancelled by a newer animate() call, or the widget is gone
        elapsed_ms = (time.time() - start) * 1000
        t = 1.0 if duration_ms <= 0 else min(1.0, elapsed_ms / duration_ms)
        try:
            on_frame(ease_fn(t))
        except Exception:
            return  # a broken frame callback must not crash the app
        if t >= 1.0:
            if on_done is not None:
                try:
                    on_done()
                except Exception:
                    pass
            return
        widget.after(_FRAME_DELAY_MS, _tick)

    _tick()


def animate_color(widget: tk.Widget, config_attr: str, from_hex: str, to_hex: str, **kwargs) -> None:
    """Convenience wrapper: animate() a single color option (e.g. "bg", "fg")
    on `widget` from `from_hex` to `to_hex` via core.shared.color.blend()."""
    from core.shared.color import blend

    def _frame(t):
        widget.config(**{config_attr: blend(from_hex, to_hex, t)})

    animate(widget, on_frame=_frame, **kwargs)


def _alive(widget: tk.Widget) -> bool:
    try:
        return bool(widget.winfo_exists())
    except Exception:
        return False

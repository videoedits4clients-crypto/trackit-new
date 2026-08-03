"""
core/shared/surface.py — rounded_frame(): a rounded-corner, optionally
elevated (shadowed) container, for every "card"-shaped surface in the app.

Tkinter has no native rounded-rectangle or drop-shadow widget, so this
draws one on a Canvas. It reuses the exact "Canvas + create_window(child)"
pattern already used by core.shared.helpers.scrollable_frame() elsewhere in
this codebase — not a new technique, just a new shape drawn with it.

Usage — the one thing that differs from a plain tk.Frame:

    card = rounded_frame(parent, bg=t["BG2"])
    card.pack(fill="x", padx=24, pady=(0, 8))         # place THIS, same as any Frame
    tk.Label(card.body, text="Hello", bg=t["BG2"]).pack(...)   # children go in `.body`

`card` is a real tk.Canvas — place it (pack/grid) exactly like a Frame.
`card.body` is a plain tk.Frame — add children to it, not to `card`.
Width follows whatever `card` is packed/gridded to (fill="x" behaves
normally). Height follows `.body`'s natural content size automatically,
the same way a plain Frame's height would, and is recalculated any time
a child is added to `.body`.

No real alpha channel exists in a Tkinter Canvas, so "elevation" (shadow)
is simulated: one or two rounded rects are drawn behind the main one,
via core.shared.color.hover_shade(), at increasing opacity. That
function already picks a lighter or darker tint from the backdrop's own
luminance rather than a fixed black — blending "darker" against this
app's dark theme (whose background is already near-black) would be
invisible, so a dark backdrop gets a light halo instead, while a light
backdrop gets a traditional dark shadow. Confirmed visually via a
throwaway smoke-test script during this primitive's own manual
verification, not guessed. core.shared.helpers' mk_btn() reuses the
same function for its hover state, for the same "darker or lighter,
whichever reads as more" reason — one shared rule, not two.

This module is a pure UI primitive: no import of licensing, business
logic, or any application module. It only depends on core.shared.color
and core.shared.theme's RADIUS/ELEVATION tokens.
"""
import tkinter as tk

from core.shared.color import hover_shade
from core.shared.theme import ELEVATION, RADIUS


def rounded_frame(parent, *, bg: str, radius="md", elevation="flat") -> tk.Canvas:
    """
    Build a rounded, optionally shadowed container. See the module
    docstring for the `.body` usage pattern.

    `radius`/`elevation` accept a token name (looked up in theme.RADIUS /
    theme.ELEVATION) or a raw override (an int for radius, a dict shaped
    like one of theme.ELEVATION's entries for elevation) for the rare
    one-off case a token doesn't fit.
    """
    r = _radius_value(radius)
    elev = _elevation_value(elevation)
    backdrop = backdrop_of(parent)

    canvas = tk.Canvas(parent, bg=backdrop, highlightthickness=0)
    body = tk.Frame(canvas, bg=bg)
    canvas.body = body
    window_id = canvas.create_window(0, 0, window=body, anchor="nw")

    def _redraw(_event=None):
        canvas.delete("shape")
        width = canvas.winfo_width()
        height = body.winfo_reqheight() + 2 * r
        if width <= 1 or height <= 1:
            return
        if canvas.winfo_height() != height:
            canvas.configure(height=height)

        blur = elev.get("blur", 0) if isinstance(elev, dict) else 0
        if blur:
            ox, oy = elev["offset"]
            opacity = elev["opacity"]
            # Two layers: a tighter, more saturated one close to the card
            # and a wider, fainter one further out — draw far-to-near so
            # the near layer's edge shows through where the far one
            # doesn't reach, giving a soft-edged look without real blur
            # support.
            for i, fraction in ((2, 0.5), (1, 1.0)):
                shade = hover_shade(backdrop, opacity * fraction)
                _rounded_rect(
                    canvas, ox * i, oy * i, ox * i + width, oy * i + height,
                    r, fill=shade, outline=shade, tags="shape",
                )

        _rounded_rect(canvas, 0, 0, width, height, r, fill=bg, outline=bg, tags="shape")
        canvas.coords(window_id, r, r)
        canvas.itemconfig(window_id, width=max(1, width - 2 * r))

    canvas.bind("<Configure>", _redraw)
    body.bind("<Configure>", _redraw)
    return canvas


def _radius_value(radius) -> int:
    if isinstance(radius, str):
        return RADIUS.get(radius, RADIUS["md"])
    return radius


def _elevation_value(elevation) -> dict:
    if isinstance(elevation, str):
        return ELEVATION.get(elevation, ELEVATION["flat"])
    return elevation


def backdrop_of(widget) -> str:
    """
    Best-effort read of the color a widget will sit on top of (its
    parent's own configured background) — used here so the canvas's own
    background (the part outside the rounded corners) and the shadow
    blend both match seamlessly, and reused by other core.shared
    components (badge, empty_state, spinner, mk_btn's "ghost" button
    variant) that need the same "blend into whatever I'm placed on"
    behavior. Falls back to a safe default if the parent's configured
    background isn't a plain "#RRGGBB" value (e.g. an unset Tk theme
    name) — this must never raise.
    """
    try:
        value = str(widget.cget("bg"))
        if value.startswith("#") and len(value) == 7:
            return value
    except Exception:
        pass
    return "#000000"


def _rounded_rect(canvas: tk.Canvas, x1, y1, x2, y2, r, **kwargs):
    """Draw a rounded rectangle as a single smoothed polygon — the standard
    Tkinter recipe for this shape (there is no built-in rounded-rect item)."""
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    points = [
        x1 + r, y1,
        x2 - r, y1,
        x2, y1,
        x2, y1 + r,
        x2, y2 - r,
        x2, y2,
        x2 - r, y2,
        x1 + r, y2,
        x1, y2,
        x1, y2 - r,
        x1, y1 + r,
        x1, y1,
        x1 + r, y1,
    ]
    return canvas.create_polygon(points, smooth=True, **kwargs)

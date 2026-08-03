"""
core/shared/color.py — pure color-math helpers, no Tkinter dependency.

Used by core.shared.surface (simulated shadows), core.shared.motion
(color-transition animations), and core.shared.helpers' mk_btn() (hover
states) to blend between hex colors. Kept independent of all three, so
none of them has to import another just to share this.
"""


def blend(hex_a: str, hex_b: str, t: float) -> str:
    """
    Linearly interpolate between two "#RRGGBB" colors at t in [0.0, 1.0].
    t=0.0 returns hex_a, t=1.0 returns hex_b; t outside that range is
    clamped rather than extrapolated.

    Tkinter's Canvas has no real alpha channel, so this is how this
    codebase simulates a shadow or a hover-color transition: blend toward
    a known, solid color instead of drawing real transparency.
    """
    t = max(0.0, min(1.0, t))
    a = _parse(hex_a)
    b = _parse(hex_b)
    mixed = tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))
    return "#{:02X}{:02X}{:02X}".format(*mixed)


def hover_shade(base_hex: str, amount: float = 0.15) -> str:
    """
    A slightly darker or lighter variant of base_hex, for a hover/pressed
    state — darker if base_hex is a light color, lighter if it's dark, so
    this always reads as "a bit more of this color" regardless of which
    theme it's used in. This is the same darker-on-light/lighter-on-dark
    rule core.shared.surface uses for shadows, generalized into one
    function so every place in this design system that needs "a bit
    more/less of this color" computes it the same way instead of each
    reinventing its own version.
    """
    tint = "#000000" if luminance(base_hex) >= 128 else "#FFFFFF"
    return blend(base_hex, tint, amount)


def luminance(hex_color: str) -> float:
    """
    Perceived brightness of a "#RRGGBB" color, on a 0 (black) to 255
    (white) scale (standard ITU-R BT.601 luma weights). Used to decide
    whether a surface sits on a dark or light background — e.g.
    core.shared.surface picks its shadow tint from this, since blending
    "darker" toward a background that's already near-black is invisible.
    """
    r, g, b = _parse(hex_color)
    return 0.299 * r + 0.587 * g + 0.114 * b


def _parse(hex_color: str) -> tuple[int, int, int]:
    """Parse a "#RRGGBB" string into an (r, g, b) tuple of ints in [0, 255]."""
    h = hex_color.lstrip("#")
    if len(h) != 6:
        raise ValueError(f"Expected a '#RRGGBB' color, got {hex_color!r}")
    try:
        return tuple(int(h[i:i + 2], 16) for i in range(0, 6, 2))
    except ValueError as exc:
        raise ValueError(f"Expected a '#RRGGBB' color, got {hex_color!r}") from exc

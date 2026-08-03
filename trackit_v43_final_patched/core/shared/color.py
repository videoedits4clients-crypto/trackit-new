"""
core/shared/color.py — pure color-math helper, no Tkinter dependency.

One function, used by core.shared.surface (simulated shadows) and
core.shared.motion (color-transition animations) to blend between two hex
colors. Kept in its own module, independent of both, so neither has to
import the other just to share this.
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

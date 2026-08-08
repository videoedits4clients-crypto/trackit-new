"""
main.py — TrackIt entry point.

Run with:
    python main.py
    python main.py --build=free
    python main.py --build=pro

Or set env var:
    TRACKIT_BUILD=studio python main.py
"""
from core.app import main


def _set_dpi_awareness() -> None:
    """
    M8: must run before core.app.main() constructs the Tk root -- Windows
    renders a non-DPI-aware process at 96 DPI into an offscreen bitmap and
    stretches that bitmap to the display's real scale, which is what
    causes a blurry window on any scaled display (125%/150%/200%, i.e.
    most modern laptops and every 4K monitor).

    System-DPI-aware (not per-monitor) is the approved scope for M8 --
    correct on launch, no WM_DPICHANGED handling, no live re-scaling if
    the window is later dragged to a differently-scaled monitor. See the
    M8 architecture review for why that trade-off is the right one for a
    single-window utility app.

    Best-effort and silent on failure, matching this codebase's existing
    style for optional OS-level calls (core/shared/helpers.py's
    is_startup_enabled()/set_startup()) -- a DPI-awareness failure must
    never prevent the app from starting.
    """
    try:
        import ctypes
        try:
            # SYSTEM_DPI_AWARE -- Windows 8.1+
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            # Vista/7 fallback -- no scale parameter, but still corrects
            # the same 96-DPI-bitmap-stretch behavior at that API level.
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


if __name__ == "__main__":
    _set_dpi_awareness()
    main()

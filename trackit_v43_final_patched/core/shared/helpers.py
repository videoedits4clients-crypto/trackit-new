"""
core/shared/helpers.py — Utility functions shared across all modules.

Import individual helpers:
    from core.shared.helpers import fmt_duration, fmt_earnings, mk_btn
"""
import os
import sys
import subprocess
import tkinter as tk


def resource_path(filename: str) -> str:
    """Resolve a bundled resource path (PyInstaller-aware)."""
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, filename)
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', filename)


def fmt_duration(seconds: int | float) -> str:
    seconds = int(seconds)
    h = seconds // 3600
    m = (seconds % 3600) // 60
    s = seconds % 60
    if h:
        return f"{h}h {m:02d}m {s:02d}s"
    return f"{m:02d}m {s:02d}s"


def fmt_earnings(seconds: int | float, rate_per_hour: float) -> str:
    if not rate_per_hour or rate_per_hour <= 0:
        return ""
    amount = (seconds / 3600) * rate_per_hour
    return f"₹ {amount:,.0f}" if amount >= 1000 else f"₹ {amount:.0f}"


def send_toast(title: str, message: str) -> None:
    """Send a Windows balloon notification via PowerShell."""
    try:
        script = (
            "Add-Type -AssemblyName System.Windows.Forms;"
            "[System.Windows.Forms.Application]::EnableVisualStyles();"
            "$n = New-Object System.Windows.Forms.NotifyIcon;"
            "$n.Icon = [System.Drawing.SystemIcons]::Information;"
            "$n.Visible = $true;"
            f"$n.ShowBalloonTip(6000, '{title}', '{message}', "
            "[System.Windows.Forms.ToolTipIcon]::None);"
            "Start-Sleep -Milliseconds 6500; $n.Dispose()"
        )
        subprocess.Popen(
            ["powershell", "-WindowStyle", "Hidden", "-Command", script],
            creationflags=0x08000000)
    except Exception:
        pass


# ── Windows startup registry ─────────────────────────────────────────────────

STARTUP_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
APP_NAME    = "TrackIt"

def is_startup_enabled() -> bool:
    try:
        import winreg
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, STARTUP_KEY, 0, winreg.KEY_READ)
        winreg.QueryValueEx(k, APP_NAME)
        winreg.CloseKey(k)
        return True
    except Exception:
        return False


def set_startup(enable: bool) -> bool:
    try:
        import winreg
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, STARTUP_KEY, 0, winreg.KEY_SET_VALUE)
        if enable and getattr(sys, "frozen", False):
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, f'"{sys.executable}"')
        else:
            try:
                winreg.DeleteValue(k, APP_NAME)
            except FileNotFoundError:
                pass
        winreg.CloseKey(k)
        return True
    except Exception:
        return False


# ── Licensing clock-tamper witness ───────────────────────────────────────────
# A second, independent copy of "the latest wall-clock time this install has
# ever seen" -- LicenseManager's own encrypted cache file already stores one;
# this registry value is deliberately a separate location using this same
# established winreg pattern, so defeating the clock-tamper check requires
# resetting both (architecture doc §4/§5), not just deleting one file.

_WITNESS_KEY = r"Software\TrackIt"
_WITNESS_VALUE = "LastObserved"


def read_clock_witness() -> str | None:
    """Returns the last-written ISO-8601 timestamp, or None if absent/unreadable."""
    try:
        import winreg
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER, _WITNESS_KEY, 0, winreg.KEY_READ)
        value, _ = winreg.QueryValueEx(k, _WITNESS_VALUE)
        winreg.CloseKey(k)
        return value
    except Exception:
        return None


def write_clock_witness(iso_timestamp: str) -> None:
    """Best-effort write; silent on failure -- same philosophy as set_startup."""
    try:
        import winreg
        k = winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, _WITNESS_KEY, 0, winreg.KEY_SET_VALUE)
        winreg.SetValueEx(k, _WITNESS_VALUE, 0, winreg.REG_SZ, iso_timestamp)
        winreg.CloseKey(k)
    except Exception:
        pass


# ── Tkinter UI helpers ────────────────────────────────────────────────────────

def mk_btn(parent: tk.Widget, text: str, cmd, *,
           accent: bool = False, danger: bool = False,
           small: bool = False,
           variant: str | None = None, icon: str | None = None) -> tk.Button:
    """
    Create a styled TrackIt button.

    Two call shapes:

    1. The original one — `accent=`/`danger=`/`small=` only, no
       `variant`/`icon`. Renders byte-for-byte identically to before
       this function was extended (M2): same Courier font, same literal
       padding, same hardcoded hover colors. This is deliberate — every
       one of this function's ~64 existing call sites uses this shape,
       and migrating the *rendered font* to the design system's type
       scale is a separate, dedicated milestone (typography rollout),
       not a side effect of adding new capabilities here.

    2. The new one — pass `variant` and/or `icon` to opt into the
       design-system's token-driven spacing, animated hover
       (core.shared.motion.animate_color), and icon support:

         mk_btn(parent, "Save", save, variant="primary")
         mk_btn(parent, "", remove_row, icon="close", variant="danger")

       variant: "primary" (accent-filled, the one primary action on a
       screen) | "secondary" (default, neutral fill) | "danger"
       (destructive actions) | "ghost" (blends into whatever it's placed
       on — for the lowest-emphasis action in a group, e.g. a Cancel
       button beside a primary Save).

       icon, if given, renders an icon-only button (see
       core.shared.icons) — `text` is ignored when `icon` is set. A
       combined icon+label button isn't supported yet: Tkinter can't mix
       two fonts in one Button's text, so that would mean rendering the
       icon glyph to a bitmap first — add that if/when a real screen
       needs it, not speculatively now.

       `accent=True`/`danger=True` also work as shorthand aliases for
       `variant="primary"`/`variant="danger"` in this new shape.

       This shape also renders a visible, on-theme focus ring (Tk's own
       default focus indicator is often invisible or off-theme against a
       dark background) — required for keyboard (Tab) navigation to be
       usable at all, and relied on by core.shared.message_dialog's
       Alert/Confirm/Prompt dialogs.
    """
    from core.shared.theme import T

    t = T()

    if variant is None and icon is None:
        fg    = t["BG"] if accent else t["TEXT"]
        bg    = t["ACCENT"] if accent else (t["RED"] if danger else t["BG3"])
        hover = "#a8cc25" if accent else ("#cc3355" if danger else t["BORDER"])
        sz    = 9 if small else 10
        return tk.Button(
            parent, text=text, command=cmd,
            bg=bg, fg=fg, relief="flat", bd=0,
            font=("Courier", sz, "bold"),
            padx=10 if small else 14, pady=5 if small else 8,
            cursor="hand2", activebackground=hover, activeforeground=fg)

    return _mk_btn_v2(parent, text, cmd, variant=variant, icon=icon, small=small,
                       accent=accent, danger=danger)


def _mk_btn_v2(parent, text, cmd, *, variant, icon, small, accent, danger) -> tk.Button:
    from core.shared.color import hover_shade
    from core.shared.icons import glyph, icon_font
    from core.shared.motion import animate_color
    from core.shared.surface import backdrop_of
    from core.shared.theme import FONT, SPACE, T

    t = T()
    variant = variant or ("primary" if accent else "danger" if danger else "secondary")

    variant_colors = {
        "primary":   (t["ACCENT"], t["BG"]),
        "secondary": (t["BG3"], t["TEXT"]),
        "danger":    (t["RED"], t["TEXT"]),
    }
    if variant == "ghost":
        bg, fg = backdrop_of(parent), t["MUTED"]
    else:
        bg, fg = variant_colors.get(variant, variant_colors["secondary"])
    hover_bg = hover_shade(bg)

    if icon:
        family = icon_font(parent)
        label_text = glyph(icon) or "?"
        font = (family or "Segoe UI", 14)
        padx = SPACE("xs")
    else:
        label_text = text
        font = FONT("button_sm" if small else "button")
        padx = SPACE("sm") if small else SPACE("md")

    btn = tk.Button(
        parent, text=label_text, command=cmd,
        bg=bg, fg=fg, relief="flat", bd=0, font=font,
        padx=padx, pady=SPACE("xs") if small else SPACE("sm"),
        cursor="hand2", activebackground=hover_bg, activeforeground=fg,
        # Explicit, on-theme focus ring -- Tk's un-styled default
        # highlightcolor is often invisible or off-theme against a dark
        # background; keyboard-only navigation (Tab) needs a real,
        # visible indicator of which control currently has focus.
        highlightthickness=2, highlightbackground=bg, highlightcolor=t["ACCENT"])

    btn.bind("<Enter>", lambda e: animate_color(btn, "bg", bg, hover_bg, duration_ms=120))
    btn.bind("<Leave>", lambda e: animate_color(btn, "bg", hover_bg, bg, duration_ms=120))
    return btn


def make_scroller(canvas: tk.Canvas):
    """
    Return (activate, deactivate, bind_region, register_root) helpers
    for a scrollable Canvas region. Attach enter/leave bindings to the
    scrollable frame so only the hovered region captures the wheel.
    NOTE: prefer bind_mousewheel(canvas) for new code — it is simpler.
    """
    _root_ref = [None]

    def _scroll(e):
        delta = _scroll_units(e)
        try:
            canvas.yview_scroll(delta, "units")
        except Exception:
            pass

    def activate(e=None):
        r = _root_ref[0]
        if r:
            r.bind("<MouseWheel>", _scroll)
            r.bind("<Button-4>",   _scroll)
            r.bind("<Button-5>",   _scroll)

    def deactivate(e=None):
        r = _root_ref[0]
        if r:
            r.unbind("<MouseWheel>")
            r.unbind("<Button-4>")
            r.unbind("<Button-5>")

    def register_root(root):
        _root_ref[0] = root

    def bind_region(*widgets):
        def _do(w):
            w.bind("<Enter>", activate)
            w.bind("<Leave>", deactivate)
            for c in w.winfo_children():
                _do(c)
        for w in widgets:
            _do(w)

    return activate, deactivate, bind_region, register_root


# ── Scroll system — hierarchy walk-up ────────────────────────────────────────
#
# Core insight: in Tkinter, canvas.create_window(window=inner_frame) makes
# inner_frame a DIRECT child of the canvas.  Every widget inside
# inner_frame (row frames, labels, buttons) therefore has the canvas
# somewhere in its .master chain.
#
# On a MouseWheel event, e.widget is the widget under the cursor.
# Walking e.widget.master repeatedly will eventually reach the canvas.
# Once found, call yview_scroll on it.  No Enter/Leave.  No polling.
# No propagation.  Works at any depth of child nesting.
#
# Fallback: if no canvas is found in the hierarchy (cursor is over the
# Scrollbar, which is a sibling of the canvas, not a child), fall back to
# a simple position check against all registered canvases.

_SCROLL_REGISTRY: list = []


def _canvas_alive(c) -> bool:
    try:
        return bool(c.winfo_exists())
    except Exception:
        return False


def _try_scroll(canvas: tk.Canvas, units: int) -> None:
    """Scroll *canvas* by *units* — but only if content overflows the viewport.

    canvas.yview() returns (top_fraction, bottom_fraction).
    If top == 0.0 and bottom == 1.0, all content is visible; skip the scroll.
    """
    try:
        top, bottom = canvas.yview()
        if top <= 0.0 and bottom >= 1.0:
            return   # content fits — nothing to scroll
        canvas.yview_scroll(units, "units")
    except Exception:
        pass


def _global_wheel(e) -> None:
    """Route a MouseWheel event to the correct scrollable canvas."""
    units = _scroll_units(e)

    # ── Step 1: walk up widget hierarchy (handles content area) ──────────
    w = getattr(e, "widget", None)
    while w is not None:
        if isinstance(w, tk.Canvas) and w in _SCROLL_REGISTRY:
            if w.winfo_ismapped():
                _try_scroll(w, units)
            return
        try:
            w = w.master
        except Exception:
            break

    # ── Step 2: position fallback (handles scrollbar area) ────────────────
    try:
        px = e.widget.winfo_pointerx()
        py = e.widget.winfo_pointery()
    except Exception:
        return
    for canvas in _SCROLL_REGISTRY:
        try:
            if not canvas.winfo_ismapped():
                continue
            cx, cy = canvas.winfo_rootx(), canvas.winfo_rooty()
            cw, ch = canvas.winfo_width(), canvas.winfo_height()
            if cw > 0 and ch > 0 and cx <= px <= cx + cw and cy <= py <= cy + ch:
                _try_scroll(canvas, units)
                return
        except Exception:
            continue


def _scroll_units(e) -> int:
    """Normalise a MouseWheel/Button-4/5 event to signed scroll units.

    Returns 3 units per standard wheel click (delta = 120).
    Negative = scroll up (content moves down in the viewport).
    """
    if e.delta:
        direction = 1 if e.delta > 0 else -1
        clicks    = max(1, abs(e.delta) // 120)
        return -direction * clicks * 3
    return -3 if e.num == 5 else 3   # Linux Button-4/5


def bind_mousewheel(canvas: tk.Canvas, inner_frame: tk.Frame = None):
    """Register *canvas* for MouseWheel scrolling.

    Uses a widget-hierarchy walk-up so scrolling works over the canvas itself
    AND every descendant widget, without Enter/Leave or polling.

    Returns a no-op ``propagate(frame)`` for backward compatibility.
    """
    _SCROLL_REGISTRY[:] = [c for c in _SCROLL_REGISTRY if _canvas_alive(c)]
    if canvas not in _SCROLL_REGISTRY:
        _SCROLL_REGISTRY.append(canvas)

    try:
        canvas.bind_all("<MouseWheel>", _global_wheel)
        canvas.bind_all("<Button-4>",   _global_wheel)
        canvas.bind_all("<Button-5>",   _global_wheel)
    except Exception:
        pass

    def propagate(frame: tk.Widget = None) -> None:
        """No-op — hierarchy walk-up handles child widgets automatically."""
        pass

    return propagate


def scrollable_frame(parent: tk.Widget, bg: str):
    """
    Create a Canvas + inner Frame pattern with a vertical scrollbar.
    Returns (canvas, inner_frame, propagate).
    Mousewheel scrolling works everywhere inside the canvas.
    """
    lc = tk.Frame(parent, bg=bg)
    lc.pack(fill="both", expand=True)
    canvas = tk.Canvas(lc, bg=bg, highlightthickness=0)
    sb = tk.Scrollbar(lc, orient="vertical", command=canvas.yview)
    canvas.configure(yscrollcommand=sb.set)
    sb.pack(side="right", fill="y")
    canvas.pack(side="left", fill="both", expand=True)
    inner = tk.Frame(canvas, bg=bg)
    cw = canvas.create_window((0, 0), window=inner, anchor="nw")
    inner.bind("<Configure>",
               lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.bind("<Configure>",
                lambda e: canvas.itemconfig(cw, width=e.width))
    propagate = bind_mousewheel(canvas, inner)
    return canvas, inner, propagate

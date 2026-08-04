"""
core/shared/message_dialog.py — alert(), confirm(), prompt(): the
permanent themed replacement for tkinter.messagebox
(showinfo/showwarning/showerror/askyesno) and tkinter.simpledialog
(askstring).

These three, plus core.shared.toast.toast(), are the ONLY way any
screen in this app should show a dialog or notification going forward —
no screen builds a Toplevel/messagebox directly. Built entirely from
already-established design-system pieces: core.shared.dialog.open_modal
(the Toplevel shell), core.shared.icons.icon (tone glyph),
core.shared.helpers.mk_btn (buttons, including its visible focus ring),
and core.shared.theme's FONT()/SPACE() tokens — no styling is
duplicated here that any of those already own.

Non-blocking, unlike messagebox: every function returns immediately and
takes callbacks instead of a return value. The dominant migration shape:

    # before:
    if not messagebox.askyesno("Delete", f"Delete {name}?"):
        return
    do_the_delete()

    # after:
    from core.shared.message_dialog import confirm
    confirm(root, title="Delete", message=f"Delete {name}?",
            confirm_label="Delete", on_confirm=do_the_delete)

Thread-safe: every function is safe to call from any thread (a
background service included) — the actual dialog is always built on the
Tk main thread via root.after(0, ...), never immediately in the calling
thread.

Lifetime-safe: every callback (on_close/on_confirm/on_cancel/on_submit)
fires at most once per dialog, even if the user somehow triggers two
dismissal paths in the same tick (e.g. Enter and a button click). If
`root` is destroyed before a deferred root.after(0, ...) callback runs
(the app closing while a call is in flight), the dialog is silently
never built rather than raising.

Keyboard: Enter triggers the dialog's primary action, Escape cancels/
dismisses, Tab moves between controls in creation order, and every
button shows a visible on-theme focus ring (via mk_btn's new-path
styling) — verified manually, since this codebase has no automated
Tkinter UI test harness (see this milestone's PR for the verification
performed).
"""
import tkinter as tk

from core.shared.dialog import open_modal
from core.shared.helpers import mk_btn
from core.shared.icons import icon as icon_widget
from core.shared.theme import FONT, SPACE, T

_TONE_ICON = {"info": "info", "warning": "warning", "danger": "warning"}
_TONE_COLOR_KEY = {"info": "ACCENT", "warning": "AMBER", "danger": "RED"}


def _once(fn):
    """
    Wrap fn so it only actually runs the first time the wrapper is
    called — every later call is silently ignored. Pure, no Tk
    dependency, hence unit tested directly (see tests/test_message_dialog.py).
    Guards every dialog callback against double-firing.
    """
    state = {"called": False}

    def wrapper(*args, **kwargs):
        if state["called"]:
            return
        state["called"] = True
        if fn is not None:
            fn(*args, **kwargs)

    return wrapper


def _tone(t, tone_name: str):
    icon_name = _TONE_ICON.get(tone_name, "info")
    color = t.get(_TONE_COLOR_KEY.get(tone_name, "ACCENT"), t["ACCENT"])
    return icon_name, color


def _dismiss(win, handler) -> None:
    try:
        if win.winfo_exists():
            win.grab_release()
            win.destroy()
    except Exception:
        pass
    if handler:
        handler()


def _header(win, t, title: str, icon_color: str, icon_name: str) -> None:
    row = tk.Frame(win, bg=t["BG"])
    row.pack(fill="x", padx=SPACE("lg"), pady=(SPACE("lg"), SPACE("sm")))
    icon_widget(row, icon_name, size=22, color=icon_color, bg=t["BG"]).pack(side="left", padx=(0, SPACE("sm")))
    tk.Label(row, text=title, bg=t["BG"], fg=icon_color, font=FONT("heading")).pack(side="left")


def _body(win, t, message: str, width: int, *, pady=(0, 0)) -> None:
    tk.Label(win, text=message, bg=t["BG"], fg=t["TEXT"], font=FONT("body"),
             wraplength=width - 2 * SPACE("lg"), justify="left").pack(
        anchor="w", padx=SPACE("lg"), fill="x", pady=pady)


# ---------------------------------------------------------------------
# alert()
# ---------------------------------------------------------------------

def alert(root, *, title: str, message: str, tone: str = "info", on_close=None,
          secondary_label: str | None = None, on_secondary=None,
          width: int = 420, height: int = 240) -> None:
    """
    Show a themed, non-blocking informational dialog — replaces
    messagebox.showinfo/showwarning/showerror.

    tone: "info" (default) | "warning" | "danger" — picks the icon and
    heading color.

    on_close, if given, is called once the dialog is dismissed, however
    that happens (the primary button, Enter, Escape, or the window's own
    close button). Optional — most alerts have nothing further to do.

    secondary_label/on_secondary, if BOTH given, add one additional
    button beside the primary dismissal — for the rare informational
    dialog that also offers exactly one specific next step (e.g. a
    Device Limit notice's "Manage Devices" action). Clicking it closes
    the dialog and calls on_secondary() instead of on_close() — never
    both. Escape/the primary button/the window close button always call
    on_close(), never on_secondary().

    Usage:

        alert(root, title="Export", message="No sessions to export.")

        alert(root, title="Device Limit Reached", message=msg, tone="warning",
              secondary_label="Manage Devices", on_secondary=open_manage_devices)
    """
    root.after(0, lambda: _build_alert(
        root, title=title, message=message, tone=tone, on_close=on_close,
        secondary_label=secondary_label, on_secondary=on_secondary,
        width=width, height=height))


def _build_alert(root, *, title, message, tone, on_close, secondary_label, on_secondary, width, height):
    if not root.winfo_exists():
        return
    t = T()
    icon_name, icon_color = _tone(t, tone)

    win = open_modal(root, title=title, width=width, height=height)
    win.configure(bg=t["BG"])

    _header(win, t, title, icon_color, icon_name)
    _body(win, t, message, width)

    handle_close = _once(on_close)
    handle_secondary = _once(on_secondary) if (secondary_label and on_secondary) else None

    btn_row = tk.Frame(win, bg=t["BG"])
    btn_row.pack(side="bottom", fill="x", padx=SPACE("lg"), pady=SPACE("lg"))
    primary_btn = mk_btn(btn_row, "OK", lambda: _dismiss(win, handle_close), variant="primary")
    primary_btn.pack(side="right")
    if handle_secondary is not None:
        mk_btn(btn_row, secondary_label, lambda: _dismiss(win, handle_secondary), variant="ghost").pack(
            side="right", padx=(0, SPACE("sm")))

    win.bind("<Return>", lambda e: _dismiss(win, handle_close))
    win.bind("<Escape>", lambda e: _dismiss(win, handle_close))
    win.protocol("WM_DELETE_WINDOW", lambda: _dismiss(win, handle_close))
    primary_btn.focus_set()


# ---------------------------------------------------------------------
# confirm()
# ---------------------------------------------------------------------

def confirm(root, *, title: str, message: str, confirm_label: str, cancel_label: str = "Cancel",
            tone: str = "warning", on_confirm, on_cancel=None,
            width: int = 420, height: int = 240) -> None:
    """
    Show a themed, non-blocking yes/no confirmation — replaces
    messagebox.askyesno. Never blocks and never returns a value;
    callback-based instead (see the module docstring for the standard
    migration shape).

    confirm_label is required, not defaulted to a generic "Confirm" — a
    button should say exactly what it does ("Delete", "Clear List",
    "Release"), not make the reader re-read the message to find out.

    tone: "warning" (default — most confirmations here are destructive)
    | "danger" | "info". tone="danger" also renders the confirm button
    in the danger variant instead of primary.

    Enter triggers confirm_label (matching messagebox.askyesno's own
    default-button behavior, preserved deliberately rather than changed
    as a side effect of this migration); Escape/the window's close
    button trigger cancel_label.
    """
    root.after(0, lambda: _build_confirm(
        root, title=title, message=message, confirm_label=confirm_label,
        cancel_label=cancel_label, tone=tone, on_confirm=on_confirm, on_cancel=on_cancel,
        width=width, height=height))


def _build_confirm(root, *, title, message, confirm_label, cancel_label, tone,
                    on_confirm, on_cancel, width, height):
    if not root.winfo_exists():
        return
    t = T()
    icon_name, icon_color = _tone(t, tone)

    win = open_modal(root, title=title, width=width, height=height)
    win.configure(bg=t["BG"])

    _header(win, t, title, icon_color, icon_name)
    _body(win, t, message, width)

    handle_confirm = _once(on_confirm)
    handle_cancel = _once(on_cancel)

    btn_row = tk.Frame(win, bg=t["BG"])
    btn_row.pack(side="bottom", fill="x", padx=SPACE("lg"), pady=SPACE("lg"))
    confirm_variant = "danger" if tone == "danger" else "primary"
    confirm_btn = mk_btn(btn_row, confirm_label, lambda: _dismiss(win, handle_confirm), variant=confirm_variant)
    confirm_btn.pack(side="right")
    mk_btn(btn_row, cancel_label, lambda: _dismiss(win, handle_cancel), variant="ghost").pack(
        side="right", padx=(0, SPACE("sm")))

    win.bind("<Return>", lambda e: _dismiss(win, handle_confirm))
    win.bind("<Escape>", lambda e: _dismiss(win, handle_cancel))
    win.protocol("WM_DELETE_WINDOW", lambda: _dismiss(win, handle_cancel))
    confirm_btn.focus_set()


# ---------------------------------------------------------------------
# prompt()
# ---------------------------------------------------------------------

def prompt(root, *, title: str, message: str = "", placeholder: str = "",
           confirm_label: str = "OK", cancel_label: str = "Cancel", tone: str = "info",
           on_submit, on_cancel=None, width: int = 420, height: int = 260) -> None:
    """
    Show a themed, non-blocking single-line text-input dialog — the
    themed equivalent of tkinter.simpledialog.askstring.

    Not used by any real call site yet — nothing in this app currently
    asks for freeform text input. Included now (per this milestone's
    API-stability requirement) so the dialog API is complete and stable
    from the start, rather than needing a later addition that could
    reshape the others' conventions.

    on_submit(value: str) is called with the entered text if the user
    confirms; on_cancel() (optional) if they cancel instead. Empty input
    is passed through as "" — validating it is the caller's job, not
    this dialog's.
    """
    root.after(0, lambda: _build_prompt(
        root, title=title, message=message, placeholder=placeholder,
        confirm_label=confirm_label, cancel_label=cancel_label, tone=tone,
        on_submit=on_submit, on_cancel=on_cancel, width=width, height=height))


def _build_prompt(root, *, title, message, placeholder, confirm_label, cancel_label,
                   tone, on_submit, on_cancel, width, height):
    if not root.winfo_exists():
        return
    t = T()
    icon_name, icon_color = _tone(t, tone)

    win = open_modal(root, title=title, width=width, height=height)
    win.configure(bg=t["BG"])

    _header(win, t, title, icon_color, icon_name)
    if message:
        _body(win, t, message, width, pady=(0, SPACE("sm")))

    entry_var = tk.StringVar(value=placeholder)
    entry = tk.Entry(
        win, textvariable=entry_var, bg=t["BG3"], fg=t["TEXT"], insertbackground=t["TEXT"],
        relief="flat", font=FONT("body"),
        highlightthickness=2, highlightbackground=t["BORDER"], highlightcolor=t["ACCENT"])
    entry.pack(fill="x", padx=SPACE("lg"), ipady=SPACE("xs"))
    entry.focus_set()
    entry.select_range(0, "end")

    handle_submit = _once(lambda: on_submit(entry_var.get()))
    handle_cancel = _once(on_cancel)

    btn_row = tk.Frame(win, bg=t["BG"])
    btn_row.pack(side="bottom", fill="x", padx=SPACE("lg"), pady=SPACE("lg"))
    mk_btn(btn_row, confirm_label, lambda: _dismiss(win, handle_submit), variant="primary").pack(side="right")
    mk_btn(btn_row, cancel_label, lambda: _dismiss(win, handle_cancel), variant="ghost").pack(
        side="right", padx=(0, SPACE("sm")))

    win.bind("<Return>", lambda e: _dismiss(win, handle_submit))
    win.bind("<Escape>", lambda e: _dismiss(win, handle_cancel))
    win.protocol("WM_DELETE_WINDOW", lambda: _dismiss(win, handle_cancel))

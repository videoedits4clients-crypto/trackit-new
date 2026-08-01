"""
modules/settings/update_dialogs.py — the mandatory-update dialog.

Per the architecture doc's §7/§10: a mandatory update gets a dialog, not
a hard lockout -- it reappears on each check for as long as the running
version stays below `minimum_supported` (which `UpdateChecker`'s own
daily interval already throttles to at most once a day; see
`SettingsUI._on_update_checked` for the same-instant duplicate guard).
The optional case has no dialog at all -- it's a `send_toast()` call
made directly from `SettingsUI`, no dedicated UI module needed for it.

All user-facing text lives in `modules.settings.strings` -- nothing here
is a literal string a user would read.
"""
import os
import tkinter as tk

from core.shared.dialog import open_modal
from core.shared.helpers import mk_btn
from modules.settings import strings


def show_mandatory_update_dialog(
    root, t, *, current_version: str, latest_version: str, download_url: str | None, on_close
) -> None:
    """
    `open_modal()` returns as soon as the window is built -- it does not
    block until the dialog closes (Tkinter's own mainloop keeps running
    the whole app while this Toplevel is up). `on_close()` is therefore
    required, not optional: it's the only way a caller finds out the
    dialog actually closed, whichever of the three ways (Download,
    Remind Me Later, Escape/window close) the user used -- mirroring
    `SettingsUI._open_running_apps_picker`'s existing `on_close` pattern.
    """
    BG = t["BG"]
    TEXT = t["TEXT"]
    RED = t["RED"]

    win = open_modal(root, title=strings.MANDATORY_UPDATE_TITLE, width=400, height=240)
    win.configure(bg=BG)

    def _close():
        try: win.grab_release()
        except Exception: pass
        win.destroy()
        on_close()

    # open_modal() already bound Escape to a bare win.destroy() -- rebind
    # here so Escape also fires on_close(), and route the window's own
    # close button through the same path.
    win.bind("<Escape>", lambda e: _close())
    win.protocol("WM_DELETE_WINDOW", _close)

    tk.Label(win, text=strings.MANDATORY_UPDATE_HEADING, bg=BG, fg=RED,
             font=("Courier", 12, "bold")).pack(anchor="w", padx=18, pady=(18, 6))

    body = strings.MANDATORY_UPDATE_BODY.format(current=current_version, latest=latest_version)
    tk.Label(win, text=body, bg=BG, fg=TEXT, font=("Courier", 9),
             wraplength=360, justify="left").pack(anchor="w", padx=18)

    btn_row = tk.Frame(win, bg=BG)
    btn_row.pack(side="bottom", fill="x", padx=18, pady=16)

    def _download():
        if download_url:
            os.startfile(download_url)
        _close()

    tk.Button(btn_row, text=strings.MANDATORY_UPDATE_DISMISS_BUTTON, command=_close,
              bg=t["BG3"], fg=t["MUTED"], relief="flat", bd=0,
              font=("Courier", 10), padx=10, pady=6,
              cursor="hand2").pack(side="right", padx=(8, 0))

    if download_url:
        mk_btn(btn_row, strings.MANDATORY_UPDATE_DOWNLOAD_BUTTON, _download, accent=True).pack(side="right")

    win.bind("<Return>", lambda e: _download() if download_url else _close())

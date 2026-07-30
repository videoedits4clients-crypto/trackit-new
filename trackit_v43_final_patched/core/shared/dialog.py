"""
core/shared/dialog.py — shared Toplevel modal chrome.

Extracted from the boilerplate repeated across modules/settings/ui.py's
existing dialogs (_open_rename_dialog, _open_add_client_dialog,
_open_invoice_edit_dialog, _open_running_apps_picker): center-on-screen,
transient/topmost, grab_set, ESC-to-close. Worth doing once Milestone D
adds a third and fourth dialog (Device Limit, Expired License) rather
than copy-pasting this a third/fourth time.

Deliberately does NOT set a background color or build any content --
callers own their own widgets and theme colors, exactly like the
existing dialogs already do (`win.configure(bg=BG)` stays the caller's
job).
"""
import tkinter as tk


def open_modal(root, *, title: str, width: int, height: int, resizable: tuple = (False, False)) -> tk.Toplevel:
    """Create and center a modal Toplevel. Caller fills in content and colors."""
    win = tk.Toplevel(root)
    win.title(title)
    win.resizable(*resizable)
    win.transient(root)
    win.attributes("-topmost", True)
    sw = win.winfo_screenwidth()
    sh = win.winfo_screenheight()
    win.geometry(f"{width}x{height}+{(sw - width) // 2}+{(sh - height) // 2}")
    win.grab_set()
    win.bind("<Escape>", lambda e: win.destroy())
    return win

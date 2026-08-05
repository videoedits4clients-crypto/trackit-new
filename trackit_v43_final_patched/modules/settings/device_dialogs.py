"""
modules/settings/device_dialogs.py — the "Manage Devices" self-service
dialog: list every active device on the current license and release one.

Every `LicenseManager` call here is a real network round trip, so each
one runs on a background thread with results marshalled back via
`root.after(0, ...)` -- the same pattern `SettingsUI`'s Activate/Remove/
Release handlers already use (principle 7: all networking is
asynchronous from the UI's perspective).

Reachable from two places: a general "Manage Devices" button in
Settings -> License (always available once a key is locally valid), and
directly from the Device Limit dialog via `on_slot_freed` -- releasing a
device OTHER than the caller's own there is the one moment this feature
exists for, so that path auto-retries the pending activation once a slot
opens up, rather than leaving the user to notice and click Activate
again themselves.

All user-facing text lives in `modules.settings.strings`.
"""
import threading
import tkinter as tk
from datetime import datetime

from core.shared.dialog import open_modal
from core.shared.helpers import mk_btn
from core.shared.message_dialog import confirm
from core.shared.theme import FONT
from modules.settings import strings


def _format_last_seen(iso_value: str) -> str:
    """Best-effort human-readable timestamp; falls back to the raw value
    rather than raising if the backend's ISO string doesn't parse cleanly."""
    try:
        value = iso_value.replace("Z", "+00:00")
        return datetime.fromisoformat(value).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return iso_value


def show_manage_devices_dialog(root, t, license_manager, *, on_slot_freed=None) -> None:
    """
    `on_slot_freed()` is called (already marshalled to the Tk thread) once
    a device OTHER than the caller's own is successfully released -- the
    Device Limit flow passes this to retry the pending activation
    automatically. Releasing the current device instead never calls it
    (there's no pending activation to retry in that case; it's the same
    outcome as the existing "Release This Device" button).
    """
    BG = t["BG"]; BG3 = t["BG3"]
    TEXT = t["TEXT"]; MUTED = t["MUTED"]; ACCENT = t["ACCENT"]; BORDER = t["BORDER"]
    RED = t.get("RED", "#e06c6c")

    win = open_modal(root, title=strings.MANAGE_DEVICES_TITLE, width=440, height=420, resizable=(False, True))
    win.configure(bg=BG)

    tk.Label(win, text=strings.MANAGE_DEVICES_HEADING, bg=BG, fg=TEXT,
             font=FONT("heading")).pack(anchor="w", padx=18, pady=(18, 10))

    body = tk.Frame(win, bg=BG)
    body.pack(fill="both", expand=True, padx=18)

    status_lbl = tk.Label(body, text=strings.MANAGE_DEVICES_LOADING, bg=BG, fg=MUTED,
                           font=FONT("body"))
    status_lbl.pack(anchor="w", pady=(0, 8))

    list_frame = tk.Frame(body, bg=BG)
    list_frame.pack(fill="both", expand=True)

    btn_row = tk.Frame(win, bg=BG)
    btn_row.pack(side="bottom", fill="x", padx=18, pady=16)
    mk_btn(btn_row, strings.MANAGE_DEVICES_CLOSE_BUTTON, win.destroy, accent=True).pack(side="right")

    def _clear_list():
        for w in list_frame.winfo_children():
            w.destroy()

    def _render_devices(devices):
        _clear_list()
        if not devices:
            status_lbl.config(text=strings.MANAGE_DEVICES_EMPTY, fg=MUTED)
            return
        status_lbl.config(text="")
        for device in devices:
            _render_row(device)

    def _render_row(device):
        row = tk.Frame(list_frame, bg=BG3, highlightbackground=BORDER, highlightthickness=1)
        row.pack(fill="x", pady=(0, 6))
        inner = tk.Frame(row, bg=BG3)
        inner.pack(fill="x", padx=10, pady=8)

        left = tk.Frame(inner, bg=BG3)
        left.pack(side="left", fill="x", expand=True)

        name = device.computer_name or "Unknown computer"
        if device.is_current:
            name += strings.MANAGE_DEVICES_CURRENT_TAG
        tk.Label(left, text=name, bg=BG3, fg=(ACCENT if device.is_current else TEXT),
                 font=FONT("body_bold")).pack(anchor="w")

        meta_bits = [b for b in (device.app_version, device.cpu_name) if b]
        meta = "  ·  ".join(meta_bits) if meta_bits else ""
        last_seen = f"Last seen {_format_last_seen(device.last_seen)}"
        meta_text = f"{meta}  ·  {last_seen}" if meta else last_seen
        tk.Label(left, text=meta_text, bg=BG3, fg=MUTED, font=FONT("caption")).pack(anchor="w")

        right = tk.Frame(inner, bg=BG3)
        right.pack(side="right")
        mk_btn(right, strings.MANAGE_DEVICES_RELEASE_BUTTON,
               lambda d=device: _confirm_and_release(d), small=True, danger=True).pack()

    def _confirm_and_release(device):
        if device.is_current:
            confirm(
                root,
                title=strings.MANAGE_DEVICES_CONFIRM_CURRENT_TITLE,
                message=strings.MANAGE_DEVICES_CONFIRM_CURRENT_BODY,
                confirm_label=strings.MANAGE_DEVICES_RELEASE_BUTTON,
                tone="danger",
                on_confirm=lambda: _release(device),
            )
        else:
            name = device.computer_name or "this device"
            confirm(
                root,
                title=strings.MANAGE_DEVICES_CONFIRM_OTHER_TITLE,
                message=strings.MANAGE_DEVICES_CONFIRM_OTHER_BODY.format(name=name),
                confirm_label=strings.MANAGE_DEVICES_RELEASE_BUTTON,
                on_confirm=lambda: _release(device),
            )

    def _release(device):
        status_lbl.config(text=strings.MANAGE_DEVICES_RELEASING, fg=MUTED)

        def worker():
            try:
                license_manager.release_device(device.machine_id, is_current=device.is_current)
            except Exception as exc:
                error = exc
                root.after(0, lambda: _on_release_done(device, error))
            else:
                root.after(0, lambda: _on_release_done(device, None))

        threading.Thread(target=worker, daemon=True).start()

    def _on_release_done(device, error):
        if error is not None:
            status_lbl.config(text=strings.MANAGE_DEVICES_RELEASE_ERROR, fg=RED)
            return
        status_lbl.config(text="")
        _load_devices()
        if not device.is_current and on_slot_freed is not None:
            on_slot_freed()

    def _load_devices():
        status_lbl.config(text=strings.MANAGE_DEVICES_LOADING, fg=MUTED)
        _clear_list()

        def worker():
            try:
                devices = license_manager.list_devices()
            except Exception as exc:
                error = exc
                root.after(0, lambda: _on_load_done(None, error))
            else:
                root.after(0, lambda: _on_load_done(devices, None))

        threading.Thread(target=worker, daemon=True).start()

    def _on_load_done(devices, error):
        if error is not None:
            _clear_list()
            status_lbl.config(text=strings.MANAGE_DEVICES_LOAD_ERROR, fg=RED)
            retry_row = tk.Frame(list_frame, bg=BG)
            retry_row.pack(anchor="w", pady=(8, 0))
            mk_btn(retry_row, strings.MANAGE_DEVICES_RETRY_BUTTON, _load_devices, small=True).pack()
            return
        _render_devices(devices)

    _load_devices()

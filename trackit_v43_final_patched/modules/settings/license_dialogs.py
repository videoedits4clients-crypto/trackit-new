"""
modules/settings/license_dialogs.py — dedicated dialogs for licensing
error states that need more than the inline red status line the
Settings License card already shows for ordinary validation errors.

Per the architecture doc §9's error-handling table: device-limit and
expired-license rejections get specific, actionable copy -- not a
generic error -- since "release a device" and "renew" are very
different next steps for the user. Everything else still worth a modal
goes through show_activation_error_dialog(), keyed off the backend's own
error `code` so the copy stays specific even for the less common cases,
rather than a one-size-fits-all "something went wrong."
"""
import tkinter as tk

from core.shared.dialog import open_modal
from core.shared.helpers import mk_btn
from modules.settings import strings


def _show_message_dialog(
    root, t, *, title: str, heading: str, body: str, accent_color: str, extra_button=None
) -> None:
    """`extra_button`, if given, is `(label, command)` -- packed to the left
    of OK. Used by the Device Limit dialog's "Manage Devices" action;
    every other caller leaves this at its default (message-only, per the
    module docstring above)."""
    BG = t["BG"]
    TEXT = t["TEXT"]

    win = open_modal(root, title=title, width=380, height=220)
    win.configure(bg=BG)

    tk.Label(win, text=heading, bg=BG, fg=accent_color,
             font=("Courier", 12, "bold")).pack(anchor="w", padx=18, pady=(18, 6))
    tk.Label(win, text=body, bg=BG, fg=TEXT, font=("Courier", 9),
             wraplength=340, justify="left").pack(anchor="w", padx=18)

    btn_row = tk.Frame(win, bg=BG)
    btn_row.pack(side="bottom", fill="x", padx=18, pady=16)
    mk_btn(btn_row, "OK", win.destroy, accent=True).pack(side="right")
    if extra_button is not None:
        label, command = extra_button

        def _run_extra():
            # Close this dialog first -- Manage Devices opens its own
            # modal, and stacking two Toplevels for one decision is worse
            # than just replacing this one.
            win.destroy()
            command()

        mk_btn(btn_row, label, _run_extra, small=True).pack(side="right", padx=(0, 8))
    win.bind("<Return>", lambda e: win.destroy())


def show_device_limit_dialog(root, t, message: str, *, license_manager=None, on_slot_freed=None) -> None:
    """
    409 device_limit_reached -- distinct from a generic error because the
    user has a real, specific next step: free up a slot. When
    `license_manager` is supplied (it always is from `SettingsUI`; kept
    optional only so this function stays independently callable/testable
    without one), also offers a "Manage Devices" button that opens the
    self-service device list right here -- `on_slot_freed` is forwarded
    to `show_manage_devices_dialog()` to auto-retry the pending activation
    once a device other than this one is released.
    """
    extra_button = None
    if license_manager is not None:
        def _open_manage_devices():
            from modules.settings.device_dialogs import show_manage_devices_dialog
            show_manage_devices_dialog(root, t, license_manager, on_slot_freed=on_slot_freed)

        extra_button = (strings.DEVICE_LIMIT_MANAGE_BUTTON, _open_manage_devices)

    _show_message_dialog(
        root, t,
        title="Device Limit Reached",
        heading="Device limit reached",
        body=(
            f"{message}\n\n"
            "This license is already active on its maximum number of devices.\n\n"
            "Release a device below, or from one of your other devices "
            "(Settings → License → Release This Device on that machine), "
            "or contact support if you believe this is an error."
        ),
        accent_color=t.get("AMBER", "#e0b23c"),
        extra_button=extra_button,
    )


def show_expired_license_dialog(root, t, message: str) -> None:
    """403 license_expired -- distinct because "renew" is the actionable
    next step, not "contact support" or "check your key."""
    _show_message_dialog(
        root, t,
        title="License Expired",
        heading="License expired",
        body=f"{message}\n\nThis license has expired. Please renew it to continue using paid features.",
        accent_color=t["RED"],
    )


_ACTIVATION_ERROR_HINTS = {
    "blacklisted": "This license has been disabled. Contact support.",
    "license_status_invalid": "Contact support if you believe this is an error.",
    "invalid_signature": "This license key appears invalid. Please check for typos and re-enter it.",
    "invalid_local_signature": "This license key appears invalid. Please check for typos and re-enter it.",
    "license_not_found": "This license key was not found. Please check for typos and try again.",
}


def show_activation_error_dialog(root, t, code: str, message: str) -> None:
    """
    Generic-but-specific dialog for every business rejection that isn't
    device-limit or expiry -- still keyed off the backend's own `code` so
    the copy stays actionable.
    """
    hint = _ACTIVATION_ERROR_HINTS.get(code, "Please try again, or contact support if this continues.")
    _show_message_dialog(
        root, t,
        title="License Error",
        heading="License error",
        body=f"{message}\n\n{hint}",
        accent_color=t["RED"],
    )

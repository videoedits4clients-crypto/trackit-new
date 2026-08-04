"""
modules/settings/update_dialogs.py — the mandatory-update dialog.

Per the architecture doc's §7/§10: a mandatory update gets a dialog, not
a hard lockout -- it reappears on each check for as long as the running
version stays below `minimum_supported` (which `UpdateChecker`'s own
daily interval already throttles to at most once a day; see
`SettingsUI._on_update_checked` for the same-instant duplicate guard).
The optional case has no dialog at all -- it's a `send_toast()` call
made directly from `SettingsUI`, no dedicated UI module needed for it.

M3: built on core.shared.message_dialog's confirm()/alert() instead of a
private hand-rolled Toplevel -- no dialog anywhere in this app builds
its own window chrome directly anymore. When a download URL is known,
this is a real confirm() (Download vs. Remind Me Later); when it isn't
(a version is below minimum_supported but no download link was
published), it degrades to a plain alert() with just a dismissal,
matching the original conditional exactly.

All user-facing text lives in `modules.settings.strings` -- nothing here
is a literal string a user would read.
"""
import os

from core.shared.message_dialog import alert, confirm
from modules.settings import strings


def show_mandatory_update_dialog(
    root, t, *, current_version: str, latest_version: str, download_url: str | None, on_close
) -> None:
    """
    `on_close` is called exactly once, however the dialog is dismissed --
    whether the user clicked Download, Remind Me Later, Escape, or the
    window's own close button -- mirroring the original implementation's
    behavior exactly (it only ever existed to reset
    `SettingsUI._mandatory_update_dialog_open`, not to distinguish which
    path was taken).

    `t` (the theme dict) is accepted but no longer used directly -- kept
    so this function's signature, and its one call site in
    `SettingsUI`, are unchanged; confirm()/alert() resolve the current
    theme themselves.
    """
    message = strings.MANDATORY_UPDATE_BODY.format(current=current_version, latest=latest_version)

    def _download_and_close():
        if download_url:
            os.startfile(download_url)
        on_close()

    if download_url:
        confirm(
            root,
            title=strings.MANDATORY_UPDATE_TITLE,
            message=message,
            confirm_label=strings.MANDATORY_UPDATE_DOWNLOAD_BUTTON,
            cancel_label=strings.MANDATORY_UPDATE_DISMISS_BUTTON,
            tone="danger",
            on_confirm=_download_and_close,
            on_cancel=on_close,
        )
    else:
        alert(
            root,
            title=strings.MANDATORY_UPDATE_TITLE,
            message=message,
            tone="danger",
            on_close=on_close,
        )

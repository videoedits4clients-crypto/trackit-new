"""
modules/settings/license_dialogs.py — dedicated dialogs for licensing
error states that need more than the inline red status line the
Settings License card already shows for ordinary validation errors,
plus (M5) the upgrade-required prompt shown for tier-gated tabs — not
an error state, but the same "specific, actionable copy over a generic
message" principle applies, so it lives alongside its siblings here.

Per the architecture doc §9's error-handling table: device-limit and
expired-license rejections get specific, actionable copy -- not a
generic error -- since "release a device" and "renew" are very
different next steps for the user. Everything else still worth a modal
goes through show_activation_error_dialog(), keyed off the backend's own
error `code` so the copy stays specific even for the less common cases,
rather than a one-size-fits-all "something went wrong."

M3: every dialog here is now built on core.shared.message_dialog.alert()
instead of a private, hand-rolled Toplevel (as this file did before M1's
tokens/M2's icon+button components existed) -- no dialog anywhere in
this app builds its own Toplevel chrome directly anymore. The one thing
that keeps show_device_limit_dialog from being a completely generic
alert() call is its optional "Manage Devices" action, which alert()
supports directly via secondary_label/on_secondary — still one call,
still no bespoke window-building here.
"""
from core.shared.message_dialog import alert
from modules.settings import strings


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

    `t` (the theme dict) is accepted but no longer used directly --
    kept as a parameter so this function's signature, and every existing
    call site, is unchanged; alert() resolves the current theme itself.
    """
    def _open_manage_devices():
        from modules.settings.device_dialogs import show_manage_devices_dialog
        show_manage_devices_dialog(root, t, license_manager, on_slot_freed=on_slot_freed)

    secondary_label = strings.DEVICE_LIMIT_MANAGE_BUTTON if license_manager is not None else None
    on_secondary = _open_manage_devices if license_manager is not None else None

    alert(
        root,
        title="Device Limit Reached",
        message=(
            f"{message}\n\n"
            "This license is already active on its maximum number of devices.\n\n"
            "Release a device below, or from one of your other devices "
            "(Settings → License → Release This Device on that machine), "
            "or contact support if you believe this is an error."
        ),
        tone="warning",
        secondary_label=secondary_label,
        on_secondary=on_secondary,
    )


def show_expired_license_dialog(root, t, message: str) -> None:
    """403 license_expired -- distinct because "renew" is the actionable
    next step, not "contact support" or "check your key." """
    alert(
        root,
        title="License Expired",
        message=f"{message}\n\nThis license has expired. Please renew it to continue using paid features.",
        tone="danger",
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
    alert(
        root,
        title="License Error",
        message=f"{message}\n\n{hint}",
        tone="danger",
    )


def show_upgrade_required_dialog(root, t, feature_name: str, tiers_text: str, *,
                                  on_go_to_settings) -> None:
    """
    M5: shown when the user clicks a locked tab (or its keyboard
    shortcut) that isn't included in their current license tier.

    `feature_name` — display name of the locked tab, e.g. "Reports".
    `tiers_text` — which tier(s) unlock it, e.g. "Studio and Pro" or
    "Pro", precomputed by the caller (core/app.py, which already
    mirrors the tier-order list locally per its own established
    pattern) -- this module renders what it's given and stays free of
    tier semantics, same separation every other dialog here already
    keeps from its caller.

    Built on alert() like every dialog in this file. secondary_label/
    on_secondary carries "Go to Settings", the exact pattern
    show_device_limit_dialog() above already uses for "Manage Devices"
    -- the primary OK button stays a plain dismiss (alert()'s primary
    label isn't customizable, and "never mind" is a legitimate outcome
    here too, not just "Go to Settings").
    """
    alert(
        root,
        title="Upgrade Required",
        message=(
            f"{feature_name} is available on {tiers_text}.\n\n"
            "Activate a license key for that tier in Settings to unlock "
            "it. TrackIt needs a restart after activating for the new "
            "tab to load."
        ),
        tone="warning",
        secondary_label="Go to Settings",
        on_secondary=on_go_to_settings,
    )

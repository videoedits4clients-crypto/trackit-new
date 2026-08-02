"""
modules/settings/strings.py — centralized user-facing text for the
Settings module.

New user-facing strings (dialog titles, headings, body text, button
labels, toast text) are added here as named constants, not written
inline where a dialog or handler is built. Keeping wording in one place
means a future copy change or localization pass touches this file only,
never the UI-building logic that uses it.

Scope note (Milestone G): this file currently holds only the
update-checker strings introduced alongside `update_dialogs.py`. The
pre-existing `license_dialogs.py` strings were left as they were —
retrofitting already-shipped, working dialogs was out of scope for this
change (see the Milestone G implementation report); this file is the
established location for anything new going forward.
"""

# ── Mandatory update dialog ──────────────────────────────────────────────────

MANDATORY_UPDATE_TITLE = "Update Required"
MANDATORY_UPDATE_HEADING = "A required update is available"
MANDATORY_UPDATE_BODY = (
    "You're running version {current}. Version {latest} is required to keep "
    "receiving support and updates.\n\n"
    "This update is required, but you can keep using TrackIt in the meantime."
)
MANDATORY_UPDATE_DOWNLOAD_BUTTON = "Download Update"
MANDATORY_UPDATE_DISMISS_BUTTON = "Remind Me Later"

# ── Optional update toast ────────────────────────────────────────────────────

OPTIONAL_UPDATE_TOAST_TITLE = "TrackIt Update Available"
OPTIONAL_UPDATE_TOAST_BODY = "Version {latest} is available — you're on {current}."

# ── Manage Devices dialog ────────────────────────────────────────────────────

MANAGE_DEVICES_TITLE = "Manage Devices"
MANAGE_DEVICES_HEADING = "Devices on this license"
MANAGE_DEVICES_LOADING = "Loading devices..."
MANAGE_DEVICES_EMPTY = "No active devices found on this license."
MANAGE_DEVICES_LOAD_ERROR = "Couldn't reach the server. Check your connection and try again."
MANAGE_DEVICES_CURRENT_TAG = " (this device)"
MANAGE_DEVICES_RELEASE_BUTTON = "Release"
MANAGE_DEVICES_RETRY_BUTTON = "Retry"
MANAGE_DEVICES_CLOSE_BUTTON = "Close"
MANAGE_DEVICES_RELEASING = "Releasing..."
MANAGE_DEVICES_RELEASE_ERROR = "Couldn't release this device. Check your connection and try again."

MANAGE_DEVICES_CONFIRM_OTHER_TITLE = "Release Device"
MANAGE_DEVICES_CONFIRM_OTHER_BODY = (
    '"{name}" will give up its slot on this license so another device can activate.\n\n'
    "Continue?"
)
MANAGE_DEVICES_CONFIRM_CURRENT_TITLE = "Release This Device"
MANAGE_DEVICES_CONFIRM_CURRENT_BODY = (
    "This is the device you're using right now.\n\n"
    "Releasing it will give up its own slot on this license -- the same as "
    "\"Release This Device\" in Settings. It will reconnect and reclaim a "
    "slot automatically next time it's back online.\n\n"
    "Are you sure you want to release THIS device?"
)

# ── Device Limit dialog: "Manage Devices" action ─────────────────────────────

DEVICE_LIMIT_MANAGE_BUTTON = "Manage Devices"

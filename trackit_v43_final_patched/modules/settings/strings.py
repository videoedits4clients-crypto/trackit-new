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

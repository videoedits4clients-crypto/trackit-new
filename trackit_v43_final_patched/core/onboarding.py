"""
core/onboarding.py — M6: a one-time, first-run-only sequence explaining
the handful of concepts a brand-new user actually needs (automatic
detection, tray/background behavior, where licensing lives).

Deliberately NOT in core/shared/ -- every core.shared module documents
itself as "a pure UI primitive: no import of licensing, business logic,
or any application module." This module has app-specific copy and
touches core.shared.database, so it lives at the core/ level alongside
core/app.py/core/config.py instead.

Built entirely as a chain of core.shared.message_dialog.alert() calls --
no new dialog/modal chrome. alert() already supports everything this
needs: a title, a message, an "OK" to advance, and one optional
secondary action ("Skip") -- see the architecture review for why this is
the simplest composition of the existing design system, not a new
onboarding/dialog framework.

Persistence: one additive key, data["settings"]["onboarding_completed"],
read/written via core.shared.database.load_data()/save_data() -- the
exact pattern core/app.py's own _toggle_theme() already uses.

core/app.py is the only caller. This module imports nothing from
modules/* -- consistent with "core never imports module internals."
"""
from pathlib import Path

from core.shared import database as db
from core.shared.message_dialog import alert

_STEPS = [
    {
        "title": "Automatic Detection (1/3)",
        "message": (
            "TrackIt watches for supported creative apps -- Premiere Pro, "
            "Photoshop, Illustrator, Figma, and more -- and starts timing "
            "automatically when you open a matching project file.\n\n"
            "No manual start button needed for auto-tracked work."
        ),
    },
    {
        "title": "Always Running in the Background (2/3)",
        "message": (
            "Closing this window doesn't quit TrackIt -- it keeps tracking "
            "from the system tray.\n\n"
            "Right-click the tray icon (or choose Quit from there) when "
            "you actually want to exit."
        ),
    },
    {
        "title": "Your Plan (3/3)",
        "message": (
            "Your current tier is shown in the badge at the top-right of "
            "the window.\n\n"
            "Manage or upgrade your license anytime from "
            "Settings → License."
        ),
    },
]


def is_first_run_ever(app_dir: Path) -> bool:
    """
    True if this install has never had a data.json before -- the one
    signal that can't be retroactively wrong for an install that
    predates onboarding entirely. Must be called before anything this
    process does could have created the file (core/app.py calls this as
    the first statement of __init__, before db.init()).
    """
    return not (app_dir / "data.json").exists()


def mark_completed() -> None:
    """
    Persist "don't show onboarding again" -- called both when a new
    user finishes/skips the flow, and to silently backfill existing
    installs (data.json already existed) so they never see it. Same
    load_data()/save_data() shape core/app.py's _toggle_theme() already
    uses; best-effort, matching this codebase's existing settings-write
    error handling.
    """
    try:
        d = db.load_data()
        d.setdefault("settings", {})["onboarding_completed"] = True
        db.save_data(d)
    except Exception:
        pass


def start(app) -> None:
    """
    Show the onboarding sequence. `app` is the TrackItApp instance --
    only `app.root` is used (alert()'s required first argument).
    Advancing through all steps or clicking "Skip" on any step both mark
    onboarding completed; skipping stops the sequence immediately rather
    than continuing to the next step.
    """
    _show_step(app.root, 0)


def _show_step(root, index: int) -> None:
    if index >= len(_STEPS):
        mark_completed()
        return

    step = _STEPS[index]
    is_last = index == len(_STEPS) - 1

    def _advance():
        if is_last:
            mark_completed()
        else:
            _show_step(root, index + 1)

    alert(
        root,
        title=step["title"],
        message=step["message"],
        tone="info",
        on_close=_advance,
        secondary_label="Skip",
        on_secondary=mark_completed,
    )

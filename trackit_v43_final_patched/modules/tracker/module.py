"""
modules/tracker/module.py — Tracker module interface.

Owns the SmartTracker engine and the Tracker tab UI.
Emits events that other modules listen to for live data.
"""
from modules.tracker.services import SmartTracker, migrate_project_keywords
from modules.tracker.ui import TrackerUI


class Module:
    id           = "tracker"
    name         = "Tracker"
    version      = "1.0"
    dependencies = []   # no deps — tracker is always first

    def __init__(self):
        self.tracker: SmartTracker | None = None
        self._ui: TrackerUI | None = None

    def register(self, app) -> None:
        from core.shared.database import load_data, save_data

        # Run keyword migration once at startup
        try:
            d = load_data()
            if migrate_project_keywords(d):
                save_data(d)
        except Exception:
            pass

        # Load user-defined auto-tracked apps (Studio/Pro feature). Gated by
        # tier so a Free — or downgraded — user gets the built-in defaults only,
        # even if custom apps are still present in data.json.
        try:
            from core.licensing import license as _license
            from core.shared import window as _window
            if _license.tier != "free":          # any paid tier
                d = load_data()
                _window.set_custom_tracked_apps(
                    d.get("settings", {}).get("custom_tracked_apps", []))
            else:
                _window.set_custom_tracked_apps([])
        except Exception:
            pass

        # Start tracker engine
        self.tracker = SmartTracker(app)
        self.tracker.start()

        # Build UI and add tab
        self._ui = TrackerUI(app, self.tracker)
        frame = self._ui.build(app._content)
        app.add_tab("TRACKER", "TRACKER", frame)

        # Load saved auto-mode preference
        try:
            d = load_data()
            auto_on = d.get("settings", {}).get("auto_mode", True)
            self.tracker.auto_mode = auto_on
            app.update_auto_badge(auto_on)
        except Exception:
            pass

    def unregister(self, app) -> None:
        """Stop tracking. Does NOT emit app.quit — that would destroy the app."""
        if self.tracker:
            self.tracker.stop()
        if self._ui:
            from core.shared.events import bus
            bus.off("tracker.tick",                         self._ui._on_tick)
            bus.off("tracker.project_switched",             self._ui._on_project_switched)
            bus.off("tracker.new_creative",                 self._ui._on_new_creative)
            bus.off("tracker.ghost_project",                self._ui._on_ghost_project)
            bus.off("ui.toggle_auto",                       self._ui._toggle_auto)
            bus.off("app.theme_changed",                    self._ui._on_theme_changed)
            bus.off("settings.inactivity_timeout_changed",  self._ui._on_timeout_changed)
            bus.off("settings.never_ask_cleared",           self._ui._on_never_ask_cleared)

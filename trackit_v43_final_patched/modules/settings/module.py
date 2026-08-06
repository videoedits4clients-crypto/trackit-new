"""modules/settings/module.py — Settings tab module."""
from modules.settings.ui import SettingsUI


class Module:
    id           = "settings"
    name         = "Settings"
    version      = "1.0"
    dependencies = ["tracker"]

    def __init__(self):
        self._ui = None

    def register(self, app) -> None:
        self._ui  = SettingsUI(app)
        frame     = self._ui.build(app._content)
        app.add_tab("SETTINGS", "SETTINGS", frame)

    def unregister(self, app) -> None:
        from core.shared.events import bus
        if self._ui:
            bus.off("app.theme_changed", self._ui._on_theme_changed)
            bus.off("license.revalidated", self._ui._on_license_revalidated)
            bus.off("update.checked", self._ui._on_update_checked)
            bus.off("nav.upgrade_required", self._ui._on_upgrade_required)

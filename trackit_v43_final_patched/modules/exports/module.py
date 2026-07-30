"""modules/exports/module.py — CSV/data export module (Pro/Studio builds)."""
from modules.exports.ui import ExportsService


class Module:
    id           = "exports"
    name         = "Exports"
    version      = "1.0"
    dependencies = ["tracker", "history"]

    def __init__(self):
        self._ui = None

    def register(self, app) -> None:
        # Exports doesn't add its own tab — it adds an Export button to the
        # History tab via the event bus, and handles export.csv events.
        from core.shared.events import bus
        self._ui = ExportsService(app)
        bus.on("export.csv",  self._ui.export_csv)
        bus.on("export.json", self._ui.export_json)

    def unregister(self, app) -> None:
        from core.shared.events import bus
        if self._ui:
            bus.off("export.csv",  self._ui.export_csv)
            bus.off("export.json", self._ui.export_json)

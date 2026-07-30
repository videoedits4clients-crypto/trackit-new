"""modules/reports/module.py"""
from modules.reports.ui import ReportsUI


class Module:
    id           = "reports"
    name         = "Reports"
    version      = "1.0"
    dependencies = ["tracker", "history"]

    def __init__(self):
        self._ui = None

    def register(self, app) -> None:
        self._ui  = ReportsUI(app)
        frame     = self._ui.build(app._content)
        app.add_tab("REPORTS", "REPORTS", frame)

    def unregister(self, app) -> None:
        from core.shared.events import bus
        if self._ui:
            bus.off("app.tab_switched",  self._ui._on_tab_switched)
            bus.off("app.theme_changed", self._ui._on_theme_changed)

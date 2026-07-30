"""modules/history/module.py"""
from modules.history.ui import HistoryUI


class Module:
    id           = "history"
    name         = "History"
    version      = "1.0"
    dependencies = ["tracker"]

    def __init__(self):
        self._ui: HistoryUI | None = None

    def register(self, app) -> None:
        self._ui  = HistoryUI(app)
        frame     = self._ui.build(app._content)
        app.add_tab("HISTORY", "HISTORY", frame)

    def unregister(self, app) -> None:
        from core.shared.events import bus
        if self._ui:
            # Mirrors every bus.on() call in HistoryUI.build()
            bus.off("app.tab_switched",  self._ui._on_tab_switched)
            bus.off("session.saved",     self._ui._on_data_changed)
            bus.off("session.added",     self._ui._on_data_changed)
            bus.off("session.edited",    self._ui._on_data_changed)
            bus.off("session.deleted",   self._ui._on_data_changed)
            bus.off("project.created",   self._ui._on_data_changed)
            bus.off("project.updated",   self._ui._on_data_changed)
            bus.off("project.deleted",   self._ui._on_data_changed)
            bus.off("app.theme_changed", self._ui._on_theme_changed)

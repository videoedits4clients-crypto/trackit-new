"""modules/invoices/module.py"""
from modules.invoices.ui import InvoicesUI


class Module:
    id           = "invoices"
    name         = "Invoices"
    version      = "1.0"
    dependencies = ["tracker", "history"]

    def __init__(self):
        self._ui = None
        # Store the lambda so unregister can pass the SAME object to bus.off().
        # bus.off() compares by identity — a new lambda never matches.
        self._manual_invoice_handler = None

    def register(self, app) -> None:
        from core.shared.events import bus
        self._ui  = InvoicesUI(app)
        frame     = self._ui.build(app._content)
        app.add_tab("INVOICES", "INVOICES", frame)

        self._manual_invoice_handler = lambda **kw: self._ui.open_manual_dialog()

        bus.on("invoice.generate_from_history",
               self._ui.generate_from_history)
        bus.on("invoice.generate_from_history_by_client",
               self._ui.generate_from_history_by_client)
        bus.on("invoice.open_manual_dialog",
               self._manual_invoice_handler)

    def unregister(self, app) -> None:
        from core.shared.events import bus
        if not self._ui:
            return
        bus.off("invoice.generate_from_history",
                self._ui.generate_from_history)
        bus.off("invoice.generate_from_history_by_client",
                self._ui.generate_from_history_by_client)
        if self._manual_invoice_handler:
            bus.off("invoice.open_manual_dialog",
                    self._manual_invoice_handler)
        bus.off("app.tab_switched",  self._ui._on_tab_switched)
        bus.off("invoice.saved",     self._ui._on_data_changed)
        bus.off("invoice.deleted",   self._ui._on_data_changed)
        bus.off("app.theme_changed", self._ui._on_theme_changed)

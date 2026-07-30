"""
core/shared/events.py — Lightweight publish/subscribe event bus.

Modules communicate exclusively through events — no direct imports between modules.

Usage:
    from core.shared.events import bus

    # Subscribe
    bus.on("tracker.tick", my_handler)

    # Emit
    bus.emit("tracker.tick", project="MyProject", elapsed=120.0)

    # Unsubscribe (on module unload)
    bus.off("tracker.tick", my_handler)

Defined events (convention — not enforced):
    tracker.tick            (project, elapsed, is_active, exe, title)
    tracker.project_started (project)
    tracker.project_stopped (project, elapsed)
    tracker.project_switched(old_project, new_project)
    tracker.new_creative    (exe, title, suggested_name)
    tracker.ghost_project   (suggested, exe, title)
    session.saved           (session)      — emitted by db.log_session()
    session.added           (session)      — emitted by history UI manual add
    session.edited          (old, new)     — emitted by history UI edit
    session.deleted         (session)      — emitted by history UI delete
    project.created         (project)
    project.updated         (old, new)
    project.deleted         (project_name)
    invoice.saved           (entry)
    invoice.deleted         (index)
    invoice.generate_from_history (project)
    invoice.open_manual_dialog    ()
    export.csv              (project)      — no emitter yet; reserved for future
    export.json             (project)      — no emitter yet; reserved for future
    settings.inactivity_timeout_changed (seconds)
    settings.never_ask_cleared          ()
    ui.toggle_auto          ()
    data.changed            ()             — generic "reload from disk"
    app.tab_switched        (tab_name)
    app.theme_changed       (theme_name)
    app.quit                ()
"""
from collections import defaultdict
from typing import Callable, Any


class EventBus:
    def __init__(self):
        self._handlers: dict[str, list[Callable]] = defaultdict(list)

    def on(self, event: str, handler: Callable) -> None:
        """Subscribe handler to event. Safe to call multiple times."""
        if handler not in self._handlers[event]:
            self._handlers[event].append(handler)

    def off(self, event: str, handler: Callable) -> None:
        """Unsubscribe handler from event. Silent if not subscribed."""
        try:
            self._handlers[event].remove(handler)
        except ValueError:
            pass

    def emit(self, event: str, **kwargs: Any) -> None:
        """
        Fire all handlers for this event.
        Handlers receive keyword arguments.
        Exceptions in individual handlers are caught and logged — one
        broken handler must never prevent others from running.
        """
        for handler in list(self._handlers[event]):
            try:
                handler(**kwargs)
            except Exception as exc:
                import traceback
                from core.shared.logging import log
                log(f"EventBus error in '{event}' handler {handler}: {exc}\n"
                    + traceback.format_exc())

    def clear(self, event: str) -> None:
        """Remove all handlers for a specific event."""
        self._handlers[event].clear()

    def clear_all(self) -> None:
        """Remove all handlers for all events (use on shutdown)."""
        self._handlers.clear()


# Singleton bus — import this in all modules
bus = EventBus()

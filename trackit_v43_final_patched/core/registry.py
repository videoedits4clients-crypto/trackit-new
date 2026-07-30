"""
core/registry.py — Module registry.

The registry tracks every loaded module.
Modules register themselves; the core app queries the registry
to build tabs, validate dependencies, etc.
"""
from __future__ import annotations
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.app import TrackItApp


class ModuleRegistry:
    def __init__(self):
        self._modules: dict[str, object] = {}   # id -> Module instance

    def register(self, module) -> None:
        """Add a loaded module to the registry."""
        self._modules[module.id] = module

    def unregister(self, module_id: str) -> None:
        self._modules.pop(module_id, None)

    def get(self, module_id: str):
        return self._modules.get(module_id)

    def all(self) -> list:
        return list(self._modules.values())

    def ids(self) -> list[str]:
        return list(self._modules.keys())

    def is_loaded(self, module_id: str) -> bool:
        return module_id in self._modules


# Singleton registry — import this in modules if they need to query others
registry = ModuleRegistry()

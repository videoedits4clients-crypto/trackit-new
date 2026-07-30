"""
core/module_loader.py — Dynamic module loader.

Scans /modules, imports enabled modules, validates dependencies,
calls module.register(app) in dependency order.

Usage (called by core/app.py at startup):
    from core.module_loader import ModuleLoader
    loader = ModuleLoader(app)
    loader.load_all(enabled_module_ids)
"""
from __future__ import annotations
import importlib
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from core.registry import registry
from core.shared.logging import log

if TYPE_CHECKING:
    from core.app import TrackItApp

if getattr(sys, "frozen", False):
    # Running as a PyInstaller bundle — files land in sys._MEIPASS
    MODULES_DIR = Path(sys._MEIPASS) / "modules"
else:
    MODULES_DIR = Path(__file__).parent.parent / "modules"


class ModuleLoader:
    def __init__(self, app: "TrackItApp"):
        self.app = app

    def discover(self) -> list[str]:
        """Return all module IDs available in the /modules directory."""
        ids = []
        for path in sorted(MODULES_DIR.iterdir()):
            if path.is_dir() and (path / "module.py").exists():
                ids.append(path.name)
        return ids

    def load_all(self, enabled: list[str]) -> None:
        """
        Load and register each module in `enabled`, in dependency order.
        Raises RuntimeError if a required dependency is missing from `enabled`.
        """
        available = self.discover()
        ordered = self._resolve_order(enabled, available)
        for module_id in ordered:
            self._load_one(module_id)

    def _load_one(self, module_id: str) -> None:
        """Import modules/<id>/module.py, instantiate Module, call register()."""
        try:
            mod = importlib.import_module(f"modules.{module_id}.module")
            instance = mod.Module()
            instance.register(self.app)
            registry.register(instance)
            log(f"[loader] loaded module: {module_id}")
        except Exception as exc:
            log(f"[loader] FAILED to load module '{module_id}': {exc}")
            import traceback
            log(traceback.format_exc())
            raise

    def unload_one(self, module_id: str) -> None:
        """Call module.unregister() and remove from registry."""
        instance = registry.get(module_id)
        if instance:
            try:
                instance.unregister(self.app)
            except Exception as exc:
                log(f"[loader] error unloading '{module_id}': {exc}")
            registry.unregister(module_id)

    def _resolve_order(self, enabled: list[str], available: list[str]) -> list[str]:
        """
        Topological sort respecting declared dependencies.
        Raises RuntimeError for missing deps or circular references.
        """
        # Check all requested modules actually exist
        for mid in enabled:
            if mid not in available:
                raise RuntimeError(
                    f"Module '{mid}' is in enabled list but not found in /modules/")

        # Collect deps for each enabled module
        deps: dict[str, list[str]] = {}
        for mid in enabled:
            try:
                mod = importlib.import_module(f"modules.{mid}.module")
                deps[mid] = getattr(mod.Module, "dependencies", [])
            except Exception:
                deps[mid] = []

        # Validate all deps are also enabled
        for mid, dep_list in deps.items():
            for dep in dep_list:
                if dep not in enabled:
                    raise RuntimeError(
                        f"Module '{mid}' depends on '{dep}', "
                        f"but '{dep}' is not in the enabled modules list.")

        # Kahn's algorithm for topological sort
        in_degree: dict[str, int] = {m: 0 for m in enabled}
        graph: dict[str, list[str]] = {m: [] for m in enabled}
        for mid, dep_list in deps.items():
            for dep in dep_list:
                graph[dep].append(mid)
                in_degree[mid] += 1

        queue = [m for m in enabled if in_degree[m] == 0]
        order = []
        while queue:
            cur = queue.pop(0)
            order.append(cur)
            for nxt in graph[cur]:
                in_degree[nxt] -= 1
                if in_degree[nxt] == 0:
                    queue.append(nxt)

        if len(order) != len(enabled):
            raise RuntimeError("Circular dependency detected in enabled modules.")

        return order

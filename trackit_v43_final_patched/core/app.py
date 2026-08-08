"""
core/app.py — Main application shell.

TrackItApp is the thin core. It:
  1. Initialises shared services (database, logging, theme)
  2. Loads the build config
  3. Creates the Tkinter root window
  4. Asks the module loader to load enabled modules
  5. Runs the main loop

Modules call app.add_tab() to register their UI into the tab bar.
Modules communicate through the event bus — core never imports module internals.
"""
import sys
import os
import re
import threading
from pathlib import Path

# ── Shared services ────────────────────────────────────────────────────────
from core.shared import logging as _log, database as db, theme, helpers
from core.shared.badge import badge
from core.shared.events import bus
from core.registry import registry
from core.module_loader import ModuleLoader
from core import config, licensing, onboarding

APP_DIR = Path(os.environ.get("APPDATA", ".")) / "TrackIt"
_OLD_DIR = Path(os.environ.get("APPDATA", ".")) / "FocusTrack"

# Auto-migrate data from old FocusTrack folder on first run after rename
if _OLD_DIR.exists() and not APP_DIR.exists():
    import shutil
    try:
        shutil.copytree(str(_OLD_DIR), str(APP_DIR))
    except Exception:
        pass  # if migration fails, start fresh — data is never deleted from old dir

APP_DIR.mkdir(parents=True, exist_ok=True)

TAB_ORDER = ["TRACKER", "HISTORY", "REPORTS", "INVOICES", "SETTINGS"]

# The FREE tier's module list, duplicated from core.licensing._TIER_MODULES
# ["free"] rather than importing that private dict -- core/licensing.py
# stays completely untouched throughout this project (its 15 tests have
# never needed to change), so this is the one place that small, stable
# list is mirrored instead. Update both together if it ever changes.
_FREE_TIER_MODULES = ["tracker", "history", "settings"]

# M5: tone for the header tier badge, matching the exact coloring
# Settings' own License card already uses for the same three tiers
# (modules/settings/ui.py's `_tier_color()`) -- kept as its own small
# local mapping rather than a shared constant, since core.shared.badge
# is a pure primitive with no concept of licensing tiers.
_TIER_BADGE_TONE = {"free": "neutral", "studio": "warning", "pro": "accent"}

# badge() resolves its `tone` param to a palette key internally but
# returns a plain tk.Label with no way to re-resolve that later -- this
# mirrors badge.py's own private _TONE_KEYS mapping (4 stable entries)
# so _on_license_changed() can recolor the already-built badge without
# reaching into that module's internals.
_TONE_COLOR_KEYS = {"neutral": "MUTED", "accent": "ACCENT", "warning": "AMBER", "danger": "RED"}

# M5: which tabs are tier-gated and which tier(s) unlock them, mirroring
# core.licensing._TIER_MODULES's actual membership (REPORTS is in both
# "studio" and "pro"; INVOICES only in "pro") -- duplicated locally as a
# small, stable pair of dicts rather than deriving it generically, same
# "duplicate small stable lists rather than import private internals"
# pattern as _FREE_TIER_MODULES above. Only two tabs are ever gated, and
# that hasn't changed since _TIER_MODULES was introduced.
_TAB_MIN_TIER = {"REPORTS": "studio", "INVOICES": "pro"}
_TAB_UNLOCK_TEXT = {"REPORTS": "Studio and Pro", "INVOICES": "Pro"}

_GEOMETRY_RE = re.compile(r"^(\d+)x(\d+)([+-]\d+)([+-]\d+)$")


def _validate_geometry(geom, screen_w: int, screen_h: int) -> bool:
    """
    M5: pure sanity check for a saved Tk geometry string
    ("WxH+X+Y") before trusting it to restore the window -- guards
    against a corrupted/hand-edited value, an absurd size, or a
    position left over from a monitor that's no longer connected
    (which would otherwise open the window somewhere unreachable).
    No Tk dependency, so it's directly unit-testable.
    """
    if not isinstance(geom, str):
        return False
    m = _GEOMETRY_RE.match(geom.strip())
    if not m:
        return False
    w, h, x, y = (int(v) for v in m.groups())
    if not (300 <= w <= 8000 and 300 <= h <= 8000):
        return False
    # At least part of the window must land within the current screen
    # bounds -- a window entirely off every connected screen is the
    # disconnected-monitor failure mode being guarded against.
    if x + w <= 0 or x >= screen_w or y + h <= 0 or y >= screen_h:
        return False
    return True


def _compute_tk_scaling(fpixels_per_inch: float) -> float:
    """
    M8: pure conversion from Tk's own reported pixels-per-inch (already
    corrected for the real display scale once the process is marked
    DPI-aware -- see main.py's _set_dpi_awareness(), which must run
    before the root window is created) to the "tk scaling" factor Tk's
    font/geometry engine uses internally. 72 is Tk's fixed points-per-
    inch base -- this is the standard, widely-used Tk-on-Windows DPI fix
    (scaling = winfo_fpixels('1i') / 72.0). No Tk dependency itself, so
    it's directly unit-testable.
    """
    return fpixels_per_inch / 72.0


class _RevalidationBridge:
    """
    Wraps `ValidationScheduler` so its per-tick `EffectiveState`, computed
    on `BackgroundServices`' background thread, is bus-emitted on the Tk
    thread instead of the background one. `bus.emit()` runs listener
    callbacks in-thread (core/shared/events.py) -- any listener that
    touches a widget (the Settings License banner) must run on the Tk
    thread, exactly like `_on_theme_changed` already does via
    `root.after(0, ...)`. `ValidationScheduler`/`LicenseManager` stay
    entirely bus/Tk-agnostic; this small bridge is the only place that
    couples them to the app's event system, kept local to `core/app.py`
    since it's app-wiring glue, not reusable library code.
    """

    def __init__(self, scheduler, root):
        self._scheduler = scheduler
        self._root = root

    def is_due(self) -> bool:
        return self._scheduler.is_due()

    def run(self):
        state = self._scheduler.run()
        self._root.after(0, lambda: bus.emit("license.revalidated", state=state))
        return state


class _UpdateCheckBridge:
    """
    Same shape and same reason as `_RevalidationBridge`, wrapping
    `UpdateChecker` instead: `core/app.py` cannot import
    `modules/settings/...` directly to show a dialog or toast (this
    file's own docstring -- "core never imports module internals"), so
    bus-emitting `"update.checked"` is the only way to hand the result to
    whatever reacts to it. Kept as a separate small class rather than
    generalizing the two bridges into one -- see the Milestone G
    implementation report for why.
    """

    def __init__(self, checker, root):
        self._checker = checker
        self._root = root

    def is_due(self) -> bool:
        return self._checker.is_due()

    def run(self):
        status = self._checker.run()
        self._root.after(0, lambda: bus.emit("update.checked", status=status))
        return status


class TrackItApp:
    """
    Thin application shell.

    Public API for modules:
        app.root              — Tkinter root window
        app.add_tab(id, name) — register a tab (module calls this in register())
        app.events            — event bus (same as core.shared.events.bus)
        app.registry          — module registry
        app.config            — active build config dict
        app.db                — database module
        app.theme             — theme module
    """

    def __init__(self):
        # M6: must run before anything else this process does -- it's the
        # one signal that can't be retroactively wrong for an install that
        # predates onboarding entirely. See core/onboarding.py.
        self._first_run_ever = onboarding.is_first_run_ever(APP_DIR)

        # Expose shared services on the app object so modules only need `app`
        self.events   = bus
        self.registry = registry
        self.db       = db
        self.theme    = theme

        # Initialise shared services
        _log.init(APP_DIR)
        db.init(APP_DIR)

        # M6: existing installs (data.json already existed) are silently
        # backfilled as onboarding-complete -- they must never see the
        # first-run sequence. A genuinely first-ever run leaves this unset
        # until the sequence finishes or is skipped (see run()).
        if not self._first_run_ever:
            onboarding.mark_completed()

        # Load build config + licensing
        build_name = config.detect_build_name()
        self.config = config.load(build_name)
        licensing.license.load(APP_DIR)

        # Milestone E: the shared LicenseManager -- constructed early
        # enough to gate THIS session's module list below. Pure local
        # computation (one encrypted cache read, one registry read), no
        # network -- never slows down startup.
        self.license_manager = self._build_license_manager()
        self._apply_effective_license_state()

        # Apply saved theme before building UI
        try:
            saved_theme = db.load_data().get("settings", {}).get("theme", "dark")
            theme.set_theme(saved_theme)
        except Exception:
            theme.set_theme("dark")

        # Build root window
        self._init_root()

        # Tab management
        self._tab_frames: dict[str, object] = {}   # id -> tk.Frame
        self._tab_btns:   dict[str, object] = {}   # id -> tk.Button
        self._active_tab: str = ""
        self._tab_order: list[str] = []             # insertion order
        self._locked_tab_ids: set[str] = set()      # M5: tier-gated tab ids, see _build_locked_tabs()

        self._build_chrome()

        # Subscribe to theme changes so chrome re-colours
        bus.on("app.theme_changed", self._on_theme_changed)
        # M5: keep the header tier badge live after an activation/removal
        # -- settings/ui.py already emits this event for its own display;
        # the badge is just one more listener on the same signal.
        bus.on("license.changed", self._on_license_changed)

        # Load modules
        enabled = licensing.license.filter_modules(config.enabled_modules())
        loader = ModuleLoader(self)
        loader.load_all(enabled)

        # M5: placeholder buttons for any tab whose module didn't load
        # this session because it's above the current tier -- see
        # _build_locked_tabs().
        self._build_locked_tabs()

        # M5: Ctrl+1..Ctrl+5 jump to the tab at that TAB_ORDER position --
        # bound after _build_locked_tabs() so both loaded and locked tab
        # ids are already known (see _bind_nav_shortcuts()).
        self._bind_nav_shortcuts()

        # Show first tab
        if self._tab_order:
            self._switch_tab(self._tab_order[0])

        # Built last -- the Tk-thread bus bridge needs self.root, which
        # only exists after _init_root() above. Construction has no side
        # effects (doesn't start any thread); run() starts it after the
        # window is interactive and the tray is up, per the approved
        # startup sequence.
        self.background_services = self._build_background_services()

    # ── Licensing (Milestone E) ─────────────────────────────────────────────

    def _build_license_manager(self):
        """Construct the one `LicenseManager` instance shared for this app's lifetime (also used by `SettingsUI`, via `self.license_manager`)."""
        from core.license_client.activation_client import ActivationClient
        from core.license_client.cache import LicenseCache
        from core.license_client.machine_fingerprint import MachineFingerprint
        from core.license_client.manager import LicenseManager
        from core.license_client.secure_storage import SecureStorage

        return LicenseManager(
            license_=licensing.license,
            activation_client=ActivationClient(
                base_url=config.backend_base_url(), timeout=config.backend_request_timeout()
            ),
            cache=LicenseCache(SecureStorage(), APP_DIR / "license_cache.bin"),
            fingerprint=MachineFingerprint(),
            app_dir=APP_DIR,
        )

    def _apply_effective_license_state(self):
        """
        `core.licensing.license.load()` only checks the LOCAL Ed25519
        signature -- it has no concept of the server-side grace period.
        Consulting `LicenseManager.get_effective_state()` here is what
        lets a lapsed grace period (or a detected clock rollback) gate
        modules down to FREE for this session, even though the local key
        itself is still genuinely valid. `core.licensing.license` is
        untouched by this -- `restrict_to()` is its own existing, public
        escape hatch for exactly this ("used by tests" per its docstring,
        not test-only by design).
        """
        effective = self.license_manager.get_effective_state()
        if effective.source == "free_fallback" and licensing.license.tier != "free":
            licensing.license.restrict_to(_FREE_TIER_MODULES)

    def _build_background_services(self):
        """Construct (but do not start) the daemon thread running `ValidationScheduler` + `UpdateChecker`; `run()` starts it after the tray is up."""
        from core.license_client.activation_client import ActivationClient
        from core.license_client.background import BackgroundServices
        from core.license_client.update_checker import UpdateChecker
        from core.license_client.validation_scheduler import ValidationScheduler

        # `ActivationClient` is a stateless, dumb transport (principle 2)
        # -- a second instance here (rather than reaching into
        # LicenseManager's own private one) costs nothing and keeps
        # LicenseManager's internals its own.
        activation_client = ActivationClient(
            base_url=config.backend_base_url(), timeout=config.backend_request_timeout()
        )
        scheduler = _RevalidationBridge(ValidationScheduler(self.license_manager), self.root)
        update_checker = _UpdateCheckBridge(
            UpdateChecker(activation_client, current_version=config.build_version()), self.root
        )
        return BackgroundServices([scheduler, update_checker])

    # ── Root window ────────────────────────────────────────────────────────

    def _init_root(self):
        import tkinter as tk
        from PIL import ImageTk
        self.root = tk.Tk()
        try:
            # M8: Tk's own internal scaling factor doesn't automatically
            # track the real display scale, even once the process itself
            # is marked DPI-aware (main.py's _set_dpi_awareness(), which
            # must run before this root is created) -- without this,
            # fonts/padding specified in points still render at the wrong
            # physical size. winfo_fpixels('1i') reports the real,
            # DPI-corrected pixels-per-inch once the process is aware;
            # converting that to Tk's scaling factor is the standard fix.
            self.root.tk.call("tk", "scaling", _compute_tk_scaling(self.root.winfo_fpixels("1i")))
        except Exception:
            pass
        try:
            self._icon_img = ImageTk.PhotoImage(
                file=helpers.resource_path("trackit_icon.ico"))
            self.root.iconphoto(True, self._icon_img)
        except Exception:
            pass
        self.root.title(config.build_label())
        t = theme.T()
        self.root.configure(bg=t["BG"])
        self.root.geometry("500x680")
        self.root.minsize(500, 600)
        self._restore_window_geometry()
        self.root.protocol("WM_DELETE_WINDOW", self._hide_window)

    # ── App chrome (header + tab bar) ──────────────────────────────────────

    def _build_chrome(self):
        import tkinter as tk
        t = theme.T()
        BG = t["BG"]; BG2 = t["BG2"]; BG3 = t["BG3"]
        ACCENT = t["ACCENT"]; TEXT = t["TEXT"]; MUTED = t["MUTED"]

        # Header row — store refs so _on_theme_changed can recolor everything
        self._hdr_frame = tk.Frame(self.root, bg=BG)
        self._hdr_frame.pack(fill="x", padx=24, pady=(18, 0))
        self._track_lbl = tk.Label(self._hdr_frame, text="TRACK", bg=BG, fg=ACCENT,
                 font=theme.FONT("display"))
        self._track_lbl.pack(side="left")
        self._it_lbl = tk.Label(self._hdr_frame, text="IT", bg=BG, fg=TEXT,
                 font=theme.FONT("display"))
        self._it_lbl.pack(side="left")
        ver = config.build_version()
        self._ver_lbl = tk.Label(self._hdr_frame, text=f" v{ver}", bg=BG, fg=MUTED,
                 font=theme.FONT("body"))
        self._ver_lbl.pack(side="left", pady=(6, 0))

        self._status_dot = tk.Label(self._hdr_frame, text="●", bg=BG, fg=MUTED,
                                    font=theme.FONT("subheading"))
        self._status_dot.pack(side="right")

        self._auto_badge = tk.Label(self._hdr_frame, text="AUTO", bg=ACCENT, fg=BG,
                                    font=theme.FONT("badge"), padx=4, pady=1,
                                    cursor="hand2")
        self._auto_badge.pack(side="right", padx=(0, 6))
        self._auto_badge.bind("<Button-1>",
                              lambda e: bus.emit("ui.toggle_auto"))

        # M5: tier badge -- the app's tier is otherwise only visible
        # buried in Settings' scrollable License card; this surfaces it
        # in the persistent chrome. Clicking it takes you straight to
        # that same License card, same destination a locked tab's
        # upgrade dialog offers.
        self._tier_badge = badge(
            self._hdr_frame, licensing.license.tier.upper(),
            tone=_TIER_BADGE_TONE.get(licensing.license.tier, "neutral"),
            on_click=self._go_to_license_settings)
        self._tier_badge.pack(side="right", padx=(0, 6))

        self._theme_btn = tk.Label(
            self._hdr_frame,
            text="  ☀ LIGHT  " if theme.name() == "dark" else "  ☾ DARK  ",
            bg=BG3, fg=TEXT, font=theme.FONT("button_sm"), cursor="hand2",
            padx=2, pady=2,
            highlightbackground=t["BORDER"], highlightthickness=1)
        self._theme_btn.pack(side="right", padx=(0, 8))
        self._theme_btn.bind("<Button-1>", lambda e: self._toggle_theme())

        # Tab bar
        self._tab_row = tk.Frame(self.root, bg=BG2)
        self._tab_row.pack(fill="x", pady=(10, 0))
        self._border_frame = tk.Frame(self.root, bg=t["BORDER"], height=1)
        self._border_frame.pack(fill="x")

        # Content area
        self._content = tk.Frame(self.root, bg=BG)
        self._content.pack(fill="both", expand=True)

    # ── Public API for modules ─────────────────────────────────────────────

    def add_tab(self, tab_id: str, display_name: str, frame) -> None:
        """
        Register a tab.  Called by modules in their register() method.
        tab_id       — internal key, e.g. "TRACKER"
        display_name — label shown in the button
        frame        — tk.Frame already created inside self._content
        """
        import tkinter as tk
        t = theme.T()
        b = tk.Button(
            self._tab_row, text=display_name,
            command=lambda n=tab_id: self._switch_tab(n),
            bg=t["BG2"], fg=t["MUTED"], relief="flat", bd=0,
            font=theme.FONT("button_sm"), padx=18, pady=8,
            cursor="hand2", activebackground=t["BG3"],
            activeforeground=t["TEXT"])
        b.pack(side="left")
        self._tab_btns[tab_id]   = b
        self._tab_frames[tab_id] = frame
        if tab_id not in self._tab_order:
            self._tab_order.append(tab_id)

        self._tab_order.sort(
            key=lambda x: TAB_ORDER.index(x)
            if x in TAB_ORDER
            else 999
        )

        self._repack_tab_bar()

    def _repack_tab_bar(self) -> None:
        """
        Re-pack every tab button in canonical TAB_ORDER position. Shared
        by add_tab() and _build_locked_tabs() (M5) -- once locked
        placeholders exist, self._tab_btns holds both loaded and locked
        tab ids while self._tab_order tracks only loaded/switchable ones,
        so this iterates the full canonical TAB_ORDER (checking
        membership in self._tab_btns) rather than just self._tab_order,
        to place both kinds correctly relative to each other.
        """
        for btn in self._tab_btns.values():
            btn.pack_forget()

        for tid in TAB_ORDER:
            if tid in self._tab_btns:
                self._tab_btns[tid].pack(side="left")

    def _build_locked_tabs(self) -> None:
        """
        M5: placeholder buttons for tabs whose module didn't load this
        session because the current tier doesn't include them (see
        _TAB_MIN_TIER). Startup-only, matching ModuleLoader's own
        startup-only loading -- there is no dynamic load/unload at
        runtime, so unlocking a tab after activating a higher tier still
        requires the existing restart flow (_prompt_restart()), same as
        it already does today.

        Tracked in self._tab_btns (so _on_theme_changed's recolor loop
        and _repack_tab_bar() both already handle them for free) and
        self._locked_tab_ids (so clicks route to the upgrade dialog
        instead of _switch_tab) -- deliberately NOT added to
        self._tab_order, which represents switchable/loaded tabs only.
        """
        import tkinter as tk
        t = theme.T()
        for tab_id, min_tier in _TAB_MIN_TIER.items():
            if tab_id in self._tab_btns:
                continue
            display_name = tab_id.title()
            b = tk.Button(
                self._tab_row, text=f"\U0001F512 {display_name}",
                command=lambda tid=tab_id, n=display_name: self._on_locked_tab_click(tid, n),
                bg=t["BG2"], fg=t["MUTED"], relief="flat", bd=0,
                font=theme.FONT("button_sm"), padx=18, pady=8,
                cursor="hand2", activebackground=t["BG3"],
                activeforeground=t["MUTED"])
            self._tab_btns[tab_id] = b
            self._locked_tab_ids.add(tab_id)
        self._repack_tab_bar()

    def _on_locked_tab_click(self, tab_id: str, feature_name: str) -> None:
        """
        Emits rather than shows the upgrade dialog directly -- core/app.py
        cannot import modules.settings.license_dialogs ("core never
        imports module internals"); modules/settings/ui.py subscribes to
        this event and shows show_upgrade_required_dialog() itself,
        matching the exact "update.checked" bridge pattern already
        established above for the same reason.
        """
        bus.emit(
            "nav.upgrade_required",
            tab_id=tab_id,
            feature_name=feature_name,
            tiers_text=_TAB_UNLOCK_TEXT.get(tab_id, "a higher tier"),
        )

    def _bind_nav_shortcuts(self) -> None:
        """
        M5: Ctrl+1..Ctrl+5 jump to the tab at that TAB_ORDER position --
        same shortcut on a locked tab opens the identical upgrade dialog
        a click on that tab's button would, since both route through
        _on_nav_shortcut() to the exact same handlers add_tab()'s button
        command / _build_locked_tabs()'s button command already use.
        """
        for i, tab_id in enumerate(TAB_ORDER, start=1):
            self.root.bind_all(f"<Control-Key-{i}>", lambda e, tid=tab_id: self._on_nav_shortcut(tid))

    def _on_nav_shortcut(self, tab_id: str) -> None:
        if tab_id in self._locked_tab_ids:
            self._on_locked_tab_click(tab_id, tab_id.title())
        elif tab_id in self._tab_order:
            self._switch_tab(tab_id)

    def update_status_dot(self, active: bool, paused: bool = False,
                          project: str = "", elapsed: float = 0.0) -> None:
        """Called by the tracker module to update the header dot + tray icon.

        project / elapsed are optional — when supplied the tray tooltip shows
        e.g. "Nikhil Paricreations · 1h 23m" instead of a generic string.
        """
        t = theme.T()
        col = t["ACCENT"] if active else (t["AMBER"] if paused else t["MUTED"])
        try:
            self._status_dot.config(fg=col)
        except Exception:
            pass
        # Keep tray icon in sync — green when tracking, amber when paused, grey otherwise
        try:
            if self._tray is not None:
                img = self._make_tray_icon(active=active, paused=paused)
                if img is not None:
                    self._tray.icon = img
                    if active and project:
                        dur = helpers.fmt_duration(elapsed) if elapsed > 0 else ""
                        tip = f"{project}  ·  {dur}" if dur else project
                    elif paused and project:
                        tip = f"{project}  ·  paused"
                    else:
                        tip = "TrackIt — idle"
                    self._tray.title = tip
        except Exception:
            pass

    def update_auto_badge(self, on: bool) -> None:
        """Called by the tracker module when auto mode is toggled."""
        t = theme.T()
        try:
            self._auto_badge.config(
                bg=t["ACCENT"] if on else t["MUTED"],
                fg=t["BG"] if on else t["BG3"])
        except Exception:
            pass

    # ── Tab switching ──────────────────────────────────────────────────────

    def _switch_tab(self, tab_id: str) -> None:
        import tkinter as tk
        t = theme.T()
        for tid, frame in self._tab_frames.items():
            frame.pack_forget()
            if tid in self._tab_btns:
                self._tab_btns[tid].config(fg=t["MUTED"], bg=t["BG2"])
        if tab_id in self._tab_frames:
            self._tab_frames[tab_id].pack(fill="both", expand=True)
            if tab_id in self._tab_btns:
                self._tab_btns[tab_id].config(fg=t["ACCENT"], bg=t["BG3"])
        self._active_tab = tab_id
        bus.emit("app.tab_switched", tab_name=tab_id)

    # ── Commercial surface (M5) ──────────────────────────────────────────────

    def _go_to_license_settings(self) -> None:
        """
        Switches to Settings and scrolls/focuses its License card --
        shared destination for the header tier badge and every locked
        tab's upgrade dialog. Reaches the running SettingsUI instance
        via the registry (the documented cross-module query mechanism,
        per core/registry.py's own docstring) rather than importing
        modules.settings.ui directly, keeping "core never imports
        module internals" intact at import time.
        """
        self._switch_tab("SETTINGS")
        mod = registry.get("settings")
        if mod is not None and getattr(mod, "_ui", None) is not None:
            mod._ui.focus_license_card()

    def _on_license_changed(self, tier: str | None = None, **kwargs) -> None:
        """Keep the header tier badge in sync after activate/remove."""
        if tier is None:
            return
        t = theme.T()
        tone = _TIER_BADGE_TONE.get(tier, "neutral")
        color = t.get(_TONE_COLOR_KEYS.get(tone, "MUTED"), t["MUTED"])
        try:
            self._tier_badge.config(text=tier.upper(), fg=color)
        except Exception:
            pass

    # ── Theme ──────────────────────────────────────────────────────────────

    def _toggle_theme(self) -> None:
        new = "light" if theme.name() == "dark" else "dark"
        theme.set_theme(new)
        try:
            d = db.load_data()
            d.setdefault("settings", {})["theme"] = new
            db.save_data(d)
        except Exception:
            pass

    def _on_theme_changed(self, theme_name: str) -> None:
        """Recolor every chrome widget when theme switches."""
        t = theme.T()
        BG = t["BG"]; BG2 = t["BG2"]; BG3 = t["BG3"]
        ACCENT = t["ACCENT"]; TEXT = t["TEXT"]; MUTED = t["MUTED"]
        try:
            self.root.configure(bg=BG)
            self._hdr_frame.configure(bg=BG)
            self._track_lbl.configure(bg=BG, fg=ACCENT)
            self._it_lbl.configure(bg=BG, fg=TEXT)
            self._ver_lbl.configure(bg=BG, fg=MUTED)
            self._status_dot.configure(bg=BG)
            self._auto_badge.configure(bg=ACCENT, fg=BG)
            tier_tone = _TIER_BADGE_TONE.get(licensing.license.tier, "neutral")
            self._tier_badge.configure(
                bg=BG, fg=t.get(_TONE_COLOR_KEYS.get(tier_tone, "MUTED"), MUTED))
            self._theme_btn.configure(
                text="  ☀ LIGHT  " if theme_name == "dark" else "  ☾ DARK  ",
                bg=BG3, fg=TEXT, highlightbackground=t["BORDER"])
            self._tab_row.configure(bg=BG2)
            self._border_frame.configure(bg=t["BORDER"])
            self._content.configure(bg=BG)
            # Recolor all tab buttons
            for tid, btn in self._tab_btns.items():
                if tid == self._active_tab:
                    btn.configure(fg=ACCENT, bg=BG3,
                                  activebackground=BG3, activeforeground=ACCENT)
                else:
                    btn.configure(fg=MUTED, bg=BG2,
                                  activebackground=BG3, activeforeground=TEXT)
        except Exception:
            pass

    # ── Window management ──────────────────────────────────────────────────

    def _restore_window_geometry(self) -> None:
        """Called once from _init_root(), after the default geometry is set, so an invalid/missing saved value just keeps that default."""
        try:
            geom = db.load_data().get("settings", {}).get("window_geometry")
        except Exception:
            return
        if not geom:
            return
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        if _validate_geometry(geom, screen_w, screen_h):
            try:
                self.root.geometry(geom)
            except Exception:
                pass

    def _save_window_geometry(self) -> None:
        """Called from both _hide_window() and quit() -- the two points the visible window's lifecycle ends."""
        try:
            geom = self.root.geometry()
            d = db.load_data()
            d.setdefault("settings", {})["window_geometry"] = geom
            db.save_data(d)
        except Exception:
            pass

    def _hide_window(self):
        self._save_window_geometry()
        self.root.withdraw()

    def _show_window(self):
        self.root.deiconify()
        self.root.lift()

    def quit(self):
        """Stop background services (bounded wait, never blocks exit indefinitely), then tear down the app."""
        self._save_window_geometry()
        try:
            self.background_services.stop(timeout=2.0)
        except Exception:
            pass
        bus.emit("app.quit")
        bus.clear_all()
        try:
            self.root.destroy()
        except Exception:
            pass

    # ── System tray ────────────────────────────────────────────────────────

    def _make_tray_icon(self, active: bool = False, paused: bool = False):
        """Return a PIL Image for the tray icon.

        green  (200, 241,  53) — actively tracking
        amber  (232, 160,  32) — project open but paused / idle
        grey   (107, 107, 122) — not tracking
        """
        try:
            from PIL import Image, ImageDraw
            img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
            d   = ImageDraw.Draw(img)
            col = ((200, 241, 53) if active
                   else ((232, 160, 32) if paused else (107, 107, 122)))
            d.ellipse([4, 4, 60, 60], fill=col)
            return img
        except Exception:
            return None

    def _setup_tray(self):
        try:
            from pystray import Icon, Menu, MenuItem

            menu = Menu(
                MenuItem("Open TrackIt",
                         lambda *_: self.root.after(0, self._show_window),
                         default=True),
                MenuItem("Quit",
                         lambda *_: self.root.after(0, self.quit)))
            self._tray = Icon(
                "TrackIt",
                self._make_tray_icon(False),
                "TrackIt",
                menu)
            threading.Thread(target=self._tray.run, daemon=True).start()
        except Exception:
            self._tray = None

    # ── Main entry point ───────────────────────────────────────────────────

    def run(self):
        self._setup_tray()
        self.background_services.start()
        if self._first_run_ever:
            # M6: small fixed delay so the onboarding dialog never competes
            # with the window's first paint -- same principle already used
            # for BackgroundServices' first tick.
            self.root.after(400, lambda: onboarding.start(self))
        self.root.mainloop()


# ── Entry point ────────────────────────────────────────────────────────────

def main():
    try:
        import winreg
        import win32gui
        import psutil
    except ImportError:
        print("Run:  py -m pip install -r requirements.txt")
        sys.exit(1)
    TrackItApp().run()


if __name__ == "__main__":
    main()

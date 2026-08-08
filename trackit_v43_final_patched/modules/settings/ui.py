"""modules/settings/ui.py — Settings tab UI."""
import sys
import threading
import tkinter as tk

from core.shared.events import bus
from core.shared import database as db, theme
from core.shared.helpers import mk_btn, is_startup_enabled, set_startup, bind_mousewheel, send_toast
from core.shared.logging import log
from core.shared.message_dialog import alert, confirm
from core.shared.spinner import spinner
from core.shared.theme import FONT, SPACE
from core.license_client.errors import ActivationError, ActivationRequiresConnectivityError
from core import config as _config
from core.licensing import license as _license


# Popular creative apps NOT in the built-in CREATIVE_EXES allowlist, offered as
# one-click suggestions in the Auto-Tracked Apps editor. Kept conservative to
# stable, single-word process names; the running-apps picker is the sure way to
# get an exact exe for anything not here. (friendly_name, exe)
_CURATED_TRACK_APPS = [
    ("Krita", "krita.exe"),
    ("Clip Studio Paint", "clipstudiopaint.exe"),
    ("Inkscape", "inkscape.exe"),
    ("Aseprite", "aseprite.exe"),
    ("Paint.NET", "paintdotnet.exe"),
    ("Rhino", "rhino.exe"),
    ("SketchUp", "sketchup.exe"),
    ("ZBrush", "zbrush.exe"),
    ("Unity", "unity.exe"),
    ("Unreal Engine", "unrealeditor.exe"),
]


class SettingsUI:
    def __init__(self, app):
        self._app   = app
        self._frame = None
        self._clients_collapsed = False   # persists across rebuilds
        self._settings_canvas   = None
        self._settings_inner    = None
        self._clients_hdr_row   = None
        # Milestone E: the shared instance core/app.py's bootstrap now
        # constructs and owns -- Milestone D's standalone construction
        # here was explicitly temporary (core/app.py wiring was always
        # planned for this milestone), and using two separate
        # LicenseManager instances against the same cache file would mean
        # two independent locks that don't coordinate with each other.
        self._license_manager = app.license_manager
        self._banner_lbl = None  # reassigned each _build_content() run; see _refresh_banner()
        # M5: both reassigned each _build_content() run, same as _banner_lbl
        # above; see focus_license_card().
        self._license_section_lbl = None
        self._key_entry = None
        # Milestone G: guards against a second mandatory-update dialog
        # stacking on top of one already open (e.g. two checks landing
        # close together during manual testing with a shortened interval).
        self._mandatory_update_dialog_open = False

    def build(self, parent) -> tk.Frame:
        t = theme.T()
        self._frame = tk.Frame(parent, bg=t["BG"])
        self._build_content()
        bus.on("app.theme_changed", self._on_theme_changed)
        bus.on("license.revalidated", self._on_license_revalidated)
        bus.on("update.checked", self._on_update_checked)
        bus.on("nav.upgrade_required", self._on_upgrade_required)
        return self._frame

    def _on_theme_changed(self, theme_name=None, **kwargs):
        try: self._app.root.after(0, self._rebuild_theme)
        except Exception: pass

    def _on_license_revalidated(self, state=None, **kwargs):
        """
        `core/app.py`'s `_RevalidationBridge` already marshals this event
        onto the Tk thread before emitting it, but re-hopping via
        `root.after` here too is free and keeps this handler safe even if
        something else ever emits the same event from a different thread
        -- same defensive style as `_on_theme_changed` above.
        """
        try: self._app.root.after(0, self._refresh_banner)
        except Exception: pass

    def _refresh_banner(self):
        """
        Re-renders the License card's health banner from
        `LicenseManager.get_banner_state()` -- the UI does no threshold
        math or state interpretation of its own, just a level->color
        lookup and a label update.
        """
        if self._banner_lbl is None:
            return
        t = theme.T()
        colors = {
            "healthy": t["ACCENT"],
            "offline_cached": t["AMBER"],
            "grace": t["AMBER"],
            "expired": t["RED"],
            "revoked": t["RED"],
            "activation_required": t["MUTED"],
        }
        try:
            banner = self._license_manager.get_banner_state()
            self._banner_lbl.config(text=banner.message, fg=colors.get(banner.level, t["MUTED"]))
        except Exception:
            pass

    def focus_license_card(self) -> None:
        """
        M5: scroll the Settings tab's canvas so the License card is
        visible, and focus the license-key entry -- called by
        core/app.py after switching to this tab, from both the header
        tier badge and the locked-tab upgrade dialog's "Go to Settings"
        action. `core/app.py` never reaches into this module's widgets
        directly (this is the one public entrypoint it calls, via the
        registered module instance, matching how every other
        core-to-module boundary in this app already works).

        Same scroll-to-fraction technique `_toggle_clients_section()`
        already uses for the Clients section -- silently does nothing if
        called before this tab has ever been built (defensive, though in
        practice core/app.py only calls this after `_switch_tab`, by
        which point every tab's `build()` has already run once).
        """
        if self._license_section_lbl is None or self._settings_canvas is None:
            return
        try:
            self._settings_inner.update_idletasks()
            total_h  = max(self._settings_inner.winfo_height(), 1)
            target_y = self._license_section_lbl.winfo_y()
            frac     = max(0.0, (target_y - 12) / total_h)
            self._settings_canvas.yview_moveto(frac)
            if self._key_entry is not None:
                self._key_entry.focus_set()
        except Exception:
            pass

    def _on_upgrade_required(self, tab_id=None, feature_name=None, tiers_text=None, **kwargs):
        """
        M5: a locked tab (or its keyboard shortcut) was clicked in
        core/app.py, which can't show this dialog itself ("core never
        imports module internals") -- it emits this event instead, and
        this module (which already legitimately imports
        modules.settings.license_dialogs) reacts and shows it, same bus-
        emit-and-react pattern _on_update_checked() below already uses
        for _UpdateCheckBridge.
        """
        from modules.settings.license_dialogs import show_upgrade_required_dialog

        def _go_to_license():
            self._app._switch_tab("SETTINGS")
            self.focus_license_card()

        show_upgrade_required_dialog(
            self._app.root, theme.T(), feature_name, tiers_text,
            on_go_to_settings=_go_to_license,
        )

    def _on_update_checked(self, status=None, **kwargs):
        """
        `core/app.py`'s `_UpdateCheckBridge` already marshals this event
        onto the Tk thread before emitting it; re-hopping via `root.after`
        here too is free and matches every other handler's defensive style.
        """
        try: self._app.root.after(0, lambda: self._handle_update_status(status))
        except Exception: pass

    def _handle_update_status(self, status):
        """
        Purely a level -> action mapping -- the actual decision (mandatory
        vs. optional vs. none) was already made by `UpdateChecker`; this
        just renders the outcome, the same division of responsibility
        `_refresh_banner()` uses for license state.
        """
        if status is None or status.kind == "none":
            return

        from modules.settings import strings

        current = _config.build_version()
        latest = status.latest.version if status.latest else "?"

        if status.kind == "mandatory":
            if self._mandatory_update_dialog_open:
                return
            from modules.settings.update_dialogs import show_mandatory_update_dialog

            def _on_close():
                self._mandatory_update_dialog_open = False

            self._mandatory_update_dialog_open = True
            show_mandatory_update_dialog(
                self._app.root, theme.T(),
                current_version=current, latest_version=latest,
                download_url=status.latest.download_url if status.latest else None,
                on_close=_on_close,
            )
        elif status.kind == "optional":
            send_toast(
                strings.OPTIONAL_UPDATE_TOAST_TITLE,
                strings.OPTIONAL_UPDATE_TOAST_BODY.format(current=current, latest=latest),
            )

    def _rebuild_theme(self):
        t = theme.T()
        self._frame.config(bg=t["BG"])
        for w in self._frame.winfo_children():
            w.destroy()
        self._build_content()

    def _open_running_apps_picker(self, t, is_disabled, on_pick, on_close):
        """Modal list of apps with a visible window right now. `is_disabled(exe)`
        returns a reason string if the app can't be added (already tracked /
        browser / already in list) or "" if it can. `on_pick(exe)` adds it and
        returns True on success. `on_close()` refreshes the parent section."""
        from core.shared import window as _window

        BG = t["BG"]; BG2 = t["BG2"]; BG3 = t["BG3"]
        ACCENT = t["ACCENT"]; TEXT = t["TEXT"]; MUTED = t["MUTED"]; BORDER = t["BORDER"]

        win = tk.Toplevel(self._app.root)
        win.title("Pick from open apps")
        win.configure(bg=BG)
        win.resizable(False, False)
        win.transient(self._app.root)
        win.attributes("-topmost", True)
        sw = win.winfo_screenwidth(); sh = win.winfo_screenheight()
        win.geometry(f"420x480+{(sw-420)//2}+{(sh-480)//2}")
        win.grab_set()

        def _close():
            try: win.grab_release()
            except Exception: pass
            win.destroy()
            on_close()
        win.bind("<Escape>", lambda e: _close())
        win.protocol("WM_DELETE_WINDOW", _close)

        tk.Label(win, text="Apps you have open now", bg=BG, fg=TEXT,
                 font=FONT("heading")).pack(anchor="w", padx=18, pady=(16, 2))
        tk.Label(win, text="Open the app you want to track, then pick it here — "
                           "the exact .exe is filled in for you.",
                 bg=BG, fg=MUTED, font=FONT("caption"), justify="left",
                 wraplength=384).pack(anchor="w", padx=18, pady=(0, 10))

        search_var = tk.StringVar()
        se = tk.Entry(win, textvariable=search_var, bg=BG3, fg=TEXT,
                      insertbackground=TEXT, relief="flat", font=FONT("body"),
                      highlightbackground=BORDER, highlightthickness=1)
        se.pack(fill="x", padx=18, ipady=4)
        se.insert(0, ""); se.focus_set()

        # Scrollable list
        list_wrap = tk.Frame(win, bg=BG)
        list_wrap.pack(fill="both", expand=True, padx=18, pady=(10, 0))
        canv = tk.Canvas(list_wrap, bg=BG, highlightthickness=0)
        sb = tk.Scrollbar(list_wrap, orient="vertical", command=canv.yview)
        canv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        canv.pack(side="left", fill="both", expand=True)
        inner = tk.Frame(canv, bg=BG)
        cw = canv.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e: canv.configure(scrollregion=canv.bbox("all")))
        canv.bind("<Configure>", lambda e: canv.itemconfig(cw, width=e.width))
        try:
            bind_mousewheel(canv, inner)
        except Exception:
            pass

        apps = _window.list_running_windowed_apps()

        def _draw(filter_text=""):
            for w in inner.winfo_children():
                w.destroy()
            ft = filter_text.strip().lower()
            shown = [a for a in apps if ft in a] if ft else apps
            if not apps:
                tk.Label(inner, text="Couldn't read running apps.\n"
                                     "Type the .exe name manually instead.",
                         bg=BG, fg=MUTED, font=FONT("body"),
                         justify="left").pack(anchor="w", pady=8)
                return
            if not shown:
                tk.Label(inner, text="No open apps match that.", bg=BG, fg=MUTED,
                         font=FONT("body")).pack(anchor="w", pady=8)
                return
            for exe in shown:
                reason = is_disabled(exe)
                row = tk.Frame(inner, bg=BG3, highlightbackground=BORDER,
                               highlightthickness=1)
                row.pack(fill="x", pady=2)
                tk.Label(row, text=f"  {exe}", bg=BG3,
                         fg=(MUTED if reason else TEXT),
                         font=FONT("mono")).pack(side="left", pady=4)
                if reason:
                    tk.Label(row, text=f"{reason} ", bg=BG3, fg=MUTED,
                             font=FONT("micro")).pack(side="right")
                else:
                    def _pick(e=None, x=exe, r=row):
                        if on_pick(x):
                            for c in r.winfo_children():
                                c.destroy()
                            tk.Label(r, text=f"  {x}", bg=BG3, fg=MUTED,
                                     font=FONT("mono")).pack(side="left", pady=4)
                            tk.Label(r, text="✓ added ", bg=BG3, fg=ACCENT,
                                     font=FONT("badge")).pack(side="right")
                    add = tk.Label(row, text="＋ add ", bg=BG3, fg=ACCENT,
                                   font=FONT("badge"), cursor="hand2")
                    add.pack(side="right")
                    add.bind("<Button-1>", _pick)
                    row.bind("<Button-1>", _pick)

        search_var.trace_add("write", lambda *a: _draw(search_var.get()))
        _draw()

        mk_btn(win, "Done", _close, accent=True).pack(pady=14)

    # ── Auto-tracked apps section (Studio/Pro) ─────────────────────────────
    def _build_tracked_apps_section(self, f, t):
        """Settings section that extends the global auto-detect allowlist.

        Free tier sees a locked upsell card. Studio/Pro get an unlock → edit →
        lock-and-apply flow: while 'unlocked' the user adds/removes .exe entries;
        'Lock & Apply' persists them and pushes them live into the tracker's
        allowlist (window.set_custom_tracked_apps) with no restart needed.
        """
        from core.shared import window as _window

        BG = t["BG"]; BG2 = t["BG2"]; BG3 = t["BG3"]
        ACCENT = t["ACCENT"]; TEXT = t["TEXT"]; MUTED = t["MUTED"]
        BORDER = t["BORDER"]; RED = t.get("RED", "#e06c6c")

        tk.Label(f, text="AUTO-TRACKED APPS", bg=BG, fg=MUTED,
                 font=FONT("caption")).pack(anchor="w", padx=24, pady=(8, 6))

        card = tk.Frame(f, bg=BG2, highlightbackground=BORDER, highlightthickness=1)
        card.pack(fill="x", padx=24, pady=(0, 8))
        body = tk.Frame(card, bg=BG2)
        body.pack(fill="x", padx=16, pady=14)

        # ── Free tier: locked upsell, no editing ──────────────────────────
        # Gate on "any paid tier" rather than a hard-coded ("studio","pro")
        # pair, so a future enterprise tier inherits the feature automatically.
        if _license.tier == "free":
            tk.Label(body, text="🔒  Custom tracked apps",
                     bg=BG2, fg=TEXT, font=FONT("body_bold")).pack(anchor="w")
            tk.Label(body,
                     text="Add your own apps to auto-detection.\n"
                          "Available on Studio and Pro.",
                     bg=BG2, fg=MUTED, font=FONT("caption"),
                     justify="left").pack(anchor="w", pady=(4, 0))
            return

        # ── Studio/Pro: editable ──────────────────────────────────────────
        # Working copy of the list; only written to disk on Lock & Apply.
        if not hasattr(self, "_ta_editing"):
            self._ta_editing = False
        d = db.load_data()
        saved = d.get("settings", {}).get("custom_tracked_apps", [])
        if not self._ta_editing:
            self._ta_working = list(saved)

        def _persist_and_apply():
            data = db.load_data()
            data.setdefault("settings", {})["custom_tracked_apps"] = list(self._ta_working)
            db.save_data(data)
            _window.set_custom_tracked_apps(self._ta_working)   # live, no restart
            bus.emit("settings.tracked_apps_changed",
                     apps=list(self._ta_working))

        def _add_exe(raw, *, silent=False) -> bool:
            """Validate + append one exe to the working list. Returns True on
            success. Shared by the text entry, the running-apps picker, and the
            curated suggestions. `silent` suppresses the info popups (used by
            the picker/curated pills, which show state inline instead)."""
            raw = _window._normalise_exe(raw)
            if not raw:
                return False
            # Browsers match too many windows to auto-track globally — the
            # tracker deliberately requires a title keyword for them.
            if _window.is_browser_exe(raw):
                if not silent:
                    alert(
                        self._app.root,
                        title="Use a keyword instead",
                        message=(f"'{raw}' is a web browser.\n\n"
                                 "Browsers open too many windows to auto-track globally.\n"
                                 "Add it to a specific project instead (Tracker → project →\n"
                                 "Apps) together with a Title Keyword."),
                    )
                return False
            # Already covered by the built-in defaults (built-in list only —
            # not apps the user added earlier this session).
            if _window.is_default_tracked_exe(raw):
                if not silent:
                    alert(self._app.root, title="Already tracked",
                          message=f"'{raw}' is already auto-tracked by default.")
                return False
            if raw in self._ta_working:
                if not silent:
                    alert(self._app.root, title="Already added",
                          message=f"'{raw}' is already in your list.")
                return False
            self._ta_working.append(raw)
            return True

        def _add_app(entry_var):
            if _add_exe(entry_var.get()):
                _render()
            entry_var.set("")

        def _remove_app(exe):
            self._ta_working = [a for a in self._ta_working if a != exe]
            _render()

        def _unlock():
            self._ta_editing = True
            # Re-read from disk so a prior Apply in this same view isn't stale.
            fresh = db.load_data().get("settings", {}).get("custom_tracked_apps", [])
            self._ta_working = list(fresh)
            _render()

        def _lock_and_apply():
            _persist_and_apply()
            self._ta_editing = False
            _render()
            alert(
                self._app.root,
                title="Applied",
                message=(f"{len(self._ta_working)} custom app"
                         f"{'s' if len(self._ta_working) != 1 else ''} now auto-tracked."),
            )

        def _cancel():
            self._ta_editing = False
            fresh = db.load_data().get("settings", {}).get("custom_tracked_apps", [])
            self._ta_working = list(fresh)
            _render()

        def _render():
            for w in body.winfo_children():
                w.destroy()

            hdr = tk.Frame(body, bg=BG2)
            hdr.pack(fill="x")

            # Reserve the button column FIRST so the expanding text on the left
            # wraps/shrinks into the remaining space instead of clipping the
            # buttons when the window narrows (same pattern as Invoice Details).
            btns = tk.Frame(hdr, bg=BG2)
            btns.pack(side="right")
            if not self._ta_editing:
                mk_btn(btns, "Unlock to Edit", _unlock, small=True).pack()
            else:
                mk_btn(btns, "Lock & Apply", _lock_and_apply,
                       accent=True, small=True).pack(side="left", padx=(0, 6))
                mk_btn(btns, "Cancel", _cancel, small=True).pack(side="left")

            lft = tk.Frame(hdr, bg=BG2)
            lft.pack(side="left", fill="x", expand=True, padx=(0, 12))
            tk.Label(lft, text="Custom tracked apps", bg=BG2, fg=TEXT,
                     font=FONT("body_bold")).pack(anchor="w")
            _ta_sub = tk.Label(
                lft,
                text="Extra apps to auto-detect. The Adobe suite, Resolve, "
                     "Blender, Maya, the major DAWs & more are built in.",
                bg=BG2, fg=MUTED, font=FONT("caption"),
                justify="left", wraplength=320)
            _ta_sub.pack(anchor="w")
            lft.bind("<Configure>",
                     lambda e, lbl=_ta_sub:
                     lbl.config(wraplength=max(e.width - 10, 120)))

            # Add row (edit mode only)
            if self._ta_editing:
                add_row = tk.Frame(body, bg=BG2)
                add_row.pack(fill="x", pady=(12, 4))
                _entry_var = tk.StringVar()
                ent = tk.Entry(add_row, textvariable=_entry_var,
                               bg=BG3, fg=TEXT, insertbackground=TEXT,
                               relief="flat", font=FONT("body"),
                               highlightbackground=BORDER, highlightthickness=1)
                ent.pack(side="left", fill="x", expand=True, ipady=4, padx=(0, 6))
                ent.bind("<Return>", lambda e: _add_app(_entry_var))
                tk.Label(add_row, text="e.g. clipstudiopaint.exe", bg=BG2,
                         fg=MUTED, font=FONT("micro")).pack(
                             side="left", padx=(0, 6))
                mk_btn(add_row, "Add", lambda: _add_app(_entry_var),
                       small=True).pack(side="left")

                # Reason an exe can't be added (shared by picker + pills).
                def _reason(exe):
                    e = _window._normalise_exe(exe)
                    if _window.is_browser_exe(e):        return "browser"
                    if _window.is_default_tracked_exe(e): return "built-in"
                    if e in self._ta_working:            return "added"
                    return ""

                # Primary path: pick from apps that are open right now.
                pick_row = tk.Frame(body, bg=BG2)
                pick_row.pack(fill="x", pady=(2, 2))
                tk.Label(pick_row, text="…or ", bg=BG2, fg=MUTED,
                         font=FONT("caption")).pack(side="left")
                mk_btn(pick_row, "＋ Pick from open apps",
                       lambda: self._open_running_apps_picker(
                           t, _reason,
                           lambda x: _add_exe(x, silent=True),
                           _render),
                       small=True).pack(side="left")

                # Curated suggestions — popular apps not built in. 3 per row.
                tk.Label(body, text="Popular apps:", bg=BG2, fg=MUTED,
                         font=FONT("caption")).pack(anchor="w", pady=(10, 2))
                sugg = tk.Frame(body, bg=BG2)
                sugg.pack(fill="x")
                _prow = None
                for _i, (_name, _exe) in enumerate(_CURATED_TRACK_APPS):
                    if _i % 3 == 0:
                        _prow = tk.Frame(sugg, bg=BG2)
                        _prow.pack(fill="x", pady=1)
                    _rsn = _reason(_exe)
                    if _rsn:
                        tk.Label(_prow, text=f" {_name} · {_rsn} ", bg=BG3,
                                 fg=MUTED, font=FONT("caption"),
                                 highlightbackground=BORDER, highlightthickness=1
                                 ).pack(side="left", padx=(0, 4), pady=1)
                    else:
                        pill = tk.Label(_prow, text=f" ＋ {_name} ", bg=BG3,
                                        fg=ACCENT, font=FONT("caption"),
                                        cursor="hand2",
                                        highlightbackground=BORDER,
                                        highlightthickness=1)
                        pill.pack(side="left", padx=(0, 4), pady=1)
                        pill.bind("<Button-1>",
                                  lambda e, x=_exe: (_add_exe(x, silent=True), _render()))

            # Current list
            lst = tk.Frame(body, bg=BG2)
            lst.pack(fill="x", pady=(8, 0))
            if not self._ta_working:
                tk.Label(lst, text="No custom apps yet."
                              + (" Type an .exe above to add one."
                                 if self._ta_editing else ""),
                         bg=BG2, fg=MUTED, font=FONT("caption")).pack(anchor="w")
            else:
                for exe in self._ta_working:
                    row = tk.Frame(lst, bg=BG3, highlightbackground=BORDER,
                                   highlightthickness=1)
                    row.pack(fill="x", pady=2)
                    tk.Label(row, text=f"  {exe}", bg=BG3, fg=ACCENT,
                             font=FONT("mono")).pack(side="left", pady=3)
                    if self._ta_editing:
                        x = tk.Label(row, text="✕ ", bg=BG3, fg=RED,
                                     font=FONT("button_sm"), cursor="hand2")
                        x.pack(side="right", padx=(0, 6))
                        x.bind("<Button-1>", lambda e, a=exe: _remove_app(a))

        _render()

    def _build_content(self):
        t  = theme.T()
        BG = t["BG"]; BG2 = t["BG2"]; BG3 = t["BG3"]
        ACCENT = t["ACCENT"]; TEXT = t["TEXT"]; MUTED = t["MUTED"]; BORDER = t["BORDER"]

        # Scrollable container
        _sc = tk.Canvas(self._frame, bg=BG, highlightthickness=0)
        _sb = tk.Scrollbar(self._frame, orient="vertical", command=_sc.yview)
        _sc.configure(yscrollcommand=_sb.set)
        _sb.pack(side="right", fill="y")
        _sc.pack(side="left", fill="both", expand=True)
        _inner = tk.Frame(_sc, bg=BG)
        self._settings_canvas = _sc
        self._settings_inner  = _inner
        _scw = _sc.create_window((0, 0), window=_inner, anchor="nw")
        _inner.bind("<Configure>",
                    lambda e: _sc.configure(scrollregion=_sc.bbox("all")))
        _sc.bind("<Configure>",
                 lambda e: _sc.itemconfig(_scw, width=e.width))
        self._settings_propagate = bind_mousewheel(_sc, _inner)

        f = _inner   # alias for convenience

        tk.Label(f, text="SETTINGS", bg=BG, fg=MUTED,
                 font=FONT("caption")).pack(anchor="w", padx=24, pady=(18, 10))

        def card(title, subtitle):
            c = tk.Frame(f, bg=BG2, highlightbackground=BORDER,
                         highlightthickness=1)
            c.pack(fill="x", padx=24, pady=(0, 8))
            inn = tk.Frame(c, bg=BG2)
            inn.pack(fill="x", padx=16, pady=14)
            lft = tk.Frame(inn, bg=BG2)
            lft.pack(side="left", fill="x", expand=True)
            tk.Label(lft, text=title, bg=BG2, fg=TEXT,
                     font=FONT("body_bold")).pack(anchor="w")
            sub_lbl = tk.Label(lft, text=subtitle, bg=BG2, fg=MUTED,
                               font=FONT("caption"), wraplength=300, justify="left")
            sub_lbl.pack(anchor="w")
            lft.bind("<Configure>",
                     lambda e, lbl=sub_lbl:
                     lbl.config(wraplength=max(e.width - 120, 80)))
            rgt = tk.Frame(inn, bg=BG2)
            rgt.pack(side="right")
            return rgt

        # ── Auto-detect ────────────────────────────────────────────────
        rgt1 = card("Auto-detect mode",
                    "Detect new creative project files automatically")
        self._auto_var = tk.BooleanVar(value=True)
        try:
            d = db.load_data()
            self._auto_var.set(d.get("settings", {}).get("auto_mode", True))
        except Exception:
            pass
        tk.Checkbutton(rgt1, variable=self._auto_var,
                       command=lambda: bus.emit("ui.toggle_auto"),
                       bg=BG2, fg=ACCENT, selectcolor=BG3,
                       activebackground=BG2, cursor="hand2",
                       relief="flat", bd=0).pack()

        # ── Inactivity timeout ─────────────────────────────────────────
        rgt2 = card("Inactivity timeout",
                    "Seconds of no input before timer pauses")
        from modules.tracker.services import INACTIVITY_TIMEOUT
        self._timeout_var = tk.StringVar(value=str(INACTIVITY_TIMEOUT))
        tk.Entry(rgt2, textvariable=self._timeout_var, width=5,
                 bg=BG3, fg=TEXT, insertbackground=TEXT, relief="flat",
                 font=FONT("mono_data"), justify="center",
                 highlightbackground=BORDER, highlightthickness=1).pack(
                     side="left", ipady=4, padx=(0, 6))
        tk.Label(rgt2, text="sec", bg=BG2, fg=MUTED,
                 font=FONT("caption")).pack(side="left")

        def apply_timeout():
            try:
                v = int(self._timeout_var.get())
                assert v >= 5
                bus.emit("settings.inactivity_timeout_changed", seconds=v)
                alert(self._app.root, title="Saved", message=f"Timeout set to {v}s.")
            except Exception:
                alert(self._app.root, title="Error", message="Enter a number ≥ 5.", tone="danger")

        mk_btn(rgt2, "Apply", apply_timeout, small=True).pack(
            side="left", padx=(6, 0))

        # ── Startup ────────────────────────────────────────────────────
        rgt3 = card("Launch at Windows startup",
                    "Auto-start when you log in (exe only)")
        self._startup_var = tk.BooleanVar(value=is_startup_enabled())
        def toggle_startup():
            if not getattr(sys, "frozen", False):
                alert(self._app.root, title="Startup",
                      message="Only works when running as TrackIt.exe.\n"
                              "Build the exe first, then enable this.")
                self._startup_var.set(False)
                return
            set_startup(self._startup_var.get())
        tk.Checkbutton(rgt3, variable=self._startup_var,
                       command=toggle_startup,
                       bg=BG2, fg=ACCENT, selectcolor=BG3,
                       activebackground=BG2, cursor="hand2",
                       relief="flat", bd=0).pack()

        # ── Never-ask list ─────────────────────────────────────────────
        rgt4 = card("Suppressed auto-detect projects",
                    "Projects you clicked 'Never Ask' on")
        def refresh_count():
            d = db.load_data()
            n = len(d.get("never_ask", []))
            _na_lbl.config(
                text=f"{n} project{'s' if n != 1 else ''} suppressed"
                     if n else "None suppressed")
        _na_lbl = tk.Label(rgt4, text="", bg=BG2, fg=MUTED,
                           font=FONT("body"), anchor="e")
        _na_lbl.pack(anchor="e", pady=(0, 4))
        refresh_count()
        def clear_never_ask():
            def _do_clear():
                d = db.load_data()
                d["never_ask"] = []
                db.save_data(d)
                bus.emit("settings.never_ask_cleared")
                refresh_count()

            confirm(
                self._app.root,
                title="Clear list",
                message="Reset suppressed list?\n\n"
                        "TrackIt will ask again next time these projects are open.",
                confirm_label="Clear List",
                on_confirm=_do_clear,
            )
        mk_btn(rgt4, "Clear list", clear_never_ask,
               danger=True, small=True).pack(anchor="e")

        # ── Auto-tracked apps (Studio/Pro) ─────────────────────────────
        self._build_tracked_apps_section(f, t)

        # ── Invoice details — only shown when license permits invoices ──
        # Collapsed into a one-line summary card with an "Edit Details"
        # button that opens a modal — avoids a 7-field wall taking up
        # most of the Settings tab on every load.
        if _license.has("invoices"):
            tk.Label(f, text="INVOICE DETAILS", bg=BG, fg=MUTED,
                     font=FONT("caption")).pack(anchor="w", padx=24, pady=(8, 6))
            inv_card = tk.Frame(f, bg=BG2, highlightbackground=BORDER,
                                highlightthickness=1)
            inv_card.pack(fill="x", padx=24, pady=(0, 8))
            inv_summary_row = tk.Frame(inv_card, bg=BG2)
            inv_summary_row.pack(fill="x", padx=16, pady=14)

            _inv_edit_btn_holder = tk.Frame(inv_summary_row, bg=BG2)
            _inv_edit_btn_holder.pack(side="right")   # reserve space FIRST

            inv_left = tk.Frame(inv_summary_row, bg=BG2)
            inv_left.pack(side="left", fill="x", expand=True, padx=(0, 12))
            _inv_name_lbl = tk.Label(inv_left, text="", bg=BG2, fg=TEXT,
                                     font=FONT("body_bold"))
            _inv_name_lbl.pack(anchor="w")
            _inv_sub_lbl = tk.Label(inv_left, text="", bg=BG2, fg=MUTED,
                                    font=FONT("caption"), wraplength=300,
                                    justify="left")
            _inv_sub_lbl.pack(anchor="w")
            inv_left.bind(
                "<Configure>",
                lambda e, lbl=_inv_sub_lbl:
                lbl.config(wraplength=max(e.width - 10, 80)))

            field_defs = [
                ("your_name",     "Your Name / Business"),
                ("your_email",    "Email"),
                ("your_phone",    "Phone"),
                ("your_address",  "Address"),
                ("gst_number",    "GST Number  (optional)"),
                ("bank_details",  "Bank / UPI  (for payment terms)"),
                ("invoice_terms", "Payment Terms  (e.g. Due within 7 days)"),
            ]

            def _refresh_inv_summary():
                d = db.load_data().get("invoice_details", {})
                name = d.get("your_name", "").strip()
                email = d.get("your_email", "").strip()
                filled = sum(1 for k, _ in field_defs if d.get(k, "").strip())
                _inv_name_lbl.config(text=name if name else "Not set up yet")
                _inv_sub_lbl.config(
                    text=(f"{email}  ·  {filled}/{len(field_defs)} fields filled"
                          if name else
                          "Add your business details to appear on invoices"))

            def _open_invoice_edit_dialog():
                iwin = tk.Toplevel(self._app.root)
                iwin.title("Invoice Details")
                iwin.configure(bg=BG)
                iwin.resizable(False, False)
                iwin.transient(self._app.root)
                iwin.attributes("-topmost", True)
                sw = iwin.winfo_screenwidth(); sh = iwin.winfo_screenheight()
                iwin.geometry(f"420x560+{(sw-420)//2}+{(sh-560)//2}")
                iwin.grab_set()
                iwin.bind("<Escape>", lambda e: iwin.destroy())

                iscroll = tk.Frame(iwin, bg=BG)
                iscroll.pack(fill="both", expand=True, padx=20, pady=16)

                inv_data = db.load_data().get("invoice_details", {})
                inv_fields = {}
                for key, label in field_defs:
                    tk.Label(iscroll, text=label, bg=BG, fg=MUTED,
                             font=FONT("caption")).pack(anchor="w", pady=(8, 1))
                    var = tk.StringVar(value=inv_data.get(key, ""))
                    tk.Entry(iscroll, textvariable=var, bg=BG3, fg=TEXT,
                             insertbackground=TEXT, relief="flat",
                             font=FONT("body"),
                             highlightbackground=BORDER,
                             highlightthickness=1).pack(fill="x", ipady=5)
                    inv_fields[key] = var

                def _save_and_close():
                    d = db.load_data()
                    d["invoice_details"] = {k: v.get().strip()
                                            for k, v in inv_fields.items()}
                    db.save_data(d)
                    iwin.destroy()
                    _refresh_inv_summary()

                btn_row = tk.Frame(iscroll, bg=BG)
                btn_row.pack(fill="x", pady=(16, 0))
                mk_btn(btn_row, "Save", _save_and_close,
                       accent=True).pack(side="right")
                tk.Button(btn_row, text="Cancel", command=iwin.destroy,
                          bg=BG3, fg=MUTED, relief="flat", bd=0,
                          font=FONT("body"), padx=10, pady=6,
                          cursor="hand2").pack(side="right", padx=(0, 8))

            mk_btn(_inv_edit_btn_holder, "Edit Details",
                   _open_invoice_edit_dialog, small=True).pack()
            _refresh_inv_summary()

        # ── Clients management (collapsible — list can grow long) ──────────
        _clients_expanded = tk.BooleanVar(value=True)

        clients_hdr_row = tk.Frame(f, bg=BG)
        self._clients_hdr_row = clients_hdr_row
        clients_hdr_row.pack(fill="x", padx=24, pady=(8, 6))

        _clients_count_lbl = tk.Label(clients_hdr_row, text="CLIENTS",
                                      bg=BG, fg=MUTED, font=FONT("caption"),
                                      cursor="hand2")
        _clients_count_lbl.pack(side="left")

        _clients_toggle_lbl = tk.Label(clients_hdr_row, text="▾ collapse",
                                       bg=BG, fg=ACCENT, font=FONT("caption"),
                                       cursor="hand2")
        _clients_toggle_lbl.pack(side="right")

        clients_card = tk.Frame(f, bg=BG2, highlightbackground=BORDER,
                                highlightthickness=1)

        clients_inner = tk.Frame(clients_card, bg=BG2)
        _clients_list_frame = tk.Frame(clients_inner, bg=BG2)

        def _show_clients_card():
            clients_card.pack(fill="x", padx=24, pady=(0, 8))
            clients_inner.pack(fill="x", padx=16, pady=14)
            _clients_list_frame.pack(fill="x")
            _refresh_clients_list()
            mk_btn(clients_inner, "+ Add Client", _open_add_client_dialog,
                   small=True).pack(anchor="w", pady=(8, 0))

        def _toggle_clients_section():
            # Flip the persistent flag and fully rebuild the whole Settings
            # tab — the exact same pattern _rebuild_theme already uses for
            # theme switches. A full rebuild is proven correct (it's how
            # the page renders right on every load), which sidesteps any
            # partial-update geometry edge case in Tkinter's pack manager
            # that kept the collapsed card stuck at its old tall size.
            self._clients_collapsed = not self._clients_collapsed
            self._rebuild_theme()
            # _rebuild_theme() resets canvas scroll to the top — restore
            # the view so the Clients section stays where the user was
            # looking, instead of jumping back to the very top of Settings.
            try:
                self._settings_inner.update_idletasks()
                total_h  = max(self._settings_inner.winfo_height(), 1)
                target_y = self._clients_hdr_row.winfo_y()
                frac     = max(0.0, (target_y - 12) / total_h)
                self._settings_canvas.yview_moveto(frac)
            except Exception:
                pass

        _clients_toggle_lbl.config(
            text="▸ expand" if self._clients_collapsed else "▾ collapse")
        for w in (_clients_count_lbl, _clients_toggle_lbl):
            w.bind("<Button-1>", lambda e: _toggle_clients_section())



        def _ghost_btn(parent, text, cmd):
            """Outlined button distinct from the row background (mk_btn's
            default bg matches BG3 which is the same as the row bg, making
            it invisible — this variant uses a visible border instead)."""
            b = tk.Button(parent, text=text, command=cmd,
                         bg=BG2, fg=TEXT, relief="flat", bd=0,
                         font=FONT("button_sm"), padx=10, pady=5,
                         cursor="hand2",
                         activebackground=BORDER, activeforeground=ACCENT,
                         highlightbackground=BORDER, highlightthickness=1)
            return b

        def _refresh_clients_list():
            for w in _clients_list_frame.winfo_children():
                w.destroy()
            data     = db.load_data()
            clients  = data.get("clients", [])
            projects = data.get("projects", [])
            sessions = db.load_sessions_cached()

            # Keep the collapsible header count in sync
            try:
                _clients_count_lbl.config(
                    text=f"CLIENTS ({len(clients)})" if clients else "CLIENTS")
            except Exception:
                pass

            if not clients:
                tk.Label(_clients_list_frame,
                         text="No clients yet. Add one from a project's "
                              "edit dialog, or click + Add Client below.",
                         bg=BG2, fg=MUTED, font=FONT("body"),
                         wraplength=420, justify="left").pack(
                             anchor="w", pady=(0, 4))
                return

            from core.shared.helpers import fmt_duration

            # Pre-compute total seconds tracked per client
            proj_to_client = {p["name"]: p.get("client_id", "")
                              for p in projects}
            client_secs = {c["id"]: 0 for c in clients}
            for s in sessions:
                cid = proj_to_client.get(s["project"])
                if cid in client_secs:
                    client_secs[cid] += s["duration"]

            # Sort by total time tracked, descending
            sorted_clients = sorted(
                clients, key=lambda c: -client_secs.get(c["id"], 0))

            for c in sorted_clients:
                proj_count  = sum(1 for p in projects
                                  if p.get("client_id") == c["id"])
                total_secs  = client_secs.get(c["id"], 0)
                time_str    = fmt_duration(total_secs) if total_secs else "0m"

                row = tk.Frame(_clients_list_frame, bg=BG3,
                               highlightbackground=BORDER, highlightthickness=1)
                row.pack(fill="x", pady=(0, 6))
                row_inner = tk.Frame(row, bg=BG3)
                row_inner.pack(fill="x", padx=10, pady=8)

                left = tk.Frame(row_inner, bg=BG3)
                left.pack(side="left", fill="x", expand=True)

                def _view_in_history(cl=c):
                    bus.emit("client.view_requested", client_name=cl["name"])
                    self._app._switch_tab("HISTORY")

                name_lbl = tk.Label(left, text=c["name"], bg=BG3, fg=TEXT,
                                    font=FONT("body_bold"),
                                    cursor="hand2")
                name_lbl.pack(anchor="w")
                name_lbl.bind("<Button-1>", lambda e, f=_view_in_history: f())
                name_lbl.bind("<Enter>", lambda e, w=name_lbl: w.config(fg=ACCENT))
                name_lbl.bind("<Leave>", lambda e, w=name_lbl: w.config(fg=TEXT))

                meta_row = tk.Frame(left, bg=BG3)
                meta_row.pack(anchor="w")
                tk.Label(meta_row,
                         text=f"{proj_count} project{'s' if proj_count != 1 else ''}",
                         bg=BG3, fg=MUTED, font=FONT("caption")).pack(side="left")
                tk.Label(meta_row, text="  ·  ", bg=BG3, fg=MUTED,
                         font=FONT("caption")).pack(side="left")
                tk.Label(meta_row, text=time_str, bg=BG3, fg=ACCENT,
                         font=FONT("mono_data")).pack(side="left")
                tk.Label(meta_row, text=" tracked", bg=BG3, fg=MUTED,
                         font=FONT("caption")).pack(side="left")

                right = tk.Frame(row_inner, bg=BG3)
                right.pack(side="right")

                def _rename(cl=c):
                    _open_rename_dialog(cl)

                def _delete(cl=c, pc=proj_count):
                    def _do_delete():
                        d = db.load_data()
                        d["clients"] = [x for x in d.get("clients", [])
                                        if x["id"] != cl["id"]]
                        for p in d.get("projects", []):
                            if p.get("client_id") == cl["id"]:
                                p["client_id"] = ""
                        db.save_data(d)
                        _refresh_clients_list()
                        bus.emit("client.deleted", client_id=cl["id"])

                    if pc > 0:
                        message = (
                            f'"{cl["name"]}" is linked to {pc} project'
                            f'{"s" if pc != 1 else ""}.\n\n'
                            "Deleting this client will NOT delete the "
                            "projects — they will simply show with no "
                            "client assigned.\n\nContinue?"
                        )
                    else:
                        message = f'Delete "{cl["name"]}"? This cannot be undone.'

                    confirm(
                        self._app.root,
                        title="Delete client?",
                        message=message,
                        confirm_label="Delete",
                        tone="danger",
                        on_confirm=_do_delete,
                    )

                _ghost_btn(right, "Rename", _rename).pack(
                    side="left", padx=(0, 6))
                mk_btn(right, "Delete", _delete, small=True,
                       danger=True).pack(side="left")

        def _open_rename_dialog(client_obj):
            rwin = tk.Toplevel(self._app.root)
            rwin.title("Rename Client")
            rwin.configure(bg=BG)
            rwin.resizable(False, False)
            rwin.transient(self._app.root)
            rwin.attributes("-topmost", True)
            sw = rwin.winfo_screenwidth(); sh = rwin.winfo_screenheight()
            rwin.geometry(f"320x150+{(sw-320)//2}+{(sh-150)//2}")
            rwin.grab_set()
            rwin.bind("<Escape>", lambda e: rwin.destroy())

            tk.Label(rwin, text="CLIENT NAME", bg=BG, fg=MUTED,
                     font=FONT("caption")).pack(anchor="w", padx=18, pady=(16, 2))
            name_var = tk.StringVar(value=client_obj["name"])
            entry = tk.Entry(rwin, textvariable=name_var, bg=BG2, fg=TEXT,
                             insertbackground=TEXT, relief="flat",
                             font=FONT("body"),
                             highlightbackground=BORDER, highlightthickness=1)
            entry.pack(fill="x", padx=18, ipady=6)
            entry.focus_set()
            entry.select_range(0, "end")

            def _do_rename():
                new_name = name_var.get().strip()
                if not new_name:
                    return
                d = db.load_data()
                for c2 in d.get("clients", []):
                    if c2["id"] == client_obj["id"]:
                        c2["name"] = new_name
                        break
                db.save_data(d)
                rwin.destroy()
                _refresh_clients_list()
                bus.emit("client.renamed", client_id=client_obj["id"],
                        new_name=new_name)

            btn_row = tk.Frame(rwin, bg=BG)
            btn_row.pack(fill="x", padx=18, pady=14)
            mk_btn(btn_row, "Save", _do_rename, accent=True).pack(side="right")
            tk.Button(btn_row, text="Cancel", command=rwin.destroy,
                      bg=BG3, fg=MUTED, relief="flat", bd=0,
                      font=FONT("body"), padx=10, pady=6,
                      cursor="hand2").pack(side="right", padx=(0, 8))
            rwin.bind("<Return>", lambda _: _do_rename())

        def _open_add_client_dialog():
            awin = tk.Toplevel(self._app.root)
            awin.title("Add Client")
            awin.configure(bg=BG)
            awin.resizable(False, False)
            awin.transient(self._app.root)
            awin.attributes("-topmost", True)
            sw = awin.winfo_screenwidth(); sh = awin.winfo_screenheight()
            awin.geometry(f"320x150+{(sw-320)//2}+{(sh-150)//2}")
            awin.grab_set()
            awin.bind("<Escape>", lambda e: awin.destroy())

            tk.Label(awin, text="CLIENT NAME", bg=BG, fg=MUTED,
                     font=FONT("caption")).pack(anchor="w", padx=18, pady=(16, 2))
            name_var = tk.StringVar()
            entry = tk.Entry(awin, textvariable=name_var, bg=BG2, fg=TEXT,
                             insertbackground=TEXT, relief="flat",
                             font=FONT("body"),
                             highlightbackground=BORDER, highlightthickness=1)
            entry.pack(fill="x", padx=18, ipady=6)
            entry.focus_set()

            def _do_add():
                name = name_var.get().strip()
                if not name:
                    return
                d = db.load_data()
                d.setdefault("clients", []).append(
                    {"id": db.make_client_id(), "name": name})
                db.save_data(d)
                awin.destroy()
                _refresh_clients_list()

            btn_row = tk.Frame(awin, bg=BG)
            btn_row.pack(fill="x", padx=18, pady=14)
            mk_btn(btn_row, "Add", _do_add, accent=True).pack(side="right")
            tk.Button(btn_row, text="Cancel", command=awin.destroy,
                      bg=BG3, fg=MUTED, relief="flat", bd=0,
                      font=FONT("body"), padx=10, pady=6,
                      cursor="hand2").pack(side="right", padx=(0, 8))
            awin.bind("<Return>", lambda _: _do_add())

        # Initial render — now that every function _show_clients_card()
        # depends on (refresh, rename dialog, add dialog) is defined.
        if not self._clients_collapsed:
            _show_clients_card()

        # ── Licensing ─────────────────────────────────────────────────────
        from core.licensing import license as _lic
        from core.app import APP_DIR as _APP_DIR
        from modules.settings.license_dialogs import (
            show_activation_error_dialog, show_device_limit_dialog, show_expired_license_dialog,
        )
        from modules.settings.device_dialogs import show_manage_devices_dialog

        self._license_section_lbl = tk.Label(f, text="LICENSE", bg=BG, fg=MUTED,
                 font=FONT("caption"))
        self._license_section_lbl.pack(anchor="w", padx=24, pady=(8, 6))

        lic_card = tk.Frame(f, bg=BG2, highlightbackground=BORDER,
                            highlightthickness=1)
        lic_card.pack(fill="x", padx=24, pady=(0, 8))
        lic_inner = tk.Frame(lic_card, bg=BG2)
        lic_inner.pack(fill="x", padx=16, pady=14)

        # Status row
        status_row = tk.Frame(lic_inner, bg=BG2)
        status_row.pack(fill="x", pady=(0, 10))

        def _tier_color(tier):
            return {"pro": ACCENT, "studio": t["AMBER"], "free": MUTED}.get(tier, MUTED)

        _tier_lbl = tk.Label(status_row,
                             text=_lic.tier.upper(),
                             bg=BG2, fg=_tier_color(_lic.tier),
                             font=FONT("heading"))
        _tier_lbl.pack(side="left")

        _status_badge = tk.Label(status_row,
                                 text="  VALID" if _lic.is_valid else "  FREE",
                                 bg=BG2,
                                 fg=ACCENT if _lic.is_valid else MUTED,
                                 font=FONT("body"))
        _status_badge.pack(side="left", padx=(8, 0))

        # Customer row (shown only when activated)
        _cust_lbl = tk.Label(lic_inner,
                             text=f"Licensed to: {_lic.customer}" if _lic.customer else "",
                             bg=BG2, fg=MUTED, font=FONT("caption"))
        _cust_lbl.pack(anchor="w")

        # License health banner -- entirely driven by LicenseManager.
        # get_banner_state(); see _refresh_banner() for the level->color
        # lookup (the only "decision" made on this side).
        self._banner_lbl = tk.Label(lic_inner, text="", bg=BG2, font=FONT("caption"),
                                     wraplength=360, justify="left")
        self._banner_lbl.pack(anchor="w", pady=(4, 0))
        self._refresh_banner()

        # License key entry -- the one site in this app where a monospace
        # face is functionally load-bearing: a license key is a string the
        # user must type or visually verify, and Consolas disambiguates
        # 0/O and 1/I/l in a way a proportional face doesn't.
        tk.Label(lic_inner, text="License key", bg=BG2, fg=MUTED,
                 font=FONT("caption")).pack(anchor="w", pady=(10, 2))
        _key_var = tk.StringVar()
        self._key_entry = tk.Entry(lic_inner, textvariable=_key_var,
                              bg=BG3, fg=TEXT, insertbackground=TEXT,
                              relief="flat", font=FONT("mono"),
                              highlightbackground=BORDER, highlightthickness=1)
        self._key_entry.pack(fill="x", ipady=5)

        # Message row -- a plain label for activation results; a spinner()
        # is packed alongside it only while a call is in flight (see
        # _start_busy()/_stop_busy() below).
        _msg_row = tk.Frame(lic_inner, bg=BG2)
        _msg_row.pack(anchor="w", pady=(4, 0), fill="x")
        _msg_lbl = tk.Label(_msg_row, text="", bg=BG2,
                            font=FONT("caption"))
        _msg_lbl.pack(side="left")

        def _show_msg(text, ok=True):
            _msg_lbl.config(text=text, fg=ACCENT if ok else t["RED"])

        def _refresh_display():
            _tier_lbl.config(text=_lic.tier.upper(), fg=_tier_color(_lic.tier))
            _status_badge.config(
                text="  VALID" if _lic.is_valid else "  FREE",
                fg=ACCENT if _lic.is_valid else MUTED)
            _cust_lbl.config(
                text=f"Licensed to: {_lic.customer}" if _lic.customer else "")

        def _prompt_restart():
            """Offer to restart the app so new modules load immediately."""
            def _do_restart():
                import os, sys
                # Re-launch the same process then exit the current one
                os.execv(sys.executable, [sys.executable] + sys.argv)

            confirm(
                self._app.root,
                title="Restart required",
                message="The license change takes effect after restarting TrackIt.\n\n"
                        "Restart now?",
                confirm_label="Restart Now",
                on_confirm=_do_restart,
            )

        # ── Busy state: every LicenseManager call is a real network round
        # trip now, so it runs on a background thread (principle 7) while
        # these controls stay disabled and a real spinner() -- M7 -- gives
        # feedback, replacing the earlier hand-rolled text-dot cycle
        # (core.shared.spinner's own docstring named this exact call site
        # as its intended first adopter).
        _spinner = {"widget": None}

        def _set_controls_busy(busy):
            state = "disabled" if busy else "normal"
            self._key_entry.config(state=state)
            _activate_btn.config(state=state)
            _remove_btn.config(state=state)
            _release_btn.config(state=state)
            _manage_devices_btn.config(state=state)

        def _start_busy(prefix):
            _set_controls_busy(True)
            _msg_lbl.config(text=prefix, fg=MUTED)
            _spinner["widget"] = spinner(_msg_row, size=12, color=MUTED, bg=BG2)
            _spinner["widget"].pack(side="left", padx=(SPACE("xs"), 0))

        def _stop_busy():
            _set_controls_busy(False)
            if _spinner["widget"] is not None:
                _spinner["widget"].destroy()
                _spinner["widget"] = None

        def _handle_activation_error(exc):
            """Route a raised exception from a LicenseManager call to the
            right dialog/message. Never surfaces a raw traceback (§9)."""
            if isinstance(exc, ActivationRequiresConnectivityError):
                _show_msg(str(exc), ok=False)
                return
            if isinstance(exc, ActivationError):
                code = exc.code
                if code == "device_limit_reached":
                    show_device_limit_dialog(
                        self._app.root, t, exc.message,
                        license_manager=self._license_manager,
                        on_slot_freed=_activate,
                    )
                    _show_msg("Device limit reached.", ok=False)
                elif code == "license_expired":
                    show_expired_license_dialog(self._app.root, t, exc.message)
                    _show_msg("License expired.", ok=False)
                else:
                    show_activation_error_dialog(self._app.root, t, code, exc.message)
                    _show_msg(exc.message, ok=False)
                return
            log(f"[settings] unexpected error during license operation: {exc!r}")
            _show_msg("Something went wrong. Please try again.", ok=False)

        def _is_already_released(error) -> bool:
            """
            True when release() failed because there was nothing left to
            release -- this device was already released from another
            session, or an admin already reset the license server-side.
            Not a connectivity problem: the end state the user wanted
            (this device not holding a slot) is already true, so it
            should be treated as success, not shown as a network error.
            """
            return isinstance(error, ActivationError) and error.code in (
                "machine_not_found", "license_not_found",
            )

        def _activate():
            key = _key_var.get().strip()
            if not key:
                _show_msg("Please enter a license key", ok=False)
                return

            _start_busy("Activating")

            def worker():
                try:
                    state = self._license_manager.activate(key)
                except Exception as exc:
                    # Copy into a stable variable BEFORE scheduling the
                    # callback: `except ... as exc` auto-clears `exc` the
                    # moment this block exits, but root.after(0, ...) runs
                    # the lambda LATER, on the Tk thread -- by then a
                    # closure over `exc` itself would see None instead of
                    # the real exception (confirmed live: this crashed
                    # with AttributeError since `state` was also None).
                    error = exc
                    self._app.root.after(0, lambda: _on_activate_done(None, error))
                else:
                    self._app.root.after(0, lambda: _on_activate_done(state, None))

            threading.Thread(target=worker, daemon=True).start()

        def _on_activate_done(state, error):
            _stop_busy()
            if error is not None:
                _handle_activation_error(error)
                return
            _key_var.set("")
            _refresh_display()
            self._refresh_banner()
            _show_msg(f"License activated — {state.tier.upper()} edition", ok=True)
            bus.emit("license.changed", tier=state.tier)
            _prompt_restart()

        def _remove():
            def _do_remove():
                _start_busy("Removing")

                def worker():
                    # Best-effort: release the server-side slot first so it
                    # doesn't stay permanently consumed, but proceed with the
                    # local removal regardless of whether that call succeeds
                    # -- the user asked to remove the license from THIS
                    # device either way, and "no internet right now" shouldn't
                    # block that.
                    release_error = None
                    try:
                        self._license_manager.release()
                    except Exception as exc:
                        release_error = exc
                    _lic.deactivate(_APP_DIR)
                    self._app.root.after(0, lambda: _on_remove_done(release_error))

                threading.Thread(target=worker, daemon=True).start()

            confirm(
                self._app.root,
                title="Remove License",
                message="Remove license and revert to FREE edition?",
                confirm_label="Remove",
                tone="danger",
                on_confirm=_do_remove,
            )

        def _on_remove_done(release_error):
            _stop_busy()
            _refresh_display()
            self._refresh_banner()
            if release_error is not None and not _is_already_released(release_error):
                log(f"[settings] license removed locally, but release() failed: {release_error!r}")
                _show_msg(
                    "License removed locally, but the device slot could not be released "
                    "(no connection?) — it stays reserved until the license is reactivated "
                    "or an admin resets it.", ok=False)
            else:
                _show_msg("License removed — now on FREE edition", ok=True)
            bus.emit("license.changed", tier=_lic.tier)
            _prompt_restart()

        def _release_device():
            if not _lic.is_valid:
                _show_msg("No active license on this device.", ok=False)
                return

            def _do_release():
                _start_busy("Releasing")

                def worker():
                    try:
                        self._license_manager.release()
                    except Exception as exc:
                        # Same fix as _activate()'s worker: capture into a
                        # stable variable before the except block exits and
                        # auto-clears `exc`, or the deferred root.after()
                        # callback would silently see None and report a
                        # release that actually failed as a success.
                        error = exc
                        self._app.root.after(0, lambda: _on_release_device_done(error))
                    else:
                        self._app.root.after(0, lambda: _on_release_device_done(None))

                threading.Thread(target=worker, daemon=True).start()

            confirm(
                self._app.root,
                title="Release This Device",
                message="Release this device's slot on the license?\n\n"
                        "Your license key stays saved on this computer, but this "
                        "device will give up its slot so another device can "
                        "activate. This device will reconnect and reclaim a slot "
                        "automatically next time it's back online.",
                confirm_label="Release",
                on_confirm=_do_release,
            )

        def _on_release_device_done(error):
            _stop_busy()
            if error is not None and not _is_already_released(error):
                _show_msg("Could not release this device (no connection?). Try again later.", ok=False)
            else:
                _show_msg("This device's slot has been released.", ok=True)
                self._refresh_banner()  # cache was cleared -- banner reflects that immediately

        def _manage_devices():
            if not _lic.is_valid:
                _show_msg("No active license on this device.", ok=False)
                return
            show_manage_devices_dialog(self._app.root, t, self._license_manager)

        btn_row = tk.Frame(lic_inner, bg=BG2)
        btn_row.pack(anchor="w", pady=(10, 0))
        _activate_btn = mk_btn(btn_row, "Activate License", _activate, accent=True, small=True)
        _activate_btn.pack(side="left", padx=(0, 6))
        _remove_btn = mk_btn(btn_row, "Remove License", _remove, danger=True, small=True)
        _remove_btn.pack(side="left", padx=(0, 6))
        _release_btn = mk_btn(btn_row, "Release This Device", _release_device, small=True)
        _release_btn.pack(side="left", padx=(0, 6))
        _manage_devices_btn = mk_btn(btn_row, "Manage Devices", _manage_devices, small=True)
        _manage_devices_btn.pack(side="left")

        # ── Data folder ────────────────────────────────────────────────
        c4 = tk.Frame(f, bg=BG2, highlightbackground=BORDER, highlightthickness=1)
        c4.pack(fill="x", padx=24, pady=(0, 8))
        inn4 = tk.Frame(c4, bg=BG2)
        inn4.pack(fill="x", padx=16, pady=14)
        tk.Label(inn4, text="Data folder", bg=BG2, fg=TEXT,
                 font=FONT("body_bold")).pack(anchor="w")
        from core.app import APP_DIR
        tk.Label(inn4, text=str(APP_DIR), bg=BG2, fg=MUTED,
                 font=FONT("caption"), wraplength=400).pack(anchor="w", pady=(4, 0))
        import os
        mk_btn(inn4, "Open Folder",
               lambda: os.startfile(str(APP_DIR)),
               small=True).pack(anchor="w", pady=(8, 0))

        # ── Version footer ─────────────────────────────────────────────
        build_label = _config.build_label()
        ver         = _config.build_version()
        tk.Label(f,
                 text=f"{build_label} v{ver}  ·  Smart creative project tracking",
                 bg=BG, fg=MUTED,
                 font=FONT("caption")).pack(side="bottom", pady=10)
        # Bind scroll over all settings content (static, so once is enough)
        try: self._settings_propagate(_inner)
        except Exception: pass

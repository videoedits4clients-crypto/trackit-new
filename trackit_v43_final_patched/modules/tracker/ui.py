"""
modules/tracker/ui.py — Tracker tab UI.

Subscribes to tracker.* events via the bus.
Owns: live timer card, TODAY strip, PROJECTS list, ghost banner,
      auto-detect popup, project add/edit/delete dialogs.
"""
import datetime
import tkinter as tk

from core.shared.events import bus
from core.shared import database as db, theme
from core.shared.helpers import mk_btn, fmt_duration, scrollable_frame, bind_mousewheel
from core.shared.message_dialog import alert, confirm
from core.shared.window import extract_project_name, match_project


class TrackerUI:
    def __init__(self, app, tracker):
        self._app     = app
        self._tracker = tracker
        self._frame:  tk.Frame | None = None
        self._any_popup_open   = False
        self._active_popup_key = None
        self._ghost_data       = None
        self._last_shown_project = None
        # Keys for which a popup is scheduled via after() but not yet shown.
        # Prevents the same popup firing multiple times before Tkinter
        # processes the callback queue.
        self._queued_popup_keys: set = set()
        self._proj_filter = "all"   # persists across list refreshes

    # ── Build ──────────────────────────────────────────────────────────────

    def build(self, parent: tk.Frame) -> tk.Frame:
        t = theme.T()
        self._frame = tk.Frame(parent, bg=t["BG"])
        self._build_content()

        # Wire up event bus
        bus.on("tracker.tick",                          self._on_tick)
        bus.on("tracker.project_switched",              self._on_project_switched)
        bus.on("tracker.new_creative",                  self._on_new_creative)
        bus.on("tracker.ghost_project",                 self._on_ghost_project)
        bus.on("ui.toggle_auto",                        self._toggle_auto)
        bus.on("app.theme_changed",                     self._on_theme_changed)
        bus.on("settings.inactivity_timeout_changed",   self._on_timeout_changed)
        bus.on("settings.never_ask_cleared",            self._on_never_ask_cleared)
        bus.on("client.renamed", lambda **kw: self._app.root.after(0, self._refresh_list))
        bus.on("client.deleted", lambda **kw: self._app.root.after(0, self._refresh_list))
        return self._frame

    def _build_content(self):
        t   = theme.T()
        BG  = t["BG"]; BG2 = t["BG2"]; BG3 = t["BG3"]
        ACCENT = t["ACCENT"]; TEXT = t["TEXT"]; MUTED = t["MUTED"]; AMBER = t["AMBER"]
        f = self._frame

        # ── Auto mode banner ───────────────────────────────────────────
        auto_on = self._tracker.auto_mode if self._tracker else True
        banner_bg = self._banner_bg(auto_on)
        banner_fg = ACCENT if auto_on else t["MUTED"]
        banner_text = ("⚡  AUTO MODE  ·  active project detected & timed automatically"
                       if auto_on else
                       "⏸  AUTO MODE OFF  ·  only manually added projects are tracked")
        self._auto_banner = tk.Frame(f, bg=banner_bg)
        self._auto_banner.pack(fill="x", padx=24, pady=(10, 0))
        self._auto_banner_lbl = tk.Label(
            self._auto_banner,
            text=banner_text,
            bg=banner_bg, fg=banner_fg, font=("Courier", 8, "bold"))
        self._auto_banner_lbl.pack(pady=5, fill="x")
        self._auto_banner.bind(
            "<Configure>",
            lambda e: self._auto_banner_lbl.config(
                wraplength=max(e.width - 24, 100)))

        # ── Live status card ───────────────────────────────────────────
        card = tk.Frame(f, bg=BG2, highlightbackground=t["BORDER"],
                        highlightthickness=1)
        card.pack(fill="x", padx=24, pady=(8, 0))
        card_top = tk.Frame(card, bg=BG2)
        card_top.pack(fill="x", padx=14, pady=(10, 0))
        tk.Label(card_top, text="NOW TRACKING", bg=BG2, fg=MUTED,
                 font=("Courier", 7)).pack(side="left", anchor="w")
        self._timer_label = tk.Label(card_top, text="00m 00s",
                                     bg=BG2, fg=MUTED,
                                     font=("Courier", 18, "bold"))
        self._timer_label.pack(side="right", anchor="e")
        self._proj_label = tk.Label(card, text="Waiting for project app…",
                                    bg=BG2, fg=TEXT,
                                    font=("Courier", 13, "bold"))
        self._proj_label.pack(anchor="w", padx=14)
        self._state_label = tk.Label(card,
                                     text="Open a tracked project to begin",
                                     bg=BG2, fg=MUTED,
                                     font=("Courier", 8))
        self._state_label.pack(anchor="w", padx=14, pady=(1, 8))
        self._window_label = tk.Label(card, text="", bg=BG2, fg=MUTED,
                                      font=("Courier", 7), wraplength=430)
        self._window_label.pack(anchor="w", padx=14)

        # ── Action row ─────────────────────────────────────────────────
        br = tk.Frame(f, bg=BG)
        br.pack(fill="x", padx=24, pady=(6, 6))
        mk_btn(br, "■  Save & Stop", self._manual_stop,
               danger=True).pack(side="left")
        mk_btn(br, "+ New Project", self._new_project).pack(side="right")

        # ── Ghost banner ────────────────────────────────────────────────
        self._ghost_banner = tk.Frame(f, bg=AMBER)
        self._ghost_inner  = tk.Frame(self._ghost_banner, bg=AMBER)
        self._ghost_inner.pack(fill="x", padx=12, pady=7)
        self._ghost_label = tk.Label(self._ghost_inner, text="",
                                     bg=AMBER, fg=BG,
                                     font=("Courier", 9, "bold"))
        self._ghost_label.pack(side="left", fill="x", expand=True)
        tk.Button(self._ghost_inner, text="Track It",
                  command=self._ghost_track,
                  bg=BG, fg=ACCENT, relief="flat", bd=0,
                  font=("Courier", 9, "bold"), padx=10, pady=3,
                  cursor="hand2").pack(side="right", padx=(8, 0))
        tk.Button(self._ghost_inner, text="Not Now",
                  command=self._ghost_dismiss,
                  bg=AMBER, fg=BG, relief="flat", bd=0,
                  font=("Courier", 9), padx=8, pady=3,
                  cursor="hand2").pack(side="right")

        # ── TODAY strip ─────────────────────────────────────────────────
        self._today_frame = tk.Frame(f, bg=BG2,
                                     highlightbackground=t["BORDER"],
                                     highlightthickness=1)
        self._today_frame.pack(fill="x", padx=24, pady=(0, 8))
        self._today_collapsed = False
        today_hdr = tk.Frame(self._today_frame, bg=BG2)
        today_hdr.pack(fill="x")
        self._today_toggle_lbl = tk.Label(today_hdr, text="▾  TODAY",
                                          bg=BG2, fg=MUTED,
                                          font=("Courier", 8), cursor="hand2")
        self._today_toggle_lbl.pack(side="left", padx=14, pady=(7, 3))

        def _toggle_today(e=None):
            self._today_collapsed = not self._today_collapsed
            if self._today_collapsed:
                self._today_scroll_frame.pack_forget()
                self._today_toggle_lbl.config(text="▸  TODAY  (collapsed)")
            else:
                self._today_scroll_frame.pack(fill="x", padx=16, pady=(0, 10))
                self._today_toggle_lbl.config(text="▾  TODAY")

        self._today_toggle_lbl.bind("<Button-1>", _toggle_today)
        today_hdr.bind("<Button-1>", _toggle_today)

        self._today_scroll_frame = tk.Frame(self._today_frame, bg=BG2)
        self._today_scroll_frame.pack(fill="x", padx=14, pady=(0, 7))
        self._today_canvas = tk.Canvas(self._today_scroll_frame, bg=BG2,
                                       highlightthickness=0, height=120)
        self._today_sb = tk.Scrollbar(self._today_scroll_frame,
                                      orient="vertical",
                                      command=self._today_canvas.yview)
        self._today_canvas.configure(yscrollcommand=self._today_sb.set)
        self._today_canvas.pack(side="left", fill="x", expand=True)
        self._today_inner = tk.Frame(self._today_canvas, bg=BG2)
        _tcw = self._today_canvas.create_window((0, 0),
                                                window=self._today_inner,
                                                anchor="nw")
        self._today_canvas.bind(
            "<Configure>",
            lambda e: self._today_canvas.itemconfig(_tcw, width=e.width))

        self._today_propagate = bind_mousewheel(self._today_canvas, self._today_inner)

        # ── Projects list ────────────────────────────────────────────────
        proj_hdr = tk.Frame(f, bg=BG)
        proj_hdr.pack(fill="x", padx=24, pady=(4, 2))
        tk.Label(proj_hdr, text="PROJECTS", bg=BG, fg=MUTED,
                 font=("Courier", 8)).pack(side="left")

        # Filter tabs
        _FILTERS = [
            ("all",            "All"),
            ("ongoing",        "Ongoing"),
            ("on_hold",        "On Hold"),
            ("completed",      "Completed"),
            ("unpaid",         "Unpaid"),
            ("paid",           "Paid"),
        ]
        self._filter_btns = {}
        _fbtn_row = tk.Frame(proj_hdr, bg=BG)
        _fbtn_row.pack(side="right")

        def _make_filter_btn(key, label):
            btn = tk.Label(_fbtn_row, text=label, bg=BG3, fg=MUTED,
                           font=("Courier", 7, "bold"), padx=7, pady=3,
                           cursor="hand2", relief="flat")
            btn.pack(side="left", padx=(0, 3))
            def _activate(k=key, b=btn):
                self._proj_filter = k
                for bk, bb in self._filter_btns.items():
                    bb.config(bg=BG3, fg=MUTED)
                b.config(bg=ACCENT, fg=BG)
                self._refresh_list()
            btn.bind("<Button-1>", lambda e, f=_activate: f())
            self._filter_btns[key] = btn
            return btn

        for k, lbl in _FILTERS:
            _make_filter_btn(k, lbl)
        # Highlight "All" as active on first build
        self._filter_btns["all"].config(bg=ACCENT, fg=BG)

        self._canvas, self._list_frame, self._list_propagate = scrollable_frame(f, BG)
        self._canvas.pack(fill="both", expand=True, padx=24, pady=(0, 8))

        tk.Frame(f, bg=t["BORDER"], height=1).pack(fill="x", padx=24)
        tk.Label(f,
                 text="Tracks active window · 30s inactivity pauses timer",
                 bg=BG, fg=MUTED, font=("Courier", 8)).pack(pady=5)

        self._refresh_list()
        self._refresh_today()

    # ── Event handlers ─────────────────────────────────────────────────────

    def _on_tick(self, project, elapsed, today_secs, is_active, exe, title):
        def update():
            t = theme.T()
            ACCENT = t["ACCENT"]; AMBER = t["AMBER"]; MUTED = t["MUTED"]
            fg_creative = (exe and __import__(
                "core.shared.window", fromlist=["is_creative_exe"]
            ).is_creative_exe(exe))
            app_open_bg = project and not is_active and not fg_creative

            if project:
                self._proj_label.config(text=project)
                # Show cumulative today time, not just current session
                self._timer_label.config(
                    text=fmt_duration(today_secs),
                    fg=ACCENT if is_active else AMBER)
                if is_active:
                    state_text, state_fg = "▶  Tracking  —  active", ACCENT
                elif app_open_bg:
                    state_text = "⏸  Paused  —  switch to your project app"
                    state_fg   = AMBER
                else:
                    state_text, state_fg = "⏸  Paused  —  no activity", AMBER
                self._state_label.config(text=state_text, fg=state_fg)
                # Tray tooltip uses today's total so hover shows all-day progress
                self._app.update_status_dot(is_active, paused=bool(project),
                                            project=project, elapsed=today_secs)
            else:
                last = self._last_shown_project
                if last:
                    self._proj_label.config(text=last)
                    self._timer_label.config(text="00m 00s", fg=MUTED)
                    self._state_label.config(
                        text="⏸  Paused  —  switch to project app to resume",
                        fg=MUTED)
                else:
                    self._proj_label.config(text="Waiting for project app…")
                    self._timer_label.config(text="00m 00s", fg=MUTED)
                    self._state_label.config(
                        text="Open a tracked project to begin", fg=MUTED)
                self._app.update_status_dot(False)

            if project:
                self._last_shown_project = project

            if exe:
                short_t = title[:55] + ("…" if len(title) > 55 else "")
                self._window_label.config(text=f"  {exe}  ·  {short_t}")
            else:
                self._window_label.config(text="")

        try: self._app.root.after(0, update)
        except Exception: pass

    def _on_project_switched(self, old_project, new_project):
        def update():
            self._refresh_list()
            self._refresh_today()
        try: self._app.root.after(0, update)
        except Exception: pass

    def _on_new_creative(self, exe, title, suggested_name):
        # Called from background tracker thread.
        # Make NO state decisions here — just post to main thread.
        # All dedup is done in _maybe_show_popup (main thread only, no races).
        try:
            self._app.root.after(
                0, lambda e=exe, ti=title, s=suggested_name:
                self._maybe_show_popup(e, ti, s))
        except Exception:
            pass

    def _maybe_show_popup(self, exe, title, suggested_name):
        """Runs on main Tkinter thread — single-threaded, zero race conditions."""
        if self._any_popup_open:
            return
        key = (exe, suggested_name.lower())
        if key in self._queued_popup_keys:
            return
        # Mark as queued BEFORE show so any stacked after() callbacks for the
        # same key that already sit in the queue see it and bail out.
        self._queued_popup_keys.add(key)
        self._show_creative_popup(exe, title, suggested_name)

    def _on_ghost_project(self, suggested, exe, title):
        def show():
            self._ghost_data = (suggested, exe, title)
            self._ghost_label.config(
                text=f"⚠  '{suggested}' is open but not being tracked")
            self._ghost_banner.pack(fill="x", padx=24, pady=(8, 0),
                                    before=self._today_frame)
        try: self._app.root.after(0, show)
        except Exception: pass

    def _on_theme_changed(self, theme_name):
        # Rebuild the entire frame on theme switch
        try:
            self._app.root.after(0, self._rebuild)
        except Exception:
            pass

    def _rebuild(self):
        t = theme.T()
        self._frame.config(bg=t["BG"])
        for w in self._frame.winfo_children():
            w.destroy()
        self._build_content()

    # ── Ghost banner ────────────────────────────────────────────────────────

    def _ghost_track(self):
        if not self._ghost_data: return
        suggested, exe, title = self._ghost_data
        self._ghost_dismiss()
        self._show_creative_popup(exe, title, suggested)

    def _ghost_dismiss(self):
        self._ghost_banner.pack_forget()
        self._ghost_data = None
        self._tracker._ghost_project = None
        self._tracker._ghost_seen_at = None

    # ── Toggle auto ─────────────────────────────────────────────────────────

    def _banner_bg(self, on: bool) -> str:
        """Return the correct auto-banner background for the current theme."""
        if not on:
            return theme.T()["BG3"]
        return "#1a2a00" if theme.name() == "dark" else "#e8f5d0"

    def _toggle_auto(self):
        on = not self._tracker.auto_mode
        self._tracker.auto_mode = on
        if on and self._ghost_data:
            self._ghost_dismiss()
        self._app.update_auto_badge(on)
        t = theme.T()
        ACCENT = t["ACCENT"]; MUTED = t["MUTED"]
        bc = self._banner_bg(on)
        fc = ACCENT if on else MUTED
        self._auto_banner.config(bg=bc)
        self._auto_banner_lbl.config(bg=bc, fg=fc,
            text=("⚡  AUTO MODE  ·  active project detected & timed automatically"
                  if on else "⏸  AUTO MODE OFF  ·  only manually added projects are tracked"))
        try:
            d = db.load_data()
            d.setdefault("settings", {})["auto_mode"] = on
            db.save_data(d)
        except Exception:
            pass

    # ── Settings event handlers ──────────────────────────────────────────────

    def _on_timeout_changed(self, seconds, **kwargs):
        """Apply new inactivity timeout to the running tracker engine."""
        try:
            self._tracker.inactivity_timeout = float(seconds)
        except Exception:
            pass

    def _on_never_ask_cleared(self, **kwargs):
        """Reset popup suppression so cleared projects can be re-proposed."""
        try:
            self._tracker._notified_projects.clear()
            self._tracker._popup_cooldown.clear()
            self._tracker._popup_queued_keys.clear()
            self._tracker._popup_queued_exes.clear()
        except Exception:
            pass

    # ── Refresh helpers ──────────────────────────────────────────────────────

    def _refresh_today(self):
        for w in self._today_inner.winfo_children():
            w.destroy()
        t     = theme.T()
        data  = db.load_data()
        live  = self._tracker.current_project
        live_e = self._tracker.session_elapsed
        shown = False; count = 0
        for proj in data.get("projects", []):
            total = db.get_today_total(proj["name"])
            if proj["name"] == live and live_e > 0:
                total += live_e
            if total == 0:
                continue
            shown = True; count += 1
            row = tk.Frame(self._today_inner, bg=t["BG2"])
            row.pack(fill="x", pady=1)
            tk.Label(row, text=proj["name"], bg=t["BG2"], fg=t["TEXT"],
                     font=("Courier", 9)).pack(side="left")
            tk.Label(row, text=fmt_duration(total),
                     bg=t["BG2"], fg=t["ACCENT"],
                     font=("Courier", 9, "bold")).pack(side="right")
        if not shown:
            tk.Label(self._today_inner,
                     text="Nothing tracked today yet.",
                     bg=t["BG2"], fg=t["MUTED"],
                     font=("Courier", 9)).pack(anchor="w")
        self._today_inner.update_idletasks()
        self._today_canvas.configure(
            scrollregion=self._today_canvas.bbox("all"))
        if count > 4:
            self._today_sb.pack(side="right", fill="y")
            self._today_canvas.configure(height=120)
        else:
            self._today_sb.pack_forget()
            self._today_canvas.configure(height=max(20, count * 22 + 4))
        # Rebind scroll over newly created child rows
        try: self._today_propagate(self._today_inner)
        except Exception: pass

    def _refresh_list(self):
        for w in self._list_frame.winfo_children():
            w.destroy()
        data = db.load_data()
        t    = theme.T()

        # Sync filter button colours to current filter state
        BG    = t["BG"]; BG3 = t["BG3"]; ACCENT = t["ACCENT"]
        for k, bb in getattr(self, "_filter_btns", {}).items():
            try:
                if k == self._proj_filter:
                    bb.config(bg=ACCENT, fg=BG)
                else:
                    bb.config(bg=BG3, fg=t["MUTED"])
            except Exception:
                pass

        projects = list(data.get("projects", []))
        if not projects:
            tk.Label(self._list_frame,
                     text="No projects yet.\nClick '+ New Project' to add one.",
                     bg=t["BG"], fg=t["MUTED"], font=("Courier", 10),
                     justify="center").pack(pady=30)
            try: self._list_propagate(self._list_frame)
            except Exception: pass
            return

        # ── Filter ──────────────────────────────────────────────────────────
        filt = getattr(self, "_proj_filter", "all")
        if filt == "ongoing":
            projects = [p for p in projects if p.get("status","ongoing") == "ongoing"]
        elif filt == "on_hold":
            projects = [p for p in projects if p.get("status","ongoing") == "on_hold"]
        elif filt == "completed":
            projects = [p for p in projects if p.get("status","ongoing") == "completed"]
        elif filt == "unpaid":
            projects = [p for p in projects
                        if p.get("status","ongoing") == "completed"
                        and p.get("payment_status","unpaid") == "unpaid"]
        elif filt == "paid":
            projects = [p for p in projects
                        if p.get("status","ongoing") == "completed"
                        and p.get("payment_status","unpaid") == "paid"]

        if not projects:
            tk.Label(self._list_frame,
                     text=f"No projects match this filter.",
                     bg=t["BG"], fg=t["MUTED"], font=("Courier", 10)).pack(pady=20)
            try: self._list_propagate(self._list_frame)
            except Exception: pass
            try: self._canvas.yview_moveto(0)
            except Exception: pass
            return

        # ── Sort: Ongoing → On Hold → Completed+Unpaid → Completed+Paid ────
        # Within each group, newer projects (higher original index) come first.
        _PRIORITY = {
            ("ongoing",   "unpaid"): 0,
            ("ongoing",   "paid"):   0,
            ("on_hold",   "unpaid"): 1,
            ("on_hold",   "paid"):   1,
            ("completed", "unpaid"): 2,
            ("completed", "paid"):   3,
        }
        def _sort_key(item):
            idx, p = item
            s = p.get("status", "ongoing")
            pm = p.get("payment_status", "unpaid")
            priority = _PRIORITY.get((s, pm), 0)
            return (priority, -idx)   # -idx = newest first within group

        sorted_projects = [p for _, p in
                           sorted(enumerate(projects), key=_sort_key)]

        for proj in sorted_projects:
            self._make_project_card(proj)
        try: self._list_propagate(self._list_frame)
        except Exception: pass
        # Reset scroll to top after every filter/sort change — prevents
        # the stale offset from a taller previous list cutting off cards
        try:
            self._list_frame.update_idletasks()
            self._canvas.yview_moveto(0)
        except Exception: pass

    def _make_project_card(self, proj):
        t  = theme.T()
        BG = t["BG"]; BG2 = t["BG2"]; BG3 = t["BG3"]
        ACCENT = t["ACCENT"]; TEXT = t["TEXT"]; MUTED = t["MUTED"]
        RED = t["RED"]; BORDER = t["BORDER"]
        is_live = self._tracker.current_project == proj["name"]

        card = tk.Frame(self._list_frame, bg=BG2,
                        highlightbackground=ACCENT if is_live else BORDER,
                        highlightthickness=1)
        card.pack(fill="x", pady=4)
        inner = tk.Frame(card, bg=BG2)
        inner.pack(fill="x", padx=14, pady=10)

        right = tk.Frame(inner, bg=BG2)
        right.pack(side="right", anchor="n")
        left  = tk.Frame(inner, bg=BG2)
        left.pack(side="left", fill="x", expand=True)

        nr = tk.Frame(left, bg=BG2)
        nr.pack(anchor="w")
        if is_live:
            tk.Label(nr, text="▶ ", bg=BG2, fg=ACCENT,
                     font=("Courier", 9)).pack(side="left")
        tk.Label(nr, text=proj["name"], bg=BG2, fg=TEXT,
                 font=("Courier", 11, "bold")).pack(side="left")
        # Show client name alongside project name if assigned
        _pdata  = db.load_data_cached()
        _cname  = db.get_client_name(proj.get("client_id", ""),
                                     _pdata.get("clients", []))
        if _cname:
            tk.Label(nr, text=f"  ·  {_cname}", bg=BG2, fg=ACCENT,
                     font=("Courier", 8)).pack(side="left")

        # ── Status + payment badges (click status to cycle) ────────────────
        status  = proj.get("status", "ongoing")
        paid    = proj.get("payment_status", "unpaid")
        _STATUS_STYLE = {
            "ongoing":   ("● ONGOING",   ACCENT),
            "on_hold":   ("⏸ ON HOLD",   t["AMBER"]),
            "completed": ("✓ COMPLETED", MUTED),
        }
        s_text, s_color = _STATUS_STYLE.get(status, _STATUS_STYLE["ongoing"])

        badge_row = tk.Frame(left, bg=BG2)
        badge_row.pack(anchor="w", pady=(3, 0))

        def _cycle_status(p=proj):
            order = ["ongoing", "on_hold", "completed"]
            cur = p.get("status", "ongoing")
            nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else "ongoing"
            d = db.load_data()
            for pp in d.get("projects", []):
                if pp["name"] == p["name"]:
                    pp["status"] = nxt
                    break
            db.save_data(d)
            bus.emit("project.updated")
            self._refresh_list()

        status_lbl = tk.Label(badge_row, text=s_text, bg=BG2, fg=s_color,
                              font=("Courier", 7, "bold"), cursor="hand2")
        status_lbl.pack(side="left")
        status_lbl.bind("<Button-1>", lambda e, f=_cycle_status: f())

        # Payment badge only shown once a project is marked completed —
        # unpaid/paid is meaningless before then.
        if status == "completed":
            def _toggle_paid(p=proj):
                d = db.load_data()
                for pp in d.get("projects", []):
                    if pp["name"] == p["name"]:
                        pp["payment_status"] = (
                            "unpaid" if pp.get("payment_status", "unpaid") == "paid"
                            else "paid")
                        break
                db.save_data(d)
                bus.emit("project.updated")
                self._refresh_list()

            p_text  = "💰 PAID" if paid == "paid" else "⚠ UNPAID"
            p_color = ACCENT if paid == "paid" else RED
            paid_lbl = tk.Label(badge_row, text=f"   {p_text}", bg=BG2,
                                fg=p_color, font=("Courier", 7, "bold"),
                                cursor="hand2")
            paid_lbl.pack(side="left")
            paid_lbl.bind("<Button-1>", lambda e, f=_toggle_paid: f())

        apps = proj.get("apps", [])
        kws  = proj.get("title_keywords", [])
        line = ("  ".join(apps[:3]) + ("…" if len(apps) > 3 else "")) if apps else "No apps"
        if kws:
            line += "  ·  🔍 " + ", ".join(kws[:2])
        else:
            from core.shared.window import is_creative_exe as _is_creative
            _has_noncreative = any(not _is_creative(a.lower()) for a in apps)
            if _has_noncreative:
                line += "  ·  ⚠ keyword required (non-creative app)"
            else:
                line += "  ·  ⚠ add title keyword in Edit"
        tk.Label(left, text=line, bg=BG2, fg=MUTED,
                 font=("Courier", 8)).pack(anchor="w", pady=(2, 0))

        tk.Label(right,
                 text=fmt_duration(db.get_project_total(proj["name"])),
                 bg=BG2, fg=TEXT,
                 font=("Courier", 10, "bold")).pack(anchor="e")
        tk.Label(right,
                 text=f"today {fmt_duration(db.get_today_total(proj['name']))}",
                 bg=BG2, fg=MUTED, font=("Courier", 8)).pack(anchor="e")

        est_h = proj.get("estimated_hours", 0)
        if est_h and est_h > 0:
            total_secs = db.get_project_total(proj["name"])
            pct  = min(total_secs / (est_h * 3600), 1.0)
            over = total_secs > est_h * 3600
            bar_frame = tk.Frame(card, bg=BG2)
            bar_frame.pack(fill="x", padx=14, pady=(0, 6))
            bar_bg = tk.Frame(bar_frame, bg=BG3, height=4)
            bar_bg.pack(fill="x")
            bar_bg.update_idletasks()
            tk.Frame(bar_bg, bg=RED if over else ACCENT, height=4).place(
                x=0, y=0, relwidth=pct, height=4)
            used_h = total_secs / 3600
            lbl = (f"⚠  {used_h:.1f}h of {est_h}h — {used_h-est_h:.1f}h OVER BUDGET"
                   if over else
                   f"{used_h:.1f}h of {est_h}h estimated ({pct*100:.0f}%)")
            tk.Label(bar_frame, text=lbl, bg=BG2,
                     fg=RED if over else MUTED,
                     font=("Courier", 8)).pack(anchor="w", pady=(3, 0))

        br = tk.Frame(right, bg=BG2)
        br.pack(anchor="e", pady=(6, 0))
        mk_btn(br, "Edit", lambda p=proj: self._edit_project(p),
               small=True).pack(side="left", padx=(0, 4))
        mk_btn(br, "✕", lambda n=proj["name"]: self._delete_project(n),
               danger=True, small=True).pack(side="left")

    # ── Auto-detect popup ────────────────────────────────────────────────────

    def _show_creative_popup(self, exe, title, suggested_name):
        if self._any_popup_open:
            return
        key = (exe, suggested_name.lower())
        if self._active_popup_key == key:
            return
        self._any_popup_open    = True
        self._active_popup_key  = key

        t = theme.T()
        BG = t["BG"]; BG2 = t["BG2"]; BG3 = t["BG3"]
        ACCENT = t["ACCENT"]; TEXT = t["TEXT"]; MUTED = t["MUTED"]; AMBER = t["AMBER"]
        BORDER = t["BORDER"]

        win = tk.Toplevel(self._app.root)
        win.title("New project detected")
        win.configure(bg=BG)
        win.bind("<Escape>", lambda e: win.destroy())
        win.resizable(False, True)
        win.minsize(460, 240)
        win.attributes("-topmost", True)

        from core.shared.window import is_custom_tracked_exe as _ictx_hdr
        _is_custom_app = _ictx_hdr(exe)
        tk.Label(win,
                 text=("🖥️  New app detected" if _is_custom_app
                       else "📂  New project file detected"),
                 bg=BG, fg=ACCENT,
                 font=("Courier", 11, "bold")).pack(anchor="w", padx=20, pady=(16, 2))
        tk.Label(win, text=f"{exe}", bg=BG, fg=MUTED,
                 font=("Courier", 8)).pack(anchor="w", padx=20)
        short = title[:60] + ("…" if len(title) > 60 else "")
        tk.Label(win, text=f'"{short}"', bg=BG, fg=MUTED,
                 font=("Courier", 8)).pack(anchor="w", padx=20)
        tk.Label(win,
                 text=("Track all time in this app to a project?"
                       if _is_custom_app else "Track time for this project?"),
                 bg=BG, fg=TEXT, font=("Courier", 10)).pack(
                     anchor="w", padx=20, pady=(12, 4))

        name_var = tk.StringVar(value=suggested_name)
        e = tk.Entry(win, textvariable=name_var, bg=BG2, fg=TEXT,
                     insertbackground=TEXT, relief="flat",
                     font=("Courier", 11),
                     highlightbackground=BORDER, highlightthickness=1)
        e.pack(fill="x", padx=20, ipady=6)
        e.focus_set()
        e.select_range(0, "end")

        _collision_lbl = tk.Label(win, text="", bg=BG, fg=AMBER,
                                  font=("Courier", 8), wraplength=380,
                                  justify="left")
        _collision_lbl.pack(anchor="w", padx=20, pady=(0, 2))

        # ── Client selector (mandatory + auto-suggest) ────────────────────
        _popup_data    = db.load_data()
        _popup_clients = _popup_data.get("clients", [])
        _popup_c_names = ["— Select Client —"] + [c["name"] for c in _popup_clients]

        # Auto-suggest: find client whose name words appear in the project name
        def _auto_suggest_client(proj_name):
            proj_words = set(proj_name.lower().split())
            best = None; best_score = 0
            for c in _popup_clients:
                c_words = set(c["name"].lower().split())
                score   = len(proj_words & c_words)
                if score > best_score:
                    best_score = score; best = c["name"]
            return best  # None if no match

        _suggested_client = _auto_suggest_client(suggested_name)
        _initial_client   = _suggested_client if _suggested_client else "— Select Client —"

        _client_frame = tk.Frame(win, bg=BG)
        _client_frame.pack(fill="x", padx=20, pady=(6, 0))

        # Label row: "CLIENT *" + suggestion hint
        _clbl_row = tk.Frame(_client_frame, bg=BG)
        _clbl_row.pack(fill="x")
        tk.Label(_clbl_row, text="CLIENT", bg=BG, fg=MUTED,
                 font=("Courier", 8)).pack(side="left")
        tk.Label(_clbl_row, text=" *required", bg=BG, fg=AMBER,
                 font=("Courier", 7)).pack(side="left", padx=(4, 0))
        _suggest_lbl = tk.Label(_clbl_row,
            text=(f"  ✦ suggested: {_suggested_client}" if _suggested_client else ""),
            bg=BG, fg=ACCENT, font=("Courier", 7))
        _suggest_lbl.pack(side="left", padx=(8, 0))

        _client_row = tk.Frame(_client_frame, bg=BG)
        _client_row.pack(fill="x", pady=(3, 0))
        popup_client_var = tk.StringVar(value=_initial_client)
        _popup_cdd = tk.OptionMenu(_client_row, popup_client_var, *_popup_c_names)
        _popup_cdd.config(bg=BG2, fg=TEXT, relief="flat", font=("Courier", 9),
                          highlightbackground=AMBER, highlightthickness=1,
                          activebackground=BG3)
        _popup_cdd["menu"].config(bg=BG2, fg=TEXT, font=("Courier", 9))
        _popup_cdd.pack(side="left", padx=(0, 0), fill="x", expand=True, ipady=2)

        def _on_client_selected(*_):
            # Turn border green when a real client is chosen
            sel = popup_client_var.get()
            if sel and sel != "— Select Client —":
                _popup_cdd.config(highlightbackground=ACCENT)
            else:
                _popup_cdd.config(highlightbackground=AMBER)
        popup_client_var.trace_add("write", _on_client_selected)
        _on_client_selected()  # set initial colour

        def _popup_add_client():
            cwin = tk.Toplevel(win)
            cwin.title("New Client"); cwin.configure(bg=BG)
            cwin.resizable(False, False)
            cwin.transient(win)
            cwin.attributes("-topmost", True)
            # Center on screen — reliable regardless of parent layout state
            sw = cwin.winfo_screenwidth()
            sh = cwin.winfo_screenheight()
            cwin.geometry(f"300x150+{(sw-300)//2}+{(sh-150)//2}")
            cwin.lift()
            cwin.grab_set()
            cwin.bind("<Escape>", lambda e: cwin.destroy())
            cwin.focus_force()
            tk.Label(cwin, text="CLIENT NAME", bg=BG, fg=MUTED,
                     font=("Courier", 8)).pack(anchor="w", padx=18, pady=(16, 2))
            cn_v = tk.StringVar()
            cn_e = tk.Entry(cwin, textvariable=cn_v, bg=BG2, fg=TEXT,
                            insertbackground=TEXT, relief="flat",
                            font=("Courier", 11),
                            highlightbackground=BORDER, highlightthickness=1)
            cn_e.pack(fill="x", padx=18, ipady=5); cn_e.focus_set()
            def _do_add():
                name = cn_v.get().strip()
                if not name: return
                new_c = {"id": db.make_client_id(), "name": name}
                d2 = db.load_data(); d2.setdefault("clients", []).append(new_c)
                db.save_data(d2)
                _popup_clients.append(new_c)
                menu = _popup_cdd["menu"]; menu.delete(0, "end")
                for opt in ["— Select Client —"] + [c["name"] for c in _popup_clients]:
                    menu.add_command(label=opt,
                                     command=lambda v=opt: popup_client_var.set(v))
                popup_client_var.set(name); cwin.destroy()
            cbr = tk.Frame(cwin, bg=BG); cbr.pack(fill="x", padx=18, pady=10)
            mk_btn(cbr, "Add", _do_add, accent=True).pack(side="right")
            tk.Button(cbr, text="Cancel", command=cwin.destroy, bg=BG3, fg=MUTED,
                      relief="flat", bd=0, font=("Courier", 10), padx=10, pady=5,
                      cursor="hand2").pack(side="right", padx=(0, 6))
            cwin.bind("<Return>", lambda _: _do_add())
        mk_btn(_client_row, "+ New", _popup_add_client,
               small=True).pack(side="left", padx=(6, 0))

        def _close_popup():
            self._any_popup_open   = False
            self._active_popup_key = None
            self._queued_popup_keys.discard(key)

        def create():
            name = name_var.get().strip()
            if not name: return
            # Enforce mandatory client
            if popup_client_var.get() in ("— Select Client —", "No Client", ""):
                _popup_cdd.config(highlightbackground=t["RED"])
                _collision_lbl.config(
                    text="⚠  Please select a client (or add a new one)",
                    fg=t["RED"])
                return
            data           = db.load_data()
            existing_names = [p["name"] for p in data.get("projects", [])]
            if name in existing_names:
                app_short = (exe.replace(".exe", "")
                               .replace("adobe premiere pro", "premiere")
                               .replace("afterfx", "ae")
                               .split()[0].title())
                suggestion = f"{name} ({app_short})"
                counter = 2
                while suggestion in existing_names:
                    suggestion = f"{name} ({app_short} {counter})"
                    counter += 1
                name_var.set(suggestion)
                _collision_lbl.config(
                    text=f"⚠  '{name}' already exists — renamed to avoid conflict")
                win.update_idletasks()
                win.geometry("")
                return
            _collision_lbl.config(text="")
            # User-added apps are title-driven (their window title is content,
            # not a filename), so a keyword derived from the app name would
            # never match. Create them keyword-less → matches any window of the
            # app. Built-in creative apps keep the file-name keyword, which
            # correctly scopes the project to that specific file.
            from core.shared.window import is_custom_tracked_exe as _ictx
            if _ictx(exe):
                kws = []
            else:
                kws = [suggested_name.lower()] if suggested_name else []
            # Resolve client_id from popup selector
            _sel  = popup_client_var.get()
            _pcid = next((c["id"] for c in db.load_data().get("clients", [])
                          if c["name"] == _sel), "")
            data.setdefault("projects", []).append({
                "name":           name,
                "apps":           [exe],
                "title_keywords": kws,
                "client_id":      _pcid,
            })
            db.save_data(data)
            self._refresh_list()
            if self._ghost_data and self._ghost_data[0].lower() == name.lower():
                self._ghost_dismiss()
            win.destroy()
            _close_popup()
            self._tracker.popup_accepted(exe, suggested_name)
            bus.emit("project.created",
                     project=next(p for p in db.load_data()["projects"]
                                  if p["name"] == name))

        def ignore():
            win.destroy()
            _close_popup()
            self._tracker.popup_dismissed(exe, suggested_name)

        def ignore_always():
            win.destroy()
            _close_popup()
            self._tracker.popup_never_ask(exe, suggested_name)

        br = tk.Frame(win, bg=BG)
        br.pack(fill="x", padx=20, pady=12)
        mk_btn(br, "Yes, Track It", create, accent=True).pack(side="right")
        mk_btn(br, "Not Now", ignore).pack(side="right", padx=(0, 8))
        mk_btn(br, "Never Ask", ignore_always, small=True).pack(side="left")

        win.bind("<Return>", lambda _: create())
        win.bind("<Escape>", lambda _: ignore())
        win.protocol("WM_DELETE_WINDOW", ignore)

    # ── Controls ─────────────────────────────────────────────────────────────

    def _manual_stop(self):
        if not self._tracker.current_project: return
        note = self._ask_note()
        self._tracker.force_stop(note)
        self._refresh_list()
        self._refresh_today()

    def _ask_note(self) -> str:
        t = theme.T()
        win = tk.Toplevel(self._app.root)
        win.title("Session Note")
        win.configure(bg=t["BG"])
        win.bind("<Escape>", lambda e: win.destroy())
        win.geometry("360x155")
        win.resizable(False, False)
        win.grab_set()
        result = {"note": ""}
        tk.Label(win, text="Add a note to this session (optional):",
                 bg=t["BG"], fg=t["TEXT"],
                 font=("Courier", 10)).pack(anchor="w", padx=20, pady=(18, 6))
        var = tk.StringVar()
        e = tk.Entry(win, textvariable=var, bg=t["BG2"], fg=t["TEXT"],
                     insertbackground=t["TEXT"], relief="flat",
                     font=("Courier", 11),
                     highlightbackground=t["BORDER"], highlightthickness=1)
        e.pack(fill="x", padx=20, ipady=6)
        e.focus_set()
        def done(save=True):
            if save: result["note"] = var.get().strip()
            win.destroy()
        br = tk.Frame(win, bg=t["BG"])
        br.pack(fill="x", padx=20, pady=12)
        mk_btn(br, "Save", lambda: done(True), accent=True).pack(side="right")
        mk_btn(br, "Skip", lambda: done(False)).pack(side="right", padx=(0, 8))
        win.bind("<Return>", lambda _: done(True))
        win.bind("<Escape>", lambda _: done(False))
        win.wait_window()
        return result["note"]

    # ── Project CRUD dialogs ─────────────────────────────────────────────────

    def _new_project(self):    self._project_dialog(None)
    def _edit_project(self, p): self._project_dialog(p)

    def _project_dialog(self, proj):
        from core.shared.window import get_running_exes
        import threading
        t = theme.T()

        # ── Inline tooltip helper (scoped to this dialog) ──────────────────
        def _make_tooltip(widget, text):
            """Show a styled tooltip on hover, hide on leave."""
            _tip_win = [None]

            def _show(event=None):
                if _tip_win[0]:
                    return
                x = widget.winfo_rootx() + 20
                y = widget.winfo_rooty() + widget.winfo_height() + 4
                tw = tk.Toplevel(widget)
                tw.wm_overrideredirect(True)
                tw.wm_geometry(f"+{x}+{y}")
                tw.attributes("-topmost", True)
                _tip_win[0] = tw
                tt = theme.T()
                outer = tk.Frame(tw, bg=tt["BORDER"], padx=1, pady=1)
                outer.pack()
                tk.Label(outer, text=text, bg=tt["BG2"], fg=tt["TEXT"],
                         font=("Courier", 8), justify="left",
                         padx=12, pady=8, wraplength=360).pack()

            def _hide(event=None):
                if _tip_win[0]:
                    try: _tip_win[0].destroy()
                    except Exception: pass
                    _tip_win[0] = None

            widget.bind("<Enter>", _show)
            widget.bind("<Leave>", _hide)
            widget.bind("<ButtonPress>", _hide)
        BG = t["BG"]; BG2 = t["BG2"]; BG3 = t["BG3"]
        ACCENT = t["ACCENT"]; TEXT = t["TEXT"]; MUTED = t["MUTED"]; AMBER = t["AMBER"]
        BORDER = t["BORDER"]

        win = tk.Toplevel(self._app.root)
        win.title("New Project" if proj is None else "Edit Project")
        win.configure(bg=BG)
        win.bind("<Escape>", lambda e: win.destroy())
        win.resizable(True, True)
        win.grab_set()

        br = tk.Frame(win, bg=BG)
        br.pack(side="bottom", fill="x", padx=24, pady=12)
        mk_btn(br, "Save", lambda: save(), accent=True).pack(side="right")
        tk.Button(br, text="Cancel", command=win.destroy, bg=BG3, fg=MUTED,
                  relief="flat", bd=0, font=("Courier", 10), padx=14, pady=8,
                  cursor="hand2").pack(side="right", padx=(0, 8))

        f = tk.Frame(win, bg=BG)
        f.pack(fill="both", expand=True, padx=24, pady=(12, 4))

        tk.Label(f, text="PROJECT NAME", bg=BG, fg=MUTED,
                 font=("Courier", 8)).pack(anchor="w", pady=(6, 2))
        name_var = tk.StringVar(value=proj["name"] if proj else "")
        tk.Entry(f, textvariable=name_var, bg=BG2, fg=TEXT,
                 insertbackground=TEXT, relief="flat", font=("Courier", 11),
                 highlightbackground=BORDER, highlightthickness=1).pack(
                     fill="x", ipady=6)

        # ── Client selector ──────────────────────────────────────────────────────
        tk.Label(f, text="CLIENT", bg=BG, fg=MUTED,
                 font=("Courier", 8)).pack(anchor="w", pady=(12, 2))
        _dlg_data    = db.load_data()
        _dlg_clients = _dlg_data.get("clients", [])

        _cur_cname = "No Client"
        if proj:
            _cur_cname = db.get_client_name(
                proj.get("client_id", ""), _dlg_clients) or "No Client"

        client_var = tk.StringVar(value=_cur_cname)
        _client_row = tk.Frame(f, bg=BG)
        _client_row.pack(fill="x")

        _client_menu_opts = ["No Client"] + [c["name"] for c in _dlg_clients]
        _client_dd = tk.OptionMenu(_client_row, client_var, *_client_menu_opts)
        _client_dd.config(bg=BG2, fg=TEXT, relief="flat", font=("Courier", 10),
                          highlightbackground=BORDER, highlightthickness=1,
                          activebackground=BG3)
        _client_dd["menu"].config(bg=BG2, fg=TEXT, font=("Courier", 10))
        _client_dd.pack(side="left", fill="x", expand=True, ipady=4)

        def _add_new_client():
            cwin = tk.Toplevel(win)
            cwin.title("New Client")
            cwin.configure(bg=BG)
            cwin.resizable(False, False)
            cwin.transient(win)
            cwin.attributes("-topmost", True)
            sw = cwin.winfo_screenwidth()
            sh = cwin.winfo_screenheight()
            cwin.geometry(f"340x160+{(sw-340)//2}+{(sh-160)//2}")
            cwin.lift()
            cwin.grab_set()
            cwin.bind("<Escape>", lambda e: cwin.destroy())
            cwin.focus_force()
            tk.Label(cwin, text="CLIENT NAME", bg=BG, fg=MUTED,
                     font=("Courier", 8)).pack(anchor="w", padx=20, pady=(18, 2))
            cn_var = tk.StringVar()
            cn_e   = tk.Entry(cwin, textvariable=cn_var, bg=BG2, fg=TEXT,
                              insertbackground=TEXT, relief="flat",
                              font=("Courier", 11),
                              highlightbackground=BORDER, highlightthickness=1)
            cn_e.pack(fill="x", padx=20, ipady=6)
            cn_e.focus_set()
            def _save_client():
                name = cn_var.get().strip()
                if not name:
                    return
                new_c = {"id": db.make_client_id(), "name": name}
                d2    = db.load_data()
                d2.setdefault("clients", []).append(new_c)
                db.save_data(d2)
                _dlg_clients.append(new_c)
                menu = _client_dd["menu"]
                menu.delete(0, "end")
                for opt in (["No Client"] + [c["name"] for c in _dlg_clients]):
                    menu.add_command(
                        label=opt, command=lambda v=opt: client_var.set(v))
                client_var.set(name)
                cwin.destroy()
            cbr = tk.Frame(cwin, bg=BG)
            cbr.pack(fill="x", padx=20, pady=12)
            mk_btn(cbr, "Add Client", _save_client, accent=True).pack(side="right")
            tk.Button(cbr, text="Cancel", command=cwin.destroy, bg=BG3, fg=MUTED,
                      relief="flat", bd=0, font=("Courier", 10), padx=10, pady=6,
                      cursor="hand2").pack(side="right", padx=(0, 8))
            cwin.bind("<Return>", lambda _: _save_client())

        mk_btn(_client_row, "+ New Client", _add_new_client,
               small=True).pack(side="left", padx=(8, 0))

        # ── Project status + payment ─────────────────────────────────────────
        tk.Label(f, text="STATUS", bg=BG, fg=MUTED,
                 font=("Courier", 8)).pack(anchor="w", pady=(12, 2))

        _status_row = tk.Frame(f, bg=BG)
        _status_row.pack(fill="x")

        _cur_status = proj.get("status", "ongoing") if proj else "ongoing"
        status_var = tk.StringVar(value=_cur_status)

        _status_opts = [("Ongoing", "ongoing"),
                        ("On Hold", "on_hold"),
                        ("Completed", "completed")]
        for lbl, val in _status_opts:
            tk.Radiobutton(
                _status_row, text=lbl, variable=status_var, value=val,
                bg=BG, fg=TEXT, selectcolor=BG3, activebackground=BG,
                font=("Courier", 9), cursor="hand2"
            ).pack(side="left", padx=(0, 14))

        # Payment status — only meaningful once a project is completed
        _payment_row = tk.Frame(f, bg=BG)
        _payment_row.pack(fill="x", pady=(6, 0))
        _cur_paid = proj.get("payment_status", "unpaid") if proj else "unpaid"
        payment_var = tk.StringVar(value=_cur_paid)
        _payment_lbl = tk.Label(_payment_row, text="Payment:", bg=BG, fg=MUTED,
                                font=("Courier", 9))
        _payment_lbl.pack(side="left", padx=(0, 8))
        _unpaid_rb = tk.Radiobutton(
            _payment_row, text="Unpaid", variable=payment_var, value="unpaid",
            bg=BG, fg=t["RED"], selectcolor=BG3, activebackground=BG,
            font=("Courier", 9), cursor="hand2")
        _unpaid_rb.pack(side="left", padx=(0, 14))
        _paid_rb = tk.Radiobutton(
            _payment_row, text="Paid", variable=payment_var, value="paid",
            bg=BG, fg=ACCENT, selectcolor=BG3, activebackground=BG,
            font=("Courier", 9), cursor="hand2")
        _paid_rb.pack(side="left")

        def _sync_payment_row(*_):
            # Grey out / disable payment controls until status=Completed —
            # paid/unpaid only makes sense once a project is actually done.
            enabled = status_var.get() == "completed"
            state = "normal" if enabled else "disabled"
            _unpaid_rb.config(state=state)
            _paid_rb.config(state=state)
            _payment_lbl.config(fg=MUTED if enabled else BORDER)
        status_var.trace_add("write", _sync_payment_row)
        _sync_payment_row()

        # ── Tracked apps ──────────────────────────────────────────────────────
        _apps_row = tk.Frame(f, bg=BG)
        _apps_row.pack(fill="x", pady=(12, 2))
        tk.Label(_apps_row, text="TRACKED APPS", bg=BG, fg=MUTED,
                 font=("Courier", 8)).pack(side="left")
        _apps_q = tk.Label(_apps_row, text=" ? ", bg=BG3, fg=MUTED,
                           font=("Courier", 7), cursor="hand2",
                           relief="flat", padx=4, pady=1,
                           highlightbackground=BORDER, highlightthickness=1)
        _apps_q.pack(side="left", padx=(6, 0))
        _make_tooltip(_apps_q,
            "Which app opens this project?\n\n"
            "Creative apps (Premiere, Illustrator, Resolve, Photoshop,\n"
            "AfterFX…) are detected automatically.\n\n"
            "For browsers (Chrome, Brave, Edge):\n"
            "  Add the .exe name here (e.g. chrome.exe)\n"
            "  then set a Title Keyword below — required!")
        _apps_default = (
            proj.get("apps", []) if proj
            else ["Premiere Pro.exe", "resolve.exe", "AfterFX.exe",
                  "photoshop.exe", "illustrator.exe"])

        # Multi-line Text widget — one exe per line
        # ── Chip/tag widget — one pill per exe, × to remove ─────────────────
        _chips_outer = tk.Frame(f, bg=BG2,
                                highlightbackground=BORDER, highlightthickness=1)
        _chips_outer.pack(fill="x")

        class _ChipsWidget:
            """Pill-chip UI for tracked apps.

            Exposes the same .get() / .set() / .trace_add() interface as the
            old _AppsAdapter so all downstream code works unchanged.
            """
            def __init__(self_):
                self_._apps      = list(_apps_default)
                self_._callbacks = []
                self_._render()

            def _render(self_):
                for w in _chips_outer.winfo_children():
                    w.destroy()
                if not self_._apps:
                    tk.Label(_chips_outer,
                             text="No apps — double-click a process below to add",
                             bg=BG2, fg=MUTED, font=("Courier", 9),
                             pady=10).pack(anchor="w", padx=10)
                    return
                # Canvas + inner frame so chips can reflow into rows on resize
                _cv    = tk.Canvas(_chips_outer, bg=BG2, highlightthickness=0)
                _cv.pack(fill="x")
                _inner = tk.Frame(_cv, bg=BG2)
                _cw_id = _cv.create_window((0, 0), window=_inner, anchor="nw")

                chip_widgets = []
                for exe in self_._apps:
                    chip = tk.Frame(_inner, bg=BG3,
                                    highlightbackground=BORDER,
                                    highlightthickness=1)
                    tk.Label(chip, text=exe, bg=BG3, fg=TEXT,
                             font=("Courier", 9),
                             padx=8, pady=4).pack(side="left")
                    tk.Button(chip, text="×", bg=BG3, fg=MUTED,
                              relief="flat", bd=0,
                              font=("Courier", 10, "bold"),
                              cursor="hand2", padx=6, pady=4,
                              activebackground=BG3,
                              activeforeground=t["RED"],
                              command=lambda e=exe: self_._remove(e)
                              ).pack(side="left")
                    chip_widgets.append(chip)

                def _reflow(avail_w):
                    """Place chips in rows, wrapping when they exceed avail_w."""
                    if avail_w < 10:
                        return
                    PAD = 6
                    x, y, row_h = PAD, PAD, 0
                    for chip in chip_widgets:
                        chip.update_idletasks()
                        cw = chip.winfo_reqwidth()
                        ch = chip.winfo_reqheight()
                        if x + cw > avail_w - PAD and x > PAD:
                            x  = PAD
                            y += row_h + 4
                            row_h = 0
                        chip.place(x=x, y=y)
                        x    += cw + 5
                        row_h = max(row_h, ch)
                    total_h = y + row_h + PAD
                    _inner.config(height=total_h)
                    _cv.config(height=total_h)
                    _cv.itemconfig(_cw_id, width=avail_w)

                _cv.bind("<Configure>", lambda e: _reflow(e.width))
                _chips_outer.after(
                    10, lambda: _reflow(_chips_outer.winfo_width() or 460))

            def _remove(self_, exe):
                self_._apps = [a for a in self_._apps if a != exe]
                self_._render()
                self_._fire()

            def _fire(self_):
                for cb in self_._callbacks:
                    try: cb()
                    except Exception: pass

            def get(self_):
                return ", ".join(self_._apps)

            def set(self_, value):
                self_._apps = [x.strip() for x in value.split(",") if x.strip()]
                self_._render()
                self_._fire()

            def add(self_, exe):
                """Add a single exe chip without replacing everything."""
                if exe not in self_._apps:
                    self_._apps.append(exe)
                    self_._render()
                    self_._fire()

            def trace_add(self_, mode, callback):
                self_._callbacks.append(callback)

        apps_var = _ChipsWidget()

        # ── Title keywords ──────────────────────────────────────────────────
        _kw_row = tk.Frame(f, bg=BG)
        _kw_row.pack(fill="x", pady=(14, 2))
        _kw_hint = tk.Label(_kw_row, text="TITLE KEYWORDS",
                            bg=BG, fg=AMBER, font=("Courier", 8, "bold"))
        _kw_hint.pack(side="left")
        _kw_q = tk.Label(_kw_row, text=" ? ", bg=BG3, fg=MUTED,
                         font=("Courier", 7), cursor="hand2",
                         relief="flat", padx=4, pady=1,
                         highlightbackground=BORDER, highlightthickness=1)
        _kw_q.pack(side="left", padx=(6, 0))

        _TIP_NORMAL = (
            "Helps TrackIt tell projects apart when multiple projects\n"
            "use the same app (e.g. two Premiere projects).\n\n"
            "Required for:  Premiere Pro, DaVinci Resolve, After Effects\n"
            "Optional for:  Photoshop, Illustrator\n\n"
            "For browsers (chrome.exe, brave.exe…)  REQUIRED:\n"
            "  Enter part of the browser TAB TITLE (not the URL).\n\n"
            "  Examples:\n"
            "    \"whatsapp\"    →  WhatsApp Web\n"
            "    \"figma\"       →  figma.com tabs\n"
            "    \"tiramisu\"    →  Google Sheet named Tiramisu\n\n"
            "  Gmail tip: the tab shows \"Inbox - you@domain.com\"\n"
            "    NOT \"gmail\" — use your email e.g. \"akshay@\""
        )
        _TIP_BROWSER = (
            "⚠  REQUIRED — browser will NOT track without this!\n\n"
            "Enter part of the BROWSER TAB TITLE (not the URL).\n\n"
            "Examples:\n"
            "  \"whatsapp\"    →  WhatsApp Web\n"
            "  \"figma\"       →  figma.com tabs\n"
            "  \"tiramisu\"    →  Google Sheet named Tiramisu\n\n"
            "Gmail tip: tab shows \"Inbox - you@domain.com\"\n"
            "  NOT \"gmail\" — use your email e.g. \"akshay@\" or domain"
        )
        _make_tooltip(_kw_q, _TIP_NORMAL)

        def _update_kw_hint(*_):
            from core.shared.window import is_creative_exe as _ice
            apps_list = [a.strip() for a in apps_var.get().split(",") if a.strip()]
            has_nc = any(not _ice(a.lower()) for a in apps_list)
            if has_nc:
                _kw_hint.config(fg="#ff4444",
                                text="TITLE KEYWORDS  ⚠  REQUIRED")
                _kw_q.config(fg="#ff6666", bg="#3a1a1a")
                _make_tooltip(_kw_q, _TIP_BROWSER)
            else:
                _kw_hint.config(fg=AMBER, text="TITLE KEYWORDS")
                _kw_q.config(fg=MUTED, bg=BG3)
                _make_tooltip(_kw_q, _TIP_NORMAL)
        apps_var.trace_add("write", _update_kw_hint)
        _update_kw_hint()  # run once on open

        kw_var = tk.StringVar(
            value=", ".join(proj.get("title_keywords", [])) if proj else "")
        kw_entry = tk.Entry(f, textvariable=kw_var, bg=BG2, fg=TEXT,
                            insertbackground=TEXT, relief="flat",
                            font=("Courier", 10),
                            highlightbackground=AMBER, highlightthickness=1)
        kw_entry.pack(fill="x", ipady=6)

        # ── Hourly rate + estimated hours (Pro only — needs Invoices) ────────
        from core import config as _dlg_config
        _show_rate = "invoices" in _dlg_config.enabled_modules()
        rate_var = tk.StringVar(
            value=str(int(proj.get("hourly_rate", 0)))
            if proj and proj.get("hourly_rate") else "")
        est_var = tk.StringVar(
            value=str(proj.get("estimated_hours", ""))
            if proj and proj.get("estimated_hours") else "")
        if _show_rate:
            tk.Label(f, text="HOURLY RATE  (optional)", bg=BG, fg=MUTED,
                     font=("Courier", 8)).pack(anchor="w", pady=(12, 2))
            rate_row = tk.Frame(f, bg=BG)
            rate_row.pack(fill="x")
            tk.Label(rate_row, text="₹", bg=BG, fg=MUTED,
                     font=("Courier", 11)).pack(side="left", padx=(0, 4))
            tk.Entry(rate_row, textvariable=rate_var, width=10, bg=BG2, fg=TEXT,
                     insertbackground=TEXT, relief="flat", font=("Courier", 11),
                     highlightbackground=BORDER, highlightthickness=1).pack(
                         side="left", ipady=6)
            tk.Label(rate_row, text="/ hr", bg=BG, fg=MUTED,
                     font=("Courier", 9)).pack(side="left", padx=(6, 0))

            tk.Label(f, text="ESTIMATED HOURS  (optional)", bg=BG, fg=MUTED,
                     font=("Courier", 8)).pack(anchor="w", pady=(12, 2))
            est_row = tk.Frame(f, bg=BG)
            est_row.pack(fill="x")
            tk.Entry(est_row, textvariable=est_var, width=8, bg=BG2, fg=TEXT,
                     insertbackground=TEXT, relief="flat", font=("Courier", 11),
                     highlightbackground=BORDER, highlightthickness=1).pack(
                         side="left", ipady=6)
            tk.Label(est_row, text="hours", bg=BG, fg=MUTED,
                     font=("Courier", 9)).pack(side="left", padx=(6, 0))

        # Process picker
        dh = tk.Frame(f, bg=BG)
        dh.pack(fill="x", pady=(14, 4))
        tk.Label(dh, text="RUNNING PROCESSES", bg=BG, fg=MUTED,
                 font=("Courier", 8)).pack(side="left")
        proc_status = tk.Label(dh, text="", bg=BG, fg=MUTED,
                               font=("Courier", 8))
        proc_status.pack(side="left", padx=8)
        lbf = tk.Frame(f, bg=BG2, highlightbackground=BORDER, highlightthickness=1)
        lbf.pack(fill="both", expand=True)
        vsb = tk.Scrollbar(lbf, orient="vertical")
        proc_lb = tk.Listbox(lbf, bg=BG2, fg=TEXT, selectbackground=BG3,
                             selectforeground=ACCENT, relief="flat",
                             font=("Courier", 9), activestyle="none",
                             yscrollcommand=vsb.set, exportselection=False, height=6)
        vsb.config(command=proc_lb.yview)
        vsb.pack(side="right", fill="y")
        proc_lb.pack(side="left", fill="both", expand=True)

        def add_proc(_=None):
            sel = proc_lb.curselection()
            if not sel: return
            apps_var.add(proc_lb.get(sel[0]))

        proc_lb.bind("<Double-Button-1>", add_proc)
        tk.Label(f, text="Double-click a process to add it to Tracked Apps",
                 bg=BG, fg=MUTED, font=("Courier", 8)).pack(anchor="w", pady=(2, 0))

        def load_procs():
            proc_status.config(text="loading…")
            def fetch():
                exes = get_running_exes()
                def populate():
                    proc_lb.delete(0, "end")
                    cur = [x.strip().lower() for x in apps_var.get().split(",") if x.strip()]
                    for exe in exes:
                        proc_lb.insert("end", exe)
                        if exe.lower() in cur:
                            proc_lb.itemconfig("end", fg=ACCENT)
                    proc_status.config(text=f"{len(exes)} found")
                try: proc_lb.after(0, populate)
                except Exception: pass
            threading.Thread(target=fetch, daemon=True).start()

        mk_btn(dh, "↻ Refresh", load_procs, small=True).pack(side="right")
        load_procs()
        win.geometry("520x620")
        kw_entry.focus_set()

        def save():
            name = name_var.get().strip()
            apps = [a.strip() for a in apps_var.get().split(",") if a.strip()]
            kws  = [k.strip() for k in kw_var.get().split(",") if k.strip()]
            if not name:
                alert(win, title="Missing", message="Project name is required.", tone="warning")
                return
            # Block save: non-creative exe with no keywords → will never track
            if not kws and apps:
                from core.shared.window import is_creative_exe as _ice
                nc = [a for a in apps if not _ice(a.lower())]
                if nc:
                    nc_str = ", ".join(nc)
                    alert(
                        win,
                        title="Title Keyword Required",
                        message=(
                            f"{nc_str} is not a creative app.\n\n"
                            "Without a Title Keyword it will NEVER match any window.\n\n"
                            "Add a keyword — e.g. for Chrome:\n"
                            "  \"whatsapp\"  → web.whatsapp.com\n"
                            "  \"figma\"  → figma.com tabs\n"
                            "  \"sheet name\"  → a specific Google Sheet"
                        ),
                        tone="warning",
                        on_close=kw_entry.focus_set,
                    )
                    return
            data = db.load_data()
            try:
                rate = float(rate_var.get().replace(",", "").strip()) \
                    if rate_var.get().strip() else 0
            except ValueError:
                rate = 0
            try:
                est_h = float(est_var.get().strip()) if est_var.get().strip() else 0
            except ValueError:
                est_h = 0

            # Resolve client_id from selected name
            _sel_cname    = client_var.get()
            _dlg_data2    = db.load_data()
            _dlg_clients2 = _dlg_data2.get("clients", [])
            _resolved_cid = next(
                (c["id"] for c in _dlg_clients2 if c["name"] == _sel_cname), "")

            _sel_status  = status_var.get()
            _sel_payment = payment_var.get()

            if proj is None:
                new_proj = {"name": name, "apps": apps,
                            "title_keywords": kws,
                            "hourly_rate": rate, "estimated_hours": est_h,
                            "client_id": _resolved_cid,
                            "status": _sel_status,
                            "payment_status": _sel_payment}
                data.setdefault("projects", []).append(new_proj)
                db.save_data(data)
                bus.emit("project.created", project=new_proj)
            else:
                old_name = proj["name"]
                old_proj_copy = dict(proj)
                for p in data["projects"]:
                    if p["name"] == old_name:
                        p["name"] = name; p["apps"] = apps
                        p["title_keywords"] = kws
                        p["hourly_rate"] = rate; p["estimated_hours"] = est_h
                        p["client_id"] = _resolved_cid
                        p["status"] = _sel_status
                        p["payment_status"] = _sel_payment
                if name != old_name:
                    sessions = db.load_sessions()
                    changed = False
                    for s in sessions:
                        if s.get("project") == old_name:
                            s["project"] = name; changed = True
                    if changed: db.save_sessions(sessions)
                    if self._tracker.current_project == old_name:
                        self._tracker.current_project = name
                db.save_data(data)
                updated = next((p for p in data["projects"] if p["name"] == name), {})
                bus.emit("project.updated", old=old_proj_copy, new=updated)

            win.destroy()
            self._refresh_list()

        win.bind("<Return>", lambda _: save())

    def _delete_project(self, name: str):
        def _do_delete():
            data = db.load_data()
            data["projects"] = [p for p in data["projects"] if p["name"] != name]
            db.save_data(data)
            self._refresh_list()
            bus.emit("project.deleted", project_name=name)

        confirm(
            self._app.root,
            title="Delete",
            message=f"Delete '{name}'?\nSession history is kept.",
            confirm_label="Delete",
            tone="danger",
            on_confirm=_do_delete,
        )

"""modules/history/ui.py — History tab UI (optimised).

Performance improvements vs original:
- Lazy loading: data is loaded only when the History tab is active.
- Dirty flag: tab switches that find no new data skip all rebuilds.
- Render key: widget tree is only destroyed/rebuilt when (filter, page,
  session_count) actually changes — repeated tab switches are free.
- Single-pass data load: load_data_cached() + load_sessions_cached()
  each called once per refresh (was 2× each = 4 disk reads).
- O(1) rate lookup: project-rate dict built once per refresh instead of
  an O(n×p) nested loop per session row.
- Pagination: >100 sessions are split into pages of 50; only the current
  page's widgets are created, bounding widget count at 50 regardless of
  total history size.
- Performance logging: load / group / widget / total timings written to
  debug.log and shown inline in the UI header.
"""
import datetime
import time
import tkinter as tk
from tkinter import messagebox, filedialog
import csv

from core.shared.events import bus
from core.shared import database as db, theme
from core.shared.helpers import mk_btn, fmt_duration, fmt_earnings, bind_mousewheel
from core.shared.logging import log as _log
from core import config as _config
from core.licensing import license as _license

# Sessions per page when total > 100
_PAGE_SIZE = 50


class HistoryUI:
    def __init__(self, app):
        self._app   = app
        self._frame = None

        # ── lazy-load / dirty state ──────────────────────────────────────
        self._is_active = False   # True only while HISTORY tab is visible
        self._dirty     = True    # True when data changed while tab hidden

        # ── render-key cache — skip widget rebuild when nothing changed ──
        # key = (filter_value, current_page, total_session_count)
        self._render_key   = None

        # ── pagination state ─────────────────────────────────────────────
        self._current_page = 0
        self._total_pages  = 1

    # ── Build ──────────────────────────────────────────────────────────────

    def build(self, parent) -> tk.Frame:
        t = theme.T()
        self._frame = tk.Frame(parent, bg=t["BG"])
        self._build_content()
        bus.on("app.tab_switched",  self._on_tab_switched)
        bus.on("session.saved",     self._on_data_changed)
        bus.on("session.added",     self._on_data_changed)
        bus.on("session.edited",    self._on_data_changed)
        bus.on("session.deleted",   self._on_data_changed)
        bus.on("project.created",   self._on_data_changed)
        bus.on("project.updated",   self._on_data_changed)
        bus.on("project.deleted",   self._on_data_changed)
        bus.on("app.theme_changed", self._on_theme_changed)
        bus.on("client.renamed",         self._on_data_changed)
        bus.on("client.deleted",         self._on_data_changed)
        bus.on("client.view_requested",  self._on_client_view_requested)
        bus.on("project.view_requested", self._on_project_view_requested)
        return self._frame

    def _build_content(self):
        t      = theme.T()
        BG     = t["BG"];  BG2 = t["BG2"]; BG3 = t["BG3"]
        ACCENT = t["ACCENT"]; TEXT = t["TEXT"]; MUTED = t["MUTED"]
        BORDER = t["BORDER"]
        f = self._frame

        # ── top action bar ────────────────────────────────────────────────
        top = tk.Frame(f, bg=BG)
        top.pack(fill="x", padx=24, pady=(18, 8))
        tk.Label(top, text="SESSION HISTORY", bg=BG, fg=MUTED,
                 font=("Courier", 8)).pack(side="left")
        # "+ Add Session" on the LEFT so it is always visible on narrow windows.
        # Invoice / Export buttons on the right may wrap off on small windows
        # but those are secondary actions.
        mk_btn(top, "+ Add Session", self._add_session,
               small=True).pack(side="left", padx=(12, 0))
        # Export CSV — Studio + Pro only
        if "reports" in _config.enabled_modules():
            mk_btn(top, "Export CSV", self._export_csv, small=True).pack(side="right")
        # Invoice — only when the license actually permits it (not just the build)
        if _license.has("invoices"):
            # Combine both invoice actions into one compact dropdown button
            _inv_mb = tk.Menubutton(
                top, text="📄 Invoice ▾",
                bg=t["BG3"], fg=t["TEXT"], relief="flat",
                font=("Courier", 9), padx=10, pady=6,
                cursor="hand2",
                highlightbackground=t["BORDER"], highlightthickness=1,
                activebackground=t["BG3"], activeforeground=t["ACCENT"])
            _inv_mb.pack(side="right", padx=(0, 8))
            _inv_menu = tk.Menu(_inv_mb, tearoff=0,
                                bg=t["BG3"], fg=t["TEXT"],
                                activebackground=t["BG2"],
                                activeforeground=t["ACCENT"],
                                font=("Courier", 9), bd=0)
            _inv_menu.add_command(label="📄  Generate from History",
                                  command=self._generate_invoice)
            _inv_menu.add_command(label="📄  Manual Invoice",
                                  command=self._manual_invoice)
            _inv_mb.configure(menu=_inv_menu)

        # ── filter row + perf label ───────────────────────────────────────
        fr = tk.Frame(f, bg=BG)
        fr.pack(fill="x", padx=24, pady=(0, 8))
        # Client filter first — narrows down the project list
        tk.Label(fr, text="Client:", bg=BG, fg=MUTED,
                 font=("Courier", 9)).pack(side="left")
        self._client_filter = tk.StringVar(value="All")
        self._client_menu   = tk.OptionMenu(fr, self._client_filter, "All",
                                            command=lambda _: self._on_client_filter_changed())
        self._client_menu.config(bg=BG3, fg=TEXT, relief="flat",
                                 font=("Courier", 9),
                                 highlightbackground=BORDER,
                                 activebackground=BORDER)
        self._client_menu["menu"].config(bg=BG3, fg=TEXT, font=("Courier", 9))
        self._client_menu.pack(side="left", padx=8)

        # Project filter second — scoped to selected client
        tk.Label(fr, text="Project:", bg=BG, fg=MUTED,
                 font=("Courier", 9)).pack(side="left", padx=(12, 0))
        self._hist_filter = tk.StringVar(value="All")
        self._hist_menu = tk.OptionMenu(fr, self._hist_filter, "All",
                                        command=lambda _: self._on_filter_changed())
        self._hist_menu.config(bg=BG3, fg=TEXT, relief="flat",
                               font=("Courier", 9),
                               highlightbackground=BORDER,
                               activebackground=BORDER)
        self._hist_menu["menu"].config(bg=BG3, fg=TEXT, font=("Courier", 9))
        self._hist_menu.pack(side="left", padx=4)

        # inline performance readout (right-aligned in filter row)
        self._perf_label = tk.Label(fr, text="", bg=BG, fg=MUTED,
                                    font=("Courier", 7))
        self._perf_label.pack(side="right")

        # ── chart mode radio ──────────────────────────────────────────────
        cc = tk.Frame(f, bg=BG)
        cc.pack(fill="x", padx=24, pady=(0, 6))
        self._chart_mode = tk.StringVar(value="week")
        for label, val in (("7 days", "week"), ("30 days", "month")):
            tk.Radiobutton(cc, text=label, variable=self._chart_mode, value=val,
                           bg=BG, fg=MUTED, selectcolor=BG, activebackground=BG,
                           activeforeground=ACCENT, font=("Courier", 8),
                           cursor="hand2",
                           command=self._refresh).pack(side="left", padx=(0, 12))

        # ── chart canvas ──────────────────────────────────────────────────
        self._chart_canvas = tk.Canvas(f, bg=BG2, highlightthickness=0, height=110)
        self._chart_canvas.pack(fill="x", padx=24, pady=(0, 10))

        # ── summary bar ───────────────────────────────────────────────────
        self._hist_summary = tk.Frame(f, bg=BG2, highlightbackground=BORDER,
                                      highlightthickness=1)
        self._hist_summary.pack(fill="x", padx=24, pady=(0, 10))

        # ── scrollable session list ───────────────────────────────────────
        lc = tk.Frame(f, bg=BG)
        lc.pack(fill="both", expand=True, padx=24, pady=(0, 0))
        self._hist_canvas = tk.Canvas(lc, bg=BG, highlightthickness=0)
        hsb = tk.Scrollbar(lc, orient="vertical",
                           command=self._hist_canvas.yview)
        self._hist_canvas.configure(yscrollcommand=hsb.set)
        hsb.pack(side="right", fill="y")
        self._hist_canvas.pack(side="left", fill="both", expand=True)
        self._hist_frame = tk.Frame(self._hist_canvas, bg=BG)
        hcw = self._hist_canvas.create_window((0, 0), window=self._hist_frame,
                                              anchor="nw")
        self._hist_frame.bind(
            "<Configure>",
            lambda e: self._hist_canvas.configure(
                scrollregion=self._hist_canvas.bbox("all")))
        self._hist_canvas.bind(
            "<Configure>",
            lambda e: self._hist_canvas.itemconfig(hcw, width=e.width))

        self._hist_propagate = bind_mousewheel(self._hist_canvas, self._hist_frame)

        # ── pagination bar (hidden when ≤ 100 sessions) ───────────────────
        self._pagination_frame = tk.Frame(f, bg=BG)
        self._pagination_frame.pack(fill="x", padx=24, pady=(4, 8))

    # ── Events ─────────────────────────────────────────────────────────────

    def _on_tab_switched(self, tab_name):
        self._is_active = (tab_name == "HISTORY")
        if self._is_active and self._dirty:
            # Deferred so the tab frame is fully visible before we measure widths
            try: self._app.root.after(10, self._refresh)
            except Exception: pass

    def _on_data_changed(self, **kwargs):
        """Called whenever sessions or projects change.

        Invalidates the sessions cache and the render key so the next
        _refresh() performs a full reload.  If the History tab is currently
        visible we refresh immediately; otherwise we just set the dirty flag
        and let _on_tab_switched trigger the refresh when the user returns.
        """
        db.invalidate_sessions_cache()
        self._dirty      = True
        self._render_key = None   # force widget rebuild on next refresh
        self._current_page = 0
        if self._is_active:
            try: self._app.root.after(0, self._refresh)
            except Exception: pass

    def _on_filter_changed(self):
        """Project dropdown changed — reset to page 0 and force rebuild."""
        self._current_page = 0
        self._render_key   = None
        self._refresh()

    def _on_client_view_requested(self, client_name=None, **kwargs):
        """Triggered from Settings > Clients — jump straight to this
        client's filtered session view."""
        if not client_name:
            return
        try:
            self._client_filter.set(client_name)
            self._current_page = 0
            self._render_key    = None
            self._refresh()
        except Exception:
            pass

    def _on_project_view_requested(self, project_name=None, **kwargs):
        """Triggered from Reports > By Project — jump straight to this
        project's filtered session view (resets client filter to All so
        the project is guaranteed to show up in the dropdown)."""
        if not project_name:
            return
        try:
            self._client_filter.set("All")
            self._hist_filter.set(project_name)
            self._current_page = 0
            self._render_key    = None
            self._refresh()
        except Exception:
            pass

    def _on_client_filter_changed(self):
        """Client dropdown changed — reset project filter and rebuild."""
        self._current_page = 0
        self._render_key   = None
        # Reset project filter to All when client changes
        if hasattr(self, "_hist_filter"):
            self._hist_filter.set("All")
        self._refresh()

    def _on_theme_changed(self, theme_name=None, **kwargs):
        try: self._app.root.after(0, self._rebuild_theme)
        except Exception: pass

    def _rebuild_theme(self):
        """Destroy and recreate all widgets, restoring volatile UI state."""
        filt   = self._hist_filter.get()  if self._hist_filter  else "All"
        mode   = self._chart_mode.get()   if self._chart_mode   else "week"
        cfilt  = self._client_filter.get()                  if hasattr(self, "_client_filter") else "All"
        t = theme.T()
        self._frame.config(bg=t["BG"])
        for w in self._frame.winfo_children():
            w.destroy()
        self._render_key = None
        # Always mark dirty: if _is_active is False when the theme event
        # fires (timing gap with after(0,...)), the tab switch handler will
        # trigger the refresh instead of leaving the tab blank.
        self._dirty = True
        self._build_content()
        self._hist_filter.set(filt)
        self._chart_mode.set(mode)
        if hasattr(self, "_client_filter"):
            self._client_filter.set(cfilt)
        if self._is_active:
            # Delay so Tkinter fully lays out new widgets before we paint
            # session rows and the chart into them.
            try: self._app.root.after(30, self._refresh)
            except Exception: pass

    # ── Refresh ────────────────────────────────────────────────────────────

    def _refresh(self):
        t_start = time.perf_counter()
        t = theme.T()

        # ── Phase 1: data loading (single pass, cached) ───────────────────
        t0 = time.perf_counter()
        data     = db.load_data_cached()          # ← was called 2× before
        sessions = db.load_sessions_cached()      # ← new mtime-cached read
        t_load   = time.perf_counter() - t0

        # ── Phase 2: session grouping / filtering ─────────────────────────
        t0 = time.perf_counter()
        filt        = self._hist_filter.get()
        client_filt = self._client_filter.get()                       if hasattr(self, "_client_filter") else "All"

        # Build client lookup structures
        clients     = data.get("clients", [])
        proj_list   = data.get("projects", [])
        # map project name → client name (for display)
        proj_client = {}
        for p in proj_list:
            cname = db.get_client_name(p.get("client_id", ""), clients)
            if cname:
                proj_client[p["name"]] = cname

        # Apply client filter first
        if client_filt != "All":
            client_obj = next((c for c in clients if c["name"] == client_filt), None)
            if client_obj:
                client_proj_names = {
                    p["name"] for p in proj_list
                    if p.get("client_id") == client_obj["id"]}
                sessions = [s for s in sessions
                            if s["project"] in client_proj_names]
                # When client is filtered, only show projects of that client
                # in the project dropdown
                proj_list = [p for p in proj_list
                             if p.get("client_id") == client_obj["id"]]

        if filt != "All":
            sessions = [s for s in sessions if s["project"] == filt]
        sessions = list(reversed(sessions))

        total_sessions = len(sessions)

        # Build project-rate lookup dict once — O(p) — replaces O(n×p) loop
        project_rates = {p["name"]: p.get("hourly_rate", 0)
                         for p in data.get("projects", [])}

        # Refresh project dropdown (scoped to current client filter)
        names = ["All"] + [p["name"] for p in proj_list]
        menu  = self._hist_menu["menu"]
        menu.delete(0, "end")
        for n in names:
            menu.add_command(
                label=n,
                command=lambda v=n: (self._hist_filter.set(v),
                                     self._on_filter_changed()))

        # Refresh client dropdown
        if hasattr(self, "_client_menu"):
            all_clients = data.get("clients", [])
            cmenu = self._client_menu["menu"]
            cmenu.delete(0, "end")
            for cn in ["All"] + [c["name"] for c in all_clients]:
                cmenu.add_command(
                    label=cn,
                    command=lambda v=cn: (self._client_filter.set(v),
                                         self._on_client_filter_changed()))

        # Summary stats
        total_secs = sum(s["duration"] for s in sessions)
        total_days = len({s["date"] for s in sessions})
        _rate      = project_rates.get(filt, 0) if filt != "All" else 0
        earn_str   = fmt_earnings(total_secs, _rate)
        t_group    = time.perf_counter() - t0

        # ── Phase 3: summary bar (always cheap — 2 labels) ───────────────
        for w in self._hist_summary.winfo_children():
            w.destroy()
        sr = tk.Frame(self._hist_summary, bg=t["BG2"])
        sr.pack(fill="x", padx=16, pady=10)
        tk.Label(sr, text=fmt_duration(total_secs), bg=t["BG2"], fg=t["ACCENT"],
                 font=("Courier", 20, "bold")).pack(side="left")
        meta = f"  {total_sessions} sessions · {total_days} days"
        if earn_str:
            meta += f"  ·  {earn_str}"
        tk.Label(sr, text=meta, bg=t["BG2"], fg=t["MUTED"],
                 font=("Courier", 9)).pack(side="left", anchor="s", pady=(0, 4))

        # Chart uses the same filtered sessions (single cached call, no 2nd load)
        self._chart_canvas.after(10, lambda s=sessions: self._draw_chart(s))

        # ── Phase 4: widget creation — guarded by render key ──────────────
        t0 = time.perf_counter()

        # Pagination: apply only when > 100 sessions
        if total_sessions > 100:
            self._total_pages  = max(1, (total_sessions + _PAGE_SIZE - 1) // _PAGE_SIZE)
            self._current_page = min(self._current_page, self._total_pages - 1)
            start         = self._current_page * _PAGE_SIZE
            page_sessions = sessions[start:start + _PAGE_SIZE]
        else:
            self._total_pages  = 1
            self._current_page = 0
            page_sessions      = sessions

        render_key = (filt, client_filt, self._current_page, total_sessions)
        if render_key == self._render_key:
            # Content is identical — skip full widget rebuild
            t_widgets = 0.0
            _log(f"[History] render skipped (key unchanged) — "
                 f"load {t_load*1000:.0f}ms  group {t_group*1000:.0f}ms  "
                 f"total {(time.perf_counter()-t_start)*1000:.0f}ms")
        else:
            self._render_key = render_key
            self._build_session_widgets(page_sessions, project_rates, t, proj_client)
            t_widgets = time.perf_counter() - t0

        self._update_pagination(total_sessions, t)

        # ── Phase 5: performance logging ──────────────────────────────────
        t_total  = time.perf_counter() - t_start
        perf_msg = (f"load {t_load*1000:.0f}ms  "
                    f"group {t_group*1000:.0f}ms  "
                    f"widgets {t_widgets*1000:.0f}ms  "
                    f"total {t_total*1000:.0f}ms")
        _log(f"[History] {perf_msg}  "
             f"({total_sessions} sessions, "
             f"page {self._current_page+1}/{self._total_pages})")
        try:
            self._perf_label.config(text=perf_msg)
        except Exception:
            pass

        self._dirty = False

    # ── Widget builders ────────────────────────────────────────────────────

    def _build_session_widgets(self, page_sessions, project_rates: dict, t, proj_client: dict = None):
        """Destroy and rebuild only the session list widgets for the current page."""
        for w in self._hist_frame.winfo_children():
            w.destroy()
        # Reset scroll to top on rebuild
        try: self._hist_canvas.yview_moveto(0)
        except Exception: pass

        if not page_sessions:
            tk.Label(self._hist_frame, text="No sessions yet.",
                     bg=t["BG"], fg=t["MUTED"],
                     font=("Courier", 10)).pack(pady=20)
            return

        prev_date = None
        for s in page_sessions:
            date = s["date"]
            if date != prev_date:
                tk.Label(self._hist_frame, text=date, bg=t["BG"], fg=t["MUTED"],
                         font=("Courier", 8)).pack(anchor="w", pady=(8, 2))
                prev_date = date

            row = tk.Frame(self._hist_frame, bg=t["BG2"],
                           highlightbackground=t["BORDER"], highlightthickness=1)
            row.pack(fill="x", pady=2)
            inner = tk.Frame(row, bg=t["BG2"])
            inner.pack(fill="x", padx=12, pady=8)

            left = tk.Frame(inner, bg=t["BG2"])
            left.pack(side="left", fill="x", expand=True)
            nr = tk.Frame(left, bg=t["BG2"])
            nr.pack(anchor="w")
            tk.Label(nr, text=s["project"], bg=t["BG2"], fg=t["TEXT"],
                     font=("Courier", 10, "bold")).pack(side="left")
            if s.get("auto"):
                tk.Label(nr, text="  AUTO", bg=t["BG2"], fg=t["MUTED"],
                         font=("Courier", 7)).pack(side="left")
            _sclient = (proj_client or {}).get(s["project"], "")
            if _sclient:
                tk.Label(nr, text=f"  ·  {_sclient}", bg=t["BG2"], fg=t["ACCENT"],
                         font=("Courier", 7)).pack(side="left")
            if s.get("note"):
                tk.Label(left, text=s["note"], bg=t["BG2"], fg=t["MUTED"],
                         font=("Courier", 8)).pack(anchor="w")
            ts = s.get("timestamp", "")[:16].replace("T", "  ")
            tk.Label(left, text=ts, bg=t["BG2"], fg=t["MUTED"],
                     font=("Courier", 8)).pack(anchor="w")

            # O(1) dict lookup instead of O(p) inner loop
            earn_s = fmt_earnings(s["duration"], project_rates.get(s["project"], 0))

            right_col = tk.Frame(inner, bg=t["BG2"])
            right_col.pack(side="right", anchor="n")
            tk.Label(right_col, text=fmt_duration(s["duration"]),
                     bg=t["BG2"], fg=t["ACCENT"],
                     font=("Courier", 11, "bold")).pack(anchor="e")
            if earn_s:
                tk.Label(right_col, text=earn_s, bg=t["BG2"], fg=t["AMBER"],
                         font=("Courier", 9)).pack(anchor="e")
            btn_row = tk.Frame(right_col, bg=t["BG2"])
            btn_row.pack(anchor="e", pady=(4, 0))
            mk_btn(btn_row, "Edit",
                   lambda _s=s: self._edit_session(_s),
                   small=True).pack(side="left", padx=(0, 4))
            mk_btn(btn_row, "✕",
                   lambda _s=s: self._delete_session(_s),
                   danger=True, small=True).pack(side="left")
        # Rebind scroll over all newly created session rows and their children
        try: self._hist_propagate(self._hist_frame)
        except Exception: pass

    def _update_pagination(self, total_sessions: int, t):
        """Render pagination controls; hidden when ≤ 100 sessions."""
        for w in self._pagination_frame.winfo_children():
            w.destroy()
        if total_sessions <= 100:
            return

        BG   = t["BG"]; MUTED = t["MUTED"]
        mk_btn(self._pagination_frame, "← Prev",
               self._prev_page, small=True).pack(side="left")
        tk.Label(
            self._pagination_frame,
            text=(f"  Page {self._current_page + 1} of {self._total_pages}"
                  f"  ({total_sessions} total sessions)  "),
            bg=BG, fg=MUTED, font=("Courier", 8),
        ).pack(side="left")
        mk_btn(self._pagination_frame, "Next →",
               self._next_page, small=True).pack(side="left")

    def _prev_page(self):
        if self._current_page > 0:
            self._current_page -= 1
            self._render_key   = None
            try: self._app.root.after(0, self._refresh)
            except Exception: pass

    def _next_page(self):
        if self._current_page < self._total_pages - 1:
            self._current_page += 1
            self._render_key   = None
            try: self._app.root.after(0, self._refresh)
            except Exception: pass

    # ── Chart ──────────────────────────────────────────────────────────────

    def _draw_chart(self, sessions):
        c = self._chart_canvas
        c.delete("all")
        t = theme.T()
        days  = 7 if self._chart_mode.get() == "week" else 30
        today = datetime.date.today()
        day_secs = {}
        for i in range(days):
            d = today - datetime.timedelta(days=days - 1 - i)
            day_secs[d.isoformat()] = 0
        for s in sessions:
            if s["date"] in day_secs:
                day_secs[s["date"]] += s["duration"]
        values  = list(day_secs.values())
        max_val = max(values) if any(values) else 1
        c.update_idletasks()
        W = c.winfo_width() or 400
        H = 110
        pad_l, pad_r, pad_t, pad_b = 38, 8, 10, 22
        chart_w = W - pad_l - pad_r
        chart_h = H - pad_t - pad_b
        n     = len(values)
        bar_w = max(2, (chart_w / n) * 0.65)
        gap   = chart_w / n
        max_h = max_val / 3600
        c.create_text(pad_l - 4, pad_t, text=f"{max_h:.1f}h",
                      anchor="ne", fill=t["MUTED"], font=("Courier", 7))
        c.create_text(pad_l - 4, pad_t + chart_h // 2,
                      text=f"{max_h/2:.1f}h", anchor="ne",
                      fill=t["MUTED"], font=("Courier", 7))
        c.create_line(pad_l, pad_t + chart_h, W - pad_r, pad_t + chart_h,
                      fill=t["BORDER"], width=1)
        for i, (date_str, secs) in enumerate(day_secs.items()):
            x_center = pad_l + gap * i + gap / 2
            bar_h    = int((secs / max_val) * chart_h) if secs else 0
            x0 = x_center - bar_w / 2; x1 = x_center + bar_w / 2
            y0 = pad_t + chart_h - bar_h; y1 = pad_t + chart_h
            col = t["ACCENT"] if date_str == today.isoformat() else "#3A4A1A"
            if bar_h > 0:
                c.create_rectangle(x0, y0, x1, y1, fill=col, outline="")
            lc = t["ACCENT"] if date_str == today.isoformat() else t["MUTED"]
            if days <= 7:
                dn = datetime.date.fromisoformat(date_str).strftime("%a")
                c.create_text(x_center, H - 4, text=dn, anchor="s",
                              fill=lc, font=("Courier", 7))
            elif i % 5 == 0 or date_str == today.isoformat():
                c.create_text(x_center, H - 4, text=date_str[8:],
                              anchor="s", fill=lc, font=("Courier", 7))
            if secs > 0 and bar_h > 14:
                hrs = secs / 3600
                c.create_text(
                    x_center, y0 - 2,
                    text=f"{hrs:.1f}" if hrs >= 1 else f"{int(secs//60)}m",
                    anchor="s", fill=t["ACCENT"], font=("Courier", 6))

    # ── Session CRUD ───────────────────────────────────────────────────────

    def _add_session(self):       self._session_dialog(None)
    def _edit_session(self, s):   self._session_dialog(s)

    def _session_dialog(self, session):
        data  = db.load_data_cached()
        names = [p["name"] for p in data.get("projects", [])]
        if not names:
            messagebox.showinfo("No Projects",
                                "Create a project first.", parent=self._frame)
            return
        t      = theme.T()
        BG     = t["BG"];  BG2 = t["BG2"]; BG3 = t["BG3"]
        ACCENT = t["ACCENT"]; TEXT = t["TEXT"]; MUTED = t["MUTED"]; BORDER = t["BORDER"]

        win = tk.Toplevel(self._app.root)
        win.title("Edit Session" if session else "Add Session")
        win.configure(bg=BG)
        win.bind("<Escape>", lambda e: win.destroy())
        win.resizable(False, False)
        win.grab_set()

        br = tk.Frame(win, bg=BG)
        br.pack(side="bottom", fill="x", padx=24, pady=12)
        f  = tk.Frame(win, bg=BG)
        f.pack(fill="both", expand=True, padx=24, pady=(18, 4))

        tk.Label(f, text="PROJECT", bg=BG, fg=MUTED,
                 font=("Courier", 8)).pack(anchor="w", pady=(0, 2))
        proj_var = tk.StringVar(
            value=session["project"] if session
            else (self._hist_filter.get() if self._hist_filter.get() != "All"
                  else names[0]))
        proj_menu = tk.OptionMenu(f, proj_var, *names)
        proj_menu.config(bg=BG2, fg=TEXT, relief="flat", font=("Courier", 10),
                         highlightbackground=BORDER, highlightthickness=1,
                         activebackground=BG3)
        proj_menu["menu"].config(bg=BG2, fg=TEXT, font=("Courier", 10))
        proj_menu.pack(fill="x", ipady=4)

        # Client — read-only, auto-populated from project
        _sess_data    = db.load_data_cached()
        _sess_clients = _sess_data.get("clients", [])
        _sess_pmap    = {p["name"]: db.get_client_name(
                            p.get("client_id", ""), _sess_clients)
                         for p in _sess_data.get("projects", [])}
        _client_info = tk.Label(f, text="", bg=BG2, fg=ACCENT,
                                font=("Courier", 9), anchor="w",
                                highlightbackground=BORDER, highlightthickness=1)
        _client_info.pack(fill="x", ipady=5, pady=(2, 0))

        def _update_client_info(*_):
            cname = _sess_pmap.get(proj_var.get(), "")
            _client_info.config(
                text=f"  Client: {cname}" if cname else "  Client: —",
                fg=ACCENT if cname else MUTED)
        proj_var.trace_add("write", _update_client_info)
        _update_client_info()

        tk.Label(f, text="DATE  (YYYY-MM-DD)", bg=BG, fg=MUTED,
                 font=("Courier", 8)).pack(anchor="w", pady=(12, 2))
        date_var = tk.StringVar(
            value=session["date"] if session
            else datetime.date.today().isoformat())
        tk.Entry(f, textvariable=date_var, bg=BG2, fg=TEXT,
                 insertbackground=TEXT, relief="flat", font=("Courier", 11),
                 highlightbackground=BORDER, highlightthickness=1).pack(
                     fill="x", ipady=6)

        tk.Label(f, text="DURATION", bg=BG, fg=MUTED,
                 font=("Courier", 8)).pack(anchor="w", pady=(12, 2))
        dur_row = tk.Frame(f, bg=BG)
        dur_row.pack(fill="x")
        es  = session.get("duration", 0) if session else 0
        h_v = tk.StringVar(value=str(es // 3600))
        m_v = tk.StringVar(value=str((es % 3600) // 60))
        s_v = tk.StringVar(value=str(es % 60))
        for var, lbl in ((h_v, "h"), (m_v, "m"), (s_v, "s")):
            tk.Entry(dur_row, textvariable=var, width=4, bg=BG2, fg=TEXT,
                     insertbackground=TEXT, relief="flat",
                     font=("Courier", 13), justify="center",
                     highlightbackground=BORDER, highlightthickness=1).pack(
                         side="left", ipady=6)
            tk.Label(dur_row, text=lbl, bg=BG, fg=MUTED,
                     font=("Courier", 11)).pack(side="left", padx=(2, 10))

        tk.Label(f, text="NOTE  (optional)", bg=BG, fg=MUTED,
                 font=("Courier", 8)).pack(anchor="w", pady=(12, 2))
        note_var = tk.StringVar(value=session.get("note", "") if session else "")
        tk.Entry(f, textvariable=note_var, bg=BG2, fg=TEXT,
                 insertbackground=TEXT, relief="flat", font=("Courier", 10),
                 highlightbackground=BORDER, highlightthickness=1).pack(
                     fill="x", ipady=6)
        win.geometry("380x420")

        def save():
            proj = proj_var.get().strip()
            date = date_var.get().strip()
            note = note_var.get().strip()
            try:
                datetime.date.fromisoformat(date)
            except ValueError:
                messagebox.showerror("Invalid Date",
                                     "Use YYYY-MM-DD format.", parent=win)
                return
            try:
                h   = int(h_v.get() or 0)
                m   = int(m_v.get() or 0)
                sec = int(s_v.get() or 0)
                dur = h * 3600 + m * 60 + sec
                assert dur > 0
            except (ValueError, AssertionError):
                messagebox.showerror("Invalid Duration",
                                     "Enter at least 1 second.", parent=win)
                return

            sessions = db.load_sessions()
            if session:
                sid = session.get("id", "")
                ts  = session.get("timestamp", "")
                for i, s_ in enumerate(sessions):
                    if ((sid and s_.get("id") == sid) or
                            (not sid and s_.get("timestamp") == ts)):
                        old = dict(sessions[i])
                        sessions[i].update(
                            project=proj, date=date, duration=dur, note=note)
                        if not sessions[i].get("id"):
                            sessions[i]["id"] = db.make_session_id()
                        db.save_sessions(sessions)
                        bus.emit("session.edited", old=old, new=sessions[i])
                        break
            else:
                new_s = {
                    "id":        db.make_session_id(),
                    "project":   proj,
                    "date":      date,
                    "duration":  dur,
                    "timestamp": f"{date}T00:00:00",
                    "note":      note,
                    "auto":      False,
                    "manual":    True,
                }
                sessions.append(new_s)
                db.save_sessions(sessions)
                bus.emit("session.added", session=new_s)
            win.destroy()
            self._refresh()

        mk_btn(br, "Save", save, accent=True).pack(side="right")
        tk.Button(br, text="Cancel", command=win.destroy,
                  bg=BG3, fg=MUTED, relief="flat", bd=0,
                  font=("Courier", 10), padx=14, pady=8,
                  cursor="hand2").pack(side="right", padx=(0, 8))
        win.bind("<Return>", lambda _: save())

    def _delete_session(self, session):
        proj = session.get("project", "")
        dur  = fmt_duration(session.get("duration", 0))
        date = session.get("date", "")
        if not messagebox.askyesno(
                "Delete Session",
                f"Delete this session?\n\n  {proj}\n  {date}  ·  {dur}\n\n"
                "This cannot be undone.", icon="warning"):
            return
        sessions = db.load_sessions()
        sid = session.get("id", ""); ts = session.get("timestamp", "")
        sessions = [s for s in sessions
                    if not ((sid and s.get("id") == sid)
                            or (not sid and s.get("timestamp") == ts
                                and s.get("project") == proj))]
        db.save_sessions(sessions)
        bus.emit("session.deleted", session=session)
        self._refresh()

    # ── CSV Export ─────────────────────────────────────────────────────────

    def _export_csv(self):
        filt     = self._hist_filter.get()
        sessions = db.load_sessions_cached()
        if filt != "All":
            sessions = [s for s in sessions if s["project"] == filt]
        if not sessions:
            messagebox.showinfo("Export", "No sessions to export.")
            return
        import datetime as _dt
        _ts = _dt.datetime.now().strftime("%Y-%m-%d_%H-%M")
        _proj_slug = filt.replace(" ", "_") if filt != "All" else "all_projects"
        path = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv")],
            initialfile=f"trackit_{_proj_slug}_{_ts}.csv")
        if not path: return
        with open(path, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            # Build client lookup for export
            _exp_data    = db.load_data_cached()
            _exp_clients = _exp_data.get("clients", [])
            _exp_pmap    = {p["name"]: db.get_client_name(
                                p.get("client_id", ""), _exp_clients)
                            for p in _exp_data.get("projects", [])}
            w.writerow(["Client", "Project", "Date", "Duration (s)", "Duration",
                        "Timestamp", "Note", "Auto"])
            for s in sessions:
                w.writerow([_exp_pmap.get(s["project"], ""),
                             s["project"], s["date"], s["duration"],
                             fmt_duration(s["duration"]),
                             s.get("timestamp", ""), s.get("note", ""),
                             "yes" if s.get("auto") else "no"])
        messagebox.showinfo("Export",
                            f"Exported {len(sessions)} sessions:\n{path}")

    # ── Invoice stubs ──────────────────────────────────────────────────────

    def _generate_invoice(self):
        proj_filt   = self._hist_filter.get()
        client_filt = (self._client_filter.get()
                       if hasattr(self, "_client_filter") else "All")

        if proj_filt != "All":
            # A specific project is selected — per-project invoice
            # (existing behaviour, individual sessions listed).
            bus.emit("invoice.generate_from_history", project=proj_filt)
        elif client_filt != "All":
            # A client is selected (no specific project) — client-level
            # invoice: one line per project showing total tracked hours,
            # with a picker to choose which of the client's projects to
            # include.
            bus.emit("invoice.generate_from_history_by_client",
                     client=client_filt)
        else:
            messagebox.showinfo(
                "Invoice",
                "Please filter by a Client or a specific Project first.\n"
                "(Use the dropdowns above)")

    def _manual_invoice(self):
        bus.emit("invoice.open_manual_dialog")

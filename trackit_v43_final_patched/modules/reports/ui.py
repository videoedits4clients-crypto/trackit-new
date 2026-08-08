"""modules/reports/ui.py — Reports tab UI."""
import datetime
import collections
import tkinter as tk
from tkinter import filedialog
import os

from core import config
from core.shared.events import bus
from core.shared import database as db, theme
from core.shared.empty_state import empty_state
from core.shared.helpers import mk_btn, fmt_duration, fmt_earnings, bind_mousewheel
from core.shared.message_dialog import alert
from core.shared.theme import FONT


class ReportsUI:
    def __init__(self, app):
        self._app   = app
        self._frame = None
        self._heat_tip = None

    def build(self, parent) -> tk.Frame:
        t = theme.T()
        self._frame = tk.Frame(parent, bg=t["BG"])
        self._build_content()
        bus.on("app.tab_switched", self._on_tab_switched)
        bus.on("app.theme_changed", self._on_theme_changed)
        return self._frame

    def _build_content(self):
        t  = theme.T()
        BG = t["BG"]; BG2 = t["BG2"]
        ACCENT = t["ACCENT"]; MUTED = t["MUTED"]
        f = self._frame

        # Row 1: time period selector
        top = tk.Frame(f, bg=BG)
        top.pack(fill="x", padx=24, pady=(16, 2))
        tk.Label(top, text="REPORTS", bg=BG, fg=MUTED,
                 font=FONT("caption")).pack(side="left")
        self._rep_mode = tk.StringVar(value="week")
        for label, val in (("This week", "week"), ("This month", "month"),
                           ("Last month", "lastmonth"), ("All time", "all")):
            tk.Radiobutton(top, text=label, variable=self._rep_mode, value=val,
                           bg=BG, fg=MUTED, selectcolor=BG, activebackground=BG,
                           activeforeground=ACCENT, font=FONT("body"),
                           cursor="hand2",
                           command=self._refresh).pack(side="left", padx=(0, 10))
        # Row 2: view toggle (left) + Export PDF (right) — separate row prevents clipping
        btn_row = tk.Frame(f, bg=BG)
        btn_row.pack(fill="x", padx=24, pady=(0, 8))
        self._rep_view = tk.StringVar(value="project")
        for vlbl, vval in (("By Project", "project"), ("By Client", "client")):
            tk.Radiobutton(btn_row, text=vlbl, variable=self._rep_view, value=vval,
                           bg=BG, fg=MUTED, selectcolor=BG, activebackground=BG,
                           activeforeground=ACCENT, font=FONT("body"),
                           cursor="hand2",
                           command=self._refresh).pack(side="left", padx=(0, 10))
        mk_btn(btn_row, "Export PDF", self._export_pdf, small=True).pack(side="right")

        lc = tk.Frame(f, bg=BG)
        lc.pack(fill="both", expand=True)
        self._rep_canvas = tk.Canvas(lc, bg=BG, highlightthickness=0)
        rsb = tk.Scrollbar(lc, orient="vertical",
                           command=self._rep_canvas.yview)
        self._rep_canvas.configure(yscrollcommand=rsb.set)
        rsb.pack(side="right", fill="y")
        self._rep_canvas.pack(side="left", fill="both", expand=True)
        self._rep_frame = tk.Frame(self._rep_canvas, bg=BG)
        rcw = self._rep_canvas.create_window((0, 0), window=self._rep_frame,
                                             anchor="nw")
        self._rep_frame.bind(
            "<Configure>",
            lambda e: self._rep_canvas.configure(
                scrollregion=self._rep_canvas.bbox("all")))
        self._rep_canvas.bind(
            "<Configure>",
            lambda e: self._rep_canvas.itemconfig(rcw, width=e.width))
        self._rep_propagate = bind_mousewheel(self._rep_canvas, self._rep_frame)

    def _on_tab_switched(self, tab_name):
        if tab_name == "REPORTS":
            try: self._app.root.after(10, self._refresh)
            except Exception: pass

    def _on_theme_changed(self, theme_name=None, **kwargs):
        try: self._app.root.after(0, self._rebuild_theme)
        except Exception: pass

    def _rebuild_theme(self):
        mode  = self._rep_mode.get()  if self._rep_mode  else "week"
        rview = self._rep_view.get()  if hasattr(self, "_rep_view") else "project"
        self._hide_tip()
        t = theme.T()
        self._frame.config(bg=t["BG"])
        for w in self._frame.winfo_children():
            w.destroy()
        self._build_content()
        self._rep_mode.set(mode)
        if hasattr(self, "_rep_view"):
            self._rep_view.set(rview)
        self._refresh()

    def _get_sessions(self):
        sessions = db.load_sessions()
        mode  = self._rep_mode.get()
        today = datetime.date.today()
        if mode == "week":
            start = today - datetime.timedelta(days=today.weekday())
            end   = today
        elif mode == "month":
            start = today.replace(day=1); end = today
        elif mode == "lastmonth":
            first = today.replace(day=1)
            last  = first - datetime.timedelta(days=1)
            start = last.replace(day=1); end = last
        else:
            start = datetime.date(2000, 1, 1); end = today
        filtered = [s for s in sessions
                    if start.isoformat() <= s["date"] <= end.isoformat()]
        return filtered, start, end

    def _get_previous_period_secs(self, mode, start, end):
        """Return total tracked seconds for the period immediately
        preceding [start, end] of the same length (week or month)."""
        all_sessions = db.load_sessions()
        if mode == "week":
            prev_start = start - datetime.timedelta(days=7)
            prev_end   = start - datetime.timedelta(days=1)
        elif mode == "month":
            # Previous calendar month, same day-count window isn't exact
            # for month, so just use the prior calendar month in full.
            prev_end   = start - datetime.timedelta(days=1)
            prev_start = prev_end.replace(day=1)
        else:
            return 0
        prev_sessions = [
            s for s in all_sessions
            if prev_start.isoformat() <= s["date"] <= prev_end.isoformat()]
        return sum(s["duration"] for s in prev_sessions)

    def _refresh(self):
        t = theme.T()
        BG = t["BG"]; BG2 = t["BG2"]; BG3 = t["BG3"]
        ACCENT = t["ACCENT"]; TEXT = t["TEXT"]; MUTED = t["MUTED"]; BORDER = t["BORDER"]
        for w in self._rep_frame.winfo_children():
            w.destroy()
        sessions, start, end = self._get_sessions()
        data     = db.load_data()
        projects = data.get("projects", [])

        if not sessions:
            empty_state(self._rep_frame, icon="info",
                        message="No sessions in this period.").pack(pady=30)
            return

        # Route to client view
        if hasattr(self, "_rep_view") and self._rep_view.get() == "client":
            self._refresh_client_view(sessions, data, start, end)
            return

        total_secs  = sum(s["duration"] for s in sessions)
        unique_days = len({s["date"] for s in sessions})
        avg_secs    = total_secs // unique_days if unique_days else 0
        total_earn  = 0
        for proj in projects:
            rate = proj.get("hourly_rate", 0)
            if rate:
                ps = sum(s["duration"] for s in sessions
                         if s["project"] == proj["name"])
                total_earn += (ps / 3600) * rate

        # ── Period-over-period comparison (week/month modes only) ───────
        # Computes the immediately preceding period of the same length and
        # shows a "+18% vs last week" style delta next to TOTAL TIME.
        _delta_text = None
        _delta_color = MUTED
        mode = self._rep_mode.get()
        if mode in ("week", "month"):
            prev_secs = self._get_previous_period_secs(mode, start, end)
            if prev_secs > 0:
                pct = ((total_secs - prev_secs) / prev_secs) * 100
                arrow = "▲" if pct >= 0 else "▼"
                _delta_color = ACCENT if pct >= 0 else t["RED"]
                period_label = "last week" if mode == "week" else "last month"
                _delta_text = f"{arrow} {abs(pct):.0f}% vs {period_label}"
            elif total_secs > 0:
                _delta_text = "first period with data"

        sum_card = tk.Frame(self._rep_frame, bg=BG2,
                            highlightbackground=BORDER, highlightthickness=1)
        sum_card.pack(fill="x", padx=24, pady=(8, 4))
        cols = tk.Frame(sum_card, bg=BG2)
        cols.pack(fill="x", padx=16, pady=12)
        earn_avg = total_earn / (total_secs / 3600) if total_secs else 0
        for label, value in [
            ("TOTAL TIME",  fmt_duration(total_secs)),
            ("ACTIVE DAYS", str(unique_days)),
            ("AVG / DAY",   fmt_duration(avg_secs)),
            ("EARNINGS",    fmt_earnings(total_secs, earn_avg) or "—"),
        ]:
            col = tk.Frame(cols, bg=BG2)
            col.pack(side="left", expand=True)
            tk.Label(col, text=value, bg=BG2, fg=ACCENT,
                     font=FONT("mono_data_lg")).pack()
            tk.Label(col, text=label, bg=BG2, fg=MUTED,
                     font=FONT("micro")).pack()
            if label == "TOTAL TIME" and _delta_text:
                tk.Label(col, text=_delta_text, bg=BG2, fg=_delta_color,
                         font=FONT("badge")).pack(pady=(2, 0))

        # Hours per project bars
        tk.Label(self._rep_frame, text="HOURS PER PROJECT", bg=BG, fg=MUTED,
                 font=FONT("caption")).pack(anchor="w", padx=24, pady=(16, 2))
        tk.Label(self._rep_frame, text="Click a project to view its sessions",
                 bg=BG, fg=MUTED, font=FONT("micro")).pack(
                     anchor="w", padx=24, pady=(0, 6))
        proj_secs = collections.Counter()
        proj_earn = collections.defaultdict(float)
        for s in sessions:
            proj_secs[s["project"]] += s["duration"]
        for proj in projects:
            rate = proj.get("hourly_rate", 0)
            if rate and proj["name"] in proj_secs:
                proj_earn[proj["name"]] = (proj_secs[proj["name"]] / 3600) * rate

        # Client lookup so each project bar can show which client it's for
        clients      = data.get("clients", [])
        proj_to_cname = {p["name"]: db.get_client_name(
                            p.get("client_id", ""), clients)
                         for p in projects}

        max_secs = max(proj_secs.values()) if proj_secs else 1
        for pname, secs in sorted(proj_secs.items(), key=lambda x: -x[1]):
            row = tk.Frame(self._rep_frame, bg=BG, cursor="hand2")
            row.pack(fill="x", padx=24, pady=(4, 0))

            def _jump_to_project(p=pname):
                bus.emit("project.view_requested", project_name=p)
                self._app._switch_tab("HISTORY")

            # Line 1: project name (+ client tag) on the left, duration on the right
            hdr = tk.Frame(row, bg=BG, cursor="hand2")
            hdr.pack(fill="x")
            name_lbl = tk.Label(hdr, text=pname, bg=BG, fg=TEXT,
                     font=FONT("body_bold"), anchor="w", cursor="hand2")
            name_lbl.pack(side="left")
            cname = proj_to_cname.get(pname, "")
            if cname:
                tk.Label(hdr, text=f"  ·  {cname}", bg=BG, fg=ACCENT,
                         font=FONT("caption"), cursor="hand2").pack(side="left")
            earn_s = f"  ·  ₹ {proj_earn[pname]:,.0f}" if proj_earn.get(pname) else ""
            tk.Label(hdr, text=fmt_duration(secs) + earn_s,
                     bg=BG, fg=MUTED, font=FONT("mono_data"),
                     anchor="e", cursor="hand2").pack(side="right")
            # Line 2: full-width proportional bar
            bar_bg = tk.Frame(row, bg=BG3, height=8, cursor="hand2")
            bar_bg.pack(fill="x", pady=(3, 6))
            bar_bg.update_idletasks()
            pct = secs / max_secs
            tk.Frame(bar_bg, bg=ACCENT, height=8).place(
                x=0, y=0, relwidth=pct, height=8)
            # Tooltip on both name and bar — shows full name + time + earnings
            tip_lines = [pname, fmt_duration(secs)]
            if cname:
                tip_lines.append(cname)
            if proj_earn.get(pname):
                tip_lines.append(f"₹ {proj_earn[pname]:,.0f}")
            tip_text = "  ·  ".join(tip_lines)
            # Click anywhere on the row to jump to History filtered by
            # this project; hover shows the tooltip with full details.
            for widget in (row, hdr, name_lbl, bar_bg):
                widget.bind("<Button-1>", lambda e, f=_jump_to_project: f())
                widget.bind("<Enter>",
                            lambda e, tx=tip_text:
                            self._show_tip(e.widget, tx))
                widget.bind("<Leave>", lambda e: self._hide_tip())

        # Heatmap
        tk.Label(self._rep_frame, text="DAILY ACTIVITY",
                 bg=BG, fg=MUTED, font=FONT("caption")).pack(
                     anchor="w", padx=24, pady=(18, 6))
        day_secs: dict[str, int] = collections.defaultdict(int)
        for s in sessions:
            day_secs[s["date"]] += s["duration"]
        if day_secs:
            all_dates = sorted(day_secs)
            d_start = datetime.date.fromisoformat(all_dates[0])
            d_end   = datetime.date.fromisoformat(all_dates[-1])
            d_start -= datetime.timedelta(days=d_start.weekday())
            heat_max = max(day_secs.values())
            heat_frame = tk.Frame(self._rep_frame, bg=BG)
            heat_frame.pack(fill="x", padx=24, pady=(0, 8))
            hdr_row = tk.Frame(heat_frame, bg=BG)
            hdr_row.pack(fill="x")
            tk.Label(hdr_row, text="", bg=BG, width=6).pack(side="left")
            for dn in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"):
                tk.Label(hdr_row, text=dn, bg=BG, fg=MUTED,
                         font=FONT("mono"), width=5).pack(side="left")
            cur = d_start
            while cur <= d_end:
                week_row = tk.Frame(heat_frame, bg=BG)
                week_row.pack(fill="x", pady=1)
                tk.Label(week_row, text=cur.strftime("%d %b"),
                         bg=BG, fg=MUTED, font=FONT("mono"), width=6).pack(side="left")
                for _ in range(7):
                    ds   = cur.isoformat()
                    secs = day_secs.get(ds, 0)
                    if secs:
                        intensity = secs / heat_max
                        r1, g1, b1 = int(BG[1:3], 16), int(BG[3:5], 16), int(BG[5:7], 16)
                        r2 = int(ACCENT[1:3], 16)
                        g2 = int(ACCENT[3:5], 16)
                        b2 = int(ACCENT[5:7], 16)
                        r = int(r1 + (r2 - r1) * intensity)
                        g = int(g1 + (g2 - g1) * intensity)
                        b = int(b1 + (b2 - b1) * intensity)
                        cell_color = f"#{r:02x}{g:02x}{b:02x}"
                        tip = fmt_duration(secs)
                    else:
                        cell_color = BG3; tip = ""
                    cell = tk.Frame(week_row, bg=cell_color, width=28, height=20,
                                   cursor="hand2" if secs else "arrow")
                    cell.pack(side="left", padx=1)
                    cell.pack_propagate(False)
                    if tip:
                        cell.bind("<Enter>",
                                  lambda e, tx=tip, d=cur.strftime("%d %b"):
                                  self._show_tip(e.widget, f"{d}: {tx}"))
                        cell.bind("<Leave>", lambda e: self._hide_tip())
                    cur += datetime.timedelta(days=1)

        # Day of week bars
        tk.Label(self._rep_frame, text="SESSIONS BY DAY OF WEEK",
                 bg=BG, fg=MUTED, font=FONT("caption")).pack(
                     anchor="w", padx=24, pady=(16, 6))
        dow_secs = [0] * 7
        for s in sessions:
            try:
                d = datetime.date.fromisoformat(s["date"])
                dow_secs[d.weekday()] += s["duration"]
            except Exception:
                pass
        dow_max = max(dow_secs) if dow_secs else 1
        dow_frame = tk.Frame(self._rep_frame, bg=BG)
        dow_frame.pack(fill="x", padx=24, pady=(0, 24))
        for i, (dn, secs) in enumerate(
                zip(("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"), dow_secs)):
            col = tk.Frame(dow_frame, bg=BG)
            col.pack(side="left", expand=True)
            bar_h = int((secs / dow_max) * 60) if dow_max else 0
            tk.Frame(col, bg=BG, height=60 - bar_h).pack()
            tk.Frame(col, bg=ACCENT, width=24, height=max(bar_h, 2)).pack()
            tk.Label(col, text=dn, bg=BG, fg=MUTED,
                     font=FONT("micro")).pack()
            tk.Label(col, text=fmt_duration(secs) if secs else "",
                     bg=BG, fg=MUTED, font=FONT("mono_data")).pack()
        # Rebind scroll over all newly created content
        try: self._rep_propagate(self._rep_frame)
        except Exception: pass

    def _refresh_client_view(self, sessions, data, start, end):
        """Render client-grouped totals with project breakdown."""
        import collections as _col
        t = theme.T()
        BG = t["BG"]; BG2 = t["BG2"]; BG3 = t["BG3"]
        ACCENT = t["ACCENT"]; TEXT = t["TEXT"]; MUTED = t["MUTED"]
        BORDER = t["BORDER"]

        clients  = data.get("clients", [])
        projects = data.get("projects", [])

        # map project_name → client_id and client_name
        proj_to_cid  = {p["name"]: p.get("client_id", "")  for p in projects}
        proj_to_cname = {p["name"]: db.get_client_name(
                            p.get("client_id", ""), clients) or "No Client"
                         for p in projects}
        proj_rates   = {p["name"]: p.get("hourly_rate", 0) for p in projects}

        # Aggregate: client → {total_secs, earn, projects: {name: secs}}
        client_data: dict = {}
        for s in sessions:
            pname  = s["project"]
            cname  = proj_to_cname.get(pname, "No Client")
            if cname not in client_data:
                client_data[cname] = {"secs": 0, "earn": 0.0,
                                      "projects": _col.defaultdict(int),
                                      "proj_earn": _col.defaultdict(float)}
            dur = s["duration"]
            client_data[cname]["secs"] += dur
            client_data[cname]["projects"][pname] += dur
            rate = proj_rates.get(pname, 0)
            if rate:
                client_data[cname]["earn"] += (dur / 3600) * rate
                client_data[cname]["proj_earn"][pname] += (dur / 3600) * rate

        total_all = sum(v["secs"] for v in client_data.values())
        if not total_all:
            return

        # Grand summary card
        total_earn_all = sum(v["earn"] for v in client_data.values())
        from core.shared.helpers import fmt_earnings
        sum_card = tk.Frame(self._rep_frame, bg=BG2,
                            highlightbackground=BORDER, highlightthickness=1)
        sum_card.pack(fill="x", padx=24, pady=(8, 4))
        cols = tk.Frame(sum_card, bg=BG2)
        cols.pack(fill="x", padx=16, pady=12)
        for label, value in [
            ("TOTAL TIME",   fmt_duration(total_all)),
            ("CLIENTS",      str(len(client_data))),
            ("PROJECTS",     str(len({p for s in sessions for p in [s["project"]]}))),
            ("EARNINGS",     f"₹ {total_earn_all:,.0f}" if total_earn_all else "—"),
        ]:
            col = tk.Frame(cols, bg=BG2)
            col.pack(side="left", expand=True)
            tk.Label(col, text=value, bg=BG2, fg=ACCENT,
                     font=FONT("mono_data_lg")).pack()
            tk.Label(col, text=label, bg=BG2, fg=MUTED,
                     font=FONT("micro")).pack()

        # One card per client, sorted by total time descending
        for cname, cinfo in sorted(client_data.items(),
                                    key=lambda x: -x[1]["secs"]):
            pct_of_all = int(cinfo["secs"] / total_all * 100) if total_all else 0

            # Client header card
            hdr = tk.Frame(self._rep_frame, bg=BG2,
                           highlightbackground=BORDER, highlightthickness=1)
            hdr.pack(fill="x", padx=24, pady=(12, 0))
            hdr_inner = tk.Frame(hdr, bg=BG2)
            hdr_inner.pack(fill="x", padx=14, pady=10)
            # Left: client name + share bar
            hl = tk.Frame(hdr_inner, bg=BG2)
            hl.pack(side="left", fill="x", expand=True)
            tk.Label(hl, text=cname, bg=BG2, fg=TEXT,
                     font=FONT("subheading")).pack(anchor="w")
            bar_bg = tk.Frame(hl, bg=BG3, height=6)
            bar_bg.pack(fill="x", pady=(4, 0))
            bar_bg.update_idletasks()
            tk.Frame(bar_bg, bg=ACCENT, height=6).place(
                x=0, y=0, relwidth=pct_of_all/100, height=6)
            # Right: total + earn
            hr = tk.Frame(hdr_inner, bg=BG2)
            hr.pack(side="right", anchor="n", padx=(12, 0))
            tk.Label(hr, text=fmt_duration(cinfo["secs"]),
                     bg=BG2, fg=ACCENT,
                     font=FONT("mono_data_lg")).pack(anchor="e")
            tk.Label(hr, text=f"{pct_of_all}% of total",
                     bg=BG2, fg=MUTED, font=FONT("micro")).pack(anchor="e")
            if cinfo["earn"]:
                tk.Label(hr, text=f"₹ {cinfo['earn']:,.0f}",
                         bg=BG2, fg=t["AMBER"],
                         font=FONT("mono_data")).pack(anchor="e")

            # Project breakdown under this client
            proj_frame = tk.Frame(self._rep_frame, bg=BG,
                                  highlightbackground=BG3, highlightthickness=1)
            proj_frame.pack(fill="x", padx=24, pady=(0, 2))
            max_proj_secs = max(cinfo["projects"].values()) if cinfo["projects"] else 1
            for pname, psecs in sorted(cinfo["projects"].items(),
                                        key=lambda x: -x[1]):
                prow = tk.Frame(proj_frame, bg=BG)
                prow.pack(fill="x", padx=18, pady=(5, 0))
                phdr = tk.Frame(prow, bg=BG)
                phdr.pack(fill="x")
                pname_lbl = tk.Label(phdr, text=pname, bg=BG, fg=TEXT,
                                     font=FONT("body"), anchor="w")
                pname_lbl.pack(side="left")
                pearn = cinfo["proj_earn"].get(pname, 0)
                pearn_s = f"  ·  ₹ {pearn:,.0f}" if pearn else ""
                tk.Label(phdr, text=fmt_duration(psecs) + pearn_s,
                         bg=BG, fg=MUTED, font=FONT("mono_data"),
                         anchor="e").pack(side="right")
                pbar_bg = tk.Frame(prow, bg=BG3, height=5)
                pbar_bg.pack(fill="x", pady=(2, 4))
                pbar_bg.update_idletasks()
                pp = psecs / max_proj_secs
                tk.Frame(pbar_bg, bg="#3A4A1A", height=5).place(
                    x=0, y=0, relwidth=pp, height=5)
                tip_t = f"{pname}: {fmt_duration(psecs)}" + (
                    f" · ₹ {pearn:,.0f}" if pearn else "")
                for w in (pname_lbl, pbar_bg):
                    w.bind("<Enter>", lambda e, tx=tip_t:
                           self._show_tip(e.widget, tx))
                    w.bind("<Leave>", lambda e: self._hide_tip())

        try: self._rep_propagate(self._rep_frame)
        except Exception: pass

    def _show_tip(self, widget, text):
        self._hide_tip()
        t = theme.T()
        self._heat_tip = tk.Toplevel(self._app.root)
        self._heat_tip.wm_overrideredirect(True)
        self._heat_tip.attributes("-topmost", True)
        x = widget.winfo_rootx() + 14
        y = widget.winfo_rooty() - 24
        self._heat_tip.wm_geometry(f"+{x}+{y}")
        tk.Label(self._heat_tip, text=text, bg=t["AMBER"], fg=t["BG"],
                 font=FONT("body"), padx=6, pady=3).pack()

    def _hide_tip(self):
        if self._heat_tip:
            try: self._heat_tip.destroy()
            except Exception: pass
            self._heat_tip = None

    def _export_pdf(self):
        sessions, start, end = self._get_sessions()
        if not sessions:
            alert(self._app.root, title="No data", message="No sessions in this period.")
            return
        data     = db.load_data()
        projects = data.get("projects", [])
        total_secs  = sum(s["duration"] for s in sessions)
        unique_days = len({s["date"] for s in sessions})
        proj_secs   = collections.Counter(s["project"] for s in sessions)
        for pn in list(proj_secs):
            proj_secs[pn] = sum(s["duration"] for s in sessions
                                if s["project"] == pn)
        proj_earn = collections.defaultdict(float)
        for proj in projects:
            rate = proj.get("hourly_rate", 0)
            if rate and proj["name"] in proj_secs:
                proj_earn[proj["name"]] = (proj_secs[proj["name"]] / 3600) * rate
        total_earn  = sum(proj_earn.values())
        mode_label  = {"week": "This Week", "month": "This Month",
                       "lastmonth": "Last Month", "all": "All Time"}.get(
                           self._rep_mode.get(), "")
        # Build client lookup for PDF
        _pdf_clients = data.get("clients", [])
        _pdf_pmap    = {p["name"]: db.get_client_name(
                            p.get("client_id", ""), _pdf_clients)
                        for p in projects}
        rows = ""
        for pname, secs in sorted(proj_secs.items(), key=lambda x: -x[1]):
            earn    = f"₹ {proj_earn[pname]:,.0f}" if proj_earn.get(pname) else "—"
            pct     = int(secs / total_secs * 100) if total_secs else 0
            cname   = _pdf_pmap.get(pname, "—")
            rows += (f"<tr><td>{cname}</td><td>{pname}</td>"
                     f"<td>{fmt_duration(secs)}</td>"
                     f"<td>{pct}%</td><td>{earn}</td></tr>")
        today_str = datetime.date.today().strftime("%d %B %Y")
        html = f"""<!DOCTYPE html><html><head><meta charset='utf-8'>
<style>*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:'Courier New',monospace;background:#fff;color:#111;
     max-width:820px;margin:40px auto;padding:0 32px;font-size:13px;line-height:1.7}}
.brand{{font-size:24px;font-weight:bold;letter-spacing:3px;margin-bottom:4px}}
.brand span{{color:#C8F135;background:#111;padding:0 3px}}
h2{{font-size:11px;text-transform:uppercase;letter-spacing:1px;color:#888;
    margin:24px 0 10px;border-bottom:1px solid #eee;padding-bottom:4px}}
.summary{{display:grid;grid-template-columns:repeat(4,1fr);gap:16px;
          margin:20px 0;padding:20px;background:#f8f8f8;border-left:4px solid #C8F135}}
.stat-val{{font-size:22px;font-weight:bold}}
.stat-lbl{{font-size:10px;color:#888;text-transform:uppercase}}
table{{width:100%;border-collapse:collapse}}
th{{text-align:left;font-size:10px;text-transform:uppercase;color:#aaa;
    padding:6px 0;border-bottom:2px solid #111}}
td{{padding:8px 0;border-bottom:1px solid #f0f0f0}}
.print-btn{{position:fixed;top:20px;right:20px;background:#C8F135;border:none;
            padding:10px 20px;font-family:monospace;font-weight:bold;cursor:pointer}}
@media print{{.print-btn{{display:none}}}}</style></head><body>
<button class='print-btn' onclick='window.print()'>🖨 Print / Save PDF</button>
<div class='brand'><span>TRACK</span>IT</div>
<div style='color:#888;font-size:12px'>{mode_label} Report &nbsp;·&nbsp;
{start.strftime("%d %b")} – {end.strftime("%d %b %Y")}</div>
<div class='summary'>
  <div><div class='stat-val'>{fmt_duration(total_secs)}</div>
       <div class='stat-lbl'>Total time</div></div>
  <div><div class='stat-val'>{unique_days}</div>
       <div class='stat-lbl'>Active days</div></div>
  <div><div class='stat-val'>{len(proj_secs)}</div>
       <div class='stat-lbl'>Projects</div></div>
  <div><div class='stat-val'>{"₹ "+f"{total_earn:,.0f}" if total_earn else "—"}</div>
       <div class='stat-lbl'>Earnings</div></div>
</div>
<h2>Hours per project</h2>
<table><tr><th>Client</th><th>Project</th><th>Time</th><th>Share</th><th>Earnings</th></tr>
{rows}</table>
<div style='margin-top:40px;font-size:10px;color:#aaa;border-top:1px solid #eee;
     padding-top:12px;display:flex;justify-content:space-between'>
  <span>Generated by TrackIt v{config.build_version()} · {today_str}</span>
  <span>Open in browser → Print → Save as PDF</span>
</div></body></html>"""
        path = filedialog.asksaveasfilename(
            defaultextension=".html",
            filetypes=[("HTML Report", "*.html"), ("All files", "*.*")],
            initialfile=(f"trackit_report_{mode_label.lower().replace(' ', '_')}_"
                         f"{datetime.date.today().isoformat()}.html"))
        if not path: return
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(html)
        os.startfile(path)

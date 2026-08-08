"""modules/invoices/ui.py — Invoice tab + invoice generation UI."""
import datetime
import os
import tkinter as tk
from tkinter import filedialog

from core.shared.events import bus
from core.shared import database as db, theme
from core.shared.empty_state import empty_state
from core.shared.helpers import mk_btn, fmt_duration, bind_mousewheel
from core.shared.message_dialog import alert, confirm
from core.shared.theme import FONT


class InvoicesUI:
    def __init__(self, app):
        self._app   = app
        self._frame = None

    def build(self, parent) -> tk.Frame:
        t = theme.T()
        self._frame = tk.Frame(parent, bg=t["BG"])
        self._build_content()
        bus.on("app.tab_switched",  self._on_tab_switched)
        bus.on("invoice.saved",     self._on_data_changed)
        bus.on("invoice.deleted",   self._on_data_changed)
        bus.on("app.theme_changed", self._on_theme_changed)
        return self._frame

    def _build_content(self):
        t  = theme.T()
        BG = t["BG"]; MUTED = t["MUTED"]; BORDER = t["BORDER"]
        f  = self._frame

        top = tk.Frame(f, bg=BG)
        top.pack(fill="x", padx=24, pady=(18, 8))
        tk.Label(top, text="INVOICE HISTORY", bg=BG, fg=MUTED,
                 font=FONT("caption")).pack(side="left")

        lc = tk.Frame(f, bg=BG)
        lc.pack(fill="both", expand=True, padx=24, pady=(0, 8))
        self._inv_canvas = tk.Canvas(lc, bg=BG, highlightthickness=0)
        isb = tk.Scrollbar(lc, orient="vertical",
                           command=self._inv_canvas.yview)
        self._inv_canvas.configure(yscrollcommand=isb.set)
        isb.pack(side="right", fill="y")
        self._inv_canvas.pack(side="left", fill="both", expand=True)
        self._inv_frame = tk.Frame(self._inv_canvas, bg=BG)
        icw = self._inv_canvas.create_window((0, 0), window=self._inv_frame,
                                             anchor="nw")
        self._inv_frame.bind(
            "<Configure>",
            lambda e: self._inv_canvas.configure(
                scrollregion=self._inv_canvas.bbox("all")))
        self._inv_canvas.bind(
            "<Configure>",
            lambda e: self._inv_canvas.itemconfig(icw, width=e.width))
        self._inv_propagate = bind_mousewheel(self._inv_canvas, self._inv_frame)

    def _on_tab_switched(self, tab_name):
        if tab_name == "INVOICES":
            try: self._app.root.after(10, self._refresh)
            except Exception: pass

    def _on_theme_changed(self, theme_name=None, **kwargs):
        try: self._app.root.after(0, self._rebuild_theme)
        except Exception: pass

    def _rebuild_theme(self):
        t = theme.T()
        self._frame.config(bg=t["BG"])
        for w in self._frame.winfo_children():
            w.destroy()
        self._build_content()
        self._refresh()

    def _on_data_changed(self, **kwargs):
        try: self._app.root.after(0, self._refresh)
        except Exception: pass

    def _refresh(self):
        t = theme.T()
        BG2 = t["BG2"]; BORDER = t["BORDER"]; MUTED = t["MUTED"]
        TEXT = t["TEXT"]
        for w in self._inv_frame.winfo_children():
            w.destroy()
        entries = db.load_invoice_log()
        if not entries:
            empty_state(self._inv_frame, icon="info", message="No invoices saved yet.",
                        action_label="Go to History",
                        on_action=lambda: self._app._switch_tab("HISTORY")).pack(pady=30)
            return
        for i, entry in enumerate(reversed(entries)):
            card = tk.Frame(self._inv_frame, bg=BG2,
                            highlightbackground=BORDER, highlightthickness=1)
            card.pack(fill="x", pady=4)
            inner = tk.Frame(card, bg=BG2)
            inner.pack(fill="x", padx=14, pady=10)
            left = tk.Frame(inner, bg=BG2)
            left.pack(side="left", fill="x", expand=True)
            tk.Label(left, text=entry.get("project", "Manual Invoice"),
                     bg=BG2, fg=TEXT, font=FONT("body_bold")).pack(anchor="w")
            client = entry.get("client", "")
            amount = entry.get("amount", "")
            meta   = f"{entry.get('date', '')}"
            if client: meta += f"  ·  {client}"
            if amount: meta += f"  ·  {amount}"
            tk.Label(left, text=meta, bg=BG2, fg=MUTED,
                     font=FONT("mono_data")).pack(anchor="w", pady=(2, 0))
            path  = entry.get("path", "")
            right = tk.Frame(inner, bg=BG2)
            right.pack(side="right", anchor="n")
            real_idx = len(entries) - 1 - i

            def open_inv(p=path):
                if os.path.exists(p):
                    os.startfile(p)
                else:
                    alert(self._app.root, title="Not found",
                          message=f"Invoice file not found:\n{p}", tone="warning")

            def delete_inv(idx=real_idx):
                def _do_delete():
                    ents = db.load_invoice_log()
                    ents.pop(idx)
                    db.save_invoice_log(ents)
                    bus.emit("invoice.deleted", index=idx)
                    self._refresh()

                confirm(
                    self._app.root,
                    title="Delete",
                    message="Remove from history?\n(File on disk not deleted)",
                    confirm_label="Remove",
                    tone="danger",
                    on_confirm=_do_delete,
                )

            def redit_inv(e=entry):
                form = e.get("form")
                if not form:
                    alert(self._app.root, title="Cannot Re-edit",
                          message="Saved before re-editing was supported.\n"
                                  "Use Open to view it.")
                    return
                inv_type = e.get("type")
                if inv_type == "manual":
                    self.open_manual_dialog(prefill=form)
                elif inv_type == "client":
                    self._reopen_client_invoice(form)
                else:
                    self._reopen_auto_invoice(form)

            mk_btn(right, "Open",    open_inv,  small=True).pack(anchor="e")
            mk_btn(right, "Re-edit", redit_inv, small=True).pack(
                anchor="e", pady=(4, 0))
            mk_btn(right, "Remove",  delete_inv, danger=True,
                   small=True).pack(anchor="e", pady=(4, 0))
        # Rebind scroll over all newly created invoice cards
        try: self._inv_propagate(self._inv_frame)
        except Exception: pass

    # ── Generate from history ──────────────────────────────────────────────

    def generate_from_history(self, project, **kwargs):
        """Called via event bus when History tab requests an invoice."""
        sessions = [s for s in db.load_sessions() if s["project"] == project]
        if not sessions:
            alert(self._app.root, title="Invoice", message="No sessions found for this project.")
            return
        data = db.load_data()
        proj_data = next(
            (p for p in data.get("projects", []) if p["name"] == project), {})
        self._show_session_selector(project, sessions, proj_data, data)

    def generate_from_history_by_client(self, client, **kwargs):
        """Called via event bus when History tab requests a CLIENT-level
        invoice (Client filter selected, Project filter left on All).

        Unlike the per-project flow, this aggregates ALL of the client's
        projects, lets the user pick which ones to include, and bills by
        total tracked hours per project rather than individual sessions.
        """
        data     = db.load_data()
        clients  = data.get("clients", [])
        client_obj = next((c for c in clients if c["name"] == client), None)
        if not client_obj:
            alert(self._app.root, title="Invoice", message=f'Client "{client}" not found.')
            return

        projects = [p for p in data.get("projects", [])
                    if p.get("client_id") == client_obj["id"]]
        if not projects:
            alert(self._app.root, title="Invoice",
                  message=f'"{client}" has no projects linked yet.')
            return

        all_sessions = db.load_sessions()
        proj_rows = []
        for p in projects:
            secs = sum(s["duration"] for s in all_sessions
                       if s["project"] == p["name"])
            if secs > 0:
                proj_rows.append({"project": p["name"], "seconds": secs,
                                  "rate": p.get("hourly_rate", 0)})

        if not proj_rows:
            alert(self._app.root, title="Invoice",
                  message=f'No tracked time found for any of "{client}"\'s '
                          "projects yet.")
            return

        self._show_project_selector(client, proj_rows, data)

    def _show_project_selector(self, client_name, proj_rows, data):
        """Checkbox list of a CLIENT's projects with total tracked hours —
        the project-level equivalent of _show_session_selector."""
        t = theme.T()
        BG = t["BG"]; BG2 = t["BG2"]; BG3 = t["BG3"]
        ACCENT = t["ACCENT"]; TEXT = t["TEXT"]; MUTED = t["MUTED"]; BORDER = t["BORDER"]

        sel_win = tk.Toplevel(self._app.root)
        sel_win.title(f"Select projects — {client_name}")
        sel_win.configure(bg=BG)
        sel_win.geometry("520x460")
        sel_win.resizable(True, True)
        sel_win.grab_set()
        sel_win.bind("<Escape>", lambda e: sel_win.destroy())

        tk.Label(sel_win, text=f"PROJECTS FOR  {client_name.upper()}",
                 bg=BG, fg=MUTED, font=FONT("caption")).pack(
                     anchor="w", padx=20, pady=(14, 6))

        lf = tk.Frame(sel_win, bg=BG)
        lf.pack(fill="both", expand=True, padx=20, pady=(0, 8))
        cv = tk.Canvas(lf, bg=BG, highlightthickness=0)
        sb = tk.Scrollbar(lf, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        cv.pack(side="left", fill="both", expand=True)
        inner = tk.Frame(cv, bg=BG)
        cw = cv.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>",
                   lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cv.bind("<Configure>",
                lambda e: cv.itemconfig(cw, width=e.width))

        check_vars = []
        for row_data in sorted(proj_rows, key=lambda x: -x["seconds"]):
            row = tk.Frame(inner, bg=BG2, highlightbackground=BORDER,
                           highlightthickness=1)
            row.pack(fill="x", pady=2)
            var = tk.BooleanVar(value=True)
            check_vars.append((var, row_data))
            tk.Checkbutton(row, variable=var, bg=BG2, fg=ACCENT,
                           selectcolor=BG3, activebackground=BG2,
                           relief="flat", bd=0).pack(side="left", padx=(8, 4))
            tk.Label(row, text=row_data["project"], bg=BG2, fg=TEXT,
                     font=FONT("body_bold"), anchor="w").pack(
                         side="left", fill="x", expand=True, padx=(4, 8), pady=8)
            tk.Label(row, text=fmt_duration(row_data["seconds"]),
                     bg=BG2, fg=ACCENT, font=FONT("mono_data"),
                     width=12).pack(side="right", padx=(0, 8))

        sel_row = tk.Frame(sel_win, bg=BG)
        sel_row.pack(fill="x", padx=20, pady=(0, 4))
        mk_btn(sel_row, "Select All",
               lambda: [v.set(True) for v, _ in check_vars],
               small=True).pack(side="left")
        mk_btn(sel_row, "Select None",
               lambda: [v.set(False) for v, _ in check_vars],
               small=True).pack(side="left", padx=(8, 0))

        br = tk.Frame(sel_win, bg=BG)
        br.pack(fill="x", padx=20, pady=10)

        def proceed():
            chosen = [r for v, r in check_vars if v.get()]
            if not chosen:
                alert(sel_win, title="No projects",
                      message="Select at least one project.", tone="warning")
                return
            sel_win.destroy()
            self._invoice_preview_client(client_name, chosen, data)

        mk_btn(br, "Preview Invoice →", proceed, accent=True).pack(side="right")
        tk.Button(br, text="Cancel", command=sel_win.destroy, bg=BG3, fg=MUTED,
                  relief="flat", bd=0, font=FONT("body"), padx=14, pady=8,
                  cursor="hand2").pack(side="right", padx=(0, 8))

    def _invoice_preview_client(self, client_name, proj_rows, data, prefill=None):
        """Editable invoice preview for a CLIENT-level invoice — one line
        per project (total tracked hours), not one line per session.

        *prefill*, when given (Re-edit flow), restores every field exactly
        as it was saved — invoice number, date, rates, amounts — instead of
        recomputing fresh defaults from the projects' CURRENT hourly rate.
        """
        from modules.invoices.services import build_client_invoice_html, save_invoice_entry
        t = theme.T()
        BG = t["BG"]; BG2 = t["BG2"]; BG3 = t["BG3"]
        ACCENT = t["ACCENT"]; TEXT = t["TEXT"]; MUTED = t["MUTED"]
        AMBER = t["AMBER"]; BORDER = t["BORDER"]

        pf = prefill or {}
        inv_det = data.get("invoice_details", {})
        today_s = datetime.date.today().strftime("%d %B %Y")
        # Only generate a new sequential number on first creation —
        # re-editing an existing invoice (prefill set) reuses its number.
        inv_num = pf.get("inv_num") or db.peek_invoice_number()

        win = tk.Toplevel(self._app.root)
        win.title("Invoice Preview")
        win.configure(bg=BG)
        win.geometry("640x700")
        win.resizable(True, True)
        win.bind("<Escape>", lambda e: win.destroy())

        br = tk.Frame(win, bg=BG)
        br.pack(side="bottom", fill="x", padx=20, pady=10)
        tk.Label(win, text="INVOICE PREVIEW  —  edit any field before saving",
                 bg=BG, fg=MUTED, font=FONT("caption")).pack(
                     anchor="w", padx=20, pady=(12, 6))

        container = tk.Frame(win, bg=BG)
        container.pack(fill="both", expand=True)
        cf = tk.Canvas(container, bg=BG, highlightthickness=0)
        sb = tk.Scrollbar(container, orient="vertical", command=cf.yview)
        cf.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        cf.pack(side="left", fill="both", expand=True)
        f = tk.Frame(cf, bg=BG)
        cw = cf.create_window((0, 0), window=f, anchor="nw")
        cf.bind("<Configure>", lambda e: cf.itemconfig(cw, width=e.width))
        f.bind("<Configure>",
               lambda e: cf.configure(scrollregion=cf.bbox("all")))
        bind_mousewheel(cf)

        def field(label, value, mono=False):
            tk.Label(f, text=label, bg=BG, fg=MUTED,
                     font=FONT("caption")).pack(anchor="w", padx=20, pady=(8, 2))
            var = tk.StringVar(value=value)
            tk.Entry(f, textvariable=var, bg=BG2, fg=TEXT,
                     insertbackground=TEXT, relief="flat",
                     font=FONT("mono") if mono else FONT("body"),
                     highlightbackground=BORDER, highlightthickness=1).pack(
                         fill="x", padx=20, ipady=5)
            return var

        v_inv_num      = field("Invoice Number", pf.get("inv_num", inv_num), mono=True)
        v_date         = field("Date", pf.get("date", today_s))
        v_your_name    = field("From — Name / Business",
                               pf.get("your_name", inv_det.get("your_name", "")))
        v_your_email   = field("Your Email",
                               pf.get("your_email", inv_det.get("your_email", "")))
        v_gst          = field("GST Number (optional)",
                               pf.get("gst", inv_det.get("gst_number", "")))
        v_client       = field("Client Name", pf.get("client", client_name))
        v_client_email = field("Client Email (optional)", pf.get("client_email", ""))
        tk.Label(f, text="CLIENT INFO  (address, GST, notes — optional)",
                 bg=BG, fg=MUTED, font=FONT("caption")).pack(
                     anchor="w", padx=20, pady=(8, 2))
        ci_frame = tk.Frame(f, bg=BG2, highlightbackground=BORDER,
                            highlightthickness=1)
        ci_frame.pack(fill="x", padx=20)
        client_info_text = tk.Text(ci_frame, bg=BG2, fg=TEXT,
                                   insertbackground=TEXT, relief="flat",
                                   font=FONT("body"), height=4, wrap="word")
        client_info_text.pack(fill="x", padx=4, pady=4)
        if pf.get("client_info"):
            client_info_text.insert("1.0", pf["client_info"])

        v_notes = field("Payment Terms",
                        pf.get("notes", inv_det.get("invoice_terms", "")))
        v_bank  = field("Bank / UPI Details",
                        pf.get("bank", inv_det.get("bank_details", "")))

        # Show/hide the "Time Tracked" column in the generated invoice —
        # some clients only want to see line items + amounts, not hours.
        show_hours_var = tk.BooleanVar(value=pf.get("show_hours", True))
        tk.Checkbutton(f, text="Show \"Time Tracked\" column on invoice",
                       variable=show_hours_var, bg=BG, fg=TEXT,
                       selectcolor=BG3, activebackground=BG,
                       font=FONT("body"), cursor="hand2").pack(
                           anchor="w", padx=20, pady=(10, 0))

        # ── Per-project line items ────────────────────────────────────────
        tk.Label(f, text=f"PROJECTS  ({len(proj_rows)} included)",
                 bg=BG, fg=MUTED, font=FONT("caption")).pack(
                     anchor="w", padx=20, pady=(14, 4))

        item_vars = []   # (row_data, name_var, rate_var, amount_var)
        for row_data in proj_rows:
            row = tk.Frame(f, bg=BG2, highlightbackground=BORDER,
                           highlightthickness=1)
            row.pack(fill="x", padx=20, pady=2)

            top_row = tk.Frame(row, bg=BG2)
            top_row.pack(fill="x", padx=8, pady=(6, 2))
            name_var = tk.StringVar(value=row_data["project"])
            tk.Entry(top_row, textvariable=name_var, bg=BG2, fg=TEXT,
                     insertbackground=TEXT, relief="flat",
                     font=FONT("body_bold"), bd=0).pack(
                         side="left", fill="x", expand=True)
            tk.Label(top_row, text=fmt_duration(row_data["seconds"]),
                     bg=BG2, fg=ACCENT, font=FONT("mono_data")).pack(
                         side="right")

            bottom_row = tk.Frame(row, bg=BG2)
            bottom_row.pack(fill="x", padx=8, pady=(0, 6))
            tk.Label(bottom_row, text="Rate ₹", bg=BG2, fg=MUTED,
                     font=FONT("caption")).pack(side="left")
            rate_var = tk.StringVar(
                value=str(int(row_data["rate"])) if row_data["rate"] else "")
            rate_entry = tk.Entry(bottom_row, textvariable=rate_var, width=8,
                                  bg=BG3, fg=TEXT, insertbackground=TEXT,
                                  relief="flat", font=FONT("mono_data"),
                                  highlightbackground=BORDER,
                                  highlightthickness=1)
            rate_entry.pack(side="left", padx=(4, 12), ipady=2)
            tk.Label(bottom_row, text="/hr  →  ₹", bg=BG2, fg=MUTED,
                     font=FONT("caption")).pack(side="left")
            # On re-edit, use the exact amount that was saved before —
            # don't silently recompute it (the user may have manually
            # overridden it away from rate × hours the first time).
            if row_data.get("amount_override"):
                amount_var = tk.StringVar(value=row_data["amount_override"])
            else:
                default_amt = ((row_data["seconds"] / 3600) * row_data["rate"]
                               if row_data["rate"] else 0)
                amount_var = tk.StringVar(
                    value=f"{default_amt:,.0f}" if default_amt else "")
            amt_entry = tk.Entry(bottom_row, textvariable=amount_var, width=10,
                                 bg=BG3, fg=ACCENT, insertbackground=TEXT,
                                 relief="flat", font=FONT("mono_data"),
                                 highlightbackground=BORDER,
                                 highlightthickness=1)
            amt_entry.pack(side="left", padx=(4, 0), ipady=2)

            item_vars.append((row_data, name_var, rate_var, amount_var))

        def recalc_all():
            total = 0.0
            for row_data, _, rate_var, amount_var in item_vars:
                try:
                    r = float(rate_var.get().replace(",", "").strip())
                except (ValueError, AttributeError):
                    r = 0
                amt = (row_data["seconds"] / 3600) * r if r else 0
                amount_var.set(f"{amt:,.0f}" if amt else "")
                total += amt
            v_total.set(f"{total:,.0f}" if total else "")

        recalc_row = tk.Frame(f, bg=BG)
        recalc_row.pack(fill="x", padx=20, pady=(4, 0))
        mk_btn(recalc_row, "↻ Recalculate All", recalc_all,
               small=True).pack(side="left")

        # Total
        tot_row = tk.Frame(f, bg=BG3, highlightbackground=ACCENT,
                           highlightthickness=1)
        tot_row.pack(fill="x", padx=20, pady=(10, 16))
        tk.Label(tot_row, text="TOTAL DUE  ₹", bg=BG3, fg=TEXT,
                 font=FONT("body_bold")).pack(
                     side="left", padx=(12, 6), pady=10)
        if pf.get("total"):
            v_total = tk.StringVar(value=pf["total"])
        else:
            default_total = sum(
                (r["seconds"] / 3600) * r["rate"] for r in proj_rows if r["rate"])
            v_total = tk.StringVar(
                value=f"{default_total:,.0f}" if default_total else "")
        tk.Entry(tot_row, textvariable=v_total, bg=BG3, fg=ACCENT,
                 insertbackground=ACCENT, relief="flat",
                 font=FONT("mono_data_lg"), width=14,
                 highlightbackground=ACCENT, highlightthickness=0).pack(
                     side="left", ipady=6)
        tk.Label(tot_row, text="  (edit to override)", bg=BG3, fg=MUTED,
                 font=FONT("caption")).pack(side="left")

        def save_invoice():
            _ci_raw = client_info_text.get("1.0", "end").strip()
            items = []
            for row_data, name_var, rate_var, amount_var in item_vars:
                # Store raw seconds + rate (not just display strings) so
                # Re-edit can rebuild exact numeric state, not just text.
                try:
                    _r = float(rate_var.get().replace(",", "").strip())
                except (ValueError, AttributeError):
                    _r = 0
                items.append({
                    "project":     name_var.get(),
                    "seconds":     row_data["seconds"],
                    "rate":        _r,
                    "hours_label": fmt_duration(row_data["seconds"]),
                    "amount":      amount_var.get(),
                })
            # Consume the counter only on actual save (not on open/preview)
            final_inv_num = (pf.get("inv_num")
                             if pf.get("inv_num")
                             else db.consume_invoice_number())
            form_data = {
                "inv_num":      final_inv_num,
                "date":         v_date.get(),
                "your_name":    v_your_name.get(),
                "your_email":   v_your_email.get(),
                "gst":          v_gst.get(),
                "client":       v_client.get(),
                "client_email": v_client_email.get(),
                "client_info":  _ci_raw,
                "notes":        v_notes.get(),
                "bank":         v_bank.get(),
                "total":        v_total.get(),
                "show_hours":   show_hours_var.get(),
                "items":        items,
            }
            html = build_client_invoice_html(form_data, v_date.get())

            # Filename matches the convention used by the other invoice
            # flows: invoice_{sanitized_name}_{date}.html — sanitized on
            # the CLIENT name here since a client invoice spans multiple
            # projects. Previously this used the invoice number alone,
            # which collides every time you generate more than one
            # invoice on the same day (INV-YYYYMMDD is the same for all).
            import re as _re
            safe = _re.sub(r'[^\w\s-]', '', v_client.get()).strip().replace(' ', '_')
            from tkinter import filedialog as _fd
            path = _fd.asksaveasfilename(
                defaultextension=".html",
                filetypes=[("HTML Invoice", "*.html"), ("All files", "*.*")],
                initialfile=(f"invoice_{safe}_"
                             f"{datetime.date.today().isoformat()}.html"))
            if not path:
                return
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(html)

            n_proj = len(items)
            save_invoice_entry({
                "type":    "client",
                # "project" key drives the title shown in Invoice History —
                # without this it silently fell back to "Manual Invoice"
                # for every client-level invoice, which was the real bug.
                "project": f"{v_client.get()}  ·  {n_proj} project"
                           f"{'s' if n_proj != 1 else ''}",
                "client":  v_client.get(),
                "amount":  (f"₹ {v_total.get()}" if v_total.get() else ""),
                "date":    v_date.get(),
                "path":    path,
                "form":    form_data,
            })
            win.destroy()
            try: os.startfile(path)
            except Exception: pass

        mk_btn(br, "Save Invoice", save_invoice, accent=True).pack(side="right")
        tk.Button(br, text="Cancel", command=win.destroy, bg=BG3, fg=MUTED,
                  relief="flat", bd=0, font=FONT("body"), padx=14, pady=8,
                  cursor="hand2").pack(side="right", padx=(0, 8))

    def _show_session_selector(self, project_name, sessions, proj_data, data):
        t = theme.T()
        BG = t["BG"]; BG2 = t["BG2"]; BG3 = t["BG3"]
        ACCENT = t["ACCENT"]; TEXT = t["TEXT"]; MUTED = t["MUTED"]; BORDER = t["BORDER"]

        sel_win = tk.Toplevel(self._app.root)
        sel_win.title("Select sessions for invoice")
        sel_win.configure(bg=BG)
        sel_win.geometry("520x500")
        sel_win.resizable(True, True)
        sel_win.grab_set()
        tk.Label(sel_win, text="SELECT SESSIONS TO INCLUDE",
                 bg=BG, fg=MUTED, font=FONT("caption")).pack(
                     anchor="w", padx=20, pady=(14, 6))
        lf = tk.Frame(sel_win, bg=BG)
        lf.pack(fill="both", expand=True, padx=20, pady=(0, 8))
        cv = tk.Canvas(lf, bg=BG, highlightthickness=0)
        sb = tk.Scrollbar(lf, orient="vertical", command=cv.yview)
        cv.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        cv.pack(side="left", fill="both", expand=True)
        inner = tk.Frame(cv, bg=BG)
        cw = cv.create_window((0, 0), window=inner, anchor="nw")
        inner.bind("<Configure>",
                   lambda e: cv.configure(scrollregion=cv.bbox("all")))
        cv.bind("<Configure>",
                lambda e: cv.itemconfig(cw, width=e.width))
        check_vars = []
        for s in sorted(sessions, key=lambda x: x["date"], reverse=True):
            row = tk.Frame(inner, bg=BG2, highlightbackground=BORDER,
                           highlightthickness=1)
            row.pack(fill="x", pady=2)
            var = tk.BooleanVar(value=True)
            check_vars.append((var, s))
            tk.Checkbutton(row, variable=var, bg=BG2, fg=ACCENT,
                           selectcolor=BG3, activebackground=BG2,
                           relief="flat", bd=0).pack(side="left", padx=(8, 4))
            tk.Label(row, text=s["date"], bg=BG2, fg=MUTED,
                     font=FONT("mono"), width=12).pack(side="left")
            tk.Label(row, text=fmt_duration(s["duration"]), bg=BG2, fg=ACCENT,
                     font=FONT("mono_data"), width=12).pack(side="left")
            note = s.get("note", "")[:40]
            tk.Label(row, text=note, bg=BG2, fg=MUTED,
                     font=FONT("caption")).pack(side="left", padx=(4, 8))
        sel_row = tk.Frame(sel_win, bg=BG)
        sel_row.pack(fill="x", padx=20, pady=(0, 4))
        mk_btn(sel_row, "Select All",
               lambda: [v.set(True) for v, _ in check_vars],
               small=True).pack(side="left")
        mk_btn(sel_row, "Select None",
               lambda: [v.set(False) for v, _ in check_vars],
               small=True).pack(side="left", padx=(8, 0))
        br = tk.Frame(sel_win, bg=BG)
        br.pack(fill="x", padx=20, pady=10)
        def proceed():
            chosen = [s for v, s in check_vars if v.get()]
            if not chosen:
                alert(sel_win, title="No sessions",
                      message="Select at least one session.", tone="warning")
                return
            sel_win.destroy()
            self._invoice_preview(project_name, chosen, proj_data, data)
        mk_btn(br, "Preview Invoice →", proceed, accent=True).pack(side="right")
        tk.Button(br, text="Cancel", command=sel_win.destroy, bg=BG3, fg=MUTED,
                  relief="flat", bd=0, font=FONT("body"), padx=14, pady=8,
                  cursor="hand2").pack(side="right", padx=(0, 8))

    def _invoice_preview(self, project_name, sessions, proj_data, data):
        """Editable invoice preview dialog (auto-invoice from sessions)."""
        from modules.invoices.services import build_auto_invoice_html, save_invoice_entry
        t = theme.T()
        BG = t["BG"]; BG2 = t["BG2"]; BG3 = t["BG3"]
        ACCENT = t["ACCENT"]; TEXT = t["TEXT"]; MUTED = t["MUTED"]
        AMBER = t["AMBER"]; BORDER = t["BORDER"]

        inv_det  = data.get("invoice_details", {})
        rate     = proj_data.get("hourly_rate", 0)
        today_s  = datetime.date.today().strftime("%d %B %Y")
        inv_num  = db.peek_invoice_number()

        win = tk.Toplevel(self._app.root)
        win.title("Invoice Preview")
        win.configure(bg=BG)
        win.geometry("640x720")
        win.resizable(True, True)

        br = tk.Frame(win, bg=BG)
        br.pack(side="bottom", fill="x", padx=20, pady=10)
        tk.Label(win, text="INVOICE PREVIEW  —  edit any field before saving",
                 bg=BG, fg=MUTED, font=FONT("caption")).pack(
                     anchor="w", padx=20, pady=(12, 6))

        container = tk.Frame(win, bg=BG)
        container.pack(fill="both", expand=True)
        cf = tk.Canvas(container, bg=BG, highlightthickness=0)
        sb = tk.Scrollbar(container, orient="vertical", command=cf.yview)
        cf.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        cf.pack(side="left", fill="both", expand=True)
        f = tk.Frame(cf, bg=BG)
        cw = cf.create_window((0, 0), window=f, anchor="nw")
        cf.bind("<Configure>", lambda e: cf.itemconfig(cw, width=e.width))
        f.bind("<Configure>",
               lambda e: cf.configure(scrollregion=cf.bbox("all")))
        bind_mousewheel(cf)  # dialog canvas

        def field(label, value, mono=False):
            tk.Label(f, text=label, bg=BG, fg=MUTED,
                     font=FONT("caption")).pack(anchor="w", padx=20, pady=(8, 2))
            var = tk.StringVar(value=value)
            tk.Entry(f, textvariable=var, bg=BG2, fg=TEXT,
                     insertbackground=TEXT, relief="flat",
                     font=FONT("mono") if mono else FONT("body"),
                     highlightbackground=BORDER, highlightthickness=1).pack(
                         fill="x", padx=20, ipady=5)
            return var

        v_inv_num      = field("Invoice Number", inv_num, mono=True)
        v_date         = field("Date", today_s)
        v_your_name    = field("From — Name / Business", inv_det.get("your_name", ""))
        v_your_email   = field("Your Email",             inv_det.get("your_email", ""))
        v_gst          = field("GST Number (optional)",  inv_det.get("gst_number", ""))
        # Auto-populate from the project's linked client (was always
        # blank before — proj_data/data were already in scope, just
        # never used to resolve client_id → client name).
        _default_client = db.get_client_name(
            proj_data.get("client_id", ""), data.get("clients", []))
        v_client       = field("Client Name", _default_client)
        v_client_email = field("Client Email (optional)", "")
        tk.Label(f, text="CLIENT INFO  (address, GST, notes — optional)",
                 bg=BG, fg=MUTED, font=FONT("caption")).pack(
                     anchor="w", padx=20, pady=(8, 2))
        ci_frame = tk.Frame(f, bg=BG2, highlightbackground=BORDER,
                            highlightthickness=1)
        ci_frame.pack(fill="x", padx=20)
        client_info_text = tk.Text(ci_frame, bg=BG2, fg=TEXT,
                                   insertbackground=TEXT, relief="flat",
                                   font=FONT("body"), height=4, wrap="word")
        client_info_text.pack(fill="x", padx=4, pady=4)
        v_project = field("Project", project_name)
        v_notes   = field("Payment Terms",       inv_det.get("invoice_terms", ""))
        v_bank    = field("Bank / UPI Details",  inv_det.get("bank_details", ""))

        tk.Label(f, text="RATE (₹/hr)", bg=BG, fg=MUTED,
                 font=FONT("caption")).pack(anchor="w", padx=20, pady=(10, 2))
        rate_row = tk.Frame(f, bg=BG)
        rate_row.pack(fill="x", padx=20, pady=(0, 4))
        v_rate = tk.StringVar(value=str(int(rate)) if rate else "")
        tk.Entry(rate_row, textvariable=v_rate, width=10, bg=BG2, fg=TEXT,
                 insertbackground=TEXT, relief="flat", font=FONT("mono_data"),
                 highlightbackground=BORDER, highlightthickness=1).pack(
                     side="left", ipady=5)
        tk.Label(rate_row, text=" / hr", bg=BG, fg=MUTED,
                 font=FONT("caption")).pack(side="left")

        # Options
        tk.Label(f, text="OPTIONS", bg=BG, fg=MUTED,
                 font=FONT("caption")).pack(anchor="w", padx=20, pady=(14, 6))
        opt_card = tk.Frame(f, bg=BG2, highlightbackground=BORDER,
                            highlightthickness=1)
        opt_card.pack(fill="x", padx=20, pady=(0, 8))
        show_sessions_var = tk.BooleanVar(value=True)
        show_duration_var = tk.BooleanVar(value=True)

        def _on_toggle():
            dur_chk.config(
                state="normal" if show_sessions_var.get() else "disabled")

        tk.Checkbutton(opt_card, text="Show session breakdown in invoice",
                       variable=show_sessions_var, bg=BG2, fg=TEXT,
                       selectcolor=BG3, activebackground=BG2,
                       font=FONT("body"), cursor="hand2",
                       command=_on_toggle).pack(anchor="w", padx=12, pady=(8, 2))
        dur_chk = tk.Checkbutton(opt_card,
                       text="    ↳  Include duration column",
                       variable=show_duration_var, bg=BG2, fg=MUTED,
                       selectcolor=BG3, activebackground=BG2,
                       font=FONT("caption"), cursor="hand2")
        dur_chk.pack(anchor="w", padx=12, pady=(0, 8))

        # Session rows
        tk.Label(f, text="SESSIONS", bg=BG, fg=MUTED,
                 font=FONT("caption")).pack(anchor="w", padx=20, pady=(4, 4))
        session_vars = []
        default_rate = rate or 0
        for s in sessions:
            row = tk.Frame(f, bg=BG2, highlightbackground=BORDER,
                           highlightthickness=1)
            row.pack(fill="x", padx=20, pady=2)
            tk.Label(row, text=s["date"], bg=BG2, fg=MUTED,
                     font=FONT("mono"), width=11).pack(
                         side="left", padx=(8, 4), pady=6)
            tk.Label(row, text=fmt_duration(s["duration"]), bg=BG2, fg=MUTED,
                     font=FONT("mono_data"), width=11).pack(side="left")
            nv = tk.StringVar(value=s.get("note", "") or project_name)
            tk.Entry(row, textvariable=nv, bg=BG3, fg=MUTED,
                     insertbackground=TEXT, relief="flat",
                     font=FONT("body")).pack(
                         side="left", fill="x", expand=True, padx=(8, 8))
            default_amt = (f"{(s['duration']/3600)*default_rate:,.0f}"
                           if default_rate else "")
            av = tk.StringVar(value=default_amt)
            tk.Entry(row, textvariable=av, width=9, bg=BG3, fg=ACCENT,
                     insertbackground=TEXT, relief="flat",
                     font=FONT("mono_data"),
                     highlightbackground=BORDER, highlightthickness=1).pack(
                         side="left", padx=(0, 4), ipady=3)
            tk.Label(row, text="₹", bg=BG2, fg=MUTED,
                     font=FONT("caption")).pack(side="right", padx=(0, 8))
            session_vars.append((s, nv, av))

        def recalculate(*_):
            try: r = float(v_rate.get().replace(",", "").strip())
            except: r = 0
            for s, nv, av in session_vars:
                av.set(f"{(s['duration']/3600)*r:,.0f}" if r else "")
            tot = sum((s["duration"]/3600)*r for s,_,_ in session_vars) if r else 0
            v_total.set(f"{tot:,.0f}" if tot else "")

        mk_btn(rate_row, "↻ Recalculate", recalculate, small=True).pack(
            side="left", padx=(10, 0))

        # Total
        tot_row = tk.Frame(f, bg=BG3, highlightbackground=ACCENT,
                           highlightthickness=1)
        tot_row.pack(fill="x", padx=20, pady=(6, 16))
        tk.Label(tot_row, text="TOTAL DUE  ₹", bg=BG3, fg=TEXT,
                 font=FONT("body_bold")).pack(
                     side="left", padx=(12, 6), pady=10)
        default_total = (sum((s["duration"]/3600)*default_rate for s in sessions)
                         if default_rate else 0)
        v_total = tk.StringVar(
            value=f"{default_total:,.0f}" if default_total else "")
        tk.Entry(tot_row, textvariable=v_total, bg=BG3, fg=ACCENT,
                 insertbackground=ACCENT, relief="flat",
                 font=FONT("mono_data_lg"), width=14,
                 highlightbackground=ACCENT, highlightthickness=0).pack(
                     side="left", ipady=6)
        tk.Label(tot_row, text="  (edit to override)", bg=BG3, fg=MUTED,
                 font=FONT("caption")).pack(side="left")

        def save_invoice():
            show_s = show_sessions_var.get()
            show_d = show_duration_var.get() and show_s
            _ci_raw = client_info_text.get("1.0", "end").strip()
            # Consume the counter on save (not on dialog open).
            # Use the field value — the user may have edited it — but
            # advance the counter so the next invoice gets a new number.
            db.consume_invoice_number()
            form_data = {
                "inv_num":    v_inv_num.get(),
                "your_name":  v_your_name.get(),
                "your_email": v_your_email.get(),
                "gst":        v_gst.get(),
                "client":     v_client.get(),
                "client_email": v_client_email.get(),
                "client_info": _ci_raw,
                "project":    v_project.get(),
                "rate":       v_rate.get(),
                "notes":      v_notes.get(),
                "bank":       v_bank.get(),
                "show_sessions": show_s,
                "show_duration": show_d,
                "total":      v_total.get(),
                "sessions": [{"date": s["date"],
                               "duration": s["duration"],
                               "note": nv.get(),
                               "amount": av.get()}
                              for s, nv, av in session_vars],
            }
            html = build_auto_invoice_html(form_data, v_date.get())
            import re as _re
            safe = _re.sub(r'[^\w\s-]', '', v_project.get()).strip().replace(' ', '_')
            path = filedialog.asksaveasfilename(
                defaultextension=".html",
                filetypes=[("HTML Invoice", "*.html"), ("All files", "*.*")],
                initialfile=(f"invoice_{safe}_"
                             f"{datetime.date.today().isoformat()}.html"))
            if not path: return
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(html)
            save_invoice_entry({
                "type":        "auto",
                "project":     v_project.get(),
                "client":      v_client.get(),
                "client_email": v_client_email.get(),
                "amount":      f"₹ {float(v_total.get().replace(',','').strip() or 0):.0f}",
                "date":        v_date.get(),
                "path":        path,
                "form":        form_data,
            })
            os.startfile(path)
            win.destroy()

        mk_btn(br, "Save & Open Invoice", save_invoice, accent=True).pack(side="right")
        tk.Button(br, text="Cancel", command=win.destroy,
                  bg=t["BG3"], fg=MUTED, relief="flat", bd=0,
                  font=FONT("body"), padx=14, pady=8,
                  cursor="hand2").pack(side="right", padx=(0, 8))

    def _reopen_client_invoice(self, form):
        """Re-open a previously-saved CLIENT-level invoice for editing.
        Rebuilds proj_rows from the saved items — each item already
        carries its raw seconds/rate (stored at save time) so amounts and
        totals come back exactly as they were, not freshly recomputed."""
        data = db.load_data()
        items = form.get("items", [])
        if not items:
            alert(self._app.root, title="Cannot Re-edit",
                  message="Saved before client-invoice re-editing was supported.\n"
                          "Use Open to view it.")
            return
        proj_rows = [
            {"project":         it.get("project", ""),
             "seconds":         it.get("seconds", 0),
             "rate":            it.get("rate", 0),
             "amount_override": it.get("amount", "")}
            for it in items
        ]
        self._invoice_preview_client(
            form.get("client", ""), proj_rows, data, prefill=form)

    def _reopen_auto_invoice(self, form):
        """Re-edit a saved auto-invoice."""
        sessions = [{"date": s["date"], "duration": s["duration"],
                     "note": s.get("note", "")}
                    for s in form.get("sessions", [])]
        if not sessions:
            alert(self._app.root, title="Re-edit",
                  message="No session data stored for this invoice.")
            return
        # Reconstruct as a simplified preview
        data = db.load_data()
        self._invoice_preview(
            form.get("project", ""), sessions, {"hourly_rate": 0}, data)

    # ── Manual invoice ─────────────────────────────────────────────────────

    def open_manual_dialog(self, prefill=None):
        from modules.invoices.services import build_manual_invoice_html, save_invoice_entry
        t = theme.T()
        BG = t["BG"]; BG2 = t["BG2"]; BG3 = t["BG3"]
        ACCENT = t["ACCENT"]; TEXT = t["TEXT"]; MUTED = t["MUTED"]
        RED = t["RED"]; BORDER = t["BORDER"]

        data = db.load_data()
        inv_det = data.get("invoice_details", {})
        pf = prefill or {}

        win = tk.Toplevel(self._app.root)
        win.title("Manual Invoice")
        win.configure(bg=BG)
        win.bind("<Escape>", lambda e: win.destroy())
        win.geometry("560x680")
        win.resizable(True, True)
        tk.Label(win, text="MANUAL INVOICE", bg=BG, fg=MUTED,
                 font=FONT("caption")).pack(anchor="w", padx=20, pady=(14, 8))

        br_bot = tk.Frame(win, bg=BG)
        br_bot.pack(side="bottom", fill="x", padx=20, pady=10)
        cf = tk.Canvas(win, bg=BG, highlightthickness=0)
        sb = tk.Scrollbar(win, orient="vertical", command=cf.yview)
        cf.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        cf.pack(fill="both", expand=True)
        f = tk.Frame(cf, bg=BG)
        cw = cf.create_window((0, 0), window=f, anchor="nw")
        f.bind("<Configure>",
               lambda e: cf.configure(scrollregion=cf.bbox("all")))
        cf.bind("<Configure>", lambda e: cf.itemconfig(cw, width=e.width))
        bind_mousewheel(cf)  # dialog canvas

        def field(lbl, val="", mono=False):
            tk.Label(f, text=lbl, bg=BG, fg=MUTED,
                     font=FONT("caption")).pack(
                         anchor="w", padx=20, pady=(8, 2))
            var = tk.StringVar(value=val)
            tk.Entry(f, textvariable=var, bg=BG2, fg=TEXT,
                     insertbackground=TEXT, relief="flat",
                     font=FONT("mono") if mono else FONT("body"),
                     highlightbackground=BORDER, highlightthickness=1).pack(
                         fill="x", padx=20, ipady=5)
            return var

        v_inv   = field("Invoice Number",
                        pf.get("inv_num") or db.peek_invoice_number(), mono=True)
        v_date  = field("Date", datetime.date.today().strftime("%d %B %Y"))
        v_from  = field("From (Your Name / Business)",
                        pf.get("your_name", inv_det.get("your_name", "")))
        v_email = field("Your Email",
                        pf.get("your_email", inv_det.get("your_email", "")))
        v_gst   = field("GST Number (optional)",
                        pf.get("gst", inv_det.get("gst_number", "")))
        v_client = field("Client Name", pf.get("client", ""))
        tk.Label(f, text="CLIENT INFO  (address, GST, notes — optional)",
                 bg=BG, fg=MUTED, font=FONT("caption")).pack(
                     anchor="w", padx=20, pady=(8, 2))
        ci_frame = tk.Frame(f, bg=BG2, highlightbackground=BORDER,
                            highlightthickness=1)
        ci_frame.pack(fill="x", padx=20)
        client_info_text = tk.Text(ci_frame, bg=BG2, fg=TEXT,
                                   insertbackground=TEXT, relief="flat",
                                   font=FONT("body"), height=4, wrap="word")
        client_info_text.pack(fill="x", padx=4, pady=4)
        if pf.get("client_info"):
            client_info_text.insert("1.0", pf["client_info"])
        v_proj  = field("Project / Work Description", pf.get("project", ""))
        v_tag   = field("Tagline / Heading (optional)", pf.get("tagline", ""))

        tk.Label(f, text="LINE ITEMS  (description + amount)",
                 bg=BG, fg=MUTED,
                 font=FONT("caption")).pack(anchor="w", padx=20, pady=(12, 4))
        items_frame = tk.Frame(f, bg=BG)
        items_frame.pack(fill="x", padx=20)
        line_items = []

        def add_line(desc="", amt=""):
            row = tk.Frame(items_frame, bg=BG)
            row.pack(fill="x", pady=2)
            dv = tk.StringVar(value=desc)
            av = tk.StringVar(value=amt)
            tk.Entry(row, textvariable=dv, bg=BG2, fg=TEXT,
                     insertbackground=TEXT, relief="flat",
                     font=FONT("body"),
                     highlightbackground=BORDER, highlightthickness=1).pack(
                         side="left", fill="x", expand=True, ipady=5)
            tk.Label(row, text="₹", bg=BG, fg=MUTED,
                     font=FONT("caption")).pack(side="left", padx=(6, 2))
            tk.Entry(row, textvariable=av, width=10, bg=BG2, fg=ACCENT,
                     insertbackground=TEXT, relief="flat",
                     font=FONT("mono_data"),
                     highlightbackground=BORDER, highlightthickness=1).pack(
                         side="left", ipady=5)
            def remove(r=row, item=(dv, av)):
                r.destroy()
                if item in line_items: line_items.remove(item)
            tk.Button(row, text="✕", command=remove, bg=BG3, fg=RED,
                      relief="flat", bd=0, font=FONT("body"),
                      padx=6, cursor="hand2").pack(side="left", padx=(4, 0))
            line_items.append((dv, av))

        if pf.get("items"):
            for it in pf["items"]:
                add_line(it.get("desc", ""), it.get("amount", ""))
        else:
            add_line("Video editing", "")
            add_line("Color grading", "")
        mk_btn(f, "+ Add Line Item", add_line, small=True).pack(
            anchor="w", padx=20, pady=(6, 0))

        v_terms = field("Payment Terms",
                        pf.get("terms",
                               inv_det.get("invoice_terms", "Due within 7 days")))
        v_bank  = field("Bank / UPI Details",
                        pf.get("bank", inv_det.get("bank_details", "")))
        v_extra = field("Additional Notes (optional)", pf.get("extra", ""))

        def generate():
            items_data = [{"desc": dv.get(), "amount": av.get()}
                          for dv, av in line_items]
            ci_raw = client_info_text.get("1.0", "end").strip()
            # Only consume a new number on fresh invoices; re-edits keep
            # their original number (pf["inv_num"] is already in v_inv).
            if not pf.get("inv_num"):
                db.consume_invoice_number()
            form_data = {
                "inv_num":    v_inv.get(),
                "date":       v_date.get(),
                "your_name":  v_from.get(),
                "your_email": v_email.get(),
                "gst":        v_gst.get(),
                "client":     v_client.get(),
                "client_info": ci_raw,
                "project":    v_proj.get(),
                "tagline":    v_tag.get(),
                "terms":      v_terms.get(),
                "bank":       v_bank.get(),
                "extra":      v_extra.get(),
                "items":      items_data,
            }
            html = build_manual_invoice_html(form_data)
            total = sum(
                (float(av.get().replace(",", "").strip()) or 0)
                for _, av in line_items)
            import re as _re
            safe = _re.sub(r'[^\w\s-]', '', v_proj.get()).strip().replace(' ', '_')
            path = filedialog.asksaveasfilename(
                defaultextension=".html",
                filetypes=[("HTML Invoice", "*.html"), ("All files", "*.*")],
                initialfile=(f"invoice_{safe}_"
                             f"{datetime.date.today().isoformat()}.html"))
            if not path: return
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(html)
            save_invoice_entry({
                "type":    "manual",
                "project": v_proj.get(),
                "client":  v_client.get(),
                "amount":  f"₹ {total:,.0f}" if total else "",
                "date":    v_date.get(),
                "path":    path,
                "form":    form_data,
            })
            os.startfile(path)
            win.destroy()

        mk_btn(br_bot, "Generate Invoice", generate, accent=True).pack(side="right")
        tk.Button(br_bot, text="Cancel", command=win.destroy,
                  bg=t["BG3"], fg=MUTED, relief="flat", bd=0,
                  font=FONT("body"), padx=14, pady=8,
                  cursor="hand2").pack(side="right", padx=(0, 8))

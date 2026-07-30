"""modules/invoices/services.py — Invoice HTML generation helpers."""
import datetime
from core.shared import database as db
from core.shared.events import bus
from core.shared.helpers import fmt_duration

_INVOICE_CSS = """
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:'Courier New',monospace;background:#fff;color:#111;
     max-width:820px;margin:40px auto;padding:0 32px;font-size:13px;line-height:1.6}
.top{display:flex;justify-content:space-between;align-items:flex-start;
     padding-bottom:20px;border-bottom:3px solid #111;margin-bottom:28px}
.brand{font-size:26px;font-weight:bold;letter-spacing:3px}
.brand span{color:#C8F135;background:#111;padding:0 3px}
.parties{display:grid;grid-template-columns:1fr 1fr;gap:32px;margin-bottom:28px}
.party-label{font-size:10px;text-transform:uppercase;letter-spacing:1px;
              color:#aaa;margin-bottom:6px}
h2{font-size:11px;text-transform:uppercase;letter-spacing:1px;color:#888;
   margin:24px 0 8px;border-bottom:1px solid #eee;padding-bottom:4px}
.project-name{font-size:20px;font-weight:bold;margin-bottom:4px}
table{width:100%;border-collapse:collapse}
th{text-align:left;font-size:10px;text-transform:uppercase;letter-spacing:1px;
   color:#aaa;padding:6px 0;border-bottom:2px solid #111}
td{padding:9px 0;border-bottom:1px solid #f0f0f0;vertical-align:top}
.grand-row td{border-top:2px solid #111;font-size:16px;font-weight:bold;padding-top:10px}
.total-row{display:flex;justify-content:flex-end;margin-top:20px}
.total-box{min-width:260px;border-top:3px solid #111;padding-top:12px;
           display:flex;justify-content:space-between;align-items:center}
.total-label{font-size:13px;font-weight:bold;color:#111}
.total-amount{font-size:22px;font-weight:bold;color:#111}
.payment-section{margin-top:28px;padding:16px;background:#f8f8f8;
                 border-left:4px solid #C8F135;font-size:12px}
.footer{margin-top:40px;font-size:10px;color:#aaa;border-top:1px solid #eee;
        padding-top:12px;display:flex;justify-content:space-between}
.print-btn{position:fixed;top:20px;right:20px;background:#C8F135;border:none;
           padding:10px 20px;font-family:monospace;font-weight:bold;
           cursor:pointer;font-size:13px}
@media print{.print-btn{display:none}}
"""


def build_auto_invoice_html(form: dict, date_str: str = "") -> str:
    """
    Build HTML for an auto-invoice (generated from session data).

    form keys: inv_num, your_name, your_email, gst, client, client_email,
               client_info, project, rate, notes, bank,
               show_sessions, show_duration, total, sessions
    """
    today = date_str or datetime.date.today().strftime("%d %B %Y")
    show_s = form.get("show_sessions", True)
    show_d = form.get("show_duration", True) and show_s
    gst_line   = f"<div>GST: {form['gst']}</div>"     if form.get("gst")   else ""
    bank_line  = f"<div><strong>Payment:</strong> {form['bank']}</div>" \
                 if form.get("bank") else ""
    terms_line = f"<div>{form['notes']}</div>"          if form.get("notes") else ""

    from_block = "".join(filter(None, [
        f"<div style='font-size:16px;font-weight:bold'>{form['your_name']}</div>"
        if form.get("your_name") else "",
        f"<div>{form['your_email']}</div>" if form.get("your_email") else "",
        gst_line,
    ])) or "<div style='color:#aaa'>Set in Settings → Invoice Details</div>"

    ci_raw  = form.get("client_info", "")
    ci_html = "".join(f"<div>{line}</div>" for line in ci_raw.splitlines()) \
              if ci_raw else ""
    to_block = "".join(filter(None, [
        f"<div style='font-size:15px;font-weight:bold'>{form['client']}</div>"
        if form.get("client") else "<div style='color:#aaa'>Client</div>",
        f"<div>{form['client_email']}</div>" if form.get("client_email") else "",
        ci_html,
    ]))

    dur_th   = "<th style='width:120px'>Duration</th>" if show_d else ""
    rows_html = ""
    if show_s:
        for s in form.get("sessions", []):
            dur_td = (f"<td style='color:#888'>{fmt_duration(s['duration'])}</td>"
                      if show_d else "")
            try:
                amt = float(str(s.get("amount", "")).replace(",", "").strip())
                amt_str = f"₹ {amt:.0f}"
            except (ValueError, TypeError):
                amt_str = ""
            rows_html += (
                f"<tr>"
                f"<td style='color:#888;width:110px'>{s['date']}</td>"
                f"{dur_td}"
                f"<td>{s.get('note','')}</td>"
                f"<td style='text-align:right;width:110px'>{amt_str}</td>"
                f"</tr>")

    try:
        total_val = float(str(form.get("total", "")).replace(",", "").strip())
        total_display = f"₹ {total_val:.0f}"
    except (ValueError, TypeError):
        total_display = "—"

    sessions_section = ""
    if show_s:
        sessions_section = (
            f"<h2>Sessions</h2>"
            f"<table>"
            f"<tr><th style='width:110px'>Date</th>{dur_th}"
            f"<th>Description</th>"
            f"<th style='text-align:right;width:110px'>Amount</th></tr>"
            f"{rows_html}</table>")

    payment_section = ""
    if form.get("bank") or form.get("notes"):
        payment_section = (
            f"<div class='payment-section'>{bank_line}{terms_line}</div>")

    return f"""<!DOCTYPE html><html><head><meta charset='utf-8'>
<style>{_INVOICE_CSS}</style></head><body>
<button class='print-btn' onclick='window.print()'>🖨 Print / Save PDF</button>
<div class='top'>
  <div><div class='brand'><span>TRACK</span>IT</div>
       <div style='font-size:11px;color:#888;margin-top:4px'>Time Tracking Invoice</div></div>
  <div style='text-align:right'>
    <div style='font-size:15px;font-weight:bold'>{form.get('inv_num','')}</div>
    <div style='font-size:12px;color:#888'>Date: {today}</div>
  </div>
</div>
<div class='parties'>
  <div><div class='party-label'>From</div>{from_block}</div>
  <div><div class='party-label'>Bill To</div>{to_block}</div>
</div>
<h2>Project</h2>
<div class='project-name'>{form.get('project','')}</div>
{sessions_section}
<div class='total-row'>
  <div class='total-box'>
    <span class='total-label'>TOTAL DUE</span>
    <span class='total-amount'>{total_display}</span>
  </div>
</div>
{payment_section}
<div class='footer'>
  <span>Generated by TrackIt v39 · {today}</span>
  <span>Open in browser → Print → Save as PDF</span>
</div>
</body></html>"""


def build_manual_invoice_html(form: dict) -> str:
    """
    Build HTML for a manual invoice (line items, no session data).

    form keys: inv_num, date, your_name, your_email, gst, client,
               client_info, project, tagline, terms, bank, extra, items
    """
    today = form.get("date", datetime.date.today().strftime("%d %B %Y"))
    gst_line = f"<div>GST: {form['gst']}</div>" if form.get("gst") else ""
    ci_raw   = form.get("client_info", "")
    ci_html  = "".join(f"<div>{line}</div>" for line in ci_raw.splitlines()) \
               if ci_raw else ""

    from_block = "".join(filter(None, [
        f"<div style='font-size:16px;font-weight:bold'>{form['your_name']}</div>"
        if form.get("your_name") else "",
        f"<div>{form['your_email']}</div>" if form.get("your_email") else "",
        gst_line,
    ])) or "<div style='color:#aaa'>—</div>"

    items_html = ""
    total = 0.0
    for it in form.get("items", []):
        try:
            a = float(str(it.get("amount", "")).replace(",", "").strip())
            total += a
        except (ValueError, TypeError):
            a = 0
        amt_str = f"₹ {a:,.0f}" if a else "—"
        items_html += (
            f"<tr><td colspan='3'>{it.get('desc','')}</td>"
            f"<td style='text-align:right'>{amt_str}</td></tr>")

    tagline_html = (f"<div style='color:#888;font-size:13px;margin-top:4px'>"
                    f"{form['tagline']}</div>") if form.get("tagline") else ""

    payment_section = ""
    if form.get("bank") or form.get("terms") or form.get("extra"):
        bank_s  = f"<div><strong>Payment:</strong> {form['bank']}</div>" \
                  if form.get("bank") else ""
        terms_s = f"<div>{form['terms']}</div>" if form.get("terms") else ""
        extra_s = (f"<div style='margin-top:8px'>{form['extra']}</div>"
                   if form.get("extra") else "")
        payment_section = (
            f"<div class='payment-section'>{bank_s}{terms_s}{extra_s}</div>")

    return f"""<!DOCTYPE html><html><head><meta charset='utf-8'>
<style>{_INVOICE_CSS}</style></head><body>
<button class='print-btn' onclick='window.print()'>🖨 Print / Save PDF</button>
<div class='top'>
  <div><div class='brand'><span>TRACK</span>IT</div>
       <div style='font-size:11px;color:#888;margin-top:4px'>Invoice</div></div>
  <div style='text-align:right'>
    <div style='font-size:15px;font-weight:bold'>{form.get('inv_num','')}</div>
    <div style='font-size:12px;color:#888'>Date: {today}</div>
  </div>
</div>
<div class='parties'>
  <div><div class='party-label'>From</div>{from_block}</div>
  <div><div class='party-label'>Bill To</div>
    <div style='font-size:15px;font-weight:bold'>{form.get('client','—')}</div>
    {ci_html}
  </div>
</div>
<h2>Work</h2>
<div class='project-name'>{form.get('project','')}</div>
{tagline_html}
<h2>Line Items</h2>
<table>
<tr><th colspan='3'>Description</th><th style='text-align:right'>Amount</th></tr>
{items_html}
<tr class='grand-row'>
  <td colspan='3'>TOTAL DUE</td>
  <td style='text-align:right'>{"₹ " + f"{total:,.0f}" if total else "—"}</td>
</tr>
</table>
{payment_section}
<div class='footer'>
  <span>Generated by TrackIt v39 · {today}</span>
  <span>Open in browser → Print → Save as PDF</span>
</div>
</body></html>"""


def build_client_invoice_html(form: dict, date_str: str = "") -> str:
    """
    Build HTML for a client-level invoice — one row per PROJECT (with its
    total tracked hours), rather than one row per individual session.

    form keys: inv_num, your_name, your_email, gst, client, client_email,
               client_info, notes, bank, total, items
               (items: list of {project, hours_label, amount})
    """
    today = date_str or datetime.date.today().strftime("%d %B %Y")
    gst_line   = f"<div>GST: {form['gst']}</div>"     if form.get("gst")   else ""
    bank_line  = f"<div><strong>Payment:</strong> {form['bank']}</div>"                  if form.get("bank") else ""
    terms_line = f"<div>{form['notes']}</div>"          if form.get("notes") else ""

    from_block = "".join(filter(None, [
        f"<div style='font-size:16px;font-weight:bold'>{form['your_name']}</div>"
        if form.get("your_name") else "",
        f"<div>{form['your_email']}</div>" if form.get("your_email") else "",
        gst_line,
    ])) or "<div style='color:#aaa'>Set in Settings → Invoice Details</div>"

    ci_raw  = form.get("client_info", "")
    ci_html = "".join(f"<div>{line}</div>" for line in ci_raw.splitlines())               if ci_raw else ""
    to_block = "".join(filter(None, [
        f"<div style='font-size:15px;font-weight:bold'>{form['client']}</div>"
        if form.get("client") else "<div style='color:#aaa'>Client</div>",
        f"<div>{form['client_email']}</div>" if form.get("client_email") else "",
        ci_html,
    ]))

    show_hours = form.get("show_hours", True)
    hours_th   = ("<th style='width:120px'>Time Tracked</th>"
                  if show_hours else "")

    rows_html = ""
    for it in form.get("items", []):
        try:
            amt = float(str(it.get("amount", "")).replace(",", "").strip())
            amt_str = f"₹ {amt:.0f}"
        except (ValueError, TypeError):
            amt_str = ""
        hours_td = (f"<td style='color:#888;width:120px'>{it.get('hours_label','')}</td>"
                    if show_hours else "")
        rows_html += (
            f"<tr>"
            f"<td>{it.get('project','')}</td>"
            f"{hours_td}"
            f"<td style='text-align:right;width:110px'>{amt_str}</td>"
            f"</tr>")

    try:
        total_val = float(str(form.get("total", "")).replace(",", "").strip())
        total_display = f"₹ {total_val:.0f}"
    except (ValueError, TypeError):
        total_display = "—"

    n_items = len(form.get("items", []))
    summary_line = (f"{n_items} project{'s' if n_items != 1 else ''} included"
                    if n_items else "")

    payment_section = ""
    if form.get("bank") or form.get("notes"):
        payment_section = (
            f"<div class='payment-section'>{bank_line}{terms_line}</div>")

    return f"""<!DOCTYPE html><html><head><meta charset='utf-8'>
<style>{_INVOICE_CSS}</style></head><body>
<button class='print-btn' onclick='window.print()'>🖨 Print / Save PDF</button>
<div class='top'>
  <div><div class='brand'><span>TRACK</span>IT</div>
       <div style='font-size:11px;color:#888;margin-top:4px'>Time Tracking Invoice</div></div>
  <div style='text-align:right'>
    <div style='font-size:15px;font-weight:bold'>{form.get('inv_num','')}</div>
    <div style='font-size:12px;color:#888'>Date: {today}</div>
  </div>
</div>
<div class='parties'>
  <div><div class='party-label'>From</div>{from_block}</div>
  <div><div class='party-label'>Bill To</div>{to_block}</div>
</div>
<h2>Projects</h2>
<div style='color:#888;font-size:12px;margin-bottom:8px'>{summary_line}</div>
<table>
<tr><th>Project</th>{hours_th}
<th style='text-align:right;width:110px'>Amount</th></tr>
{rows_html}</table>
<div class='total-row'>
  <div class='total-box'>
    <span class='total-label'>TOTAL DUE</span>
    <span class='total-amount'>{total_display}</span>
  </div>
</div>
{payment_section}
<div class='footer'>
  <span>Generated by TrackIt v41 · {today}</span>
  <span>Open in browser → Print → Save as PDF</span>
</div>
</body></html>"""


def save_invoice_entry(entry: dict) -> None:
    """Append an invoice entry to the log and emit event."""
    entries = db.load_invoice_log()
    entries.append(entry)
    db.save_invoice_log(entries)
    bus.emit("invoice.saved", entry=entry)

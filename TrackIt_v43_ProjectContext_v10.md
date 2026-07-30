# TrackIt v43 — Developer Context Document v9
*Generated: 18-Jul-2026 | Supersedes v8*

---

## Project Overview

**TrackIt** is a Windows desktop time tracker for creative professionals.
- Stack: Python + Tkinter, distributed as `.exe` via PyInstaller + Inno Setup
- Three tiers: Free, Studio, Pro
- Owner: Akshay Jain — Akshay Creations (hello@paricreations.com)
- Active zip: `trackit_v43_tracked_apps.zip` → working dir: `trackit_v42_final_patched/`

---

## Architecture

| File | Purpose |
|------|---------|
| `core/app.py` | Main window, tray, `_switch_tab(tab_id)` — tab IDs are **UPPERCASE** (`"HISTORY"`, `"TRACKER"` etc.) |
| `core/licensing.py` | Ed25519 offline licensing via PyNaCl. Public key: `jxbHDL1W_8IbB4sZm8WYas-OUrrWuyHcUQQMOgBSoIY` |
| `core/shared/window.py` | `match_project(projects, exe, title, url=None)`, `get_active_window_info()` → `(exe, title, hwnd)`. **Auto-track allowlist:** built-in `CREATIVE_EXES` (~25 apps) + user-extensible `_CUSTOM_EXES`. `is_creative_exe()` checks both; `is_default_tracked_exe()` (built-ins only), `is_browser_exe()`, `is_custom_tracked_exe()`, `app_name_from_exe()`, `suggested_project_name(exe,title)` (custom→stable app name, built-in→file extract), `set_custom_tracked_apps()/get_custom_tracked_apps()`, `list_running_windowed_apps()` (visible-window processes minus `_SYSTEM_WINDOW_EXES`). `get_all_creative_windows()` includes custom-app windows regardless of title format. Custom entries use exact normalised match; `_BROWSER_EXES` shared constant. |
| `core/shared/browser_url.py` | UIAutomation URL reading via comtypes (4-strategy: AutomationId, ClassName, Edit scan, HWND fallback) |
| `core/shared/database.py` | `load_data_cached()`, `load_sessions_cached()`. Client helpers: `get_client_by_id/name/make_client_id`. Invoice counter: `peek_invoice_number()` (read-only) / `consume_invoice_number()` (saves). |
| `core/shared/events.py` | Synchronous event bus: `bus.on/emit/off` |
| `core/shared/helpers.py` | `mk_btn(parent, text, cmd, *, accent, danger, small)`, `fmt_duration(secs)`, `bind_mousewheel` |
| `core/shared/theme.py` | `T()` → dict of color keys: BG, BG2, BG3, BORDER, ACCENT, TEXT, MUTED, RED, AMBER |
| `modules/tracker/ui.py` | Full project CRUD. Project cards with status/payment badges. Filter bar (All/Ongoing/On Hold/Completed/Unpaid/Paid). Smart sort. `_maybe_show_popup()` dedup (main thread only). Auto-detect popup with mandatory client + auto-suggest. For user-added (custom) apps the popup reads "New app detected", suggests the app name, and creates the project **keyword-less** (matches any window of that app); built-in creative apps keep the file-name keyword. |
| `modules/tracker/services.py` | SmartTracker background thread. Captures `fg_hwnd`, calls `get_browser_url()` each tick for browsers. Auto-detect popup + ghost paths use `suggested_project_name()` so user-added apps get a stable app-name suggestion (not the changing title). |
| `modules/history/ui.py` | Client filter (first) → Project filter. Session rows show client tag. CSV includes Client column. Add Session shows client read-only. Jump to History from Reports/Settings via `bus.emit("project.view_requested")` / `bus.emit("client.view_requested")`. |
| `modules/reports/ui.py` | By Project (bars, clickable → History, client tags, period delta) + By Client (total + project breakdown cards). Layout: time-period radios row 1; By Project/Client + Export PDF row 2. |
| `modules/invoices/ui.py` | Three invoice flows: per-project (session list), client-level (project list), manual. Re-edit works for all three. `_reopen_client_invoice()` for client type. Sequential numbering via `peek/consume_invoice_number`. |
| `modules/invoices/services.py` | `build_auto_invoice_html()`, `build_client_invoice_html()` (show_hours toggle), `build_manual_invoice_html()`, `save_invoice_entry()` |
| `modules/invoices/module.py` | Registers `invoice.generate_from_history` + `invoice.generate_from_history_by_client` bus events. |
| `modules/settings/ui.py` | Invoice Details: collapsed summary + "Edit Details" modal. Clients: collapsible (destroy/rebuild on toggle), click name → jump to History, shows total tracked time sorted descending. License section. **Auto-Tracked Apps** (`_build_tracked_apps_section`, paid tiers): unlock-to-edit → add via manual `.exe` entry, **＋ Pick from open apps** modal (`_open_running_apps_picker`: searchable list from `window.list_running_windowed_apps()`, click to add, greys already-tracked/browser/dupe), or one-click curated pills (`_CURATED_TRACK_APPS`) → remove via ✕ → Lock & Apply; persists `settings.custom_tracked_apps`, pushes live via `window.set_custom_tracked_apps()`, emits `settings.tracked_apps_changed`. Shared validation in `_add_exe(raw, silent)`. Free tier sees locked upsell. |
| `tools/create_cert.ps1` | Generates self-signed code-signing cert (run once as Admin). Outputs `tools/keys/trackit_cert.pfx` + `cert_password.txt` (both gitignored). |
| `tools/trackit_keygen.html` | Mobile license key generator (TweetNaCl.js, private key embedded). Keep private. |
| `tools/trackit_license_manager.html` | License dashboard. `window.storage` in Claude.ai (synced); `localStorage` fallback standalone. |
| `build.py` | Generates spec + ISS + calls PyInstaller + ISCC. Auto-signs exe + installer via `sign_file()` using `signtool.exe` from Windows SDK. |
| `tests/test_licensing.py` | 15 tests, all passing. |
| `tests/test_tracked_apps.py` | 19 tests for the custom auto-track allowlist (normalisation, exact-match safety, built-in vs custom, browser guard, clear/downgrade, `match_project` integration, running-apps enumeration, curated-list quality). Suite total: 34. |
| `modules/tracker/module.py` | On `register()`: keyword migration, then loads `settings.custom_tracked_apps` into the allowlist via `window.set_custom_tracked_apps()` — **only when `license.tier != "free"`** (any paid tier); Free/downgrade loads an empty set. |

---

## Build Commands

```bash
py main.py --build=pro                          # dev run (no build needed)
py -m pip install -r requirements.txt           # installs comtypes, PyNaCl etc.
py build.py --build=pro --run --installer       # build → sign → installer → sign

# Code signing (one-time, Admin PowerShell):
.\tools\create_cert.ps1
```

---

## Licensing

> **Commercial licensing system (backend + desktop client) added after this
> document was generated.** Full architecture, lifecycle diagrams,
> troubleshooting, and security review: see
> [`docs/LICENSING_ARCHITECTURE.md`](docs/LICENSING_ARCHITECTURE.md) and
> [`docs/PRODUCTION_READINESS_REPORT.md`](docs/PRODUCTION_READINESS_REPORT.md)
> in the project root. The local-only Ed25519 details below still describe
> `core/licensing.py` accurately — that module was never modified.

- **Key format:** `TRACKIT-<base64url(payload_json)>.<base64url(ed25519_sig)>`
- **Payload:** `{"tier":"PRO","customer":"Akshay","issued":"2026-06-23","version":1}`
- **Tiers:** free=[tracker,history,settings]; studio=[+reports]; pro=[+exports,invoices]
- **Private key:** `tools/keys/private_key.b64` — 32-byte Ed25519 seed, base64url, NEVER COMMIT
- **Public key baked into:** `core/licensing.py` → `_PUBLIC_KEY_B64`
- **Mobile generate:** `tools/trackit_keygen.html` (TweetNaCl.js, same Ed25519)
- **Manage issued licenses:** `tools/trackit_license_manager.html` (☁ synced in Claude.ai, 💾 localStorage standalone)

---

## Data Model (`%APPDATA%\TrackIt\data.json`)

```json
{
  "clients": [
    {"id": "a3f9b2c1d4", "name": "Nikhil Paricreations"}
  ],
  "projects": [
    {
      "name": "June 2026 Edit",
      "client_id": "a3f9b2c1d4",
      "apps": ["Premiere Pro.exe"],
      "title_keywords": ["nikhil"],
      "hourly_rate": 0,
      "estimated_hours": 0,
      "status": "ongoing",
      "payment_status": "unpaid"
    }
  ],
  "invoice_counter": 5,
  "invoice_details": {
    "your_name": "Akshay Creations",
    "your_email": "hello@paricreations.com",
    "your_phone": "",
    "your_address": "",
    "gst_number": "",
    "bank_details": "",
    "invoice_terms": "Due within 7 days"
  },
  "settings": {
    "auto_mode": true,
    "timeout": 30,
    "custom_tracked_apps": ["clipstudiopaint.exe"]
  }
}
```

`custom_tracked_apps` (v43): user-added exe names that extend the built-in
`CREATIVE_EXES` auto-track allowlist. Normalised to lowercase `.exe`. Only
loaded at startup for paid tiers; edited via Settings → Auto-Tracked Apps.

---

## Client Management

### database.py helpers
```python
db.make_client_id()                         # → 10-char hex UUID
db.get_client_by_id(client_id, clients)    # → dict or None
db.get_client_name(client_id, clients)     # → str or ""
db.peek_invoice_number()                   # → "INV-006" (no increment, call on dialog open)
db.consume_invoice_number()               # → "INV-006" (increments counter, call on save only)
```

### Where client appears
| Surface | Behaviour |
|---------|-----------|
| Project dialog | Dropdown + "+ New Client" inline |
| Auto-detect popup | Mandatory; auto-suggests by word overlap with project name |
| Project card | `Name  ·  Client` in accent color |
| History filter bar | Client first → narrows Project dropdown |
| History session rows | Client name in small accent text |
| History CSV export | "Client" as first column |
| Add Session dialog | Read-only client label, auto from selected project |
| Reports By Project | Client tag on each bar |
| Reports By Client | Full client cards with project breakdown |
| Settings Clients | Rename/Delete/Add; click name → jump to History; total time shown |
| Invoice auto (project) | Client pre-filled from project's client_id |
| Invoice auto (client) | Full client-level flow (see Invoicing section) |

---

## Project Status & Payment

### Fields
- `status`: `"ongoing"` (default) | `"on_hold"` | `"completed"`
- `payment_status`: `"unpaid"` (default) | `"paid"`

### Project card badges (click to toggle)
- `● ONGOING` (green) → click → `⏸ ON HOLD` (amber) → click → `✓ COMPLETED` (muted)
- `⚠ UNPAID` (red) / `💰 PAID` (green) — appears only when status=completed

### Project list sort order (always applied)
1. Ongoing (newest first by insertion index)
2. On Hold (newest first)
3. Completed + Unpaid
4. Completed + Paid (very bottom)

### Filter bar tabs
`All` | `Ongoing` | `On Hold` | `Completed` | `Unpaid` | `Paid`
Active tab highlighted green. Filter state persists on `self._proj_filter`.

---

## Invoicing

### Three flows

**1. Per-project** (select Project filter → Generate from History)
- Session-level: checkboxes per session, rate/amount editable
- Filename: `invoice_{project}_{date}.html`
- Re-edit: `_reopen_auto_invoice(form)`

**2. Client-level** (select Client filter, Project=All → Generate from History)
- Step 1: `generate_from_history_by_client()` → opens project-picker dialog (checkboxes per project, total hours shown, sorted by time)
- Step 2: `_invoice_preview_client()` → one row per project: name/hours/rate/amount, "Show Time Tracked" column toggle, recalculate all button
- Filename: `invoice_{client}_{date}.html`
- Re-edit: `_reopen_client_invoice(form)` — restores exact amounts/rates from saved `form["items"][]["seconds"/"rate"/"amount_override"]`
- History title: `ClientName  ·  N projects`
- Bus event: `invoice.generate_from_history_by_client`

**3. Manual**
- Free-form line items; not tied to tracked sessions
- Re-edit: `open_manual_dialog(prefill=form)`

### Invoice numbering
- Sequential: `INV-001`, `INV-002` … stored in `data.json["invoice_counter"]`
- `peek_invoice_number()` on dialog open — shows next number without incrementing
- `consume_invoice_number()` on actual save — increments and persists
- Re-edits reuse saved `pf["inv_num"]`, never consume a new number

---

## Browser URL Tracking

Four-strategy fallback in `core/shared/browser_url.py`:

| # | Strategy | Covers |
|---|----------|--------|
| 1 | UIAutomation `FindFirst` AutomationId=`"omnibox"` | Chrome |
| 2 | UIAutomation `FindFirst` ClassName=`"OmniboxViewViews"` | Chrome fallback |
| 3 | UIAutomation `FindAll` Edit controls + URL heuristic | **Brave**, Edge, any Chromium fork |
| 4 | `Chrome_OmniboxView` child HWND + `WM_GETTEXT` | Older Chromium |

`comtypes` handles x64 VARIANT ABI (raw ctypes crashed). In `services.py`:
```python
fg_exe, fg_title, fg_hwnd = get_active_window_info()
fg_url = get_browser_url(fg_hwnd, fg_exe) if fg_exe in BROWSER_EXES else None
fg_matched = match_project(projects, fg_exe, fg_title, url=fg_url)
```

---

## Popup Dedup (race condition fix)

Background thread calls `_on_new_creative()` → blindly posts to main thread via `after(0, ...)`. All dedup logic runs in `_maybe_show_popup()` on the main thread. No locks needed, no races possible.

```python
def _on_new_creative(self, exe, title, suggested_name):
    self._app.root.after(0, lambda: self._maybe_show_popup(exe, title, suggested_name))

def _maybe_show_popup(self, exe, title, suggested_name):
    if self._any_popup_open: return
    key = (exe, suggested_name.lower())
    if key in self._queued_popup_keys: return
    self._queued_popup_keys.add(key)
    self._show_creative_popup(exe, title, suggested_name)
```

---

## Keyword Matching

- **60% prefix rule** (creative apps): `_kw_matches_extracted()` in `window.py`
- **Browser exe exception**: plain substring only (no 60% rule)
- **URL matching**: `keyword in url` — catches pin pages where title loses keyword

### Title extraction — unsaved-changes marker (v42 fix, 02-Jul)
`extract_project_name()` PS/AI branch must strip the `*` **modified-state marker**
before the extension. Illustrator places it *mid-title* (`kayaan.pdf* @ 78% (cmyk/preview)`);
Photoshop places it *at the end* (`kayaan.psd @ 66% (rgb/8) *`). Correct order:
strip ` @ zoom% (mode)` suffix → `name.replace('*','')` (`*` is illegal in Windows
filenames, so always safe to drop) → strip extension. Getting this wrong yielded
`Kayaan.Pdf*`, which then fell under 60% coverage (`kayaan` 6 / `kayaan.pdf*` 11 = 54.5%)
so `match_project()` returned None → duplicate auto-detect popup once editing began.

---

## Code Signing (Self-signed, $0)

Run once as Admin: `.\tools\create_cert.ps1`
- Creates 4096-bit RSA SHA-256 cert, 10-year validity
- Exports to `tools/keys/trackit_cert.pfx` + `cert_password.txt` (both gitignored)
- `build.py` auto-discovers `signtool.exe` via Windows SDK glob + fallbacks
- Signs `dist/TrackItPro/TrackItPro.exe` after PyInstaller, then `installer/TrackItProSetup_v43.exe` after ISCC
- Password read from `tools/keys/cert_password.txt` with `encoding="utf-8-sig"` (handles PowerShell BOM)
- **Limitation**: only removes "Unknown Publisher" on machines where cert is in Trusted Root. SmartScreen still warns on customer PCs. Full fix needs paid CA cert (~$70/yr).

---

## Settings Tab Layout

| Section | Behaviour |
|---------|-----------|
| Auto-detect mode | Toggle checkbox card |
| Inactivity timeout | Number entry + Apply |
| Launch at startup | Toggle checkbox |
| Suppressed projects | "Clear list" button |
| **AUTO-TRACKED APPS** *(paid tiers)* | Extends the global auto-detect allowlist. Unlock to Edit → add via manual `.exe`, **＋ Pick from open apps** (searchable modal of visible-window processes; exact exe, no guessing), or curated popular-app pills / remove via ✕ → **Lock & Apply**. Live-applied (no restart). Blocks browsers (→ per-project keyword) and built-in dupes. Free tier: locked upsell card. `_build_tracked_apps_section` + `_open_running_apps_picker`; edit state on `self._ta_editing`/`self._ta_working`; shared add validation in `_add_exe()`. |
| **INVOICE DETAILS** | Collapsed → summary card (name + "X/7 filled") + "Edit Details" modal |
| **CLIENTS (N)** | Collapsible (▾ collapse / ▸ expand). destroy/rebuild on toggle (not pack_forget). Scroll restored via `self._clients_hdr_row.winfo_y()` after rebuild. |
| LICENSE | Tier badge, key entry, Activate/Remove buttons |
| Data folder | "Open Folder" button |

---

## Reports Tab Layout

- Row 1: `REPORTS` + time-period radios (This week / month / last month / All time)
- Row 2: `By Project` / `By Client` radios + `Export PDF` button (right)
- **By Project**: bars with client tags, clickable → History filtered by project, period delta under Total Time
- **By Client**: sorted by total time; per-client card with project breakdown bars; summary card at top

---

## History Tab Layout

- Filters: **Client** (first, narrows project list) → **Project**
- Session rows: project name + AUTO badge + client name in green
- Generate Invoice button: branches on filter state
  - Project filter set → per-project flow
  - Client filter set, Project=All → client-level flow
  - Both = All → shows info message

---

## Bus Events

| Event | Emitter | Consumer |
|-------|---------|----------|
| `tracker.tick` | services.py | tracker/ui.py |
| `tracker.new_creative` | services.py | tracker/ui.py `_on_new_creative` |
| `project.created/updated/deleted` | tracker/ui.py | various |
| `project.view_requested` | reports/ui.py | history/ui.py `_on_project_view_requested` |
| `client.view_requested` | settings/ui.py | history/ui.py `_on_client_view_requested` |
| `client.renamed/deleted` | settings/ui.py | history/ui.py, tracker/ui.py |
| `settings.tracked_apps_changed` | settings/ui.py | *(none yet — emitted on Lock & Apply; allowlist updated directly via `window.set_custom_tracked_apps()`)* |
| `invoice.generate_from_history` | history/ui.py | invoices/module.py → ui.py |
| `invoice.generate_from_history_by_client` | history/ui.py | invoices/module.py → ui.py |
| `invoice.open_manual_dialog` | history/ui.py | invoices/module.py → ui.py |
| `invoice.saved/deleted` | invoices/ui.py | invoices/ui.py (refresh list) |
| `app.theme_changed` | app.py | all UI modules `_on_theme_changed` |
| `app.tab_switched` | app.py | modules that need to refresh on visibility |

---

## All Bugs Fixed (cumulative)

### v43 (this session)
| # | Fix / Feature |
|---|-----|
| 1 | **Custom auto-tracked apps (Studio/Pro)** — Settings section to extend the global auto-detect allowlist beyond the ~25 built-in creative apps. Unlock → add/remove `.exe` → Lock & Apply. Persists `settings.custom_tracked_apps`, live-applied to the tracker with no restart. `is_creative_exe()` now unions built-in `CREATIVE_EXES` + user `_CUSTOM_EXES`. |
| 2 | **Browser footgun (introduced-and-fixed same session)** — routing custom apps through `is_creative_exe()` would have let a user add `chrome.exe`, defeating `match_project()`'s no-keyword guard → phantom tracking on every tab. Add-flow now blocks `_BROWSER_EXES` and points to the per-project keyword flow. |
| 3 | **Tier gate future-proofing** — gated on `tier != "free"` (any paid tier) instead of a hard-coded `("studio","pro")` pair, so a future enterprise tier inherits the feature. Applied in both settings/ui.py and tracker/module.py. |
| 4 | **"Already tracked by default" precision** — check now uses `is_default_tracked_exe()` (built-ins only), so an app the user added and removed earlier in the same edit session isn't misreported as a built-in. |
| 5 | **Exact-match safety** — custom entries match by exact normalised name, not substring, so a stray short entry (e.g. `a.exe`) can't over-match (`maya.exe`, `ba.exe`). Normalisation dedups, lowercases, and appends `.exe`. |
| 6 | **Tests** — `tests/test_tracked_apps.py` (19 tests); suite now 34, all passing. |
| 7 | **App picker + curated suggestions** — Auto-Tracked Apps editor gains **＋ Pick from open apps** (searchable modal `_open_running_apps_picker` listing visible-window processes via `window.list_running_windowed_apps()`, exact exe filled in — no guessing) and one-click curated pills (`_CURATED_TRACK_APPS`: Krita, Clip Studio, Inkscape, Rhino, ZBrush, Unity, Unreal, …). Manual entry kept as fallback; shared validation refactored into `_add_exe()`. |
| 8 | **Button-clip layout fix** — edit-mode buttons ("Unlock to Edit" / "Lock & Apply" / "Cancel") were clipped on window narrowing because the expanding description was packed before them. Reserve the button column first + reflow the description (Invoice Details pattern). |
| 9 | **Custom apps auto-detect end-to-end** — adding an app now makes it trackable, not just detectable. `get_all_creative_windows()` includes user-added apps regardless of title format; the popup fires with a **stable app-name** suggestion (`suggested_project_name()`: custom→`app_name_from_exe()`, so `claude.exe`→"Claude", one project not one-per-window); on accept the project is created **keyword-less** so it matches every window of the app. Popup copy switches to "New app detected". Built-in creative apps unchanged (file-name scoped). New helpers `is_custom_tracked_exe()`, `app_name_from_exe()`, `suggested_project_name()`. |

### v42 (previous session)
| # | Fix |
|---|-----|
| 1 | Client-level invoice flow (project picker + preview + re-edit) |
| 2 | Invoice History showing "Manual Invoice" for client invoices |
| 3 | Invoice re-edit failed with "No session data stored" for client type |
| 4 | Sequential invoice numbering (peek on open, consume on save) |
| 5 | Project status + payment tracking with clickable badges |
| 6 | Project filter bar (6 filters) + smart sort by status priority |
| 7 | Filter glitch — stale scroll offset cutting cards; fixed with `yview_moveto(0)` |
| 8 | ESC closes every remaining dialog |
| 9 | Reports By Project: clickable bars → History; client tags; period delta |
| 10 | Settings Clients: collapsible; click → History; total time shown |
| 11 | Settings Invoice Details: collapsed summary + modal |
| 12 | Duplicate auto-detect popup on edit — `extract_project_name()` PS/AI branch now strips the `*` modified marker before the extension (order fix + `replace('*','')`). Fixes `Kayaan.Pdf*` → `Kayaan`, restores `match_project()`, stops the second popup. Detection cadence (`POPUP_STABLE_TICKS=3`, 0.75s tick) reviewed and deliberately left unchanged. |

### v41 (previous session)
| # | Fix |
|---|-----|
| 1 | Full client management system (data model, UI in all tabs) |
| 2 | Double popup race condition (main-thread-only dedup) |
| 3 | New Client dialog at corner → screen-centered |
| 4 | History `proj_client` NameError → passed as parameter |
| 5 | Client filter not triggering rebuild → added to render_key |
| 6 | Filter order (Client first, Project second) |
| 7 | Reports text clipping → view toggle to own row |
| 8 | Self-signed code signing (`create_cert.ps1` + `build.py`) |

### v40 (earlier)
- Browser URL tracking: Chrome (UIAutomation comtypes) + Brave (Edit control scan)
- Mobile key generator + License manager dashboard

### v39 (earlier)
- PyNaCl bundling, cumulative timer, browser keyword precision, popup dedup, restart-free license

---

## Pending

- [ ] Auto-updater (GitHub Releases JSON)
- [ ] Gumroad listing — Gumroad Setup Guide doc written (`TrackIt_Gumroad_Setup_Guide.md`)
- [ ] Paid CA code signing cert (~$70/yr, deferred)
- [ ] Enterprise tier differentiation (currently identical to Pro)
- [ ] Client rename/delete accessible from tracker project card directly (currently Settings only)
- [ ] Edge browser URL tracking (untested, Chrome+Brave confirmed working)

---

## Key Files — Quick Reference

| File | What | Secret? |
|------|------|---------|
| `tools/keys/private_key.b64` | Ed25519 32-byte seed | **YES** |
| `tools/keys/trackit_cert.pfx` | Code-signing cert | **YES** (gitignored) |
| `tools/keys/cert_password.txt` | PFX password | **YES** (gitignored) |
| `tools/generate_license.py` | CLI key gen | Keep private |
| `tools/create_cert.ps1` | Cert generator | No |
| `tools/trackit_keygen.html` | Mobile key gen | **YES** (key embedded) |
| `tools/trackit_license_manager.html` | License dashboard | **YES** (key embedded) |
| `builds/publisher.json` | Branding + cert paths | No |
| `TrackIt_Gumroad_Setup_Guide.md` | Pricing + descriptions | No |

---

## Dependencies

| Package | Purpose |
|---------|---------|
| `pywin32` | Win32 API |
| `psutil` | Process enumeration |
| `pynput` | Activity detection |
| `pystray` | Tray icon |
| `Pillow` | Tray image |
| `PyNaCl` | License signing (bundled via hook) |
| `comtypes` | UIAutomation COM x64-safe (bundled via collect_all) |
| `pyinstaller` | Exe bundling (dev only) |

---

## Session History

### v43 (18-Jul-2026)
Added user-extensible auto-track allowlist (Studio/Pro "Auto-Tracked Apps" in Settings). Users unlock, add/remove `.exe` entries, and Lock & Apply; the list persists to `settings.custom_tracked_apps` and is pushed live into the tracker via `window.set_custom_tracked_apps()` with no restart. Implemented as a union of built-in `CREATIVE_EXES` and a runtime `_CUSTOM_EXES` set consulted by the single chokepoint `is_creative_exe()`, so the auto-detect popup, window enumeration, and no-file-title path all honour custom apps at once. Custom entries use exact normalised matching to prevent substring over-match. Design-review pass caught and fixed three issues before shipping: (1) a browser footgun — adding `chrome.exe` would have bypassed `match_project()`'s no-keyword guard and caused phantom tracking, now blocked in the add-flow with a redirect to the per-project keyword flow; (2) the tier gate hard-coded `("studio","pro")` which would exclude a future enterprise tier, changed to `tier != "free"`; (3) the "already tracked by default" check conflated built-ins with previously-added custom apps, now uses `is_default_tracked_exe()`. Added `tests/test_tracked_apps.py` (11 tests; suite now 26). Version bumped to v43 across build configs, README, USER_GUIDE, and this doc; `build.py` derives all installer/version fields from `builds/*.json` so no build-script change was needed.

**v43 follow-up (same session):** replaced the type-only add flow with an app picker — **＋ Pick from open apps** opens a searchable modal of processes that currently own a visible window (`window.list_running_windowed_apps()`, filtered by `_SYSTEM_WINDOW_EXES`), so the exact exe is captured with no guessing; plus one-click curated suggestions for popular non-built-in apps. Manual `.exe` entry retained as a fallback; add-validation centralised in `_add_exe()`. Fixed a layout bug where edit-mode buttons clipped on window narrowing (reserve button column first, reflow description). Headless Tk smoke tests confirm read-only render, edit-mode render, and picker open/draw/close. Tests now 34.

**v43 auto-detect completion (same session):** closed the "added but not tracking" gap. Previously, adding a custom app made it eligible for detection but the "New project detected" popup never fired (its `get_all_creative_windows()` gate requires a file-style title, which content-driven apps like Claude never have), so users had to create the project by hand — and even then the popup would have created it with a title-derived keyword that couldn't match. Fix spans three files: `get_all_creative_windows()` now includes any visible window of a user-added app; `suggested_project_name()` returns a stable app-derived name for custom apps (`claude.exe`→"Claude") so there's one popup, not one per conversation; and the popup creates custom-app projects **keyword-less** so they match every window of the app. Popup copy adapts ("New app detected"). Built-in creative apps are untouched (still file-scoped). Verified the full chain: stable suggestion across differing titles, and a keyword-less project matching three unrelated Claude titles. Tests 34.

### v42-patch (02-Jul-2026)
Fixed duplicate "New project detected" popup that re-fired once the user began editing a file after clicking "Yes, Track It". Root cause traced to `extract_project_name()` in `core/shared/window.py`: the PS/AI branch stripped the trailing `*` before removing the ` @ zoom% (mode)` suffix, so Illustrator's mid-title modified marker (`kayaan.pdf* @ ...`) survived, the extension strip failed, and the name resolved to `Kayaan.Pdf*`. That polluted name dropped under the 60% prefix-coverage rule, `match_project()` returned None, and the dedup key changed — firing a second popup with a malformed suggested name. Fix reorders the branch (strip ` @ ...` first → `replace('*','')` → strip extension) and now handles both Illustrator (marker mid-title) and Photoshop (marker at end). Verified against the running code; other title formats regression-checked. Auto-detect timing discussed (`POPUP_STABLE_TICKS=3` ≈ 1.5–2.25s) and intentionally left as-is — the perceived lag was the flicker-reset from the bug, not the debounce.

### v42 (30-Jun-2026)
Client-based invoicing complete (project picker → preview → save → re-edit). Sequential invoice numbering (peek/consume pattern). Project status+payment badges with filter bar and smart sort. Reports By Project click-through and period delta. Settings improvements (collapsible clients, invoice details modal). ESC on all dialogs. Filter glitch fix.

### v41 (27-Jun-2026)
Full client management system. Popup race condition fix. Code signing. Reports By Client view.

### v40 (25-Jun-2026)
Browser URL tracking (Chrome + Brave). Mobile keygen. License manager dashboard.

### v39 (earlier)
PyNaCl bundling. Cumulative timer. Browser keyword precision. Initial popup dedup. Restart-free license.

# TrackIt v43 — Complete Guide

> **For users and developers.** Covers every tab, button, and setting in the app, plus the full developer reference for building and extending it.

---

## Table of Contents

1. [What is TrackIt?](#what-is-trackit)
2. [Versions](#versions)
3. [Installation](#installation)
4. [The App — Tab by Tab](#the-app--tab-by-tab)
   - [Tracker](#tracker-tab)
   - [History](#history-tab)
   - [Reports](#reports-tab-studio--pro)
   - [Invoices](#invoices-tab-pro-only)
   - [Settings](#settings-tab)
5. [Auto-detection — How it Works](#auto-detection--how-it-works)
6. [Browser & Chrome Tracking](#browser--chrome-tracking)
7. [Data Storage](#data-storage)
8. [Developer Guide](#developer-guide)
9. [Build & Distribution](#build--distribution)
10. [Changelog](#changelog)
11. [Troubleshooting](#troubleshooting)

---

## What is TrackIt?

TrackIt is a Windows desktop time tracker for creative professionals — video editors, designers, motion artists. It watches which app window is in focus, matches it to your projects, and logs time automatically. You can also add sessions manually, generate reports, and create invoices.

---

## Versions

| Version | Tabs | Best for |
|---|---|---|
| **TrackItFree** | Tracker · History · Settings | Freelancers who just need time logs |
| **TrackItStudio** | + Reports | Teams who want charts and session analytics |
| **TrackIt Pro** | + Invoices | Freelancers who bill clients |

---

## Installation

1. Run the installer: `TrackItFreeSetup_v43.exe` / `TrackItStudioSetup_v43.exe` / `TrackItProSetup_v43.exe`
2. Optional: tick **Start with Windows** during install
3. Launch from the desktop shortcut or Start menu
4. Data is saved to `%APPDATA%\TrackIt\` automatically

> **Upgrading from an older version?** If `%APPDATA%\FocusTrack\` exists, TrackIt automatically copies all your data across to `%APPDATA%\TrackIt\` on first launch. Nothing is deleted.

---

## The App — Tab by Tab

### Tracker Tab

The main tab. Shows what is being tracked right now and a list of all your projects.

#### Header bar
| Element | What it does |
|---|---|
| **TRACK IT  v41** | App name and version |
| **☀ LIGHT / ☾ DARK** | Toggle between light and dark theme |
| **AUTO** badge (green) | Auto-mode is ON — app detects active windows automatically |
| **AUTO** badge (grey) | Auto-mode is OFF — only manual tracking |
| **●** dot (green/red) | Green = currently tracking; red = paused/idle |

#### NOW TRACKING section
Shows the project currently being timed.
- **Project name** — the active project
- **Timer** — elapsed time for the current session (resets on save)
- **▶ Tracking — active** / **⏸ Paused — switch to project app to resume** — status
- **exe · window title** — which app window triggered this project
- **■ Save & Stop** — saves the current session and stops the timer
- **+ New Project** — opens the New Project dialog

#### AUTO MODE banner (green bar)
Appears when Auto-mode is ON.
- Shows: `active project detected & timed automatically`
- Click **AUTO** badge to toggle auto-mode on/off

#### TODAY section
Lists all projects that have had time logged today, with today's total for each.
- Click **▾ TODAY** / **▸ TODAY (collapsed)** to expand/collapse the list

#### PROJECTS section
All your projects, each showing:
- **Project name**
- **Total time** logged (all time)
- **today Xm Xs** — time logged today
- **Tracked apps** — exe names this project watches
- **🔍 keyword** — title keyword(s) set, or **⚠ add title keyword in Edit** warning
- **⚠ keyword required (non-creative app)** — shown when a browser/non-creative exe has no keyword (won't track until fixed)
- **Edit** button — opens the Edit Project dialog
- **×** button — deletes the project (sessions are kept)

#### New / Edit Project dialog

| Field | Purpose |
|---|---|
| **PROJECT NAME** | Name shown everywhere in the app |
| **TRACKED APPS** | Pill chips showing exe names — one chip per app, click × to remove. Double-click a process in the list below to add it as a chip. |
| **?** (tooltip) | Hover for explanation of what to put here |
| **TITLE KEYWORDS** | Words that must appear in the window title to match this project. Required for Premiere/DaVinci/AE. Required for browsers. |
| **?** (tooltip) | Hover for keyword guidance including browser/Gmail tips |
| **HOURLY RATE** *(Pro only)* | Used to calculate earnings in Reports and Invoices |
| **ESTIMATED HOURS** *(Pro only)* | Shows a progress bar on the project card |
| **RUNNING PROCESSES** | Live list of running exes. Double-click to add to Tracked Apps. |
| **↻ Refresh** | Reload the process list |

> **Save is blocked** if you add a non-creative exe (e.g. `chrome.exe`) without setting a Title Keyword — the app would never be able to match it.

---

### History Tab

A full log of every tracked session.

#### Top bar
| Button | What it does |
|---|---|
| **+ Add Session** | Manually add a session (project, date, duration, note) |
| **📄 Invoice ▾** *(Pro only)* | Dropdown: **Generate from History** (creates invoice from filtered sessions) or **Manual Invoice** (blank invoice form) |
| **Export CSV** | Save all visible sessions to a `.csv` file. Filename includes the project name and current date/time e.g. `trackit_all_projects_2026-06-17_14-30.csv` |

#### Filter row
- **Project:** dropdown — filter sessions to one project or show All
- **Performance readout** — `load Xms  group Xms  widgets Xms  total Xms` (developer timing info)

#### Chart
- Bar chart showing daily time for the selected range
- **7 days** / **30 days** radio buttons switch the range

#### Summary bar
Shows total time, session count, and days worked for the current filter/range. In Pro with a rate set, also shows earnings.

#### Session list
Each row shows:
- **Project name** + **AUTO** badge (if auto-tracked)
- **Date and time** the session started
- **Duration** (top right, in green)
- **Edit** — change project, date, duration, or add a note
- **×** — delete the session

Sessions are grouped by date, newest first. When total sessions exceed 100, pagination kicks in (50 per page) with **← Prev** / **Next →** buttons.

---

### Reports Tab *(Studio + Pro)*

Visual summary of your work.

- **7 days / 30 days** toggle — changes the date range
- **Bar chart** — time per project for the selected period
- **Heatmap** — daily activity grid
- **Per-project breakdown** — name, total time, bar showing proportion
- **PDF export** — saves a formatted report

---

### Invoices Tab *(Pro only)*

Generate HTML invoices to send to clients.

#### Manual Invoice button
Opens a form to fill in:
- Client name, address
- Your details (pre-filled from Settings)
- Line items (project, hours, rate)
- Notes / payment terms

#### Generate from History
Accessible from the History tab's `📄 Invoice ▾` dropdown. Pre-fills line items from the currently filtered sessions and project hourly rate.

#### Invoice list
Previously generated invoices listed with status, amount, and date. Each can be opened, re-exported, or deleted.

---

### Settings Tab

#### Auto-detection
- **Inactivity timeout** — seconds of no keyboard/mouse activity before the timer pauses (default: 30s)
- **Never ask again list** — projects the auto-detect popup was dismissed for permanently. Clear this to get popups again.

#### Invoice details *(Pro only)*
Pre-filled into every new invoice:
- Your name, company, address, email, bank details, GST/tax number

#### License
Shows your current license status and lets you activate or remove a license key.

| Field | Description |
|---|---|
| Tier badge | `FREE` / `STUDIO` / `PRO` in the matching colour |
| Status | `VALID` (activated) or `FREE` (no license) |
| Licensed to | Customer name from the license key |
| License key field | Paste your `TRACKIT-...` key here |
| **Activate License** | Validates and saves the key — takes effect on next restart |
| **Remove License** | Deletes the license file and reverts to FREE on next restart |

**Messages shown:**
- `License activated — PRO edition` — success
- `Invalid license signature` — key is tampered or wrong
- `Not a TrackIt license key` — wrong format pasted
- `License removed — now on FREE edition` — removed successfully

#### Theme
- Dark / Light toggle (same as the header button)

#### Data folder
- Shows the path to `%APPDATA%\TrackIt\`
- **Open Folder** button — opens it in Windows Explorer

---

## Auto-detection — How it Works

TrackIt polls the active foreground window every 0.75 seconds.

1. Gets the current window's **exe name** and **title**
2. Checks your project list for a match:
   - Exe must be in the project's **Tracked Apps** list
   - If the project has **Title Keywords**, at least one must appear in the window title
   - If no keywords, the title must yield an extractable project name (works for Photoshop/Illustrator)
3. If matched → starts/continues timing that project
4. If a creative window is open that doesn't match any project → shows the **New Project Detected** popup

#### New Project Detected popup
Appears when Auto-mode detects a creative app with a file open that isn't tracked yet.
- **Project name field** — pre-filled from the window title, editable
- **Yes, Track It** — creates the project and starts tracking
- **Not Now** — dismisses for this session
- **Never Ask** — adds to the never-ask list; popup won't show again for this file

#### Inactivity pause
If no keyboard or mouse activity for the timeout period (default 30s), the timer pauses automatically. Resumes when you interact again.

#### TrackIt grace period
When you click on TrackIt itself (e.g. to check history), the timer keeps running for 5 seconds before pausing, so brief app-switches don't fragment sessions.

---

## Browser & Chrome Tracking

TrackIt can track time spent in Chrome, Brave, Edge, or any browser — but it **requires a Title Keyword** because browsers aren't in the creative apps list.

#### Setup
1. Edit (or create) a project
2. In **Tracked Apps**: add `chrome.exe` (or `brave.exe`, `msedge.exe`, etc.)
3. In **Title Keywords**: enter text that appears in the **browser tab title** (not the URL)

#### Keyword examples
| What you want to track | Tab title looks like | Keyword to use |
|---|---|---|
| WhatsApp Web | `WhatsApp` | `whatsapp` |
| Figma in browser | `Project Name – Figma` | `figma` |
| A specific Google Sheet | `Tiramisu \| Ads - Google Sheets` | `tiramisu` |
| Gmail | `Inbox - akshay@gemius.co` | `akshay@` or `gemius` |

> ⚠ **Gmail gotcha:** the tab title shows your email address, NOT the word "gmail". Using `gmail` as a keyword will never match.

---

## Data Storage

All data lives in `%APPDATA%\TrackIt\`:

| File | Contents |
|---|---|
| `data.json` | Projects list + all settings (theme, rates, invoice details, never-ask list) |
| `sessions.json` | Every tracked session (project, date, duration, timestamp, note, auto flag) |
| `invoices.json` | Invoice history |
| `debug.log` | Module load events, errors, performance timings — useful for troubleshooting |

> **Backup tip:** copy the entire `%APPDATA%\TrackIt\` folder to keep all your data.

---

## Developer Guide

### Project structure

```
trackit_modular/
├── main.py                    ← entry point
├── build.py                   ← generates .spec + .iss, calls PyInstaller + ISCC
├── requirements.txt
│
├── builds/
│   ├── free.json              → TrackItFree   (tracker, history, settings)
│   ├── studio.json            → TrackItStudio (+ reports)
│   ├── pro.json               → TrackIt Pro   (+ exports, invoices)
│   └── enterprise.json        → same as pro (extend as needed)
│
├── core/
│   ├── app.py                 ← main window, tab shell, theme toggle, APP_DIR
│   ├── config.py              ← reads builds/<name>.json; sys._MEIPASS in frozen mode
│   ├── module_loader.py       ← dynamic import + topological sort (Kahn's algorithm)
│   ├── registry.py            ← loaded module index
│   ├── licensing.py           ← Ed25519 offline licensing (PyNaCl); load/activate/deactivate
│   └── shared/
│       ├── database.py        ← ALL file I/O; mtime-based caching
│       ├── events.py          ← pub/sub EventBus singleton
│       ├── helpers.py         ← fmt_duration, mk_btn, scrollable_frame, bind_mousewheel
│       ├── logging.py         ← debug.log writer
│       ├── theme.py           ← dark / light colour palettes + set_theme()
│       └── window.py          ← Win32 window detection, CREATIVE_EXES, match_project()
│
├── tools/                     ← dev-only tools, never shipped in the installer
│   ├── generate_license.py    ← generate signed TRACKIT-... license keys
│   └── keys/
│       ├── private_key.b64    ← Ed25519 private key — NEVER commit or ship this
│       ├── public_key.b64     ← Ed25519 public key (reference copy)
│       └── .gitignore         ← excludes private_key.b64
│
├── tests/
│   └── test_licensing.py      ← 15 unit tests (valid/invalid/tamper/file ops)
│
└── modules/
    ├── tracker/               → Tracker tab + SmartTracker engine
    ├── history/               → History tab + CSV export + pagination
    ├── reports/               → Reports tab (charts, heatmap, PDF)
    ├── invoices/              → Invoices tab (HTML invoice generator)
    ├── exports/               → CSV/JSON export service
    └── settings/              → Settings tab
```

### Setup

```bash
py -m pip install -r requirements.txt
```

Requirements: `pywin32`, `psutil`, `pynput`, `pystray`, `Pillow`, `PyNaCl`, `pyinstaller`

### Run in development

```bash
py main.py                  # defaults to pro
py main.py --build=free
py main.py --build=studio
py main.py --build=pro
```

### Build variants

Each `builds/*.json` lists which modules to load. No code changes between variants.

| Variant | Modules |
|---|---|
| free | tracker, history, settings |
| studio | tracker, history, reports, settings |
| pro | tracker, history, reports, exports, invoices, settings |

### Adding a creative app to auto-detection

Edit `core/shared/window.py`, add to `CREATIVE_EXES`:

```python
CREATIVE_EXES: set[str] = {
    # existing entries ...
    "myapp.exe",
}
```

That's the only change needed. Auto-detection, popups, and ghost banner all pick it up.

### Adding a new module

1. Create `modules/myfeature/__init__.py` (empty)
2. Create `modules/myfeature/module.py`:

```python
class Module:
    id           = "myfeature"
    name         = "My Feature"
    version      = "1.0"
    dependencies = ["tracker"]   # load after these

    def register(self, app) -> None:
        from modules.myfeature.ui import MyFeatureUI
        from core.shared.events import bus
        self._ui = MyFeatureUI(app)
        frame = self._ui.build(app._content)
        app.add_tab("MYFEATURE", "MYFEATURE", frame)

    def unregister(self, app) -> None:
        pass   # bus.off() calls go here
```

3. Add `"myfeature"` to the relevant `builds/*.json` files.

### Event bus

Modules never import each other. All cross-module communication uses the bus.

```python
from core.shared.events import bus

bus.on("event.name", handler)      # subscribe
bus.emit("event.name", key=value)  # publish
bus.off("event.name", handler)     # unsubscribe — required in unregister()
```

**Key events:**

| Event | Emitted by | Payload |
|---|---|---|
| `session.saved` | `database.log_session()` | `session` |
| `session.added` | History UI | `session` |
| `session.edited` | History UI | `old, new` |
| `session.deleted` | History UI | `session` |
| `project.created` | Tracker UI | `project` |
| `project.updated` | Tracker UI | `old, new` |
| `project.deleted` | Tracker UI | `project_name` |
| `tracker.tick` | SmartTracker (0.75s) | `project, elapsed, is_active, exe, title` |
| `tracker.new_creative` | SmartTracker | `exe, title, suggested_name` |
| `tracker.project_switched` | SmartTracker | `old_project, new_project` |
| `invoice.generate_from_history` | History UI | `project` |
| `invoice.open_manual_dialog` | History UI | — |
| `settings.inactivity_timeout_changed` | Settings UI | `seconds` |
| `settings.never_ask_cleared` | Settings UI | — |
| `app.tab_switched` | App chrome | `tab_name` |
| `app.theme_changed` | App chrome | `theme_name` |
| `ui.toggle_auto` | AUTO badge | — |

### Theme colours

```python
from core.shared import theme
t = theme.T()

t["BG"]      # main background
t["BG2"]     # card / panel background
t["BG3"]     # input / button background
t["ACCENT"]  # green (primary highlight, timers)
t["AMBER"]   # amber (earnings, keyword labels)
t["TEXT"]    # primary text
t["MUTED"]   # secondary / hint text
t["BORDER"]  # border colour
t["RED"]     # danger / stop button
```

### Quick reference — which file to edit

| Task | File |
|---|---|
| Change theme colours | `core/shared/theme.py` |
| Add a tracked creative app | `core/shared/window.py` → `CREATIVE_EXES` |
| Change data schema | `core/shared/database.py` |
| Change which tabs appear per build | `builds/<name>.json` |
| Change inactivity timeout default | `modules/tracker/services.py` → `INACTIVITY_TIMEOUT` |
| Change popup debounce behaviour | `modules/tracker/services.py` → `POPUP_*` constants |
| Change invoice HTML / CSS | `modules/invoices/services.py` |
| Change report charts | `modules/reports/ui.py` |
| Change installer script | `build.py` → `write_iss()` |
| Change data folder name | `core/app.py` → `APP_DIR` |

---

## Licensing

TrackIt uses **offline Ed25519 license keys** — no server, no internet required. Keys are cryptographically signed; the app verifies them locally using a baked-in public key.

### License tiers

| Tier | Modules included |
|---|---|
| **FREE** | Tracker, History, Settings |
| **STUDIO** | Tracker, History, Reports, Settings |
| **PRO** | Tracker, History, Reports, Exports, Invoices, Settings |

A Pro build with a Studio license only loads Studio modules. The build config sets the ceiling; the license sets the actual access.

### How keys work

```
tools/generate_license.py  →  TRACKIT-<signed payload>
                               ↓
                           Customer pastes into Settings → License
                               ↓
                           App verifies with baked-in public key
                               ↓
                           Saved to %APPDATA%\TrackIt\license.dat
                               ↓
                           Correct modules loaded on next restart
```

### Generating a license key

```bash
py tools/generate_license.py
```

Prompts for:
```
Customer name : Akshay Jain
Tier          : PRO
```

Outputs a `TRACKIT-...` key to send to the customer.

### Key format

```
TRACKIT-<base64url(payload_json)>.<base64url(ed25519_signature)>
```

Payload JSON:
```json
{"tier":"PRO","customer":"Akshay Jain","issued":"2026-06-23","version":1}
```

The tier is inside the signed payload — any tampering invalidates the signature.

### Backward compatibility

| Situation | Result |
|---|---|
| No `license.dat` | FREE tier, no error |
| Corrupt / invalid key | FREE tier, logged to `debug.log` |
| PyNaCl not installed | FREE tier, logged |
| Any startup error | FREE tier, never crashes |

### Key security

- **Private key** — `tools/keys/private_key.b64` — never commit, never ship in installer
- **Public key** — baked into `core/licensing.py` as `_PUBLIC_KEY_B64`
- If you ever need to rotate keys, generate a new keypair and redeploy with the new public key

### Running the tests

```bash
py -m pytest tests/test_licensing.py -v
```

15 tests covering: valid Pro, valid Studio, invalid signature, tier tampering, missing file, corrupt file, activate/deactivate, module filtering.

---

## Build & Distribution

Requires [Inno Setup 6](https://jrsoftware.org/isinfo.php) installed.

```bash
py build.py --build=free    --run --installer
py build.py --build=studio  --run --installer
py build.py --build=pro     --run --installer
```

**What `build.py` does:**

| Step | Output |
|---|---|
| Read `builds/publisher.json` | Company name, URLs, copyright for all outputs |
| Write `_version_<ExeName>.py` | PyInstaller version file — shows in exe Properties → Details |
| Write `_rthook_<build>.py` | Runtime hook that bakes `TRACKIT_BUILD` into the exe |
| Write `<Label>.spec` | PyInstaller spec with correct datas + hiddenimports |
| Run PyInstaller | `dist/<ExeName>/<ExeName>.exe` |
| Write `<Label>.iss` | Inno Setup script with full publisher metadata |
| Run ISCC.exe | `installer/<ExeName>Setup_v43.exe` |

**To update publisher / company details:** edit `builds/publisher.json` — no other files need changing.

**Flags:**

| Flag | Effect |
|---|---|
| `--build=<name>` | Which variant (free / studio / pro / enterprise) |
| `--run` | Call PyInstaller (without it, only the .spec is written) |
| `--installer` | Generate .iss and compile with ISCC |
| `--iscc="C:\path\ISCC.exe"` | Override auto-detected Inno Setup path |

---

## Changelog

### v43

| Fix / Feature | Files changed |
|---|---|
| **Custom auto-tracked apps (Studio/Pro)** — new "Auto-Tracked Apps" section in Settings lets users extend the global auto-detect allowlist beyond the ~25 built-in creative apps. Unlock-to-edit → add/remove `.exe` entries → **Lock & Apply**. Changes persist to `data.json` (`settings.custom_tracked_apps`) and take effect live in the tracker with no restart. Gated to any paid tier (Free sees a locked upsell). | `modules/settings/ui.py`, `core/shared/window.py`, `modules/tracker/module.py` |
| **Extensible allowlist plumbing** — `set_custom_tracked_apps()` / `get_custom_tracked_apps()` maintain a user set that `is_creative_exe()` consults alongside the built-ins. Custom entries use **exact** (normalised) matching to avoid substring over-matching (e.g. a stray `a.exe` can't flip `maya.exe`). New helpers `is_default_tracked_exe()` (built-ins only) and `is_browser_exe()`. | `core/shared/window.py` |
| **Browser guard** — the Settings add-flow blocks known browsers (`chrome.exe`, `firefox.exe`, …) and points users to the per-project keyword flow instead, preventing phantom tracking through the no-keyword auto-match path. `_BROWSER_EXES` now a shared constant reused by `match_project()`. | `core/shared/window.py`, `modules/settings/ui.py` |
| **Tests** — `tests/test_tracked_apps.py`: normalisation, exact-match safety, built-in vs custom separation, browser guard, clear/downgrade, and `match_project()` integration. | `tests/test_tracked_apps.py` |
| **App picker + suggestions** — the Auto-Tracked Apps editor now offers **＋ Pick from open apps** (a searchable modal listing processes with a visible window right now, so the exact `.exe` is filled in — no guessing) and a row of one-click **popular-app** suggestions (Krita, Clip Studio, Inkscape, Rhino, ZBrush, Unity, Unreal, …). Manual `.exe` entry kept as fallback. New helper `window.list_running_windowed_apps()` (visible-window processes minus a shell/system denylist). | `modules/settings/ui.py`, `core/shared/window.py`, `tests/test_tracked_apps.py` |
| **Layout fix** — the "Unlock to Edit" / edit-mode buttons no longer clip when the window narrows; the button column is reserved before the expanding description (same pattern as Invoice Details), and the description reflows. | `modules/settings/ui.py` |
| **Custom apps auto-detect end-to-end** — adding an app now makes it *trackable*, not just detectable. The "New app detected" popup fires for user-added apps even though their titles aren't file-style, suggests a **stable app name** (`claude.exe` → "Claude", one project not one-per-window), and creates the project **keyword-less** so it matches any window of that app. Built-in creative apps are unchanged (still file-name-scoped). New helpers `is_custom_tracked_exe()`, `app_name_from_exe()`, `suggested_project_name()`; `get_all_creative_windows()` includes custom-app windows; detection + ghost paths use the stable name. Suite now 34 tests. | `core/shared/window.py`, `modules/tracker/services.py`, `modules/tracker/ui.py` |

### v42

| Fix / Feature | Files changed |
|---|---|
| **Client-based invoicing** — selecting a Client filter in History and clicking Generate Invoice now opens a project-picker (checkboxes, one per project with total tracked hours) then an editable preview with one line per project, rate/amount per line, "Show Time Tracked" toggle, and proper filename `invoice_{client}_{date}.html`. | `modules/invoices/ui.py`, `modules/invoices/services.py`, `modules/invoices/module.py`, `modules/history/ui.py` |
| **Invoice Re-edit fixed** — client invoices previously fell through to the wrong handler showing "No session data stored". `_reopen_client_invoice` added; re-edits restore exact saved amounts/rates/total without recomputing. | `modules/invoices/ui.py` |
| **Invoice History title fixed** — client invoices showed "Manual Invoice" label. Now shows `ClientName · N projects`. | `modules/invoices/ui.py` |
| **Sequential invoice numbers** — `INV-001`, `INV-002` … replacing `INV-YYYYMMDD` which collided. Counter stored in `data.json["invoice_counter"]`. `peek_invoice_number()` on dialog open (no increment); `consume_invoice_number()` only on actual save. Re-edits keep original number. | `core/shared/database.py`, `modules/invoices/ui.py` |
| **Project status & payment tracking** — each project card shows clickable badges: `● ONGOING` → `⏸ ON HOLD` → `✓ COMPLETED` (click to cycle); once Completed, `⚠ UNPAID` / `💰 PAID` badge appears (click to toggle). Edit dialog has radio button version. Fields `status` + `payment_status` saved per project. | `modules/tracker/ui.py` |
| **Project filter bar** — six filter tabs above the project list: All / Ongoing / On Hold / Completed / Unpaid / Paid. Active tab highlights green. | `modules/tracker/ui.py` |
| **Smart project sort** — Ongoing (newest first) → On Hold → Completed+Unpaid → Completed+Paid (bottom). Applied on every refresh. | `modules/tracker/ui.py` |
| **Filter glitch fixed** — switching filters while scrolled mid-list left a stale scroll offset that cut cards off. `yview_moveto(0)` resets scroll to top on every filter change. | `modules/tracker/ui.py` |
| **Reports: By Project improvements** — client name tag on each bar; click any bar to jump straight to History filtered by that project; period-over-period `▲/▼ X% vs last week/month` delta shown under Total Time. | `modules/reports/ui.py`, `modules/history/ui.py` |
| **Settings: Invoice Details collapsed** — replaced 7-field wall with a one-line summary card + "Edit Details" modal. | `modules/settings/ui.py` |
| **Settings: Clients collapsible** — collapse/expand toggle with live count in header (`CLIENTS (6)`). Click client name → jump to History filtered by that client. Total tracked time shown per client, sorted by it. | `modules/settings/ui.py` |
| **ESC closes every dialog** — added `<Escape>` binding to all remaining modals: project dialog, auto-detect popup, session note, add/edit session, manual invoice, and all New/Rename/Add Client dialogs. | `tracker/ui.py`, `history/ui.py`, `invoices/ui.py`, `settings/ui.py` |

### v41

| Fix / Feature | Files changed |
|---|---|
| **Client management** — every project links to a client. New `clients` array in `data.json`. Helper functions `get_client_by_id`, `get_client_name`, `make_client_id` added to `database.py`. Existing projects without a `client_id` are unaffected. | `core/shared/database.py`, all UI modules |
| **Client selector in project dialog** — dropdown with "+ New Client" inline button. Client name shown in project card next to project name. | `modules/tracker/ui.py` |
| **Client selector in auto-detect popup** — client required before "Yes, Track It" is allowed. Auto-suggests client by matching words in the project name against existing client names. | `modules/tracker/ui.py` |
| **Double popup race condition fixed** — moved all dedup logic to main Tkinter thread (`_maybe_show_popup`). Background thread now just blindly posts a callback. Zero races possible. | `modules/tracker/ui.py` |
| **History: Client filter** — Client dropdown added before Project dropdown (client narrows the project list). Client name shown on each session row. CSV export includes Client column. | `modules/history/ui.py` |
| **History: Add Session shows client** — read-only client label auto-populates from selected project. Updates live when project changes. | `modules/history/ui.py` |
| **History: render-key includes client filter** — switching client filter now correctly rebuilds session list. | `modules/history/ui.py` |
| **Reports: By Client view** — new "By Client" radio toggle. Shows client cards with total time, % of total, earnings, and project breakdown bars underneath. | `modules/reports/ui.py` |
| **Reports: layout fix** — By Project / By Client toggle moved to its own row below the time-period radios. Prevents text clipping on narrow windows. | `modules/reports/ui.py` |
| **New Client dialog positioning** — dialog now centers on screen (was appearing at top-left corner). | `modules/tracker/ui.py` |
| **Self-signed code signing** — `tools/create_cert.ps1` generates a 10-year SHA-256 code-signing cert. `build.py` auto-discovers `signtool.exe` and signs both the exe and installer after each build. Replaces "Unknown Publisher" with "Akshay Creations". | `build.py`, `tools/create_cert.ps1`, `builds/publisher.json` |

### v40

| Fix / Feature | Files changed |
|---|---|
| **Browser URL reading — Pinterest pin pages now tracked** — when navigating from a board to a pin page the tab title loses the word "pinterest" (e.g. "Pune City – Google Chrome"). TrackIt now reads the address-bar URL via UIAutomation and matches it against your title keywords, so the project stays active on pin pages. | `core/shared/browser_url.py`, `modules/tracker/services.py` |
| **comtypes UIAutomation — x64 VARIANT ABI fixed** — previous raw-ctypes attempt crashed with an access violation because `CreatePropertyCondition` passes a 16-byte VARIANT by hidden pointer per x64 ABI, which `WINFUNCTYPE` gets wrong. `comtypes` generates correct COM vtable wrappers that follow the calling convention. | `core/shared/browser_url.py` |
| **Four-strategy URL fallback** — (1) UIAutomation by AutomationId `"omnibox"` (Chrome), (2) by ClassName `"OmniboxViewViews"` (Chrome fallback), (3) scan all Edit controls for URL-like value (Brave and any Chromium fork with different accessibility names), (4) `Chrome_OmniboxView` child HWND + `WM_GETTEXT` (older Chromium builds). | `core/shared/browser_url.py` |
| **`hwnd` now captured in tracker loop** — was previously discarded (`_`); now passed to `get_browser_url()` each tick and forwarded as `url=` to `match_project()`. | `modules/tracker/services.py` |
| **`comtypes` added to requirements and build** — `requirements.txt` and `build.py` spec now collect `comtypes` so it is correctly bundled in the installer exe. | `requirements.txt`, `build.py` |

### v38 patches

| Fix / Feature | Files changed |
|---|---|
| **Tray icon now reflects live tracking state** — grey (idle), amber (paused), green (tracking) | `core/app.py` |
| **Tray tooltip shows live project + time** — hover shows e.g. `"Nikhil Akshay Creations · 1h 23m"` | `core/app.py`, `modules/tracker/ui.py` |
| **Tracked Apps field replaced with chip/tag UI** — one pill per exe, × to remove, wraps on narrow windows | `modules/tracker/ui.py` |
| **Reports bar chart hover tooltips** — hover project name or bar to see full name + duration + earnings | `modules/reports/ui.py` |
| **Keyword precision fix** — keyword "teast" no longer falsely matches project "teast track"; 60% coverage rule applied when matching against extracted project names | `core/shared/window.py` |
| **Offline licensing via Ed25519** — PyNaCl signatures, FREE/STUDIO/PRO module gating, Settings UI to activate/remove license | `core/licensing.py`, `modules/settings/ui.py`, `tools/generate_license.py` |
| **Installer polish** — publisher name, copyright, Windows 10 min version, 64-bit mode, exe Properties → Details populated | `build.py`, `builds/publisher.json` |

### v37 post-release patches (now part of v38)

| Fix | Files changed |
|---|---|
| Invoice buttons hidden in Free + Studio builds | `modules/history/ui.py` |
| Invoice buttons merged into single `📄 Invoice ▾` dropdown | `modules/history/ui.py` |
| `+ Add Session` always visible on narrow windows | `modules/history/ui.py` |
| History tab blank after dark/light theme switch (dirty-flag race) | `modules/history/ui.py` |
| CSV export filename now includes date/time | `modules/history/ui.py` |
| Chrome/browser tracking requires explicit Title Keyword | `core/shared/window.py` |
| New Project dialog: `?` hover tooltips for Tracked Apps and Title Keywords | `modules/tracker/ui.py` |
| Tracked Apps field changed from single-line Entry to multi-line text area | `modules/tracker/ui.py` |
| Save blocked if non-creative exe added without a keyword | `modules/tracker/ui.py` |
| Hourly Rate + Estimated Hours hidden in Free + Studio builds | `modules/tracker/ui.py` |
| Data folder renamed `FocusTrack` → `TrackIt` (auto-migrates on first launch) | `core/app.py` |

---

## Troubleshooting

**App shows wrong variant after install**
The runtime hook wasn't included. Run `build.py` again — it regenerates the hook automatically.

**History tab is blank after switching theme**
Fixed in v38. Update to the latest build.

**A browser project never starts tracking**
The Title Keyword must appear in the browser tab title (not the URL). Check the actual tab title text. Gmail shows `Inbox - you@domain.com`, not "gmail".

**Project tracks everything in Chrome, not just one site**
The keyword is too broad (e.g. a single common word), or no keyword is set. Edit the project and use a more specific keyword.

**Auto-detect popup never appears**
Check Settings → never-ask list. If the project was dismissed with "Never Ask", it's suppressed. Clear the list to reset.

**"Cannot find path .../modules" on launch**
Run `build.py --run` again. The `modules/` directory must be in `datas`.

**ISCC not found**
Install [Inno Setup 6](https://jrsoftware.org/isinfo.php) or pass `--iscc="C:\path\ISCC.exe"`.

**Debug log location**
`%APPDATA%\TrackIt\debug.log` — all errors, module load events, and performance timings.

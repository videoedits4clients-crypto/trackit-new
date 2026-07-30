# TrackIt — User Guide

> **For TrackIt users.** Everything you need to install, set up, and get the most out of TrackIt.
> No technical knowledge required.

---

## Table of Contents

1. [What is TrackIt?](#what-is-trackit)
2. [Which version do I have?](#which-version-do-i-have)
3. [Installation](#installation)
4. [Activating your license](#activating-your-license)
5. [Quick start — your first project](#quick-start--your-first-project)
6. [Tracker tab](#tracker-tab)
7. [History tab](#history-tab)
8. [Reports tab](#reports-tab-studio--pro)
9. [Invoices tab](#invoices-tab-pro-only)
10. [Settings tab](#settings-tab)
11. [Auto-detection — how it works](#auto-detection--how-it-works)
12. [Tracking browsers and Chrome](#tracking-browsers-and-chrome)
13. [System tray](#system-tray)
14. [Your data](#your-data)
15. [FAQ](#faq)
16. [Troubleshooting](#troubleshooting)

---

## What is TrackIt?

TrackIt is a Windows desktop app that automatically tracks how long you spend on each project. It watches which app window is in focus, figures out which project you're working on, and logs the time — all in the background.

When you're done with a session you can view reports, export CSVs, and generate invoices — without ever starting or stopping a timer manually.

**Works with:** Adobe Premiere, Illustrator, Photoshop, After Effects, DaVinci Resolve, and any other creative app — plus browsers like Chrome and Brave for web-based tools.

---

## Which version do I have?

| Version | What's included | Best for |
|---|---|---|
| **TrackIt Free** | Tracker · History · Settings | Just want time logs |
| **TrackIt Studio** | + Reports | Want charts and analytics |
| **TrackIt Pro** | + Invoices + Exports | Bill clients by the hour |

You can see your version in the top-left of the app (`TRACK IT  v41`).

> **Want to upgrade?** Contact support for an upgrade license key — your data carries over automatically.

---

## Installation

1. Run the installer you received:
   - `TrackItFreeSetup_v43.exe`, or
   - `TrackItStudioSetup_v43.exe`, or
   - `TrackItProSetup_v43.exe`
2. Follow the installer steps
3. Optional: tick **Create a desktop shortcut** and **Launch at Windows startup**
4. Click **Launch TrackIt now** at the end, or open it from the desktop shortcut

> **No admin password needed** — TrackIt installs per-user, not system-wide.

> **Upgrading from an older version?** Install over the top. Your data in `%APPDATA%\TrackIt\` is never touched by the installer.

---

## Activating your license

If you purchased TrackIt Studio or Pro, you received a license key by email. It looks like:

```
TRACKIT-eyJ0aWVyI...
```

**To activate:**

1. Open TrackIt
2. Go to the **Settings** tab
3. Scroll down to the **LICENSE** section
4. Paste your full key into the **License key** field
5. Click **Activate License**
6. You'll see `PRO  VALID` (or `STUDIO  VALID`) and your name
7. **Restart TrackIt** — the new tabs appear after restart

**What you'll see:**

| Message | Meaning |
|---|---|
| `License activated — PRO edition` | ✓ All good, restart to unlock tabs |
| `Invalid license signature` | Key was modified — use the original key from your email |
| `Not a TrackIt license key` | Wrong text pasted — make sure you copied the full key |

> **License survives reinstalls.** It's saved in `%APPDATA%\TrackIt\license.dat` which the installer never touches.

> **Switching computers?** Use **Remove License** on the old machine, then activate on the new one.

---

## Quick start — your first project

1. Open a project file in Illustrator, Premiere, or any creative app
2. TrackIt will show a **New Project Detected** popup
3. Edit the project name if needed → click **Yes, Track It**
4. TrackIt starts timing automatically

That's it. The popup handles everything. You don't need to set up anything in advance.

---

## Tracker tab

The main tab — shows what's being tracked right now and all your projects.

### Header bar

| Element | What it does |
|---|---|
| **☀ LIGHT / ☾ DARK** | Toggle between light and dark theme |
| **AUTO** badge (green) | Auto-mode ON — detects active windows automatically |
| **AUTO** badge (grey) | Auto-mode OFF — only manual tracking |
| **●** dot | Green = tracking · Amber = paused · Grey = idle |

### NOW TRACKING section

Shows the project currently being timed.

- **Project name** — what's being tracked
- **Timer** — time for the current session
- **Tracking — active** / **Paused** — current status
- **■ Save & Stop** — saves the session and stops the timer
- **+ New Project** — opens the New Project dialog

### TODAY section

All projects with time logged today. Click **▾ TODAY** to collapse/expand.

### PROJECTS section

All your projects. Each card shows:

- Project name and total time logged
- Which apps and keywords are set
- **Edit** — change project settings
- **×** — delete the project (your session history is kept)

### Setting up a project manually

Click **+ New Project** or **Edit** on an existing one:

| Field | What to enter |
|---|---|
| **PROJECT NAME** | Whatever you want to call it |
| **TRACKED APPS** | The exe names of apps you use for this project. Double-click a running process from the list below to add it as a chip. Click **×** on a chip to remove it. |
| **TITLE KEYWORDS** | Words from the window title that identify this project. Required for Premiere/DaVinci/AE (multiple projects in the same app). Required for browsers. Hover **?** for examples. |
| **HOURLY RATE** *(Pro only)* | Your rate for this project — used in invoices and reports |
| **ESTIMATED HOURS** *(Pro only)* | Shows a progress bar on the project card |

> **Tip:** For most creative apps (Illustrator, Photoshop, etc.) TrackIt can detect the filename automatically — you don't need keywords unless you have multiple projects in the same app.

---

## History tab

A full log of every session.

### Top bar

| Button | What it does |
|---|---|
| **+ Add Session** | Manually log a session you forgot to track |
| **📄 Invoice ▾** *(Pro only)* | Generate an invoice from the visible sessions |
| **Export CSV** | Save the session list to a spreadsheet file |

### Filtering

Use the **Project** dropdown to show sessions for one project or all projects.

### Session list

Each row shows the project, date, start time, and duration. You can:

- **Edit** — fix the project, date, time, or add a note
- **×** — delete the session

Sessions are grouped by date, newest first. If you have more than 100 sessions, they paginate (50 per page).

---

## Reports tab *(Studio + Pro)*

Visual summary of your work over the last 7 or 30 days.

- **Bar chart** — time logged per project. Hover a bar or project name to see the exact hours and earnings.
- **Heatmap** — daily activity grid showing how busy each day was. Hover a cell to see the date and total time.
- **Hours per project** — ranked breakdown with proportional bars.
- **Export PDF** — saves the report as an HTML file you can print or save as PDF from your browser.

Switch between **7 days** and **30 days** with the toggle at the top.

---

## Invoices tab *(Pro only)*

Generate and manage client invoices.

### Generating an invoice

**From History (recommended):**
1. Go to **History** tab
2. Filter to the project you want to invoice
3. Click **📄 Invoice ▾** → **Generate from History**
4. Line items are pre-filled from your sessions and hourly rate
5. Review, adjust, and export

**Manual invoice:**
1. History tab → **📄 Invoice ▾** → **Manual Invoice**
2. Fill in client details and line items manually

### Invoice list

The Invoices tab shows all previously generated invoices with their status, amount, and date. Each can be reopened, re-exported, or deleted.

> **Before generating invoices:** fill in your business details in **Settings → Invoice Details** — these are pre-filled into every invoice automatically.

---

## Settings tab

### Auto-detect mode

Toggle automatic project detection on or off. When off, you need to start tracking manually.

### Inactivity timeout

How many seconds of no keyboard/mouse activity before the timer pauses. Default is 30 seconds. Set higher if you think a lot between actions. Minimum is 5 seconds.

Click **Apply** after changing.

### Launch at Windows startup

Start TrackIt automatically when you log in. Only works when running the installed `.exe` — not in development mode.

### Suppressed auto-detect projects

Lists projects you clicked **Never Ask** on. If you want TrackIt to ask about a file again, click **Clear suppressed list**.

### Auto-Tracked Apps *(Studio + Pro)*

TrackIt already auto-detects around 25 common creative apps out of the box — the Adobe suite, DaVinci Resolve, Blender, Maya, Cinema 4D, the major DAWs, and more. This section lets you **add your own apps** to that list, so TrackIt's "New Project Detected" popup fires for software it doesn't recognise by default (e.g. Clip Studio Paint, Rhino, a niche editor).

How to use it:
1. Click **Unlock to Edit**.
2. Add an app one of three ways:
   - **＋ Pick from open apps** (easiest) — opens a searchable list of everything you have open right now. Click an app and its exact `.exe` is added for you, so there's no need to know the process name. Tip: open the app you want to track first, then come here.
   - **Popular apps** — one-click chips for common apps that aren't built in (Krita, Clip Studio Paint, Inkscape, Rhino, ZBrush, Unity, Unreal, and more).
   - **Type it** — enter the process name manually (e.g. `clipstudiopaint.exe`); the `.exe` is added automatically if you leave it off.
3. Remove any entry with the **✕** next to it.
4. Click **Lock & Apply**. Your changes take effect immediately — no restart needed.

Notes:
- Once you add an app, the next time it's open and in focus TrackIt shows a **"New app detected"** popup offering to create a project for it (named after the app). Click **Yes, Track It** and all your time in that app is tracked to that project. You can also make the project yourself in the Tracker tab.
- **Browsers** (Chrome, Firefox, Edge, …) can't be added here — they open too many windows to track globally. Add a browser to a *specific project* with a **Title Keyword** instead (see *Tracking browsers and Chrome*).
- Apps already covered by the built-in list are rejected with a note, so you can't duplicate them.
- On **Free**, this section is locked. If you downgrade from a paid tier, your custom apps are kept but ignored until you upgrade again.

### License

| Field | Description |
|---|---|
| Tier badge | `FREE` / `STUDIO` / `PRO` in colour |
| Status | `VALID` (activated) or `FREE` (no license) |
| Licensed to | Your name as it appears on the license |
| **Activate License** | Paste your `TRACKIT-...` key and click this |
| **Remove License** | Reverts to FREE on next restart |

### Invoice details *(Pro only)*

Pre-filled into every invoice you generate:
- Your name / business name
- Email, phone, address
- GST/tax number (optional)
- Bank / UPI details
- Default payment terms

Click **Save Invoice Details** when done.

### Data folder

Shows where TrackIt stores your data. Click **Open Folder** to open it in Windows Explorer. Useful for backing up or moving your data.

---

## Auto-detection — how it works

TrackIt checks the active window every 0.75 seconds. Here's what happens:

1. **Gets the current window** — which app is in focus and what the title says
2. **Matches to a project** — checks your project list:
   - The app's `.exe` must be in the project's Tracked Apps
   - If you set Title Keywords, at least one must appear in the window title
   - For creative apps with no keywords, TrackIt extracts the filename automatically
3. **Match found** → timer runs
4. **No match, but a creative app is open** → **New Project Detected** popup appears

### New Project Detected popup

Appears when TrackIt sees a creative app with a file it doesn't recognise.

| Button | What it does |
|---|---|
| **Yes, Track It** | Creates the project and starts tracking immediately |
| **Not Now** | Dismisses for this session (will ask again next launch) |
| **Never Ask** | Permanently suppresses this project (reversible in Settings) |

### Inactivity pause

If you stop typing and moving the mouse for longer than your inactivity timeout (default: 30s), the timer pauses. It resumes the moment you interact again.

The tray icon changes colour:
- 🟢 Green = actively tracking
- 🟡 Amber = project open but paused (you went idle)
- ⚫ Grey = nothing being tracked

### TrackIt grace period

When you switch to TrackIt itself (to check history, edit a project, etc.) the timer keeps running for 5 seconds before pausing — so quick glances at the app don't chop your sessions up.

---

## Tracking browsers and Chrome

Browsers aren't creative apps, so TrackIt requires a **Title Keyword** to track them. The keyword must appear in the **browser tab title** — not the URL.

### How to set it up

1. Edit (or create) a project
2. **Client** — select an existing client or click **+ New Client** to add one inline
3. **Tracked Apps** — add `chrome.exe` (or `brave.exe` / `msedge.exe`)
4. **Title Keywords** — enter a word from the tab title or the URL

> **Pinterest tip:** Use `pinterest` as your keyword. TrackIt reads the address bar URL so tracking stays active even on pin pages where the tab title changes to the pin name (e.g. "Pune City – Google Chrome").

### Keyword examples

| What you want to track | Tab title looks like | Keyword to use |
|---|---|---|
| WhatsApp Web | `WhatsApp` | `whatsapp` |
| Figma in browser | `My Project – Figma` | `figma` |
| A specific Google Sheet | `Budget 2026 - Google Sheets` | `budget 2026` |
| Gmail | `Inbox - akshay@gemius.co` | `akshay@` or `gemius` |
| A client's website | `Homepage / Client Co` | `client co` |

> ⚠ **Gmail gotcha:** The tab title shows your **email address**, not the word "gmail". Keyword `gmail` will never match. Use your email address or domain instead — e.g. `akshay@` or `gemius`.

> ⚠ **Be specific:** A keyword like `google` would match almost every tab. Use something unique to the project.

---

## System tray

TrackIt minimises to the system tray (bottom-right corner of the taskbar, behind the **^** arrow) when you close the window. It keeps tracking in the background.

**Tray icon colours:**
- 🟢 Green = actively tracking a project
- 🟡 Amber = project detected but timer paused (you went idle)
- ⚫ Grey = nothing being tracked

**Hover the tray icon** to see the current project and elapsed time — e.g. `Nikhil Paricreations  ·  1h 23m`.

**Right-click the tray icon:**
- **Open TrackIt** — brings the window back
- **Quit** — fully exits the app and stops tracking

> If you don't see the TrackIt icon, click the **^** arrow on the taskbar to show hidden tray icons. You can drag the TrackIt icon out to keep it always visible.

---

## Your data

All data is stored locally on your computer in:

```
%APPDATA%\TrackIt\
```

(Type this into Windows Explorer's address bar to open it.)

| File | Contents |
|---|---|
| `data.json` | Your projects and settings |
| `sessions.json` | All tracked sessions |
| `invoices.json` | Invoice history |
| `license.dat` | Your license key |
| `debug.log` | Error and event log (useful for support) |

**To back up your data:** copy the entire `%APPDATA%\TrackIt\` folder.

**To move to a new computer:** copy that folder to the same location on the new machine, then install TrackIt and activate your license.

> Your data is **never uploaded anywhere** — it stays on your machine only.

---

## FAQ

**Does TrackIt track everything I do on my computer?**
No. It only tracks apps you've added to a project's Tracked Apps list. Everything else is ignored.

**Does it work when the app is minimised?**
Yes. TrackIt runs in the system tray and tracks in the background. You don't need the window open.

**The timer keeps running when I'm not working.**
Lower your **Inactivity timeout** in Settings. The default is 30 seconds — if you step away from your computer the timer pauses after 30 seconds of no keyboard/mouse input.

**A project stopped being detected after I renamed my file.**
The title keyword you set may no longer match the new filename. Edit the project and update the keyword.

**I accidentally clicked "Never Ask" on a project.**
Go to **Settings → Suppressed auto-detect projects → Clear suppressed list**. TrackIt will ask again next time the file is open.

**Can I edit a session after it's been logged?**
Yes. Go to **History**, find the session, and click **Edit**. You can change the project, date, start time, duration, and add a note.

**Can I log time I forgot to track?**
Yes. History tab → **+ Add Session** → fill in the project, date, and duration manually.

**My license key isn't working.**
Make sure you copied the full key from your email — it starts with `TRACKIT-` and is quite long. Don't add any spaces. If it still fails, contact support with the error message shown.

**Can I use my license on multiple computers?**
Use **Remove License** on the old machine before activating on the new one.

**Where is my data stored?**
`%APPDATA%\TrackIt\` — see [Your data](#your-data) above.

**Will reinstalling delete my data?**
No. The installer never touches `%APPDATA%\TrackIt\`.

---

## Troubleshooting

**TrackIt isn't detecting my project**
- Check that the correct `.exe` is in the project's Tracked Apps (Edit the project → look at the chips)
- Make sure the app has a file open — TrackIt ignores "bare" app windows with no file
- If it's a browser project, check that the Title Keyword appears in the actual tab title
- Check Settings → suppressed list — the project may have been "Never Ask"'d

**The timer pauses too quickly / too slowly**
Go to **Settings → Inactivity timeout** and adjust the value. Click **Apply**.

**I see a project called "browser" or random names being tracked**
A project has no Title Keywords set but uses a non-creative exe like `chrome.exe`. Edit the project and add a specific keyword — or delete it.

**The app window disappeared and there's no tray icon**
Click the **^** arrow on the taskbar (bottom-right). The icon may be hidden. You can drag it out to keep it visible permanently.

**My license shows FREE after activating**
Activation takes effect on the **next restart**. Close and reopen TrackIt.

**Reports or Invoices tabs are missing**
You may be on Free or Studio tier, or your license needs activating. Check Settings → LICENSE.

**Something went wrong and the app isn't working**
Open `%APPDATA%\TrackIt\debug.log` in Notepad and send it to support — it contains error details that help diagnose the issue.

---

## Support

📧 hello@paricreations.com
🌐 paricreations.com/trackit/support

Include your **TrackIt version** (shown in the top-left of the app) and a description of the issue. If something crashed, attach `%APPDATA%\TrackIt\debug.log`.

---

*TrackIt v43 · Copyright © 2026 Akshay Creations*

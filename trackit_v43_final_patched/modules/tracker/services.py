"""
modules/tracker/services.py — SmartTracker engine.

Pure tracking logic — no Tkinter imports.
Communicates exclusively via the event bus.

Events emitted:
    tracker.tick           (project, elapsed, is_active, exe, title)
    tracker.project_started(project)
    tracker.project_stopped(project, elapsed)
    tracker.project_switched(old_project, new_project)
    tracker.new_creative   (exe, title, suggested_name)
    tracker.ghost_project  (suggested, exe, title)
"""
import threading

import time
import datetime
import traceback

from core.shared.events import bus
from core.shared.logging import log
from core.shared import database as db
from core.shared.window import (
    get_active_window_info, get_all_creative_windows,
    is_creative_exe, is_main_creative_window,
    extract_project_name, suggested_project_name,
    match_project, match_project_any_window,
)
from core.shared.browser_url import get_browser_url, BROWSER_EXES

from core.shared.helpers import fmt_duration, send_toast

INACTIVITY_TIMEOUT  = 30
POPUP_STABLE_TICKS  = 3
POPUP_COOLDOWN_TICKS = 8

_OWN_EXES = {"trackit.exe", "trackit_pro.exe", "focustrack.exe",
             "python.exe", "pythonw.exe"}


def migrate_project_keywords(data: dict) -> bool:
    """Fix full-path keywords saved by early auto-detect versions."""
    import re
    changed = False
    _RE = re.compile(
        r'^(adobe premiere(?: pro)?|davinci resolve|after effects|'
        r'adobe photoshop|photoshop|adobe illustrator|illustrator|'
        r'adobe audition|audition)[\w\s.]*\s*[\u2013\u2014\-]+\s*',
        re.IGNORECASE)
    for proj in data.get("projects", []):
        new_kws = []
        for kw in proj.get("title_keywords", []):
            if '\\' in kw or '/' in kw:
                import re as _re
                parts = _re.split(r'[/\\]+', kw)
                short = parts[-1].strip().rstrip(' *')
                short = _re.sub(r'\.[a-zA-Z0-9]+$', '', short).strip()
                short = _re.sub(r'[_\-]+', ' ', short).strip().lower()
                if len(short) >= 2:
                    new_kws.append(short); changed = True; continue
            m = _RE.match(kw)
            if m:
                import re as _re
                rem = kw[m.end():].strip().rstrip(' *')
                if '\\' in rem or '/' in rem:
                    parts = _re.split(r'[/\\]+', rem)
                    short = parts[-1].strip()
                    short = _re.sub(r'\.[a-zA-Z0-9]+$', '', short).strip()
                    short = _re.sub(r'[_\-]+', ' ', short).strip().lower()
                    if len(short) >= 2:
                        new_kws.append(short); changed = True; continue
            new_kws.append(kw)
        if new_kws != proj.get("title_keywords", []):
            proj["title_keywords"] = new_kws
    return changed


class SmartTracker:
    def __init__(self, app):
        self._app = app
        self.current_project:    str | None = None
        self.session_elapsed:    float = 0.0
        self.last_activity:      float = time.time()
        self.is_active:          bool  = False
        self._running:           bool  = False
        self._lock                     = threading.Lock()
        self._listeners:         list  = []
        self.inactivity_timeout: float = INACTIVITY_TIMEOUT
        self.auto_mode:          bool  = True

        # popup throttle
        self._notified_projects: set   = set()
        self._popup_showing            = threading.Event()
        self._popup_queued_keys: set   = set()
        self._popup_queued_exes: set   = set()
        self._toast_sent_date: str | None = None
        self._daily_work_secs: float   = 0.0
        self._idle_since:      float | None = None
        self._last_creative_fg_time: float = 0.0
        self._last_creative_fg_exe:  str | None = None

        self._ghost_project:   str | None = None
        self._ghost_seen_at:   float | None = None
        self._title_stable:    dict    = {}
        self._popup_cooldown:  dict    = {}
        self._last_date:       str     = datetime.date.today().isoformat()

    # ── Input listeners ────────────────────────────────────────────────────

    def _on_activity(self, *_):
        self.last_activity = time.time()

    def start_listeners(self):
        try:
            import pynput.mouse as m
            import pynput.keyboard as k
            ml = m.Listener(on_move=self._on_activity, on_click=self._on_activity,
                            on_scroll=self._on_activity)
            kl = k.Listener(on_press=self._on_activity)
            ml.start(); kl.start()
            self._listeners = [ml, kl]
        except Exception:
            pass

    def stop_listeners(self):
        for l in self._listeners:
            try: l.stop()
            except Exception: pass
        self._listeners = []

    # ── Session management ─────────────────────────────────────────────────

    def _save_current_session(self, note: str = "") -> None:
        if self.current_project and self.session_elapsed > 1:
            db.log_session(self.current_project, self.session_elapsed,
                           note=note, auto=self.auto_mode)
            bus.emit("tracker.project_stopped",
                     project=self.current_project,
                     elapsed=self.session_elapsed)
        self.session_elapsed = 0.0

    def force_stop(self, note: str = "") -> float:
        elapsed = self.session_elapsed
        self._save_current_session(note)
        self.current_project = None
        self.is_active       = False
        return elapsed

    # ── Thread control ─────────────────────────────────────────────────────

    def start(self):
        self.start_listeners()
        self._running = True
        threading.Thread(target=self._loop, daemon=True).start()

    def stop(self):
        self._running = False
        self.stop_listeners()
        self._save_current_session()

    # ── Main tracking loop ─────────────────────────────────────────────────

    def _loop(self):
        tick_start = time.time()
        self._title_stable = {}

        while self._running:
            time.sleep(0.75)
            now  = time.time()
            dt   = now - tick_start
            tick_start = now

            inactive = (now - self.last_activity) > self.inactivity_timeout
            fg_exe, fg_title, fg_hwnd = get_active_window_info()
            data     = db.load_data_cached()
            projects = data.get("projects", [])

            # ── 1. Project matching ──────────────────────────────────────
            # For browser windows read the address bar URL so keywords like
            # "pinterest" still match pin pages whose tab title no longer
            # contains the keyword (e.g. "Pin on Pugalia – Brave").
            fg_url = None
            if fg_exe and fg_exe.lower() in BROWSER_EXES:
                fg_url = get_browser_url(fg_hwnd, fg_exe)

            fg_matched = (match_project(projects, fg_exe, fg_title, url=fg_url)
                          if fg_exe else None)
            _in_fallback_a = False

            if fg_matched:
                new_proj_name = fg_matched["name"]
                self._last_creative_fg_time = now
                self._last_creative_fg_exe  = fg_exe

            elif fg_exe and fg_exe.lower() in _OWN_EXES:
                _TRACKIT_GRACE = 5.0
                if (now - self._last_creative_fg_time) < _TRACKIT_GRACE:
                    new_proj_name  = self.current_project
                    _in_fallback_a = True
                else:
                    new_proj_name = None

            elif fg_exe and is_creative_exe(fg_exe) and not is_main_creative_window(fg_title):
                bg_proj, _, _ = match_project_any_window(projects, fg_exe_filter=fg_exe)
                if bg_proj and bg_proj["name"] == self.current_project:
                    new_proj_name = self.current_project
                else:
                    new_proj_name = None

            else:
                new_proj_name = None

            # ── 2. Auto-detect popup debounce ────────────────────────────
            if self.auto_mode and not self._popup_showing.is_set():
                self._run_auto_detect(projects, data, now)

            # ── 2b. Ghost detection (auto=OFF) ───────────────────────────
            if not self.auto_mode:
                self._run_ghost_detection(projects)

            # ── 3. Project switch / stop ─────────────────────────────────
            if new_proj_name != self.current_project:
                old_proj = self.current_project
                self._save_current_session()
                self.current_project = new_proj_name
                bus.emit("tracker.project_switched",
                         old_project=old_proj,
                         new_project=new_proj_name)
                if new_proj_name:
                    bus.emit("tracker.project_started", project=new_proj_name)

            # ── 4. Accumulate time ───────────────────────────────────────
            if self.current_project and not inactive and not _in_fallback_a:
                with self._lock:
                    self.session_elapsed += dt
                self.is_active         = True
                self._daily_work_secs += dt
                self._idle_since       = None
            else:
                self.is_active = False
                if self._daily_work_secs > 0 and self._idle_since is None:
                    self._idle_since = time.time()

            # ── Daily summary toast ──────────────────────────────────────
            self._check_daily_toast()

            _today = datetime.date.today().isoformat()
            if _today != self._last_date:
                self._daily_work_secs = 0
                self._idle_since      = None
            self._last_date = _today

            # ── Today total for current project ──────────────────────────
            _today_secs = 0.0
            if self.current_project:
                _today_sessions = db.load_sessions_cached()
                _today_secs = sum(
                    s.get("duration", 0.0)
                    for s in _today_sessions
                    if s.get("project") == self.current_project
                    and s.get("date", "")[:10] == _today
                ) + self.session_elapsed

            # ── Emit tick ────────────────────────────────────────────────
            bus.emit("tracker.tick",
                     project=self.current_project,
                     elapsed=self.session_elapsed,
                     today_secs=_today_secs,
                     is_active=self.is_active,
                     exe=fg_exe,
                     title=fg_title)

    # ── Auto-detect popup logic ────────────────────────────────────────────

    def _run_auto_detect(self, projects, data, now):
        best_per_exe = {}
        for _exe in list(self._popup_cooldown):
            self._popup_cooldown[_exe] -= 1
            if self._popup_cooldown[_exe] <= 0:
                del self._popup_cooldown[_exe]
                self._popup_queued_exes.discard(_exe)
                self._notified_projects = {
                    k for k in self._notified_projects if k[0] != _exe}

        for hwnd, exe, title in get_all_creative_windows():
            if exe in self._popup_queued_exes or exe in self._popup_cooldown:
                continue
            suggested = suggested_project_name(exe, title)
            if not suggested:
                continue
            if exe not in best_per_exe or len(suggested) > len(best_per_exe[exe][0]):
                best_per_exe[exe] = (suggested, title)

        for gone_exe in list(self._title_stable):
            if gone_exe not in best_per_exe:
                del self._title_stable[gone_exe]

        for exe, (suggested, title) in best_per_exe.items():
            key = (exe, suggested.lower())
            if key in self._notified_projects:
                if match_project(projects, exe, title):
                    self._title_stable.pop(exe, None)
                    continue
                else:
                    self._notified_projects.discard(key)

            never_key = key[0] + "|" + key[1]
            if any(x == never_key for x in data.get("never_ask", [])):
                self._notified_projects.add(key)
                self._title_stable.pop(exe, None)
                continue

            if match_project(projects, exe, title):
                self._notified_projects.discard(key)
                self._title_stable.pop(exe, None)
                continue

            prev_name, count = self._title_stable.get(exe, ("", 0))
            count = count + 1 if suggested.lower() == prev_name.lower() else 1
            self._title_stable[exe] = (suggested, count)

            if count >= POPUP_STABLE_TICKS and key not in self._popup_queued_keys:
                self._notified_projects.add(key)
                self._popup_queued_keys.add(key)
                self._popup_queued_exes.add(exe)
                self._popup_showing.set()
                log(f"POPUP FIRE exe={exe} suggested={suggested!r}")
                bus.emit("tracker.new_creative",
                         exe=exe, title=title, suggested_name=suggested)
                break

    def _run_ghost_detection(self, projects):
        ghost_found = None
        for hwnd, exe, title in get_all_creative_windows():
            sug = suggested_project_name(exe, title)
            if not sug: continue
            if match_project(projects, exe, title): continue
            ghost_found = (sug, exe, title)
            break

        if ghost_found:
            sug, exe, ttl = ghost_found
            if self._ghost_project != sug:
                self._ghost_project = sug
                self._ghost_seen_at = time.time()
            elif (self._ghost_seen_at and
                  time.time() - self._ghost_seen_at >= 60):
                bus.emit("tracker.ghost_project",
                         suggested=sug, exe=exe, title=ttl)
                self._ghost_seen_at = None
        else:
            self._ghost_project = None
            self._ghost_seen_at = None

    def _check_daily_toast(self):
        _today = datetime.date.today().isoformat()
        if (self._daily_work_secs >= 60
                and self._toast_sent_date != _today
                and self._idle_since is not None
                and time.time() - self._idle_since >= 300):
            try:
                _ss = [s for s in db.load_sessions_cached() if s["date"] == _today]
                _ps = list({s["project"] for s in _ss})
                _t  = fmt_duration(sum(s["duration"] for s in _ss)
                                   + self.session_elapsed)
                _p  = ", ".join(_ps[:2]) + (" & more" if len(_ps) > 2 else "")
                send_toast("TrackIt — Daily Summary",
                           f"You worked {_t} today"
                           + (f" on {_p}" if _p else ""))
            except Exception:
                pass
            self._toast_sent_date = _today

    # ── Popup gate management (called by UI after popup closes) ───────────

    def popup_accepted(self, exe: str, suggested: str) -> None:
        key = (exe, suggested.lower())
        self._popup_showing.clear()
        self._popup_queued_keys.discard(key)
        self._popup_queued_exes.discard(exe)
        self._title_stable.pop(exe, None)
        self._popup_cooldown.pop(exe, None)
        self._notified_projects.discard(key)

    def popup_dismissed(self, exe: str, suggested: str) -> None:
        key = (exe, suggested.lower())
        self._popup_showing.clear()
        self._popup_queued_keys.discard(key)
        self._popup_cooldown[exe] = POPUP_COOLDOWN_TICKS
        self._title_stable.pop(exe, None)

    def popup_never_ask(self, exe: str, suggested: str) -> None:
        key = (exe, suggested.lower())
        try:
            d = db.load_data()
            never = d.setdefault("never_ask", [])
            nk = key[0] + "|" + key[1]
            if nk not in never:
                never.append(nk)
                db.save_data(d)
        except Exception:
            pass
        self._popup_showing.clear()
        self._popup_queued_keys.discard(key)
        self._popup_queued_exes.discard(exe)
        self._title_stable.pop(exe, None)
        self._popup_cooldown.pop(exe, None)

"""
core/shared/window.py — Windows foreground-window detection.

Encapsulates all win32api / psutil calls.
Modules never import win32gui directly — they call these functions.

Key functions:
    get_active_window_info()         → (exe, title)
    get_all_creative_windows()       → [(hwnd, exe, title), ...]
    is_creative_exe(exe)             → bool
    is_main_creative_window(title)   → bool
    extract_project_name(title, exe) → str | None
    match_project(projects, exe, title) → project_dict | None
    match_project_any_window(...)    → (project | None, exe, title)
"""
import re
from typing import Optional

# Populated at import time — guarded so unit tests can import this module
# on non-Windows systems without crashing.
try:
    import win32gui, win32process
    import psutil
    WIN32_OK = True
except ImportError:
    WIN32_OK = False

# ── Creative apps allowlist ───────────────────────────────────────────────────
CREATIVE_EXES: set[str] = {
    "premiere pro.exe", "adobe premiere pro.exe", "adobe premiere.exe",
    "resolve.exe", "davinci resolve.exe",
    "afterfx.exe", "after effects.exe",
    "photoshop.exe", "adobe photoshop.exe",
    "illustrator.exe", "adobe illustrator.exe",
    "audition.exe", "adobe audition.exe",
    "mediaencoder.exe", "adobe media encoder.exe",
    "indesign.exe", "adobe indesign.exe",
    "lightroom.exe", "lightroom classic.exe",
    "adobexd.exe",
    "figma.exe",
    "blender.exe",
    "maya.exe", "autodesk maya.exe",
    "cinema 4d.exe", "c4d.exe",
    "houdini.exe",
    "nuke.exe", "nukex.exe",
    "fusion.exe",
    "capcut.exe",
    "vegas pro.exe", "vegaspro.exe",
    "finalcut.exe",
    "logicpro.exe",
    "protools.exe", "pro tools.exe",
    "ableton live.exe", "ableton.exe",
    "fl studio.exe", "fl64.exe",
    "reaper.exe",
    "cubase.exe", "cubase13.exe",
}

# ── User-extensible allowlist (Studio/Pro "Tracked Apps" feature) ─────────────
# Populated at runtime from data.json settings["custom_tracked_apps"] via
# set_custom_tracked_apps(). Kept separate from the built-in CREATIVE_EXES so the
# defaults can never be edited or lost, and so a downgrade to Free simply stops
# loading this set. is_creative_exe() consults both. Matching for custom entries
# is EXACT (normalised) — unlike the built-in substring rule — because users type
# the real process name and exact match avoids accidental over-matching
# (e.g. a stray "a.exe" would substring-match "maya.exe").
_CUSTOM_EXES: set[str] = set()

# Known web browsers. Kept as a module constant so match_project() and the
# Settings "Tracked Apps" guard share one source of truth (includes firefox,
# unlike browser_url.BROWSER_EXES which only lists the Chromium family).
_BROWSER_EXES: set[str] = {
    "chrome.exe", "brave.exe", "msedge.exe", "chromium.exe",
    "firefox.exe", "opera.exe", "vivaldi.exe",
}


def _normalise_exe(name: str) -> str:
    """Lowercase, trim, and ensure a trailing '.exe'. Returns '' for junk."""
    e = (name or "").strip().lower()
    if not e:
        return ""
    if not e.endswith(".exe"):
        e += ".exe"
    return e


def set_custom_tracked_apps(exes) -> None:
    """Replace the user-defined tracked-app allowlist.

    Called at startup (from the tracker module, Studio/Pro only) and again
    whenever the user applies changes in Settings. The tracker thread reads
    the resulting set live via is_creative_exe() — no restart needed.
    """
    global _CUSTOM_EXES
    _CUSTOM_EXES = {n for n in (_normalise_exe(e) for e in (exes or [])) if n}


def get_custom_tracked_apps() -> list[str]:
    """Current user-defined tracked apps, sorted, for display in Settings."""
    return sorted(_CUSTOM_EXES)


# Windowed shell/system processes to hide from the "pick from running apps"
# list — they own a visible window but are never something a user tracks.
_SYSTEM_WINDOW_EXES: set[str] = {
    "explorer.exe", "searchhost.exe", "searchapp.exe", "textinputhost.exe",
    "applicationframehost.exe", "systemsettings.exe", "shellexperiencehost.exe",
    "startmenuexperiencehost.exe", "lockapp.exe", "widgets.exe",
    "widgetservice.exe", "sihost.exe", "ctfmon.exe", "dwm.exe",
    "taskmgr.exe", "runtimebroker.exe", "phoneexperiencehost.exe",
    "nvcontainer.exe", "nvidia overlay.exe", "gameinputsvc.exe",
}


def list_running_windowed_apps() -> list[str]:
    """Distinct lowercase exe names of processes that own a visible top-level
    window right now, minus known shell/system noise.

    Backs the Settings 'pick from running apps' picker — the exe names come
    straight from live processes, so they're guaranteed correct (no guessing).
    Returns [] off-Windows.
    """
    if not WIN32_OK:
        return []
    found: set[str] = set()

    def _cb(hwnd, _):
        try:
            if not win32gui.IsWindowVisible(hwnd):
                return
            if not win32gui.GetWindowText(hwnd).strip():
                return
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            exe = psutil.Process(pid).name().lower()
            if exe and exe not in _SYSTEM_WINDOW_EXES:
                found.add(exe)
        except Exception:
            pass

    try:
        win32gui.EnumWindows(_cb, None)
    except Exception:
        pass
    return sorted(found)

STRIP_APP_SUFFIXES = re.compile(
    r'\s*[-–|]\s*(adobe premiere pro|davinci resolve|blackmagic design|'
    r'after effects|adobe after effects|photoshop|adobe photoshop|'
    r'illustrator|adobe illustrator|audition|adobe audition|'
    r'media encoder|adobe media encoder|indesign|adobe indesign|'
    r'lightroom|lightroom classic|adobe xd|figma|blender|maya|'
    r'cinema 4d|houdini|nuke|nukex|fusion|capcut|vegas pro|'
    r'final cut pro|logic pro|pro tools|ableton live|fl studio|'
    r'reaper|cubase).*',
    re.IGNORECASE
)

STRIP_EXTENSIONS = re.compile(
    r'\.(prproj|aep|drp|dra|psd|psb|ai|eps|svg|indd|xd|blend|c4d|hip|nk|'
    r'veg|fcpxml|logicx|ptx|als|flp|rpp|cpr|mp4|mov|avi|mkv|'
    r'wav|mp3|aif|xml|json)$',
    re.IGNORECASE
)

_BARE_APP_TITLES: set[str] = {
    "adobe premiere", "premiere pro", "adobe premiere pro",
    "davinci resolve", "blackmagic davinci resolve",
    "adobe after effects", "after effects",
    "adobe photoshop", "photoshop",
    "adobe illustrator", "illustrator",
    "adobe audition", "audition",
    "blender", "figma", "maya",
}

_APP_PREFIX_RE = re.compile(
    r'^(adobe premiere(?: pro)?|davinci resolve|blackmagic davinci resolve|'
    r'after effects|adobe after effects|adobe photoshop|photoshop|'
    r'adobe illustrator|illustrator|adobe audition|audition)'
    r'[\w\s.]*\s*[\u2013\u2014\-]+\s*',
    re.IGNORECASE
)

_APP_SUFFIX_RE = re.compile(
    r'[\u2013\u2014\-]\s*(adobe premiere(?: pro)?|davinci resolve|'
    r'after effects|adobe photoshop|adobe illustrator|adobe audition)',
    re.IGNORECASE
)

_GENERIC_NAMES = {
    'adobe premiere pro', 'premiere pro', 'adobe premiere',
    'davinci resolve', 'after effects',
    'adobe photoshop', 'photoshop',
    'adobe illustrator', 'illustrator',
    'audition', 'blender', 'figma', 'maya',
}


def is_default_tracked_exe(exe_lower: str) -> bool:
    """True only if exe is in the BUILT-IN creative allowlist.

    Deliberately ignores user-added custom apps — used by the Settings UI to
    tell the user 'this is already tracked by default' without confusing it
    with an app they added themselves earlier in the same session.
    """
    e = exe_lower.strip()
    for known in CREATIVE_EXES:
        if known in e or e in known:
            return True
    return False


def is_browser_exe(exe_lower: str) -> bool:
    """True for known web browsers. Browsers match too many windows to be
    auto-tracked globally, so they must be scoped to a project via keywords."""
    return exe_lower.strip().lower() in _BROWSER_EXES


def is_custom_tracked_exe(exe_lower: str) -> bool:
    """True if this exe was added by the user (not a built-in creative app)."""
    return bool(_CUSTOM_EXES) and exe_lower.strip().lower() in _CUSTOM_EXES


def app_name_from_exe(exe: str) -> str:
    """Derive a friendly project name from an exe, e.g. 'claude.exe' → 'Claude',
    'clip_studio_paint.exe' → 'Clip Studio Paint'."""
    base = re.sub(r'\.exe$', '', (exe or "").strip(), flags=re.IGNORECASE)
    base = re.sub(r'[_\-]+', ' ', base).strip()
    return base.title() if base else ""


def suggested_project_name(exe: str, title: str) -> Optional[str]:
    """Name to offer when auto-detecting a new project.

    User-added apps suggest a STABLE app-derived name ('Claude') because their
    window titles are usually content (a conversation, a page) rather than a
    saved file — using the title would spawn a new suggestion per window.
    Built-in creative apps keep extracting the file name from the title.
    """
    if is_custom_tracked_exe(exe):
        return app_name_from_exe(exe) or None
    return extract_project_name(title, exe)


def is_creative_exe(exe_lower: str) -> bool:
    if is_default_tracked_exe(exe_lower):
        return True
    # User-added apps: exact (normalised) match only — see _CUSTOM_EXES note.
    if _CUSTOM_EXES and exe_lower.strip() in _CUSTOM_EXES:
        return True
    return False


def is_main_creative_window(title: str) -> bool:
    t = title.strip()
    m = _APP_PREFIX_RE.match(t)
    if m:
        remainder = t[m.end():]
        return '\\' in remainder or '/' in remainder
    if _APP_SUFFIX_RE.search(t):
        return True
    if re.search(r'\.(prproj|drp|dra|aep|psd|psb|ai)\b', t, re.IGNORECASE):
        return True
    if (re.search(r'@\s*[\d.]+\s*%', t) and
            re.search(r'\((rgb|cmyk|lab|grayscale|bitmap|indexed)', t, re.IGNORECASE)):
        return True
    return False


def extract_project_name(title: str, exe: str) -> Optional[str]:
    t = title.strip()
    m = _APP_PREFIX_RE.match(t)
    if m:
        remainder = t[m.end():].strip().rstrip(' *')
        parts = re.split(r'[/\\\\]+', remainder)
        name = parts[-1].strip() if parts else ''
        name = re.sub(r'\.[a-zA-Z0-9]+$', '', name).strip()
        name = re.sub(r'[_\-]+', ' ', name).strip().title()
        return name if len(name) >= 2 else None

    if 'photoshop' in exe or 'illustrator' in exe:
        _ps_ai_suffix = re.compile(
            r'\s*[-\u2013\u2014]\s*(adobe\s+)?(photoshop|illustrator).*$', re.IGNORECASE)
        name = _ps_ai_suffix.sub('', t).strip()
        # Strip the ' @ 78% (cmyk/preview)' zoom/mode suffix FIRST. Illustrator
        # puts the unsaved-changes '*' right after the extension (kayaan.pdf* @ ...)
        # while Photoshop puts it at the very end, so removing this suffix first
        # exposes the '*' for the next step regardless of app.
        name = re.sub(r'\s*@.*$', '', name).strip()
        # '*' is a reserved character that can never appear in a Windows
        # filename, so any '*' present is purely the modified-state marker.
        name = name.replace('*', '').strip()
        name = re.sub(r'\.[a-zA-Z0-9]{1,6}$', '', name).strip()
        name = re.sub(r'[_\-]+', ' ', name).strip().title()
        return name if len(name) >= 2 else None

    name = STRIP_APP_SUFFIXES.sub('', t).strip()
    name = STRIP_EXTENSIONS.sub('', name).strip()
    name = re.sub(r'^[\[\(\'\"]+ | [\]\)\'\"]+ $', '', name).strip()
    if len(name) < 2:
        return None
    name = re.sub(r'[_\-]+', ' ', name).strip().title()
    return None if name.lower() in _GENERIC_NAMES else name


def _is_bare_app_title(title: str) -> bool:
    t = title.strip().lower()
    if t in _BARE_APP_TITLES:
        return True
    for bare in _BARE_APP_TITLES:
        if t.startswith(bare) and '/' not in t and '\\' not in t:
            rest = t[len(bare):].strip(' -–|')
            if not rest or rest.replace('.', '').isdigit():
                return True
    return False


def _kw_matches_extracted(kw: str, extracted: str) -> bool:
    """Precise keyword match against an extracted project name.

    Rules:
    - Exact match → always True
    - Keyword is a prefix of the extracted name, and the very next
      character is a WHOLE NEW WORD (a space) → always False, regardless
      of coverage. "Apple Hospital Van Design" followed by " Final" (or
      " V2", " Draft", " Copy", ...) is a real, deliberately different
      file name someone typed on purpose — not the same file with minor
      jitter — so a shared leading phrase must never be enough on its
      own. (Bug: a genuinely different file named with an extra trailing
      word was being auto-tracked as the same project as the original,
      because high prefix coverage alone made it match.)
    - Keyword is a prefix of the extracted name, and the next character
      continues the SAME word (no space) — e.g. "untitled-2" in
      "untitled-2asdasdasda" — → True only if coverage ≥ 60%. This is
      the actual autosave/duplicate-suffix jitter case the coverage rule
      exists for.
    - Keyword appears in the MIDDLE or END of the name → True
      (e.g. "akshay@" in "inbox akshay@gmail").
    """
    kw_l  = kw.lower()
    ext_l = extracted.lower()
    if kw_l not in ext_l:
        return False
    if kw_l == ext_l:
        return True
    # Any prefix — apply coverage rule regardless of what follows
    if ext_l.startswith(kw_l):
        if ext_l[len(kw_l):len(kw_l) + 1] == ' ':
            return False
        return (len(kw_l) / len(ext_l)) >= 0.60
    # Mid/suffix occurrence — allow (keyword doesn't lead the name)
    return True


def match_project(projects: list, exe: str, title: str,
                  url: str | None = None) -> Optional[dict]:
    """Return the first project that matches the active window.

    url — optional browser address bar URL. When supplied, keywords are also
    tested against it so e.g. keyword 'pinterest' matches pin pages even when
    the tab title no longer contains 'pinterest'.
    """
    if _is_bare_app_title(title):
        return None
    _extracted_name = extract_project_name(title, exe)
    _kw_target      = _extracted_name.lower() if _extracted_name else title.lower()
    _has_extracted  = bool(_extracted_name)
    _url_target     = url.lower() if url else ""
    # Browser windows use plain substring matching — the 60 % prefix rule is
    # designed for creative-app file names, not website titles.
    _is_browser = exe.lower() in _BROWSER_EXES
    for proj in projects:
        apps = proj.get("apps", [])
        if not any(a.lower() in exe for a in apps):
            continue
        keywords = proj.get("title_keywords", [])
        if keywords:
            if _has_extracted and not _is_browser:
                # Creative app with an extracted file name: precise prefix-rule matching
                title_match = any(_kw_matches_extracted(kw, _kw_target) for kw in keywords)
            else:
                # Browser title OR no extraction: simple substring — more permissive
                title_match = any(kw.lower() in _kw_target for kw in keywords)
            url_match = bool(_url_target and any(kw.lower() in _url_target for kw in keywords))
            if not title_match and not url_match:
                continue
        else:
            # No title keywords: only auto-match if the matched exe is a
            # known creative app AND the window title yields an extractable name.
            # Non-creative exes (browsers, terminals, etc.) MUST have explicit
            # title_keywords set — otherwise they would match any window and
            # cause phantom tracking.
            if not _extracted_name:
                continue
            matched_app = next((a for a in apps if a.lower() in exe), "")
            if not is_creative_exe(matched_app.lower()):
                continue   # e.g. chrome.exe, edge.exe — needs explicit keywords
        return proj
    return None


def match_project_any_window(projects: list,
                              fg_exe_filter: Optional[str] = None
                              ) -> tuple[Optional[dict], str, str]:
    for hwnd, exe, title in get_all_creative_windows():
        if fg_exe_filter and exe != fg_exe_filter:
            continue
        proj = match_project(projects, exe, title)
        if proj:
            return proj, exe, title
    return None, "", ""


def get_active_window_info() -> tuple[str, str, int]:
    """Return (exe, title, hwnd) for the foreground window."""
    if not WIN32_OK:
        return "", "", 0
    try:
        hwnd   = win32gui.GetForegroundWindow()
        title  = win32gui.GetWindowText(hwnd).lower()
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        exe    = psutil.Process(pid).name().lower()
        return exe, title, hwnd
    except Exception:
        return "", "", 0


def get_all_creative_windows() -> list[tuple]:
    if not WIN32_OK:
        return []
    results = []
    def _cb(hwnd, _):
        try:
            if not win32gui.IsWindowVisible(hwnd):
                return
            title = win32gui.GetWindowText(hwnd).strip().lower()
            if not title:
                return
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            exe = psutil.Process(pid).name().lower()
            # Built-in creative apps still require a file-style ("main") window
            # title. User-added apps are content/title-driven (a chat, a page),
            # so their titles never look like files — include any visible window
            # of a user-added app so auto-detect can still offer a project.
            if is_creative_exe(exe) and (
                    is_main_creative_window(title) or is_custom_tracked_exe(exe)):
                results.append((hwnd, exe, title))
        except Exception:
            pass
    try:
        win32gui.EnumWindows(_cb, None)
    except Exception:
        pass
    return results


def get_running_exes() -> list[str]:
    if not WIN32_OK:
        return []
    exes: set[str] = set()
    for p in psutil.process_iter(["name"]):
        try:
            if p.info["name"]:
                exes.add(p.info["name"])
        except Exception:
            pass
    return sorted(exes, key=str.lower)

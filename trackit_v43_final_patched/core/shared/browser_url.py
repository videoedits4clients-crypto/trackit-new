"""
core/shared/browser_url.py

Reads the current URL from Chromium-based browsers via three strategies,
tried in order until one succeeds:

  1. UIA FindFirst by AutomationId = "omnibox"         — Chrome / new Chromium
  2. UIA FindFirst by ClassName  = "OmniboxViewViews"  — Chrome fallback
  3. UIA FindAll  Edit controls  + URL heuristic       — Brave (different names)
  4. Chrome_OmniboxView child HWND + WM_GETTEXT         — older Chromium builds

comtypes is used for 1-3: it generates proper COM vtable wrappers that follow
the x64 calling convention, avoiding the VARIANT-by-value crash that broke the
previous raw-ctypes UIAutomation attempt.  Strategies 1 and 2 create a string
VARIANT condition; strategy 3 uses an integer VARIANT (ControlType id) which is
simpler and more reliably handled.  Strategy 4 is pure Win32 — no COM at all.
"""
from __future__ import annotations
import re
import threading
from typing import Optional
from core.shared.logging import log

BROWSER_EXES: set[str] = {
    "chrome.exe", "brave.exe", "msedge.exe", "chromium.exe",
    "opera.exe", "vivaldi.exe",
}

# ── UIAutomation lazy-init ────────────────────────────────────────────────────
_uia_lock = threading.Lock()
_uia_obj  = None   # IUIAutomation COM object
_uia_mod  = None   # comtypes type-lib wrapper
_uia_ok   = None   # True / False — stops retrying on permanent failure

_RE_URL = re.compile(
    r'^(https?://|www\.)?'
    r'[a-zA-Z0-9][a-zA-Z0-9\-]*\.[a-zA-Z]{2,}'
)

def _looks_like_url(text: str) -> bool:
    return bool(text and _RE_URL.match(text.strip()))


def _init_uia() -> bool:
    global _uia_obj, _uia_mod, _uia_ok
    if _uia_ok is not None:
        return _uia_ok
    with _uia_lock:
        if _uia_ok is not None:
            return _uia_ok
        try:
            import comtypes
            import comtypes.client
            comtypes.CoInitialize()
            _uia_mod = comtypes.client.GetModule("UIAutomationCore.dll")
            _uia_obj = comtypes.client.CreateObject(
                _uia_mod.CUIAutomation._reg_clsid_,
                interface=_uia_mod.IUIAutomation,
            )
            log("[url] UIAutomation ready (comtypes)")
            _uia_ok = True
        except Exception as exc:
            log(f"[url] UIAutomation init failed: {exc}")
            _uia_ok = False
    return _uia_ok


def _url_via_uia(hwnd: int) -> Optional[str]:
    """
    Strategies 1-3 using comtypes UIAutomation.

    1. FindFirst by AutomationId="omnibox"         — works for Chrome
    2. FindFirst by ClassName="OmniboxViewViews"   — Chrome fallback
    3. FindAll  Edit controls + URL value heuristic — works for Brave
       (uses integer VARIANT for ControlType, avoids string-VARIANT issues)
    """
    if not _init_uia():
        return None

    uia, m = _uia_obj, _uia_mod

    try:
        root = uia.ElementFromHandle(hwnd)
    except Exception as exc:
        log(f"[url] ElementFromHandle failed: {exc}")
        return None

    # ── helper: get URL string from an omnibox element ────────────────────
    def _read_value(el) -> Optional[str]:
        try:
            raw = el.GetCurrentPattern(m.UIA_ValuePatternId)
            vp  = raw.QueryInterface(m.IUIAutomationValuePattern)
            val = vp.CurrentValue
            if _looks_like_url(val):
                return val
        except Exception:
            pass
        try:
            name = el.CurrentName
            if _looks_like_url(name):
                return name
        except Exception:
            pass
        return None

    # ── helper: FindFirst by a single property condition ──────────────────
    def _find_first(prop_id, value) -> Optional[object]:
        try:
            cond = uia.CreatePropertyCondition(prop_id, value)
            return root.FindFirst(m.TreeScope_Descendants, cond)
        except Exception:
            return None

    # Strategy 1 — AutomationId "omnibox"  (Chrome)
    el = _find_first(m.UIA_AutomationIdPropertyId, "omnibox")
    if el:
        url = _read_value(el)
        if url:
            log(f"[url] uia[1]: {url[:100]}")
            return url

    # Strategy 2 — ClassName "OmniboxViewViews"  (Chrome fallback)
    el = _find_first(m.UIA_ClassNamePropertyId, "OmniboxViewViews")
    if el:
        url = _read_value(el)
        if url:
            log(f"[url] uia[2]: {url[:100]}")
            return url

    # Strategy 3 — scan all Edit controls and pick the one with a URL value
    # Uses integer VARIANT (ControlType id) — simpler and more reliable.
    # Handles Brave, where the omnibox has a different AutomationId/ClassName.
    try:
        edit_cond = uia.CreatePropertyCondition(
            m.UIA_ControlTypePropertyId,
            m.UIA_EditControlTypeId,   # integer — VT_I4 VARIANT
        )
        edits = root.FindAll(m.TreeScope_Descendants, edit_cond)
        for i in range(edits.Length):
            try:
                url = _read_value(edits.GetElement(i))
                if url:
                    log(f"[url] uia[3]: {url[:100]}")
                    return url
            except Exception:
                continue
    except Exception as exc:
        log(f"[url] uia scan error: {exc}")

    return None


def _url_via_hwnd(hwnd: int) -> Optional[str]:
    """
    Strategy 4 — locate Chrome_OmniboxView child HWND and read via WM_GETTEXT.
    Pure Win32, no COM.  Works on older Chromium builds that still expose the
    omnibox as a discrete Win32 window.
    """
    try:
        import win32gui
        import ctypes

        WM_GETTEXT = 0x000D
        result: list[str] = []

        class _Stop(Exception):
            pass

        def _cb(child_hwnd: int, _) -> bool:
            try:
                cls = win32gui.GetClassName(child_hwnd)
                if cls in ("Chrome_OmniboxView", "Chrome_OmniboxViewViews"):
                    buf = ctypes.create_unicode_buffer(2048)
                    n   = ctypes.windll.user32.SendMessageW(
                        child_hwnd, WM_GETTEXT, 2048, buf
                    )
                    text = buf.value.strip() if n > 0 else ""
                    if not text:
                        text = win32gui.GetWindowText(child_hwnd).strip()
                    if _looks_like_url(text):
                        result.append(text)
                    raise _Stop()
            except _Stop:
                raise
            except Exception:
                pass
            return True

        try:
            win32gui.EnumChildWindows(hwnd, _cb, None)
        except _Stop:
            pass

        if result:
            log(f"[url] hwnd: {result[0][:100]}")
        return result[0] if result else None

    except Exception as exc:
        log(f"[url] hwnd error: {exc}")
    return None


def get_browser_url(hwnd: int, exe: str) -> Optional[str]:
    """Return the URL currently shown in the browser address bar, or None."""
    if not hwnd or exe.lower() not in BROWSER_EXES:
        return None
    return _url_via_uia(hwnd) or _url_via_hwnd(hwnd)

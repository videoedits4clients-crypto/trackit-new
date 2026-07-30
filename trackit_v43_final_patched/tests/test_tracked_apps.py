"""tests/test_tracked_apps.py — user-extensible auto-track allowlist (v43).

Covers the Studio/Pro "Tracked Apps" feature in core/shared/window.py:
custom-app normalisation, exact-match safety, built-in vs custom separation,
browser guarding, and match_project() integration. Runs headless (win32 is
import-guarded in window.py) so it needs no display or Windows.
"""
import unittest
from unittest.mock import patch

from core.shared import window as w


class TrackedAppsBase(unittest.TestCase):
    def tearDown(self):
        # Never leak custom apps into other tests.
        w.set_custom_tracked_apps([])


class TestBuiltInsUnaffected(TrackedAppsBase):
    def test_builtins_still_detected(self):
        self.assertTrue(w.is_creative_exe("photoshop.exe"))
        self.assertTrue(w.is_creative_exe("adobe premiere pro.exe"))
        self.assertTrue(w.is_creative_exe("resolve.exe"))

    def test_unknown_app_not_detected_by_default(self):
        self.assertFalse(w.is_creative_exe("clipstudiopaint.exe"))
        self.assertFalse(w.is_creative_exe("notepad.exe"))

    def test_is_default_tracked_ignores_custom(self):
        w.set_custom_tracked_apps(["clipstudiopaint.exe"])
        # is_creative_exe sees it, but is_default_tracked_exe must not.
        self.assertTrue(w.is_creative_exe("clipstudiopaint.exe"))
        self.assertFalse(w.is_default_tracked_exe("clipstudiopaint.exe"))
        self.assertTrue(w.is_default_tracked_exe("photoshop.exe"))


class TestNormalisation(TrackedAppsBase):
    def test_missing_extension_and_case_and_spaces(self):
        w.set_custom_tracked_apps(["ClipStudioPaint", "  Rhino.exe  "])
        got = w.get_custom_tracked_apps()
        self.assertIn("clipstudiopaint.exe", got)
        self.assertIn("rhino.exe", got)

    def test_dedup_and_blanks_dropped(self):
        w.set_custom_tracked_apps(
            ["rhino", "rhino.exe", "", "   ", "RHINO.EXE"])
        self.assertEqual(w.get_custom_tracked_apps(), ["rhino.exe"])

    def test_normalise_helper(self):
        self.assertEqual(w._normalise_exe("Foo"), "foo.exe")
        self.assertEqual(w._normalise_exe(" bar.exe "), "bar.exe")
        self.assertEqual(w._normalise_exe(""), "")
        self.assertEqual(w._normalise_exe("   "), "")


class TestExactMatchSafety(TrackedAppsBase):
    def test_no_substring_overmatch(self):
        # A stray short custom entry must not flip unrelated processes.
        w.set_custom_tracked_apps(["a.exe"])
        self.assertTrue(w.is_creative_exe("a.exe"))
        self.assertFalse(w.is_creative_exe("ba.exe"))
        self.assertFalse(w.is_creative_exe("ca.exe"))


class TestBrowserGuard(TrackedAppsBase):
    def test_browsers_flagged(self):
        for b in ("chrome.exe", "brave.exe", "msedge.exe", "firefox.exe"):
            self.assertTrue(w.is_browser_exe(b), b)

    def test_non_browser_not_flagged(self):
        self.assertFalse(w.is_browser_exe("photoshop.exe"))
        self.assertFalse(w.is_browser_exe("clipstudiopaint.exe"))


class TestClearAndDowngrade(TrackedAppsBase):
    def test_clearing_restores_defaults_only(self):
        w.set_custom_tracked_apps(["clipstudiopaint.exe"])
        self.assertTrue(w.is_creative_exe("clipstudiopaint.exe"))
        w.set_custom_tracked_apps([])          # Free / downgrade path
        self.assertEqual(w.get_custom_tracked_apps(), [])
        self.assertFalse(w.is_creative_exe("clipstudiopaint.exe"))
        self.assertTrue(w.is_creative_exe("photoshop.exe"))


class TestMatchProjectIntegration(TrackedAppsBase):
    def test_custom_app_project_auto_matches_without_keywords(self):
        projs = [{"name": "Comic", "apps": ["clipstudiopaint.exe"],
                  "title_keywords": []}]
        # Before adding: the no-keyword guard blocks the match.
        self.assertIsNone(
            w.match_project(projs, "clipstudiopaint.exe",
                            "chapter1.clip - Clip Studio Paint"))
        # After adding: it auto-matches like a built-in creative app.
        w.set_custom_tracked_apps(["clipstudiopaint.exe"])
        res = w.match_project(projs, "clipstudiopaint.exe",
                              "chapter1.clip - Clip Studio Paint")
        self.assertIsNotNone(res)
        self.assertEqual(res["name"], "Comic")


class TestRunningAppsPicker(TrackedAppsBase):
    def test_enumeration_headless_safe(self):
        """
        Off-Windows (WIN32_OK False) it must return an empty list, never
        raise. Previously this asserted `list_running_windowed_apps() == []`
        without ever actually forcing WIN32_OK False -- so it only ever
        tested "whatever happens to be running on the machine executing
        this test," and failed the moment it ran on a real interactive
        Windows session with real windows open (confirmed directly: it
        returned ['chrome.exe', 'claude.exe'] on the dev machine -- correct
        behavior for the function, wrong assumption in the test). Patching
        WIN32_OK explicitly makes this deterministic and actually exercises
        the code path (window.py line ~123: `if not WIN32_OK: return []`)
        the test claims to cover, regardless of what's running or what OS
        this suite executes on.
        """
        with patch.object(w, "WIN32_OK", False):
            apps = w.list_running_windowed_apps()
        self.assertIsInstance(apps, list)
        self.assertEqual(apps, [])

    def test_enumeration_on_windows_returns_a_list_without_raising(self):
        """
        The real, on-Windows code path -- deliberately does NOT assert
        specific contents (which windows are open is inherently
        environment-dependent and not this test's business), only that it
        runs to completion and returns a list. This is the case the
        previous version of `test_enumeration_headless_safe` accidentally
        exercised while claiming to test the opposite branch; it now has
        its own explicit, honestly-scoped test instead.
        """
        apps = w.list_running_windowed_apps()
        self.assertIsInstance(apps, list)
        self.assertTrue(all(isinstance(exe, str) for exe in apps))

    def test_system_denylist_hides_shell(self):
        self.assertIn("explorer.exe", w._SYSTEM_WINDOW_EXES)
        self.assertIn("searchhost.exe", w._SYSTEM_WINDOW_EXES)


class TestCuratedSuggestions(unittest.TestCase):
    def test_curated_entries_are_valid_and_useful(self):
        # Import here so the whole suite doesn't hard-depend on tkinter.
        try:
            from modules.settings.ui import _CURATED_TRACK_APPS
        except ModuleNotFoundError:
            self.skipTest("tkinter not available")
        for name, exe in _CURATED_TRACK_APPS:
            self.assertEqual(w._normalise_exe(exe), exe, name)
            self.assertFalse(w.is_default_tracked_exe(exe),
                             f"{name} is already built-in — drop it")
            self.assertFalse(w.is_browser_exe(exe), f"{name} is a browser")


class TestCustomAppAutoDetect(TrackedAppsBase):
    def test_is_custom_tracked_exe(self):
        w.set_custom_tracked_apps(["claude.exe"])
        self.assertTrue(w.is_custom_tracked_exe("claude.exe"))
        self.assertFalse(w.is_custom_tracked_exe("photoshop.exe"))  # built-in
        self.assertFalse(w.is_custom_tracked_exe("notepad.exe"))    # unknown

    def test_app_name_from_exe(self):
        self.assertEqual(w.app_name_from_exe("claude.exe"), "Claude")
        self.assertEqual(w.app_name_from_exe("clip_studio_paint.exe"),
                         "Clip Studio Paint")
        self.assertEqual(w.app_name_from_exe("obs64.exe"), "Obs64")

    def test_suggested_name_stable_for_custom(self):
        w.set_custom_tracked_apps(["claude.exe"])
        # Any title of a custom app collapses to the app name — one project,
        # not one-per-conversation.
        names = {w.suggested_project_name("claude.exe", t) for t in
                 ("conversation one", "a different chat", "third thing")}
        self.assertEqual(names, {"Claude"})

    def test_suggested_name_builtin_still_extracts_file(self):
        # Built-in apps keep extracting the file name from the title.
        self.assertEqual(
            w.suggested_project_name("photoshop.exe", "kayaan.psd @ 66% (rgb/8)"),
            "Kayaan")

    def test_keywordless_custom_project_matches_any_title(self):
        # The popup creates custom-app projects keyword-less; verify one such
        # project catches every window of that app regardless of title.
        w.set_custom_tracked_apps(["claude.exe"])
        proj = [{"name": "Claude", "apps": ["claude.exe"], "title_keywords": []}]
        for ttl in ("writing a poem", "debugging a script", "planning a trip"):
            self.assertEqual(
                (w.match_project(proj, "claude.exe", ttl) or {}).get("name"),
                "Claude", ttl)


if __name__ == "__main__":
    unittest.main()

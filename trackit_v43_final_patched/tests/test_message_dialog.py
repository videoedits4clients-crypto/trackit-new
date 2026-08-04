"""
tests/test_message_dialog.py — tests for core.shared.message_dialog's
`_once()` guard, the one pure, non-Tkinter piece of M3's dialog
components. Everything else in message_dialog.py/toast.py builds real
Tk widgets and has no precedent for automated testing in this codebase
(see tests/test_color.py's docstring) — verified instead via manual
visual/behavioral verification (see this milestone's PR).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.shared.message_dialog import _once


def test_once_calls_the_wrapped_function_on_first_invocation():
    calls = []
    wrapped = _once(lambda: calls.append(1))
    wrapped()
    assert calls == [1]


def test_once_ignores_every_call_after_the_first():
    calls = []
    wrapped = _once(lambda: calls.append(1))
    wrapped()
    wrapped()
    wrapped()
    assert calls == [1]


def test_once_forwards_arguments_on_the_first_call_only():
    seen = []
    wrapped = _once(lambda value: seen.append(value))
    wrapped("first")
    wrapped("second")
    assert seen == ["first"]


def test_once_with_none_is_a_safe_no_op():
    # message_dialog builds `_once(on_cancel)` even when on_cancel wasn't
    # given -- must not raise when actually invoked.
    wrapped = _once(None)
    wrapped()  # should not raise
    wrapped()

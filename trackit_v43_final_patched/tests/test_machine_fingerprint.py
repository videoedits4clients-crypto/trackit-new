"""
tests/test_machine_fingerprint.py — tests for the hardware fingerprint hash.

The hashing *logic* is tested against faked WMI/registry responses (not
the real machine) so results don't depend on what hardware happens to run
the test suite. A separate real-hardware smoke test confirms the module
doesn't crash against whatever this machine actually reports.
"""
import sys
import threading
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.license_client.machine_fingerprint import MachineFingerprint, _is_placeholder


def _make_wmi_mock(processor_id=None, disk_serial=None):
    def exec_query(query):
        if "Win32_Processor" in query:
            if processor_id is None:
                return []
            item = MagicMock()
            item.ProcessorId = processor_id
            return [item]
        if "Win32_DiskDrive" in query:
            if disk_serial is None:
                return []
            item = MagicMock()
            item.SerialNumber = disk_serial
            return [item]
        return []

    wmi = MagicMock()
    wmi.ExecQuery.side_effect = exec_query
    return wmi


def test_is_placeholder_detects_known_placeholders():
    assert _is_placeholder("Default string") is True
    assert _is_placeholder("DEFAULT STRING") is True
    assert _is_placeholder("") is True
    assert _is_placeholder(None) is True
    assert _is_placeholder("To Be Filled By O.E.M.") is True
    assert _is_placeholder("WD-WX42D95M85CL") is False


def test_deterministic_given_the_same_inputs():
    with patch(
        "core.license_client.machine_fingerprint.MachineFingerprint._machine_guid",
        return_value="0ed9682f-619c-4a48-813b-6a27f85d03d1",
    ), patch(
        "win32com.client.GetObject",
        return_value=_make_wmi_mock(processor_id="BFEBFBFF00090672", disk_serial="WD-WX42D95M85CL"),
    ):
        fp = MachineFingerprint()
        first = fp.get()
        second = fp.get()

    assert first.value == second.value
    assert first.is_reliable is True


def test_get_is_memoized_and_does_not_recompute_on_a_second_call():
    """
    Regression test for the Milestone F audit finding: `get()` originally
    re-ran the WMI queries + registry read on every call, contradicting
    this module's own documented design ("computed once, cached"). Proves
    caching actually happens (not just coincidentally-equal output) by
    changing the underlying mocked signals between calls on the SAME
    instance and confirming the second call still returns the FIRST
    result rather than reflecting the changed mock.
    """
    fp = MachineFingerprint()

    with patch(
        "core.license_client.machine_fingerprint.MachineFingerprint._machine_guid",
        return_value="0ed9682f-619c-4a48-813b-6a27f85d03d1",
    ), patch(
        "win32com.client.GetObject",
        return_value=_make_wmi_mock(processor_id="BFEBFBFF00090672", disk_serial="WD-WX42D95M85CL"),
    ):
        first = fp.get()

    # Different underlying signals now -- if get() recomputed, this would
    # produce a different hash. It must not: the instance already cached.
    with patch(
        "core.license_client.machine_fingerprint.MachineFingerprint._machine_guid",
        return_value="ffffffff-ffff-ffff-ffff-ffffffffffff",
    ), patch(
        "win32com.client.GetObject",
        return_value=_make_wmi_mock(processor_id="DIFFERENT", disk_serial="DIFFERENT"),
    ):
        second = fp.get()

    assert second.value == first.value
    assert second is first  # same cached FingerprintResult object, not just equal


def test_output_is_a_64_char_hex_sha256_digest():
    with patch(
        "core.license_client.machine_fingerprint.MachineFingerprint._machine_guid",
        return_value="0ed9682f-619c-4a48-813b-6a27f85d03d1",
    ), patch("win32com.client.GetObject", return_value=_make_wmi_mock()):
        result = MachineFingerprint().get()

    assert len(result.value) == 64
    assert all(c in "0123456789abcdef" for c in result.value)


def test_different_machine_guid_produces_different_fingerprint():
    with patch("win32com.client.GetObject", return_value=_make_wmi_mock()):
        with patch(
            "core.license_client.machine_fingerprint.MachineFingerprint._machine_guid",
            return_value="11111111-1111-1111-1111-111111111111",
        ):
            result_a = MachineFingerprint().get()
        with patch(
            "core.license_client.machine_fingerprint.MachineFingerprint._machine_guid",
            return_value="22222222-2222-2222-2222-222222222222",
        ):
            result_b = MachineFingerprint().get()

    assert result_a.value != result_b.value


def test_missing_machine_guid_marks_result_unreliable_but_still_returns_a_value():
    with patch(
        "core.license_client.machine_fingerprint.MachineFingerprint._machine_guid", return_value=None
    ), patch("win32com.client.GetObject", return_value=_make_wmi_mock()):
        result = MachineFingerprint().get()

    assert result.is_reliable is False
    assert len(result.value) == 64  # still a valid, usable hash -- just not hardware-anchored


def test_placeholder_wmi_values_are_excluded_from_the_hash():
    """
    Reproduces the real finding from building this module: a placeholder
    BaseBoard/BIOS serial must not be hashed as if it were real, unique
    data -- confirm two machines that only differ by a placeholder value
    (which _wmi_value already filters to None) produce the SAME
    fingerprint, since neither contributed real entropy.
    """
    with patch(
        "core.license_client.machine_fingerprint.MachineFingerprint._machine_guid",
        return_value="0ed9682f-619c-4a48-813b-6a27f85d03d1",
    ):
        with patch("win32com.client.GetObject", return_value=_make_wmi_mock(processor_id="Default string")):
            result_placeholder = MachineFingerprint().get()
        with patch("win32com.client.GetObject", return_value=_make_wmi_mock(processor_id=None)):
            result_missing = MachineFingerprint().get()

    assert result_placeholder.value == result_missing.value


def test_real_hardware_smoke_test_does_not_crash():
    """Runs against whatever this actual machine reports -- proves the module works end-to-end, not just against fakes."""
    result = MachineFingerprint().get()
    assert len(result.value) == 64
    assert isinstance(result.is_reliable, bool)


def test_get_from_a_background_thread_matches_the_main_thread():
    """
    Regression test for a real bug found during Milestone C's live manual
    verification: `win32com.client.GetObject` requires COM initialized on
    the calling thread. It's implicitly initialized on the main thread,
    but a plain `threading.Thread` (exactly what `BackgroundServices` runs
    on) has no such initialization -- without `pythoncom.CoInitialize()`,
    every WMI query there raised `CO_E_NOTINITIALIZED` and was silently
    swallowed as "signal unavailable," so the SAME physical machine
    produced a DIFFERENT fingerprint hash depending on which thread asked
    (confirmed live: the backend recorded two device slots for one
    computer). Runs against real hardware/real COM, not fakes -- a faked
    WMI response wouldn't reproduce a COM apartment-threading bug.
    """
    main_thread_result = MachineFingerprint().get()

    background_thread_result = {}

    def worker():
        background_thread_result["value"] = MachineFingerprint().get()

    thread = threading.Thread(target=worker)
    thread.start()
    thread.join(timeout=10)

    assert "value" in background_thread_result, "background thread call did not complete"
    assert background_thread_result["value"].value == main_thread_result.value
    assert background_thread_result["value"].is_reliable == main_thread_result.is_reliable

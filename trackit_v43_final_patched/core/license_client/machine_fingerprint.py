"""
Stable per-machine fingerprint, hashed from hardware/OS identifiers.

Design grounded in *real* WMI output captured while building this module,
not assumption: on the actual development machine, `Win32_BaseBoard.
SerialNumber` and `Win32_BIOS.SerialNumber` both returned the literal
string `"Default string"` -- a well-known, common real-world limitation
(many motherboard manufacturers never populate a real SMBIOS serial), not
a bug in the query. Placeholder values like this are filtered out rather
than hashed as if they were real, unique data -- including one would make
every machine sharing that manufacturer's default collide.

Primary signal is the Windows-install `MachineGuid`
(`HKLM\\SOFTWARE\\Microsoft\\Cryptography\\MachineGuid`) -- confirmed
present and a real GUID on the dev machine, and a standard, widely-used
identifier for exactly this purpose. It changes on a Windows reinstall,
which is expected/intentional for a license fingerprint (a reinstalled OS
is treated as a new machine, matching common commercial licensing
practice), not a defect.

`Win32_Processor.ProcessorId` and the primary disk's `Win32_DiskDrive.
SerialNumber` are layered on top when available and non-placeholder, for
additional hardware binding -- note `ProcessorId` identifies the CPU
*model/family*, not a unique-per-unit serial (two machines with an
identical CPU model report the identical id) -- it strengthens the hash,
it does not uniquely identify a machine on its own.

No new dependency: WMI is queried via `win32com.client` (part of
`pywin32`, already a project dependency) -- the separate `wmi` convenience
package was never added and isn't needed.
"""
import hashlib
import logging
from dataclasses import dataclass

import pythoncom
import win32com.client
import winreg

logger = logging.getLogger(__name__)

_PLACEHOLDER_VALUES = {
    "", "default string", "none", "system serial number", "to be filled by o.e.m.",
    "not specified", "0", "sernum0", "fill by oem", "unknown",
}


def _is_placeholder(value: str | None) -> bool:
    return not value or value.strip().lower() in _PLACEHOLDER_VALUES


@dataclass
class FingerprintResult:
    """
    `value` is the SHA-256 hex digest to send to the backend. `is_reliable`
    is False when the primary signal (MachineGuid) couldn't be read at all
    -- callers (`LicenseManager`) may choose to layer a persisted fallback
    identifier on top in that case. True whenever MachineGuid was read
    successfully, regardless of whether the supplementary WMI signals were
    available.
    """

    value: str
    is_reliable: bool


class MachineFingerprint:
    """Computes a stable SHA-256 hash from available hardware/OS identifiers."""

    def __init__(self) -> None:
        self._cached: FingerprintResult | None = None

    def get(self) -> FingerprintResult:
        """
        Return this machine's fingerprint, computing and caching it on the
        first call (hardware identifiers don't change at runtime -- see the
        comment below on why that cache matters for more than performance).
        """
        # Hardware identifiers don't change at runtime, so this is computed
        # once per instance and cached -- avoids re-running 2 WMI queries +
        # a registry read on every activate()/revalidate() call. Found
        # during the Milestone F audit: the original implementation had no
        # caching at all, contradicting this module's own documented design
        # intent ("computed once, cached").
        if self._cached is not None:
            return self._cached

        machine_guid = self._machine_guid()

        # win32com requires COM initialized on the calling thread. It's
        # implicitly initialized on the main thread by something earlier
        # in the process, but NOT on a plain threading.Thread (e.g.
        # BackgroundServices' daemon thread) -- calling ExecQuery there
        # without this raises CO_E_NOTINITIALIZED, which _wmi_value
        # swallows as "signal unavailable." That degrades gracefully
        # (is_reliable still True -- machine_guid alone is unaffected),
        # but it silently produces a DIFFERENT hash for the same physical
        # machine depending on which thread asked -- confirmed live: a
        # background revalidation's fingerprint didn't match the initial
        # activation's, and the backend recorded it as a second device.
        # CoInitialize is ref-counted and safe to call even if this
        # thread already has COM initialized; always pair with
        # CoUninitialize so nothing leaks across repeated calls.
        pythoncom.CoInitialize()
        try:
            cpu = self._wmi_value("SELECT ProcessorId FROM Win32_Processor", "ProcessorId") or ""
            disk = self._wmi_value("SELECT SerialNumber FROM Win32_DiskDrive", "SerialNumber") or ""
        finally:
            pythoncom.CoUninitialize()

        components = [machine_guid or "", cpu, disk]
        digest = hashlib.sha256(":".join(components).encode("utf-8")).hexdigest()
        self._cached = FingerprintResult(value=digest, is_reliable=machine_guid is not None)
        return self._cached

    @staticmethod
    def _machine_guid() -> str | None:
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography") as key:
                value, _ = winreg.QueryValueEx(key, "MachineGuid")
                return None if _is_placeholder(value) else value
        except OSError as exc:
            logger.warning("Could not read MachineGuid: %s", exc)
            return None

    @staticmethod
    def _wmi_value(query: str, field: str) -> str | None:
        try:
            wmi = win32com.client.GetObject("winmgmts:")
            for item in wmi.ExecQuery(query):
                value = getattr(item, field, None)
                if not _is_placeholder(value):
                    return str(value).strip()
                return None  # first row was a placeholder -- don't fall through to a second, less-primary row
        except Exception as exc:  # WMI/COM failures surface as generic exceptions from win32com
            logger.warning("WMI query failed (%s): %s", query, exc)
        return None

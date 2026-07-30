"""
core/license_client/clock_witness.py — pure clock-plausibility check.

`LicenseManager` already detects a clock rollback by comparing `now`
against the cached `last_observed_at` (Milestone B, `_clock_rolled_back`).
This module backs the SECOND, independent witness the architecture doc
(§4/§5) called for: the same comparison against a value stored in the
Windows registry (`core.shared.helpers.read_clock_witness` /
`write_clock_witness`) -- so a user would need to reset BOTH the
encrypted cache file AND a registry value to erase the trail, raising
the effort bar without adding a new storage mechanism.

Kept as a tiny pure function, not a method on `LicenseManager` or folded
into the registry I/O -- the actual comparison is then trivially
unit-testable without touching the registry, DPAPI, or any I/O at all.
"""
from datetime import datetime


def is_clock_plausible(observed_before: datetime | None, now: datetime) -> bool:
    """
    False (implausible) only when there's a prior observation AND `now`
    is strictly earlier than it -- the system clock has moved backward
    since the last time anything recorded "the current time." `None` (no
    prior observation -- first run, or the witness was reset/unreadable)
    is always plausible: there's nothing to contradict yet.
    """
    if observed_before is None:
        return True
    return now >= observed_before

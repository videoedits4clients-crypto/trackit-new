"""
tests/test_update_checker.py — tests for `UpdateChecker`, a
`BackgroundServices` job comparing the running version against the
backend's `check_latest_version()` response.

Entirely against a fake `ActivationClient` -- the real HTTP behavior is
already covered by `test_activation_client.py`. This file is about the
version-comparison logic (including the bare-integer legacy format
gotcha) and the is_due()/run() job contract.
"""
import sys
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.license_client.activation_client import VersionInfo
from core.license_client.errors import ActivationError, NetworkError
from core.license_client.update_checker import UpdateChecker, _compare, _parse_version


@dataclass
class FakeClock:
    now: datetime

    def __call__(self):
        return self.now


class FakeActivationClient:
    def __init__(self):
        self.result = None
        self.exception = None
        self.calls = 0

    def check_latest_version(self):
        self.calls += 1
        if self.exception is not None:
            raise self.exception
        return self.result


def _version(version="44", minimum_supported=None, download_url="https://example.test/download", is_latest=True):
    return VersionInfo(
        version=version, minimum_supported=minimum_supported, download_url=download_url,
        release_notes=None, is_latest=is_latest,
    )


# ---------------------------------------------------------------------
# _parse_version / _compare -- the bare-integer legacy format gotcha
# ---------------------------------------------------------------------


def test_parse_bare_integer_string_becomes_single_element_tuple():
    assert _parse_version("43") == (43,)


def test_parse_semver_string():
    assert _parse_version("43.2.1") == (43, 2, 1)


def test_parse_unparseable_string_falls_back_to_zero():
    assert _parse_version("not-a-version") == (0,)


def test_compare_bare_integers_is_numeric_not_lexicographic():
    # The actual bug this exists to prevent: "43" < "9" as strings, but
    # 43 > 9 as versions.
    assert _compare(_parse_version("43"), _parse_version("9")) == 1
    assert _compare(_parse_version("9"), _parse_version("43")) == -1


def test_compare_pads_shorter_tuple_with_zeros():
    assert _compare(_parse_version("43"), _parse_version("43.0.0")) == 0
    assert _compare(_parse_version("43.1"), _parse_version("43")) == 1


# ---------------------------------------------------------------------
# UpdateChecker.run() -- mandatory / optional / none
# ---------------------------------------------------------------------


def _checker(client=None, current_version="43", clock=None, **kwargs):
    return UpdateChecker(
        client or FakeActivationClient(),
        current_version,
        clock=clock or FakeClock(datetime(2026, 1, 1, tzinfo=timezone.utc)),
        **kwargs,
    )


def test_no_latest_version_registered_yields_none():
    client = FakeActivationClient()
    client.result = None
    status = _checker(client=client).run()
    assert status.kind == "none"
    assert status.latest is None


def test_current_version_up_to_date_yields_none():
    client = FakeActivationClient()
    client.result = _version(version="43")
    status = _checker(client=client, current_version="43").run()
    assert status.kind == "none"


def test_older_than_latest_but_at_or_above_minimum_yields_optional():
    client = FakeActivationClient()
    client.result = _version(version="45", minimum_supported="40")
    status = _checker(client=client, current_version="43").run()
    assert status.kind == "optional"
    assert status.latest.version == "45"


def test_below_minimum_supported_yields_mandatory():
    client = FakeActivationClient()
    client.result = _version(version="45", minimum_supported="44")
    status = _checker(client=client, current_version="43").run()
    assert status.kind == "mandatory"


def test_bare_integer_current_version_does_not_falsely_trigger_mandatory():
    # Regression case for the lexicographic-comparison bug: "43" is NOT
    # less than "9" as a version, so a minimum_supported of "9" must not
    # be treated as "update required."
    client = FakeActivationClient()
    client.result = _version(version="43", minimum_supported="9")
    status = _checker(client=client, current_version="43").run()
    assert status.kind == "none"


def test_network_error_yields_none_and_does_not_propagate():
    client = FakeActivationClient()
    client.exception = NetworkError("network_error", "unreachable")
    status = _checker(client=client).run()  # must not raise
    assert status.kind == "none"


def test_activation_error_yields_none_and_does_not_propagate():
    client = FakeActivationClient()
    client.exception = ActivationError("some_code", "unexpected rejection", 400)
    status = _checker(client=client).run()  # must not raise
    assert status.kind == "none"


# ---------------------------------------------------------------------
# is_due() / interval
# ---------------------------------------------------------------------


def test_is_due_on_first_tick():
    assert _checker().is_due() is True


def test_run_schedules_next_check_at_the_configured_interval_even_on_failure():
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    clock = FakeClock(now)
    client = FakeActivationClient()
    client.exception = NetworkError("network_error", "unreachable")
    checker = _checker(client=client, clock=clock, interval=timedelta(days=1))

    checker.run()
    assert checker.is_due() is False

    clock.now = now + timedelta(hours=23)
    assert checker.is_due() is False

    clock.now = now + timedelta(days=1)
    assert checker.is_due() is True

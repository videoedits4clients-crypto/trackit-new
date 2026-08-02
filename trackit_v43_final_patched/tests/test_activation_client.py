"""
tests/test_activation_client.py — unit tests for the licensing client's
thin HTTP transport (`core.license_client.activation_client`).

Mocks `requests.request` entirely -- this is a transport-layer test, not
an integration test against a real backend (that's covered by manual
verification, see the milestone report). Response bodies below mirror the
*actual* backend envelope shape exactly (`{"success", "data"|"error"}`),
confirmed against the real Phase 3/4 implementation, not guessed.
"""
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.license_client.activation_client import ActivationClient
from core.license_client.errors import ActivationError, NetworkError


def _mock_response(status_code, json_body):
    response = MagicMock()
    response.status_code = status_code
    response.json.return_value = json_body
    return response


@pytest.fixture()
def client():
    return ActivationClient(base_url="http://127.0.0.1:8000", timeout=5.0)


def test_activate_success_parses_result(client):
    body = {
        "success": True,
        "data": {
            "activated": True,
            "machine_id": "11111111-1111-1111-1111-111111111111",
            "license": {
                "tier": "PRO",
                "status": "ACTIVE",
                "max_devices": 3,
                "current_devices": 1,
                "expires_at": None,
            },
        },
    }
    with patch("requests.request", return_value=_mock_response(200, body)) as mock_request:
        result = client.activate(license_key="TRACKIT-abc.def", machine_fingerprint="fp-1")

    assert result.activated is True
    assert result.machine_id == "11111111-1111-1111-1111-111111111111"
    assert result.license.tier == "PRO"
    assert result.license.current_devices == 1

    # correct method/URL/JSON body
    args, kwargs = mock_request.call_args
    assert args[0] == "POST"
    assert args[1] == "http://127.0.0.1:8000/api/v1/activations"
    assert kwargs["json"]["license_key"] == "TRACKIT-abc.def"
    assert kwargs["json"]["machine_fingerprint"] == "fp-1"
    assert kwargs["timeout"] == 5.0


def test_every_request_carries_a_unique_x_request_id(client):
    body = {"success": True, "data": {"activated": True, "machine_id": "x", "license": {
        "tier": "FREE", "status": "ACTIVE", "max_devices": 1, "current_devices": 0, "expires_at": None
    }}}
    seen_ids = []
    with patch("requests.request", return_value=_mock_response(200, body)) as mock_request:
        client.activate(license_key="k", machine_fingerprint="fp-1")
        client.activate(license_key="k", machine_fingerprint="fp-1")
        for call in mock_request.call_args_list:
            seen_ids.append(call.kwargs["headers"]["X-Request-ID"])

    assert len(seen_ids) == 2
    assert seen_ids[0] != seen_ids[1]
    assert all(len(rid) == 32 for rid in seen_ids)  # uuid4().hex length


@pytest.mark.parametrize(
    "status_code,code,expected_exc",
    [
        (403, "blacklisted", ActivationError),
        (403, "license_status_invalid", ActivationError),
        (403, "license_expired", ActivationError),
        (403, "invalid_signature", ActivationError),
        (404, "license_not_found", ActivationError),
        (409, "device_limit_reached", ActivationError),
        (500, "internal_error", NetworkError),
        (429, "rate_limited", NetworkError),
    ],
)
def test_error_codes_map_to_the_right_exception_type(client, status_code, code, expected_exc):
    body = {"success": False, "request_id": "abc", "error": {"code": code, "message": "some message"}}
    with patch("requests.request", return_value=_mock_response(status_code, body)):
        with pytest.raises(expected_exc) as exc_info:
            client.activate(license_key="k", machine_fingerprint="fp-1")

    assert exc_info.value.code == code
    assert exc_info.value.status_code == status_code


def test_network_failure_raises_network_error(client):
    import requests

    with patch("requests.request", side_effect=requests.exceptions.ConnectionError("no route to host")):
        with pytest.raises(NetworkError) as exc_info:
            client.activate(license_key="k", machine_fingerprint="fp-1")

    assert exc_info.value.code == "network_error"
    assert exc_info.value.status_code is None


def test_non_json_response_raises_network_error(client):
    response = MagicMock()
    response.status_code = 200
    response.json.side_effect = ValueError("not json")
    with patch("requests.request", return_value=response):
        with pytest.raises(NetworkError) as exc_info:
            client.activate(license_key="k", machine_fingerprint="fp-1")

    assert exc_info.value.code == "invalid_response"


def test_release_posts_key_and_fingerprint(client):
    body = {"success": True, "data": None}
    with patch("requests.request", return_value=_mock_response(200, body)) as mock_request:
        client.release(license_key="TRACKIT-abc.def", machine_fingerprint="fp-1")

    args, kwargs = mock_request.call_args
    assert args[1] == "http://127.0.0.1:8000/api/v1/activations/release"
    assert kwargs["json"] == {"license_key": "TRACKIT-abc.def", "machine_fingerprint": "fp-1"}


def test_list_devices_parses_devices_and_posts_key_and_fingerprint(client):
    body = {
        "success": True,
        "data": {
            "devices": [
                {
                    "machine_id": "11111111-1111-1111-1111-111111111111",
                    "computer_name": "OFFICE-PC",
                    "windows_version": "10.0.19045",
                    "cpu_name": "Test CPU",
                    "app_version": "43.0.0",
                    "last_seen": "2026-01-01T00:00:00Z",
                    "is_current": True,
                },
                {
                    "machine_id": "22222222-2222-2222-2222-222222222222",
                    "computer_name": "LAPTOP",
                    "windows_version": None,
                    "cpu_name": None,
                    "app_version": None,
                    "last_seen": "2026-01-02T00:00:00Z",
                    "is_current": False,
                },
            ]
        },
    }
    with patch("requests.request", return_value=_mock_response(200, body)) as mock_request:
        devices = client.list_devices(license_key="TRACKIT-abc.def", machine_fingerprint="fp-1")

    assert len(devices) == 2
    assert devices[0].machine_id == "11111111-1111-1111-1111-111111111111"
    assert devices[0].computer_name == "OFFICE-PC"
    assert devices[0].is_current is True
    assert devices[1].is_current is False

    args, kwargs = mock_request.call_args
    assert args[0] == "POST"
    assert args[1] == "http://127.0.0.1:8000/api/v1/activations/devices"
    assert kwargs["json"] == {"license_key": "TRACKIT-abc.def", "machine_fingerprint": "fp-1"}


def test_release_device_posts_key_and_machine_id(client):
    body = {"success": True, "data": None}
    with patch("requests.request", return_value=_mock_response(200, body)) as mock_request:
        client.release_device(license_key="TRACKIT-abc.def", machine_id="11111111-1111-1111-1111-111111111111")

    args, kwargs = mock_request.call_args
    assert args[0] == "POST"
    assert args[1] == "http://127.0.0.1:8000/api/v1/activations/devices/11111111-1111-1111-1111-111111111111/release"
    assert kwargs["json"] == {"license_key": "TRACKIT-abc.def"}


def test_release_device_wrong_license_raises_activation_error(client):
    body = {"success": False, "request_id": "abc", "error": {"code": "machine_not_found", "message": "not found"}}
    with patch("requests.request", return_value=_mock_response(404, body)):
        with pytest.raises(ActivationError) as exc_info:
            client.release_device(license_key="k", machine_id="x")

    assert exc_info.value.code == "machine_not_found"


def test_check_latest_version_returns_version_info(client):
    body = {
        "success": True,
        "data": {
            "id": "x", "version": "43.1.0", "minimum_supported": "42.0.0",
            "download_url": "https://example.com/download", "release_notes": "notes",
            "published_at": "2026-01-01T00:00:00Z", "is_latest": True,
        },
    }
    with patch("requests.request", return_value=_mock_response(200, body)) as mock_request:
        info = client.check_latest_version()

    assert info.version == "43.1.0"
    assert info.minimum_supported == "42.0.0"
    args, kwargs = mock_request.call_args
    assert args[0] == "GET"
    assert args[1] == "http://127.0.0.1:8000/api/v1/versions/latest"


def test_check_latest_version_returns_none_on_404(client):
    body = {"success": False, "request_id": "abc", "error": {"code": "not_found", "message": "No version is currently marked as latest"}}
    with patch("requests.request", return_value=_mock_response(404, body)):
        info = client.check_latest_version()

    assert info is None

"""
tests/test_admin_auth.py — Milestone H: admin API authentication.

`client` (conftest.py) already sends a valid key on every request by
default, which is why none of the other test files needed to change to
keep passing. This file is specifically about the auth behavior itself:
missing/wrong/unconfigured key rejected, correct key admitted, and the
genuinely public routes staying reachable without any key at all --
including the two mixed routers (`activations`, `app_versions`) where
getting the public/admin split wrong in either direction would be a
real regression (block a real desktop call, or leave an admin route
unprotected).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.database.session import get_db
from app.main import app as fastapi_app
from tests.conftest import TEST_ADMIN_API_KEY, _override_get_db


# ---------------------------------------------------------------------
# Rejection cases
# ---------------------------------------------------------------------


def test_admin_route_without_key_returns_401(unauthenticated_client):
    resp = unauthenticated_client.get("/api/v1/customers")
    assert resp.status_code == 401
    body = resp.json()
    assert body["success"] is False
    assert body["error"]["code"] == "unauthorized"


def test_admin_route_with_wrong_key_returns_401(unauthenticated_client):
    resp = unauthenticated_client.get(
        "/api/v1/customers", headers={"Authorization": "Bearer wrong-key"}
    )
    assert resp.status_code == 401


def test_admin_route_with_malformed_header_returns_401(unauthenticated_client):
    """No "Bearer " prefix -- the raw key alone must not be accepted."""
    resp = unauthenticated_client.get(
        "/api/v1/customers", headers={"Authorization": TEST_ADMIN_API_KEY}
    )
    assert resp.status_code == 401


def test_unconfigured_admin_key_rejects_every_request(test_engine, monkeypatch):
    """
    Fail-closed: an empty ADMIN_API_KEY must reject every admin request,
    not silently allow everything through -- confirms a forgotten
    environment variable doesn't reopen the vulnerability this closes.
    """
    monkeypatch.setattr(get_settings(), "ADMIN_API_KEY", "")
    fastapi_app.dependency_overrides[get_db] = _override_get_db(test_engine)
    try:
        with TestClient(fastapi_app, headers={"Authorization": "Bearer anything"}) as tc:
            resp = tc.get("/api/v1/customers")
    finally:
        fastapi_app.dependency_overrides.clear()
    assert resp.status_code == 401


# ---------------------------------------------------------------------
# Success case
# ---------------------------------------------------------------------


def test_admin_route_with_correct_key_succeeds(client):
    resp = client.get("/api/v1/customers")
    assert resp.status_code == 200
    assert resp.json()["success"] is True


# ---------------------------------------------------------------------
# Public routes -- must stay reachable WITHOUT any key at all.
# ---------------------------------------------------------------------


def test_root_is_public(unauthenticated_client):
    assert unauthenticated_client.get("/").status_code == 200


def test_health_is_public(unauthenticated_client):
    assert unauthenticated_client.get("/api/v1/health").status_code == 200


def test_get_latest_version_is_public_and_reaches_the_route(unauthenticated_client):
    """
    A 404 (no version currently marked latest) is still "the route was
    reached," not a 401 -- confirms this specific route genuinely has no
    auth dependency, rather than happening to succeed for an unrelated
    reason. This is the one live check that matters most: `GET
    /versions/latest` is called daily by every desktop install's
    `UpdateChecker` (Milestone G) -- gating it by mistake would silently
    break every installed copy's update check.
    """
    resp = unauthenticated_client.get("/api/v1/versions/latest")
    assert resp.status_code == 404
    assert resp.status_code != 401


def test_get_latest_version_is_public_when_one_exists(unauthenticated_client, make_app_version):
    make_app_version(version="1.2.3", is_latest=True)
    resp = unauthenticated_client.get("/api/v1/versions/latest")
    assert resp.status_code == 200


def test_activate_is_public(unauthenticated_client):
    """Doesn't need to succeed (no real signed license key here) -- just must not be rejected by admin auth."""
    resp = unauthenticated_client.post(
        "/api/v1/activations",
        json={"license_key": "TRACKIT-not-a-real-key", "machine_fingerprint": "fp"},
    )
    assert resp.status_code != 401


def test_release_is_public(unauthenticated_client):
    resp = unauthenticated_client.post(
        "/api/v1/activations/release",
        json={"license_key": "TRACKIT-not-a-real-key", "machine_fingerprint": "fp"},
    )
    assert resp.status_code != 401


# ---------------------------------------------------------------------
# The OTHER half of the mixed-router story: their ADMIN routes must
# still be gated, not accidentally left open alongside the public ones.
# ---------------------------------------------------------------------


def test_list_activations_requires_admin_auth(unauthenticated_client):
    assert unauthenticated_client.get("/api/v1/activations").status_code == 401


def test_get_activation_by_id_requires_admin_auth(unauthenticated_client):
    assert unauthenticated_client.get("/api/v1/activations/00000000-0000-0000-0000-000000000000").status_code == 401


def test_list_app_versions_requires_admin_auth(unauthenticated_client):
    assert unauthenticated_client.get("/api/v1/versions").status_code == 401


def test_create_app_version_requires_admin_auth(unauthenticated_client):
    resp = unauthenticated_client.post("/api/v1/versions", json={"version": "9.9.9"})
    assert resp.status_code == 401


def test_update_app_version_requires_admin_auth(unauthenticated_client):
    resp = unauthenticated_client.patch(
        "/api/v1/versions/00000000-0000-0000-0000-000000000000", json={"version": "9.9.9"}
    )
    assert resp.status_code == 401


def test_delete_app_version_requires_admin_auth(unauthenticated_client):
    resp = unauthenticated_client.delete("/api/v1/versions/00000000-0000-0000-0000-000000000000")
    assert resp.status_code == 401

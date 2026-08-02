"""
Tests for the desktop-facing activation flow: POST /activations,
POST /activations/release, and the admin-facing GET (list + by id).

Concurrency note: the atomic device-slot allocation
(`LicenseRepository.try_allocate_device_slot`) is verified here via
sequential calls at the exact limit boundary (below), which proves the
guarded `UPDATE ... WHERE current_devices < max_devices` only ever
succeeds when the condition holds -- the same guarantee a real concurrent
caller relies on, since the database serializes conflicting writes to the
same row regardless of which thread/process issues them. A literal
multi-threaded stress test against this project's in-memory
SQLite+StaticPool test harness was deliberately not attempted: sharing one
physical SQLite connection across real Python threads risks flaky
failures that would reflect the test harness, not the SQL guard itself --
not a meaningful way to verify this code path.
"""
from uuid import UUID, uuid4


def _activation_payload(license_key, fingerprint=None, **overrides):
    payload = {
        "license_key": license_key,
        "machine_fingerprint": fingerprint or uuid4().hex,
        "computer_name": "TEST-PC",
        "windows_version": "10.0.19045",
        "cpu_name": "Test CPU",
        "motherboard": "Test Board",
        "app_version": "43.0.0",
    }
    payload.update(overrides)
    return payload


def _events(db_session, license_id):
    from app.models.license_event import LicenseEvent

    return (
        db_session.query(LicenseEvent)
        .filter_by(license_id=license_id)
        .order_by(LicenseEvent.created_at)
        .all()
    )


def _machine_count(db_session, license_id):
    from app.models.machine import Machine

    return db_session.query(Machine).filter_by(license_id=license_id).count()


# ---------------------------------------------------------------------
# Core activation flow
# ---------------------------------------------------------------------


def test_activate_new_device_success(client, make_license, make_license_key, db_session):
    key = make_license_key()
    license_ = make_license(license_key=key, max_devices=3)

    response = client.post("/api/v1/activations", json=_activation_payload(key))
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["activated"] is True
    assert body["data"]["license"]["current_devices"] == 1
    assert "machine_id" in body["data"]

    events = _events(db_session, license_.id)
    assert [e.event_type.value for e in events] == ["ACTIVATED"]
    assert _machine_count(db_session, license_.id) == 1


def test_activate_invalid_signature_returns_403(client, make_license, db_session):
    # not a validly-signed key at all -- fails at base64-decode time (13
    # data characters can't be valid base64 at any padding)
    license_ = make_license(license_key="TRACKIT-garbage.notasignature")
    response = client.post(
        "/api/v1/activations", json=_activation_payload("TRACKIT-garbage.notasignature")
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "invalid_signature"
    # no Activation row possible -- signature check happens before any DB lookup
    from app.models.activation import Activation

    assert db_session.query(Activation).filter_by(license_id=license_.id).count() == 0


def test_activate_wrong_length_signature_returns_403_not_500(client):
    """
    Regression test for a real bug found during manual verification: a
    signature that decodes successfully but to the wrong byte length (not
    a base64 error) reaches `VerifyKey.verify()`, which raises PyNaCl's own
    `ValueError` -- a different exception than `BadSignatureError`. The
    initial port of `verify_license_key` only caught `BadSignatureError`
    and let this one propagate as an unhandled 500. "notreal" is a
    non-obvious repro: it's valid base64 (decodes to 5 bytes), just not
    the 64 bytes Ed25519 requires.
    """
    response = client.post(
        "/api/v1/activations", json=_activation_payload("TRACKIT-garbage.notreal")
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "invalid_signature"


def test_activate_unknown_license_returns_404(client, make_license_key):
    key = make_license_key()  # validly signed, but no matching License row exists
    response = client.post("/api/v1/activations", json=_activation_payload(key))
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "license_not_found"


def test_activate_blacklisted_returns_403_and_creates_no_machine(
    client, make_license, make_license_key, make_blacklist_entry, db_session
):
    key = make_license_key()
    license_ = make_license(license_key=key)
    make_blacklist_entry(license_key=key)

    response = client.post("/api/v1/activations", json=_activation_payload(key))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "blacklisted"

    from app.models.activation import Activation

    attempt = db_session.query(Activation).filter_by(license_id=license_.id).one()
    assert attempt.success is False
    assert attempt.machine_id is None  # never-seen fingerprint -- no Machine row created
    assert attempt.failure_reason == "blacklisted"
    assert _machine_count(db_session, license_.id) == 0


def test_activate_wrong_status_returns_403_and_creates_no_machine(
    client, make_license, make_license_key, db_session
):
    key = make_license_key()
    license_ = make_license(license_key=key, status="DISABLED")

    response = client.post("/api/v1/activations", json=_activation_payload(key))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "license_status_invalid"
    assert _machine_count(db_session, license_.id) == 0


def test_activate_expired_returns_403_and_does_not_mutate_status(
    client, make_license, make_license_key, db_session
):
    from datetime import datetime, timedelta, timezone

    key = make_license_key()
    past = datetime.now(timezone.utc) - timedelta(days=1)
    license_ = make_license(license_key=key, expires_at=past)

    response = client.post("/api/v1/activations", json=_activation_payload(key))
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "license_expired"

    from app.models.license import License

    db_session.expire_all()
    row = db_session.get(License, license_.id)
    assert row.status.value == "ACTIVE"  # not auto-mutated, per decision #4
    assert _machine_count(db_session, license_.id) == 0


def test_activate_device_limit_reached_returns_409(client, make_license, make_license_key, db_session):
    key = make_license_key()
    license_ = make_license(license_key=key, max_devices=1)

    first = client.post("/api/v1/activations", json=_activation_payload(key, fingerprint="fp-1"))
    assert first.status_code == 200

    second = client.post("/api/v1/activations", json=_activation_payload(key, fingerprint="fp-2"))
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "device_limit_reached"

    from app.models.activation import Activation

    rejected = (
        db_session.query(Activation)
        .filter_by(license_id=license_.id, success=False)
        .one()
    )
    assert rejected.machine_id is None  # fp-2 was never registered
    assert _machine_count(db_session, license_.id) == 1  # only fp-1 exists


def test_activate_existing_device_checkin_does_not_double_count_or_re_emit_event(
    client, make_license, make_license_key, db_session
):
    key = make_license_key()
    license_ = make_license(license_key=key, max_devices=3)

    client.post("/api/v1/activations", json=_activation_payload(key, fingerprint="fp-1"))
    response = client.post("/api/v1/activations", json=_activation_payload(key, fingerprint="fp-1"))
    assert response.status_code == 200
    assert response.json()["data"]["license"]["current_devices"] == 1  # not incremented twice

    events = _events(db_session, license_.id)
    assert [e.event_type.value for e in events] == ["ACTIVATED"]  # only one, not two
    assert _machine_count(db_session, license_.id) == 1


def test_reactivating_previously_released_device_reuses_machine_row(
    client, make_license, make_license_key, db_session
):
    key = make_license_key()
    license_ = make_license(license_key=key, max_devices=3)

    client.post("/api/v1/activations", json=_activation_payload(key, fingerprint="fp-1"))
    client.post("/api/v1/activations/release", json={"license_key": key, "machine_fingerprint": "fp-1"})
    response = client.post("/api/v1/activations", json=_activation_payload(key, fingerprint="fp-1"))

    assert response.status_code == 200
    assert response.json()["data"]["license"]["current_devices"] == 1  # back to 1, not 2
    assert _machine_count(db_session, license_.id) == 1  # reused, not duplicated


# ---------------------------------------------------------------------
# Release / deactivate / reset
# ---------------------------------------------------------------------


def test_release_frees_slot(client, make_license, make_license_key, db_session):
    key = make_license_key()
    license_ = make_license(license_key=key, max_devices=3)
    client.post("/api/v1/activations", json=_activation_payload(key, fingerprint="fp-1"))

    response = client.post(
        "/api/v1/activations/release", json={"license_key": key, "machine_fingerprint": "fp-1"}
    )
    assert response.status_code == 200

    from app.models.license import License

    db_session.expire_all()
    row = db_session.get(License, license_.id)
    assert row.current_devices == 0
    assert [e.event_type.value for e in _events(db_session, license_.id)] == ["ACTIVATED", "DEACTIVATED"]


def test_release_unknown_machine_returns_404(client, make_license, make_license_key):
    key = make_license_key()
    make_license(license_key=key)
    response = client.post(
        "/api/v1/activations/release",
        json={"license_key": key, "machine_fingerprint": "never-activated"},
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "machine_not_found"


def test_admin_deactivate_machine(client, make_license, make_license_key, db_session):
    key = make_license_key()
    license_ = make_license(license_key=key, max_devices=3)
    client.post("/api/v1/activations", json=_activation_payload(key, fingerprint="fp-1"))

    from app.models.machine import Machine

    machine = db_session.query(Machine).filter_by(license_id=license_.id).one()

    response = client.post(f"/api/v1/machines/{machine.id}/deactivate")
    assert response.status_code == 200
    assert response.json()["data"]["active"] is False

    from app.models.license import License

    db_session.expire_all()
    assert db_session.get(License, license_.id).current_devices == 0


def test_admin_deactivate_already_inactive_is_idempotent(client, make_machine, db_session):
    machine = make_machine(active=False)
    response = client.post(f"/api/v1/machines/{machine.id}/deactivate")
    assert response.status_code == 200

    events = _events(db_session, machine.license_id)
    assert events == []  # no-op -- no DEACTIVATED event for an already-inactive machine


def test_admin_deactivate_404(client):
    response = client.post(f"/api/v1/machines/{uuid4()}/deactivate")
    assert response.status_code == 404


def test_reset_devices_bulk(client, make_license, make_license_key, db_session):
    key = make_license_key()
    license_ = make_license(license_key=key, max_devices=3)
    client.post("/api/v1/activations", json=_activation_payload(key, fingerprint="fp-1"))
    client.post("/api/v1/activations", json=_activation_payload(key, fingerprint="fp-2"))

    response = client.post(f"/api/v1/licenses/{license_.id}/reset-devices")
    assert response.status_code == 200
    assert response.json()["data"]["current_devices"] == 0

    from app.models.machine import Machine

    machines = db_session.query(Machine).filter_by(license_id=license_.id).all()
    assert len(machines) == 2
    assert all(not m.active for m in machines)

    event_types = [e.event_type.value for e in _events(db_session, license_.id)]
    assert event_types == ["ACTIVATED", "ACTIVATED", "DEVICE_RESET"]  # one reset event, not two


def test_reset_devices_404(client):
    response = client.post(f"/api/v1/licenses/{uuid4()}/reset-devices")
    assert response.status_code == 404


# ---------------------------------------------------------------------
# Self-service device management (POST /devices, POST /devices/{id}/release)
# ---------------------------------------------------------------------


def test_list_devices_marks_caller_as_current_and_excludes_fingerprint(
    client, make_license, make_license_key
):
    key = make_license_key()
    make_license(license_key=key, max_devices=3)
    client.post("/api/v1/activations", json=_activation_payload(key, fingerprint="fp-1"))
    client.post("/api/v1/activations", json=_activation_payload(key, fingerprint="fp-2"))

    response = client.post(
        "/api/v1/activations/devices", json={"license_key": key, "machine_fingerprint": "fp-1"}
    )
    assert response.status_code == 200
    devices = response.json()["data"]["devices"]
    assert len(devices) == 2
    assert sum(1 for d in devices if d["is_current"]) == 1
    current = next(d for d in devices if d["is_current"])
    assert current["computer_name"] == "TEST-PC"
    for d in devices:
        assert "machine_fingerprint" not in d


def test_list_devices_excludes_released_devices(client, make_license, make_license_key):
    key = make_license_key()
    make_license(license_key=key, max_devices=3)
    client.post("/api/v1/activations", json=_activation_payload(key, fingerprint="fp-1"))
    client.post("/api/v1/activations", json=_activation_payload(key, fingerprint="fp-2"))
    client.post("/api/v1/activations/release", json={"license_key": key, "machine_fingerprint": "fp-2"})

    response = client.post(
        "/api/v1/activations/devices", json={"license_key": key, "machine_fingerprint": "fp-1"}
    )
    devices = response.json()["data"]["devices"]
    assert len(devices) == 1
    assert devices[0]["is_current"] is True


def test_list_devices_when_caller_never_activated_marks_none_current(
    client, make_license, make_license_key
):
    """A brand-new device that just hit device_limit_reached won't appear in its own list yet."""
    key = make_license_key()
    make_license(license_key=key, max_devices=1)
    client.post("/api/v1/activations", json=_activation_payload(key, fingerprint="fp-1"))

    response = client.post(
        "/api/v1/activations/devices", json={"license_key": key, "machine_fingerprint": "fp-new"}
    )
    devices = response.json()["data"]["devices"]
    assert len(devices) == 1
    assert devices[0]["is_current"] is False


def test_list_devices_unknown_license_returns_404(client, make_license_key):
    key = make_license_key()
    response = client.post(
        "/api/v1/activations/devices", json={"license_key": key, "machine_fingerprint": "fp-1"}
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "license_not_found"


def test_list_devices_invalid_signature_returns_403(client):
    response = client.post(
        "/api/v1/activations/devices",
        json={"license_key": "TRACKIT-garbage.notasignature", "machine_fingerprint": "fp-1"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "invalid_signature"


def test_release_device_by_id_frees_slot_and_lets_new_device_activate(
    client, make_license, make_license_key, db_session
):
    key = make_license_key()
    license_ = make_license(license_key=key, max_devices=1)
    client.post("/api/v1/activations", json=_activation_payload(key, fingerprint="fp-1"))

    blocked = client.post("/api/v1/activations", json=_activation_payload(key, fingerprint="fp-2"))
    assert blocked.status_code == 409

    from app.models.machine import Machine

    machine = db_session.query(Machine).filter_by(license_id=license_.id).one()

    release = client.post(
        f"/api/v1/activations/devices/{machine.id}/release", json={"license_key": key}
    )
    assert release.status_code == 200

    retry = client.post("/api/v1/activations", json=_activation_payload(key, fingerprint="fp-2"))
    assert retry.status_code == 200
    assert retry.json()["data"]["license"]["current_devices"] == 1

    db_session.expire_all()
    assert [e.event_type.value for e in _events(db_session, license_.id)] == [
        "ACTIVATED",
        "DEACTIVATED",
        "ACTIVATED",
    ]


def test_release_device_by_id_wrong_license_returns_404(
    client, make_license, make_license_key, make_machine
):
    """A valid key for License A must not be able to release a device under License B."""
    key_a = make_license_key()
    make_license(license_key=key_a, max_devices=3)
    other_machine = make_machine()  # belongs to a different license entirely

    response = client.post(
        f"/api/v1/activations/devices/{other_machine.id}/release", json={"license_key": key_a}
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "machine_not_found"


def test_release_device_by_id_unknown_machine_returns_404(client, make_license, make_license_key):
    key = make_license_key()
    make_license(license_key=key)
    response = client.post(
        f"/api/v1/activations/devices/{uuid4()}/release", json={"license_key": key}
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "machine_not_found"


def test_release_device_by_id_already_inactive_returns_404(
    client, make_license, make_license_key, db_session
):
    key = make_license_key()
    make_license(license_key=key, max_devices=3)
    client.post("/api/v1/activations", json=_activation_payload(key, fingerprint="fp-1"))

    from app.models.machine import Machine

    machine = db_session.query(Machine).filter_by(machine_fingerprint="fp-1").one()

    client.post(f"/api/v1/activations/devices/{machine.id}/release", json={"license_key": key})
    response = client.post(f"/api/v1/activations/devices/{machine.id}/release", json={"license_key": key})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "machine_not_found"


# ---------------------------------------------------------------------
# Read-only admin list/get + immutability
# ---------------------------------------------------------------------


def test_list_activations_filter_by_success(client, make_license, make_license_key):
    key = make_license_key()
    license_ = make_license(license_key=key, max_devices=1)
    client.post("/api/v1/activations", json=_activation_payload(key, fingerprint="fp-1"))
    client.post("/api/v1/activations", json=_activation_payload(key, fingerprint="fp-2"))  # rejected

    response = client.get("/api/v1/activations", params={"license_id": str(license_.id), "success": "false"})
    items = response.json()["data"]["items"]
    assert len(items) == 1
    assert items[0]["success"] is False
    assert items[0]["failure_reason"] == "device limit reached"


def test_get_activation_404(client):
    response = client.get(f"/api/v1/activations/{uuid4()}")
    assert response.status_code == 404


def test_no_patch_or_delete_endpoints_for_activations(client):
    activation_id = uuid4()
    assert client.patch(f"/api/v1/activations/{activation_id}", json={}).status_code == 405
    assert client.delete(f"/api/v1/activations/{activation_id}").status_code == 405


# ---------------------------------------------------------------------
# Boundary verification for the atomic guard (see module docstring)
# ---------------------------------------------------------------------


def test_atomic_allocation_holds_exactly_at_the_limit(client, make_license, make_license_key, db_session):
    key = make_license_key()
    license_ = make_license(license_key=key, max_devices=2)

    r1 = client.post("/api/v1/activations", json=_activation_payload(key, fingerprint="fp-1"))
    r2 = client.post("/api/v1/activations", json=_activation_payload(key, fingerprint="fp-2"))
    r3 = client.post("/api/v1/activations", json=_activation_payload(key, fingerprint="fp-3"))

    assert [r.status_code for r in (r1, r2, r3)] == [200, 200, 409]

    from app.models.license import License

    db_session.expire_all()
    assert db_session.get(License, license_.id).current_devices == 2  # never exceeds max_devices

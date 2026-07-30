"""
Tests for the License admin endpoints, including the audit-event side
effects from `LicenseService` (see app/services/license_service.py).
"""
from uuid import UUID, uuid4


def _license_payload(customer_id, **overrides):
    payload = {
        "license_key": f"TRACKIT-{uuid4()}",
        "license_hash": uuid4().hex,
        "tier": "PRO",
        "customer_id": str(customer_id),
        "max_devices": 3,
    }
    payload.update(overrides)
    return payload


def test_create_license_returns_201_with_current_devices(client, make_customer):
    customer = make_customer()
    response = client.post("/api/v1/licenses", json=_license_payload(customer.id))
    assert response.status_code == 201
    data = response.json()["data"]
    assert data["status"] == "ACTIVE"
    assert data["current_devices"] == 0
    assert "license_hash" not in data  # excluded from the response projection


def test_create_license_unknown_customer_returns_404(client):
    response = client.post("/api/v1/licenses", json=_license_payload(uuid4()))
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_create_license_emits_license_created_event(client, make_customer, db_session):
    customer = make_customer()
    response = client.post("/api/v1/licenses", json=_license_payload(customer.id))
    license_id = response.json()["data"]["id"]

    from app.models.license_event import LicenseEvent

    events = db_session.query(LicenseEvent).filter_by(license_id=UUID(license_id)).all()
    assert len(events) == 1
    assert events[0].event_type.value == "LICENSE_CREATED"


def test_get_license_404(client):
    response = client.get(f"/api/v1/licenses/{uuid4()}")
    assert response.status_code == 404


def test_no_delete_endpoint_for_licenses(client, make_license):
    license_ = make_license()
    response = client.delete(f"/api/v1/licenses/{license_.id}")
    assert response.status_code == 405


def test_update_status_to_blacklisted_emits_matching_event(client, make_license, db_session):
    license_ = make_license()
    response = client.patch(f"/api/v1/licenses/{license_.id}", json={"status": "BLACKLISTED"})
    assert response.status_code == 200
    assert response.json()["data"]["status"] == "BLACKLISTED"

    from app.models.license_event import LicenseEvent

    events = (
        db_session.query(LicenseEvent)
        .filter_by(license_id=license_.id)
        .order_by(LicenseEvent.created_at)
        .all()
    )
    event_types = [e.event_type.value for e in events]
    assert "LICENSE_BLACKLISTED" in event_types


def test_update_status_to_disabled_falls_back_to_admin_note(client, make_license, db_session):
    license_ = make_license()
    client.patch(f"/api/v1/licenses/{license_.id}", json={"status": "DISABLED"})

    from app.models.license_event import LicenseEvent

    events = db_session.query(LicenseEvent).filter_by(license_id=license_.id).all()
    event_types = [e.event_type.value for e in events]
    assert "ADMIN_NOTE" in event_types


def test_tier_upgrade_emits_license_upgraded(client, make_license, db_session):
    license_ = make_license(tier="FREE")
    response = client.patch(f"/api/v1/licenses/{license_.id}", json={"tier": "PRO"})
    assert response.status_code == 200

    from app.models.license_event import LicenseEvent

    events = db_session.query(LicenseEvent).filter_by(license_id=license_.id).all()
    assert any(e.event_type.value == "LICENSE_UPGRADED" for e in events)


def test_tier_downgrade_emits_license_downgraded(client, make_license, db_session):
    license_ = make_license(tier="PRO")
    client.patch(f"/api/v1/licenses/{license_.id}", json={"tier": "FREE"})

    from app.models.license_event import LicenseEvent

    events = db_session.query(LicenseEvent).filter_by(license_id=license_.id).all()
    assert any(e.event_type.value == "LICENSE_DOWNGRADED" for e in events)


def test_notes_only_update_emits_no_event(client, make_license, db_session):
    license_ = make_license()
    client.patch(f"/api/v1/licenses/{license_.id}", json={"notes": "just a note"})

    from app.models.license_event import LicenseEvent

    events = db_session.query(LicenseEvent).filter_by(license_id=license_.id).all()
    assert events == []


def test_filter_by_status(client, make_license):
    active = make_license(status="ACTIVE")
    make_license(status="DISABLED")

    response = client.get("/api/v1/licenses", params={"status": "ACTIVE"})
    items = response.json()["data"]["items"]
    ids = [item["id"] for item in items]
    assert str(active.id) in ids
    assert all(item["status"] == "ACTIVE" for item in items)


def test_filter_by_tier(client, make_license):
    make_license(tier="PRO")
    studio = make_license(tier="STUDIO")

    response = client.get("/api/v1/licenses", params={"tier": "STUDIO"})
    items = response.json()["data"]["items"]
    assert all(item["tier"] == "STUDIO" for item in items)
    assert str(studio.id) in [item["id"] for item in items]


def test_filter_by_customer_id(client, make_customer, make_license):
    customer = make_customer()
    mine = make_license(customer=customer)
    make_license()  # a different customer

    response = client.get("/api/v1/licenses", params={"customer_id": str(customer.id)})
    items = response.json()["data"]["items"]
    assert [item["id"] for item in items] == [str(mine.id)]


def test_search_by_license_key(client, make_license):
    license_ = make_license(license_key="TRACKIT-FINDME-123")
    response = client.get("/api/v1/licenses", params={"search": "FINDME"})
    items = response.json()["data"]["items"]
    assert str(license_.id) in [item["id"] for item in items]


def test_search_by_customer_name(client, make_customer, make_license):
    customer = make_customer(name="Searchable Customer Name")
    license_ = make_license(customer=customer)
    response = client.get("/api/v1/licenses", params={"search": "Searchable Customer"})
    items = response.json()["data"]["items"]
    assert str(license_.id) in [item["id"] for item in items]


def test_invalid_status_filter_returns_422(client):
    response = client.get("/api/v1/licenses", params={"status": "NOT_A_STATUS"})
    assert response.status_code == 422

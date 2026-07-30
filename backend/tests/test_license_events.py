"""
Tests for the read-only License Events endpoints.

Events are only ever created via `LicenseService` (see test_licenses.py),
so these tests generate real events by exercising the License endpoints
rather than inserting rows directly -- that also exercises the full
create -> list/filter path end-to-end.
"""
from uuid import uuid4


def _create_license(client, customer_id, **overrides):
    payload = {
        "license_key": f"TRACKIT-{uuid4()}",
        "license_hash": uuid4().hex,
        "tier": "PRO",
        "customer_id": str(customer_id),
        "max_devices": 3,
    }
    payload.update(overrides)
    response = client.post("/api/v1/licenses", json=payload)
    assert response.status_code == 201
    return response.json()["data"]


def test_no_patch_endpoint_for_license_events(client, make_license):
    license_ = make_license()
    response = client.patch(
        f"/api/v1/license-events/{uuid4()}", json={"description": "edited"}
    )
    assert response.status_code == 405


def test_no_delete_endpoint_for_license_events(client, make_license):
    response = client.delete(f"/api/v1/license-events/{uuid4()}")
    assert response.status_code == 405


def test_get_event_by_id(client, make_customer):
    customer = make_customer()
    lic = _create_license(client, customer.id)

    events = client.get(
        "/api/v1/license-events", params={"license_id": lic["id"]}
    ).json()["data"]["items"]
    assert len(events) == 1
    event_id = events[0]["id"]

    response = client.get(f"/api/v1/license-events/{event_id}")
    assert response.status_code == 200
    assert response.json()["data"]["event_type"] == "LICENSE_CREATED"


def test_get_event_404(client):
    response = client.get(f"/api/v1/license-events/{uuid4()}")
    assert response.status_code == 404


def test_metadata_key_is_serialized_as_metadata_not_event_metadata(client, make_customer):
    """
    Confirms FastAPI's response serialization actually applies the
    schema's serialization_alias -- not assumed, verified end-to-end
    through the real endpoint response (see app.schemas.license_event for
    why event_metadata/metadata are handled asymmetrically).
    """
    customer = make_customer()
    lic = _create_license(client, customer.id)

    events = client.get(
        "/api/v1/license-events", params={"license_id": lic["id"]}
    ).json()["data"]["items"]
    assert "metadata" in events[0]
    assert "event_metadata" not in events[0]


def test_filter_by_license_id(client, make_customer):
    customer = make_customer()
    lic_a = _create_license(client, customer.id)
    _create_license(client, customer.id)

    response = client.get("/api/v1/license-events", params={"license_id": lic_a["id"]})
    items = response.json()["data"]["items"]
    assert all(item["license_id"] == lic_a["id"] for item in items)
    assert len(items) == 1


def test_filter_by_event_type(client, make_customer):
    customer = make_customer()
    lic = _create_license(client, customer.id)
    client.patch(f"/api/v1/licenses/{lic['id']}", json={"status": "BLACKLISTED"})

    response = client.get(
        "/api/v1/license-events",
        params={"license_id": lic["id"], "event_type": "LICENSE_BLACKLISTED"},
    )
    items = response.json()["data"]["items"]
    assert len(items) == 1
    assert items[0]["event_type"] == "LICENSE_BLACKLISTED"


def test_filter_by_date_range_excludes_out_of_range(client, make_customer):
    customer = make_customer()
    lic = _create_license(client, customer.id)

    far_future = "2099-01-01T00:00:00Z"
    response = client.get(
        "/api/v1/license-events",
        params={"license_id": lic["id"], "date_from": far_future},
    )
    assert response.json()["data"]["items"] == []


def test_invalid_event_type_returns_422(client):
    response = client.get(
        "/api/v1/license-events", params={"event_type": "NOT_A_REAL_TYPE"}
    )
    assert response.status_code == 422


def test_events_ordered_newest_first(client, make_customer):
    customer = make_customer()
    lic = _create_license(client, customer.id)
    client.patch(f"/api/v1/licenses/{lic['id']}", json={"tier": "STUDIO"})
    client.patch(f"/api/v1/licenses/{lic['id']}", json={"status": "DISABLED"})

    response = client.get("/api/v1/license-events", params={"license_id": lic["id"]})
    items = response.json()["data"]["items"]
    timestamps = [item["created_at"] for item in items]
    assert timestamps == sorted(timestamps, reverse=True)
    assert [item["event_type"] for item in items] == [
        "ADMIN_NOTE",
        "LICENSE_DOWNGRADED",
        "LICENSE_CREATED",
    ]

"""Tests for the Blacklist admin endpoints."""
from uuid import uuid4


def test_create_blacklist_entry_returns_201(client):
    response = client.post(
        "/api/v1/blacklist",
        json={"license_key": "TRACKIT-LEAKED-1", "reason": "found on forum", "created_by": "akshay"},
    )
    assert response.status_code == 201
    data = response.json()["data"]
    assert data["license_key"] == "TRACKIT-LEAKED-1"
    assert data["reason"] == "found on forum"


def test_create_duplicate_key_is_allowed(client):
    """Not unique-constrained by design -- the same key can be blacklisted more than once."""
    payload = {"license_key": "TRACKIT-DUPE", "reason": "first"}
    r1 = client.post("/api/v1/blacklist", json=payload)
    r2 = client.post("/api/v1/blacklist", json={**payload, "reason": "second"})
    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r1.json()["data"]["id"] != r2.json()["data"]["id"]


def test_no_patch_endpoint_for_blacklist(client, make_blacklist_entry):
    entry = make_blacklist_entry()
    response = client.patch(f"/api/v1/blacklist/{entry.id}", json={"reason": "x"})
    assert response.status_code == 405


def test_delete_blacklist_entry(client, make_blacklist_entry, db_session):
    entry = make_blacklist_entry(license_key="TRACKIT-TO-REMOVE")
    response = client.delete(f"/api/v1/blacklist/{entry.id}")
    assert response.status_code == 200
    assert response.json()["data"]["license_key"] == "TRACKIT-TO-REMOVE"

    from sqlalchemy import select

    from app.models.blacklisted_license import BlacklistedLicense

    row = db_session.execute(
        select(BlacklistedLicense).where(BlacklistedLicense.id == entry.id)
    ).scalar_one_or_none()
    assert row is None


def test_delete_blacklist_entry_404(client):
    response = client.delete(f"/api/v1/blacklist/{uuid4()}")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_search_by_license_key(client, make_blacklist_entry):
    target = make_blacklist_entry(license_key="TRACKIT-FINDME-999")
    make_blacklist_entry(license_key="TRACKIT-OTHER-111")

    response = client.get("/api/v1/blacklist", params={"search": "findme"})
    items = response.json()["data"]["items"]
    assert [item["id"] for item in items] == [str(target.id)]


def test_search_by_reason(client, make_blacklist_entry):
    target = make_blacklist_entry(reason="stolen credit card chargeback")
    make_blacklist_entry(reason="unrelated")

    response = client.get("/api/v1/blacklist", params={"search": "chargeback"})
    items = response.json()["data"]["items"]
    assert [item["id"] for item in items] == [str(target.id)]


def test_pagination_and_sort(client, make_blacklist_entry):
    for i in range(3):
        make_blacklist_entry(license_key=f"TRACKIT-{i}")

    response = client.get(
        "/api/v1/blacklist", params={"sort": "license_key", "page_size": 2}
    )
    body = response.json()["data"]
    assert len(body["items"]) == 2
    assert body["total"] >= 3


def test_invalid_sort_value_returns_422(client):
    response = client.get("/api/v1/blacklist", params={"sort": "not_a_field"})
    assert response.status_code == 422


def test_create_missing_license_key_returns_422(client):
    response = client.post("/api/v1/blacklist", json={"reason": "no key provided"})
    assert response.status_code == 422
    assert response.json()["success"] is False

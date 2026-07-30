"""Tests for the GET /stats dashboard summary endpoint."""


def test_stats_shape_on_empty_database(client):
    response = client.get("/api/v1/stats")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data == {
        "customers": 0,
        "licenses": 0,
        "active_licenses": 0,
        "machines": 0,
        "latest_version": None,
    }


def test_stats_counts_reflect_seeded_data(client, make_customer, make_license, make_machine):
    # make_license creates its own customer when none is passed (see
    # conftest.py) -- pass one explicitly so the customer count here is
    # exact rather than incidentally inflated by that default.
    customer = make_customer()
    make_customer()
    active = make_license(status="ACTIVE", customer=customer)
    make_license(status="DISABLED", customer=customer)
    make_machine(license=active)

    response = client.get("/api/v1/stats")
    data = response.json()["data"]
    assert data["customers"] == 2
    assert data["licenses"] == 2
    assert data["active_licenses"] == 1
    assert data["machines"] == 1


def test_stats_excludes_soft_deleted_customers(client, make_customer):
    make_customer()
    removed = make_customer()
    client.delete(f"/api/v1/customers/{removed.id}")

    response = client.get("/api/v1/stats")
    assert response.json()["data"]["customers"] == 1


def test_stats_reports_latest_version(client):
    client.post("/api/v1/versions", json={"version": "43.0.0", "is_latest": True})
    client.post("/api/v1/versions", json={"version": "44.0.0", "is_latest": True})

    response = client.get("/api/v1/stats")
    assert response.json()["data"]["latest_version"] == "44.0.0"


def test_stats_response_success_envelope(client):
    response = client.get("/api/v1/stats")
    assert response.json()["success"] is True
    assert "X-Request-ID" in response.headers

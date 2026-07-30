"""Tests for the Machine admin endpoints."""
from uuid import uuid4


def test_get_machine_by_id(client, make_machine):
    machine = make_machine(computer_name="DESKTOP-A")
    response = client.get(f"/api/v1/machines/{machine.id}")
    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["computer_name"] == "DESKTOP-A"
    # fingerprint/hardware fields are deliberately excluded from the response
    assert "machine_fingerprint" not in body["data"]
    assert "cpu_name" not in body["data"]


def test_get_machine_404(client):
    response = client.get(f"/api/v1/machines/{uuid4()}")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_no_post_endpoint_for_machines(client, make_license):
    license_ = make_license()
    response = client.post(
        "/api/v1/machines",
        json={"license_id": str(license_.id), "machine_fingerprint": "abc"},
    )
    assert response.status_code == 405


def test_no_delete_endpoint_for_machines(client, make_machine):
    machine = make_machine()
    response = client.delete(f"/api/v1/machines/{machine.id}")
    assert response.status_code == 405


def test_update_machine_active_flag(client, make_machine):
    machine = make_machine(active=True)
    response = client.patch(f"/api/v1/machines/{machine.id}", json={"active": False})
    assert response.status_code == 200
    assert response.json()["data"]["active"] is False


def test_update_machine_404(client):
    response = client.patch(f"/api/v1/machines/{uuid4()}", json={"active": False})
    assert response.status_code == 404


def test_filter_by_license_id(client, make_license, make_machine):
    license_ = make_license()
    mine = make_machine(license=license_)
    make_machine()  # a different license

    response = client.get("/api/v1/machines", params={"license_id": str(license_.id)})
    items = response.json()["data"]["items"]
    assert [item["id"] for item in items] == [str(mine.id)]


def test_filter_by_active(client, make_machine):
    active_machine = make_machine(active=True)
    make_machine(active=False)

    response = client.get("/api/v1/machines", params={"active": "true"})
    items = response.json()["data"]["items"]
    ids = [item["id"] for item in items]
    assert str(active_machine.id) in ids
    assert all(item["active"] is True for item in items)


def test_filter_by_app_version(client, make_machine):
    v43 = make_machine(app_version="43.0.0")
    make_machine(app_version="42.0.0")

    response = client.get("/api/v1/machines", params={"app_version": "43.0.0"})
    items = response.json()["data"]["items"]
    assert [item["id"] for item in items] == [str(v43.id)]


def test_filter_by_computer_name_substring(client, make_machine):
    target = make_machine(computer_name="NIKHIL-DESKTOP")
    make_machine(computer_name="SOMEONE-LAPTOP")

    response = client.get("/api/v1/machines", params={"computer_name": "nikhil"})
    items = response.json()["data"]["items"]
    assert [item["id"] for item in items] == [str(target.id)]


def test_filter_by_machine_fingerprint_exact(client, make_machine, db_session):
    target = make_machine(machine_fingerprint="exact-fp-123")
    make_machine(machine_fingerprint="exact-fp-123-but-longer")

    response = client.get(
        "/api/v1/machines", params={"machine_fingerprint": "exact-fp-123"}
    )
    items = response.json()["data"]["items"]
    assert [item["id"] for item in items] == [str(target.id)]


def test_pagination_and_sort(client, make_machine):
    for i in range(3):
        make_machine(computer_name=f"PC-{i}")

    response = client.get(
        "/api/v1/machines", params={"sort": "computer_name", "page_size": 2}
    )
    body = response.json()["data"]
    assert len(body["items"]) == 2
    assert body["total"] >= 3


def test_invalid_sort_value_returns_422(client):
    response = client.get("/api/v1/machines", params={"sort": "not_a_field"})
    assert response.status_code == 422

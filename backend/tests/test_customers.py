"""Tests for the Customer admin endpoints."""
from uuid import uuid4


def test_create_customer_returns_201_and_envelope(client):
    response = client.post(
        "/api/v1/customers",
        json={"name": "Nikhil", "email": "nikhil@example.com", "country": "IN"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["success"] is True
    assert body["data"]["name"] == "Nikhil"
    assert body["data"]["email"] == "nikhil@example.com"
    assert "id" in body["data"]


def test_create_customer_invalid_email_returns_422_with_envelope(client):
    response = client.post(
        "/api/v1/customers", json={"name": "Bad Email", "email": "not-an-email"}
    )
    assert response.status_code == 422
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "validation_error"


def test_get_customer_by_id(client, make_customer):
    customer = make_customer(name="Priya", email="priya@example.com")
    response = client.get(f"/api/v1/customers/{customer.id}")
    assert response.status_code == 200
    body = response.json()
    assert body["data"]["id"] == str(customer.id)
    assert body["data"]["name"] == "Priya"


def test_get_customer_404(client):
    response = client.get(f"/api/v1/customers/{uuid4()}")
    assert response.status_code == 404
    body = response.json()
    assert body["success"] is False
    assert body["error"]["code"] == "not_found"


def test_update_customer_patch(client, make_customer):
    customer = make_customer(name="Old Name")
    response = client.patch(f"/api/v1/customers/{customer.id}", json={"name": "New Name"})
    assert response.status_code == 200
    assert response.json()["data"]["name"] == "New Name"


def test_update_customer_404(client):
    response = client.patch(f"/api/v1/customers/{uuid4()}", json={"name": "X"})
    assert response.status_code == 404


def test_delete_customer_is_soft_delete(client, make_customer, db_session):
    customer = make_customer()
    response = client.delete(f"/api/v1/customers/{customer.id}")
    assert response.status_code == 200
    assert response.json()["success"] is True

    # the row still exists in the DB, just marked deleted
    from app.models.customer import Customer

    db_session.expire_all()
    row = db_session.get(Customer, customer.id)
    assert row is not None
    assert row.deleted_at is not None

    # GET by id still works (admin can still view a removed customer)
    get_response = client.get(f"/api/v1/customers/{customer.id}")
    assert get_response.status_code == 200


def test_deleted_customer_excluded_from_list(client, make_customer):
    active = make_customer(name="Still Active", email="active@example.com")
    removed = make_customer(name="Removed", email="removed@example.com")
    client.delete(f"/api/v1/customers/{removed.id}")

    response = client.get("/api/v1/customers")
    ids = [c["id"] for c in response.json()["data"]["items"]]
    assert str(active.id) in ids
    assert str(removed.id) not in ids


def test_pagination_shape_and_limits(client, make_customer):
    for i in range(5):
        make_customer(name=f"Customer {i}", email=f"cust{i}@example.com")

    response = client.get("/api/v1/customers", params={"page": 1, "page_size": 2})
    body = response.json()["data"]
    assert len(body["items"]) == 2
    assert body["total"] >= 5
    assert body["page"] == 1
    assert body["page_size"] == 2
    assert body["total_pages"] >= 3


def test_page_size_capped_at_100(client):
    response = client.get("/api/v1/customers", params={"page_size": 500})
    assert response.status_code == 422


def test_search_by_name_and_email(client, make_customer):
    make_customer(name="Akshay Jain", email="akshay@paricreations.com")
    make_customer(name="Someone Else", email="someone@example.com")

    by_name = client.get("/api/v1/customers", params={"search": "akshay"}).json()["data"]["items"]
    assert any("Akshay" in c["name"] for c in by_name)
    assert all("Someone" not in c["name"] for c in by_name)

    by_email = client.get(
        "/api/v1/customers", params={"search": "paricreations"}
    ).json()["data"]["items"]
    assert any("paricreations" in c["email"] for c in by_email)


def test_sort_by_name_ascending(client, make_customer):
    make_customer(name="Zed", email="zed@example.com")
    make_customer(name="Alice", email="alice2@example.com")

    response = client.get("/api/v1/customers", params={"sort": "name", "page_size": 100})
    names = [c["name"] for c in response.json()["data"]["items"]]
    assert names == sorted(names)


def test_invalid_sort_value_returns_422(client):
    response = client.get("/api/v1/customers", params={"sort": "not_a_field"})
    assert response.status_code == 422

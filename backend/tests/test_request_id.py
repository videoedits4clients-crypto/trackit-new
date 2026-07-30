"""
Tests for the request correlation ID: response header on every response
(success and error), propagation of a caller-supplied ID, and inclusion in
license audit events.
"""


def test_response_header_present_on_success(client):
    response = client.get("/api/v1/customers")
    assert "X-Request-ID" in response.headers
    assert len(response.headers["X-Request-ID"]) > 0


def test_response_header_present_on_error(client):
    response = client.get("/api/v1/customers/00000000-0000-0000-0000-000000000000")
    assert response.status_code == 404
    assert "X-Request-ID" in response.headers
    body = response.json()
    assert body["request_id"] == response.headers["X-Request-ID"]


def test_caller_supplied_request_id_is_echoed_back(client):
    response = client.get(
        "/api/v1/customers", headers={"X-Request-ID": "my-custom-trace-id"}
    )
    assert response.headers["X-Request-ID"] == "my-custom-trace-id"


def test_different_requests_get_different_ids(client):
    r1 = client.get("/api/v1/customers")
    r2 = client.get("/api/v1/customers")
    assert r1.headers["X-Request-ID"] != r2.headers["X-Request-ID"]


def test_license_created_event_carries_request_id(client, make_customer, db_session):
    from uuid import UUID, uuid4

    customer = make_customer()
    response = client.post(
        "/api/v1/licenses",
        headers={"X-Request-ID": "trace-abc-123"},
        json={
            "license_key": f"TRACKIT-{uuid4()}",
            "license_hash": uuid4().hex,
            "tier": "PRO",
            "customer_id": str(customer.id),
            "max_devices": 3,
        },
    )
    license_id = response.json()["data"]["id"]

    from app.models.license_event import LicenseEvent

    event = (
        db_session.query(LicenseEvent).filter_by(license_id=UUID(license_id)).one()
    )
    assert event.event_metadata == {"request_id": "trace-abc-123"}


def test_cors_headers_present_even_on_error_response(client):
    """
    Confirms the corrected middleware order: CORS wraps Auth (and therefore
    routes/errors), so even a 404 response carries CORS headers instead of
    only successful ones. The value is the echoed Origin, not a literal
    "*" -- CORSMiddleware can't return the wildcard once
    allow_credentials=True is set (the CORS spec forbids combining them),
    so it echoes the specific Origin instead. Presence is what matters here.
    """
    response = client.get(
        "/api/v1/customers/00000000-0000-0000-0000-000000000000",
        headers={"Origin": "http://example.com"},
    )
    assert response.status_code == 404
    assert response.headers.get("access-control-allow-origin") == "http://example.com"

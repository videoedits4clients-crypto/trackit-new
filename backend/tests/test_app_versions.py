"""
Tests for the AppVersion admin endpoints, including the single
`is_latest=True` invariant enforced by `AppVersionService`.
"""
from uuid import uuid4


def test_create_version_returns_201(client):
    response = client.post(
        "/api/v1/versions",
        json={"version": "43.0.0", "release_notes": "Initial release"},
    )
    assert response.status_code == 201
    data = response.json()["data"]
    assert data["version"] == "43.0.0"
    assert data["is_latest"] is False


def test_create_duplicate_version_returns_409(client):
    client.post("/api/v1/versions", json={"version": "43.0.0"})
    response = client.post("/api/v1/versions", json={"version": "43.0.0"})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


def test_first_latest_version_has_no_prior_to_unset(client):
    response = client.post(
        "/api/v1/versions", json={"version": "43.0.0", "is_latest": True}
    )
    assert response.status_code == 201
    assert response.json()["data"]["is_latest"] is True


def test_publishing_new_latest_unsets_the_previous_one(client, db_session):
    client.post("/api/v1/versions", json={"version": "43.0.0", "is_latest": True})
    response = client.post("/api/v1/versions", json={"version": "44.0.0", "is_latest": True})
    assert response.json()["data"]["is_latest"] is True

    from app.models.app_version import AppVersion

    old = db_session.query(AppVersion).filter_by(version="43.0.0").one()
    new = db_session.query(AppVersion).filter_by(version="44.0.0").one()
    assert old.is_latest is False
    assert new.is_latest is True

    # exactly one row is flagged latest
    latest_count = db_session.query(AppVersion).filter_by(is_latest=True).count()
    assert latest_count == 1


def test_get_latest_returns_the_flagged_version(client):
    client.post("/api/v1/versions", json={"version": "43.0.0", "is_latest": True})
    response = client.get("/api/v1/versions/latest")
    assert response.status_code == 200
    assert response.json()["data"]["version"] == "43.0.0"


def test_get_latest_404_when_none_flagged(client, make_app_version):
    make_app_version(version="43.0.0", is_latest=False)
    response = client.get("/api/v1/versions/latest")
    assert response.status_code == 404


def test_patch_is_latest_true_unsets_previous(client, make_app_version, db_session):
    old = make_app_version(version="43.0.0", is_latest=True)
    new = make_app_version(version="44.0.0", is_latest=False)

    response = client.patch(f"/api/v1/versions/{new.id}", json={"is_latest": True})
    assert response.status_code == 200
    assert response.json()["data"]["is_latest"] is True

    from app.models.app_version import AppVersion

    db_session.refresh(old)
    assert old.is_latest is False


def test_patch_already_latest_does_not_unset_itself(client, make_app_version):
    version_ = make_app_version(version="43.0.0", is_latest=True)
    response = client.patch(
        f"/api/v1/versions/{version_.id}",
        json={"is_latest": True, "release_notes": "updated notes"},
    )
    assert response.status_code == 200
    assert response.json()["data"]["is_latest"] is True
    assert response.json()["data"]["release_notes"] == "updated notes"


def test_patch_version_to_existing_value_returns_409(client, make_app_version):
    make_app_version(version="43.0.0")
    other = make_app_version(version="44.0.0")
    response = client.patch(f"/api/v1/versions/{other.id}", json={"version": "43.0.0"})
    assert response.status_code == 409


def test_patch_version_404(client):
    response = client.patch(f"/api/v1/versions/{uuid4()}", json={"release_notes": "x"})
    assert response.status_code == 404


def test_delete_version(client, make_app_version, db_session):
    version_ = make_app_version(version="43.0.0")
    response = client.delete(f"/api/v1/versions/{version_.id}")
    assert response.status_code == 200
    assert response.json()["data"]["version"] == "43.0.0"

    from sqlalchemy import select

    from app.models.app_version import AppVersion

    # Deliberately a fresh `select()`, not `db_session.get()`: db_session
    # already has this row in its identity map from make_app_version(), and
    # .get() on an expired-but-mapped instance tries to refresh that exact
    # row and raises ObjectDeletedError when it's gone rather than
    # returning None. A plain select() has no such instance to refresh --
    # it just reports zero rows.
    row = db_session.execute(
        select(AppVersion).where(AppVersion.id == version_.id)
    ).scalar_one_or_none()
    assert row is None


def test_delete_version_404(client):
    response = client.delete(f"/api/v1/versions/{uuid4()}")
    assert response.status_code == 404


def test_pagination_and_sort(client):
    for v in ["1.0.0", "2.0.0", "3.0.0"]:
        client.post("/api/v1/versions", json={"version": v})

    response = client.get("/api/v1/versions", params={"sort": "version", "page_size": 2})
    body = response.json()["data"]
    assert len(body["items"]) == 2
    assert body["total"] >= 3


def test_invalid_sort_value_returns_422(client):
    response = client.get("/api/v1/versions", params={"sort": "not_a_field"})
    assert response.status_code == 422

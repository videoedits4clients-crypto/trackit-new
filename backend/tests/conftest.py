"""
Shared pytest fixtures.

Phase 3 addendum: `client` now overrides `get_db` to point at an isolated
in-memory SQLite database instead of whatever `DATABASE_URL` the
environment configures. Phase 1/2 tests never mutated data (the health
check is read-only; Phase 2's own verification committed via a standalone
script), so this wasn't needed yet -- Phase 3's CRUD tests do mutate data,
and must not share state with a real dev database file or with each other.

`StaticPool` keeps ONE underlying SQLite connection alive for the engine's
whole lifetime, which is what lets the `client` fixture's session (used
inside HTTP requests) and the `db_session`/`make_*` fixtures (used to seed
data directly, bypassing the API) see each other's committed rows despite
being different `Session` objects -- the standard pattern for testing a
FastAPI+SQLAlchemy app against in-memory SQLite.

Phase 4 addendum: `make_license_key` generates a throwaway Ed25519 keypair
per test and monkeypatches `app.core.license_signature`'s public key
constant to match, so tests can produce license keys that pass real
signature verification without ever touching the actual private key
(which only exists in the desktop app's separate keygen tooling).
`make_license`'s *default* `license_key` is still just a random
`TRACKIT-<uuid>` string with no real signature -- fine for tests that
never call `/activations` (the vast majority, from Phases 2-3), but any
test that does exercise activation must pass an explicit
`license_key=make_license_key(...)` override.
"""
import base64
import json
from uuid import uuid4

import nacl.signing
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401  registers every model on Base.metadata
from app.core import license_signature as sigmod
from app.core.config import get_settings
from app.database.base import Base
from app.database.session import enable_sqlite_foreign_keys, get_db
from app.main import app as fastapi_app

# A fixed admin key for tests only -- never a real credential. The `client`
# fixture below configures the app to expect this exact value and sends it
# on every request, so none of the existing admin-endpoint tests (written
# before Milestone H's auth) need to change to keep passing.
TEST_ADMIN_API_KEY = "test-admin-key-do-not-use-in-production"
from app.models.app_version import AppVersion
from app.models.blacklisted_license import BlacklistedLicense
from app.models.customer import Customer
from app.models.enums import LicenseStatus, LicenseTier
from app.models.license import License
from app.models.machine import Machine
from app.utils.time import utc_now


@pytest.fixture()
def test_engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    enable_sqlite_foreign_keys(engine)
    Base.metadata.create_all(engine)
    yield engine
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture()
def db_session(test_engine):
    """A session for seeding/inspecting data directly, bypassing the API."""
    testing_session_local = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    session = testing_session_local()
    try:
        yield session
    finally:
        session.close()


def _override_get_db(test_engine):
    """Shared by every `TestClient`-building fixture below -- points `get_db` at the isolated `test_engine`."""
    testing_session_local = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

    def override_get_db():
        db = testing_session_local()
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    return override_get_db


@pytest.fixture()
def client(test_engine, monkeypatch):
    """
    A `TestClient` whose `get_db` dependency is overridden onto `test_engine`,
    and whose every request carries a valid admin API key by default (see
    `TEST_ADMIN_API_KEY` above) -- `get_settings()` is `lru_cache`d, so the
    only reliable way to point it at a known test value is mutating the
    already-cached `Settings` instance's attribute directly, which is what
    `monkeypatch.setattr` does here (and reverts automatically after the
    test, same as it does for `app.core.license_signature`'s public key in
    `make_license_key` below).
    """
    monkeypatch.setattr(get_settings(), "ADMIN_API_KEY", TEST_ADMIN_API_KEY)
    fastapi_app.dependency_overrides[get_db] = _override_get_db(test_engine)
    with TestClient(
        fastapi_app, headers={"Authorization": f"Bearer {TEST_ADMIN_API_KEY}"}
    ) as test_client:
        yield test_client
    fastapi_app.dependency_overrides.clear()


@pytest.fixture()
def unauthenticated_client(test_engine, monkeypatch):
    """
    Same DB wiring and the same configured `TEST_ADMIN_API_KEY` as `client`,
    but with no default `Authorization` header at all -- for Milestone H's
    auth tests: asserting what happens with no key, a wrong key (passed
    per-request), and confirming the genuinely public routes stay reachable
    with none.
    """
    monkeypatch.setattr(get_settings(), "ADMIN_API_KEY", TEST_ADMIN_API_KEY)
    fastapi_app.dependency_overrides[get_db] = _override_get_db(test_engine)
    with TestClient(fastapi_app) as test_client:
        yield test_client
    fastapi_app.dependency_overrides.clear()


@pytest.fixture()
def make_customer(db_session):
    """Directly inserts a `Customer` row, bypassing the API, for use as test setup."""

    def _make(**overrides) -> Customer:
        defaults = {
            "name": "Test Customer",
            "email": f"test-{uuid4()}@example.com",
            "country": "IN",
        }
        defaults.update(overrides)
        customer = Customer(**defaults)
        db_session.add(customer)
        db_session.commit()
        db_session.refresh(customer)
        return customer

    return _make


@pytest.fixture()
def make_license(db_session, make_customer):
    """Directly inserts a `License` row (creating a customer if none given)."""

    def _make(**overrides) -> License:
        customer = overrides.pop("customer", None) or make_customer()
        defaults = {
            "license_key": f"TRACKIT-{uuid4()}",
            "license_hash": uuid4().hex,
            "tier": LicenseTier.PRO,
            "status": LicenseStatus.ACTIVE,
            "customer_id": customer.id,
            "max_devices": 3,
            "issued_at": utc_now(),
        }
        defaults.update(overrides)
        license_ = License(**defaults)
        db_session.add(license_)
        db_session.commit()
        db_session.refresh(license_)
        return license_

    return _make


@pytest.fixture()
def make_machine(db_session, make_license):
    """Directly inserts a `Machine` row (creating a license if none given)."""

    def _make(**overrides) -> Machine:
        license_ = overrides.pop("license", None) or make_license()
        defaults = {
            "license_id": license_.id,
            "machine_fingerprint": uuid4().hex,
            "computer_name": "TEST-PC",
            "app_version": "43.0.0",
            "active": True,
        }
        defaults.update(overrides)
        machine = Machine(**defaults)
        db_session.add(machine)
        db_session.commit()
        db_session.refresh(machine)
        return machine

    return _make


@pytest.fixture()
def make_app_version(db_session):
    """Directly inserts an `AppVersion` row."""

    def _make(**overrides) -> AppVersion:
        defaults = {"version": f"0.0.{uuid4().hex[:6]}", "is_latest": False}
        defaults.update(overrides)
        version_ = AppVersion(**defaults)
        db_session.add(version_)
        db_session.commit()
        db_session.refresh(version_)
        return version_

    return _make


@pytest.fixture()
def make_license_key(monkeypatch):
    """
    Generates a throwaway Ed25519 keypair for this test only and points
    `app.core.license_signature` at its public key, so keys built by the
    returned factory pass real signature verification. Restored
    automatically after the test by `monkeypatch`.
    """
    signing_key = nacl.signing.SigningKey.generate()
    public_b64 = base64.urlsafe_b64encode(bytes(signing_key.verify_key)).decode().rstrip("=")
    monkeypatch.setattr(sigmod, "_TRUSTED_PUBLIC_KEYS_B64", [public_b64])

    def _make(*, tier="PRO", customer="Test Customer", issued="2026-01-01", version=1) -> str:
        payload = {"tier": tier, "customer": customer, "issued": issued, "version": version}
        payload_bytes = json.dumps(payload).encode("utf-8")
        signature = signing_key.sign(payload_bytes).signature
        payload_b64 = base64.urlsafe_b64encode(payload_bytes).decode().rstrip("=")
        sig_b64 = base64.urlsafe_b64encode(signature).decode().rstrip("=")
        return f"TRACKIT-{payload_b64}.{sig_b64}"

    return _make


@pytest.fixture()
def make_blacklist_entry(db_session):
    """Directly inserts a `BlacklistedLicense` row."""

    def _make(**overrides) -> BlacklistedLicense:
        defaults = {"license_key": f"TRACKIT-{uuid4()}", "reason": "test reason"}
        defaults.update(overrides)
        entry = BlacklistedLicense(**defaults)
        db_session.add(entry)
        db_session.commit()
        db_session.refresh(entry)
        return entry

    return _make

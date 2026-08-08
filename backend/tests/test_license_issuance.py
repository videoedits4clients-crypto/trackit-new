"""
tests/test_license_issuance.py — tests for POST /api/v1/licenses/issue
(M9 Phase 4) and the underlying `LicenseService.issue()`.

Every signing key used here is a throwaway, per-test Ed25519 keypair,
monkeypatched into `LICENSE_SIGNING_PRIVATE_KEY_B64` -- never the real
production key.
"""
import base64
import json

import nacl.signing
import pytest

from app.core.config import get_settings
from app.core.exceptions import ConflictError
from app.core.license_signature import verify_license_key
from app.models.enums import LicenseEventType
from app.models.license import License
from app.models.license_event import LicenseEvent
from app.repositories.customer_repository import CustomerRepository
from app.repositories.license_event_repository import LicenseEventRepository
from app.repositories.license_repository import LicenseRepository
from app.schemas.license import LicenseIssueRequest
from app.services.license_service import LicenseService


def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


@pytest.fixture()
def signing_key_configured(monkeypatch):
    """Configures a throwaway signing key AND trusts its public half, so a
    key issued in a test both signs successfully and verifies successfully
    through the existing verifier -- proving real format compatibility."""
    sk = nacl.signing.SigningKey.generate()
    monkeypatch.setattr(get_settings(), "LICENSE_SIGNING_PRIVATE_KEY_B64", _b64e(bytes(sk)))
    import app.core.license_signature as sigmod
    monkeypatch.setattr(sigmod, "_TRUSTED_PUBLIC_KEYS_B64", [_b64e(bytes(sk.verify_key))])
    return sk


def _issue_payload(customer_id, **overrides):
    payload = {"tier": "PRO", "customer_id": str(customer_id), "max_devices": 3}
    payload.update(overrides)
    return payload


class TestIssueLicenseEndpoint:

    def test_valid_authorized_issuance_returns_201(self, client, make_customer, signing_key_configured):
        customer = make_customer(name="Issuance Test")
        response = client.post("/api/v1/licenses/issue", json=_issue_payload(customer.id))
        assert response.status_code == 201
        data = response.json()["data"]
        assert data["license_key"].startswith("TRACKIT-")
        assert data["tier"] == "PRO"
        assert data["status"] == "ACTIVE"
        assert "license_hash" not in data

    def test_unauthorized_issuance_fails(self, unauthenticated_client, make_customer, signing_key_configured):
        customer = make_customer(name="Unauth Test")
        response = unauthenticated_client.post("/api/v1/licenses/issue", json=_issue_payload(customer.id))
        assert response.status_code == 401

    def test_unknown_customer_returns_404(self, client, signing_key_configured):
        from uuid import uuid4
        response = client.post("/api/v1/licenses/issue", json=_issue_payload(uuid4()))
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "not_found"

    def test_invalid_tier_fails_safely(self, client, make_customer, signing_key_configured):
        customer = make_customer(name="Bad Tier")
        response = client.post(
            "/api/v1/licenses/issue", json=_issue_payload(customer.id, tier="ENTERPRISE")
        )
        assert response.status_code == 422

    def test_missing_max_devices_fails_safely(self, client, make_customer, signing_key_configured):
        customer = make_customer(name="Missing Field")
        payload = _issue_payload(customer.id)
        del payload["max_devices"]
        response = client.post("/api/v1/licenses/issue", json=payload)
        assert response.status_code == 422

    def test_signing_not_configured_returns_503(self, client, make_customer):
        """No `signing_key_configured` fixture here -- the default test
        state has no signing key set, exactly like a real unconfigured
        deployment (fails closed)."""
        customer = make_customer(name="No Key Configured")
        response = client.post("/api/v1/licenses/issue", json=_issue_payload(customer.id))
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "service_unavailable"

    def test_returned_key_has_exact_trackit_format(self, client, make_customer, signing_key_configured):
        customer = make_customer(name="Format Test")
        response = client.post("/api/v1/licenses/issue", json=_issue_payload(customer.id, tier="STUDIO"))
        key = response.json()["data"]["license_key"]

        assert key.startswith("TRACKIT-")
        body = key[len("TRACKIT-"):]
        assert body.count(".") == 1
        payload_b64, sig_b64 = body.rsplit(".", 1)

        def _b64d(s):
            s = s.replace("-", "+").replace("_", "/")
            pad = 4 - len(s) % 4
            if pad != 4:
                s += "=" * pad
            return base64.b64decode(s)

        payload = json.loads(_b64d(payload_b64).decode("utf-8"))
        assert payload == {
            "tier": "STUDIO",
            "customer": "Format Test",
            "issued": payload["issued"],  # date string, exact value asserted below
            "version": 1,
        }
        from datetime import date
        assert payload["issued"] == date.today().isoformat()

    def test_returned_key_verifies_with_existing_verifier(self, client, make_customer, signing_key_configured):
        customer = make_customer(name="Verify Test")
        response = client.post("/api/v1/licenses/issue", json=_issue_payload(customer.id, tier="PRO"))
        key = response.json()["data"]["license_key"]

        payload = verify_license_key(key)  # raises if invalid -- the actual production verifier
        assert payload["tier"] == "PRO"
        assert payload["customer"] == "Verify Test"

    def test_persisted_license_matches_issued_key_and_hash(self, client, make_customer, db_session, signing_key_configured):
        import hashlib
        from uuid import UUID
        customer = make_customer(name="Persist Test")
        response = client.post("/api/v1/licenses/issue", json=_issue_payload(customer.id))
        data = response.json()["data"]

        license_ = db_session.query(License).filter_by(id=UUID(data["id"])).one()
        assert license_.license_key == data["license_key"]
        assert license_.license_hash == hashlib.sha256(data["license_key"].encode("utf-8")).hexdigest()
        assert license_.customer_id == customer.id
        assert license_.max_devices == 3

    def test_issuance_creates_license_created_event(self, client, make_customer, db_session, signing_key_configured):
        customer = make_customer(name="Event Test")
        response = client.post("/api/v1/licenses/issue", json=_issue_payload(customer.id))
        license_id = response.json()["data"]["id"]

        from uuid import UUID
        events = db_session.query(LicenseEvent).filter_by(license_id=UUID(license_id)).all()
        assert len(events) == 1
        assert events[0].event_type == LicenseEventType.LICENSE_CREATED
        assert events[0].actor == "admin_api"

    def test_production_key_material_never_in_response_or_event(self, client, make_customer, db_session, signing_key_configured):
        sk = signing_key_configured
        seed_b64 = _b64e(bytes(sk))
        customer = make_customer(name="Secret Sweep")
        response = client.post("/api/v1/licenses/issue", json=_issue_payload(customer.id))

        assert seed_b64 not in response.text
        from uuid import UUID
        events = db_session.query(LicenseEvent).filter_by(license_id=UUID(response.json()["data"]["id"])).all()
        for event in events:
            assert seed_b64 not in (event.description or "")
            assert seed_b64 not in json.dumps(event.event_metadata or {})


class TestDuplicateIssuanceRollback:
    """M9 Phase 4 explicit requirement: a same-day duplicate issuance must
    roll the session back cleanly (not just return 409) -- exactly one
    License and one LicenseEvent must remain, no orphaned/partial records,
    and the session/app must stay usable afterward."""

    def test_duplicate_returns_409_with_no_orphans_and_app_stays_usable(
        self, client, make_customer, db_session, signing_key_configured
    ):
        customer = make_customer(name="Dup HTTP Test")
        payload = _issue_payload(customer.id, tier="PRO")

        first = client.post("/api/v1/licenses/issue", json=payload)
        assert first.status_code == 201

        second = client.post("/api/v1/licenses/issue", json=payload)
        assert second.status_code == 409
        assert second.json()["error"]["code"] == "duplicate_license_key"

        # Exactly one License, exactly one LicenseEvent -- the failed
        # second attempt left no partial/orphaned row of either kind.
        assert db_session.query(License).count() == 1
        assert db_session.query(LicenseEvent).filter_by(
            event_type=LicenseEventType.LICENSE_CREATED
        ).count() == 1

        # The app/DB layer isn't wedged by the failed request -- a
        # subsequent, unrelated issuance still succeeds normally.
        other_customer = make_customer(name="Different Customer")
        third = client.post(
            "/api/v1/licenses/issue",
            json=_issue_payload(other_customer.id, tier="STUDIO"),
        )
        assert third.status_code == 201
        assert db_session.query(License).count() == 2

    def test_duplicate_at_service_layer_leaves_session_usable(self, db_session, make_customer, signing_key_configured):
        """Direct, session-level proof (not just via HTTP): calling
        LicenseService.issue() twice with an identical payload raises
        ConflictError on the second call, and the SAME session object can
        still run queries immediately afterward -- proving the internal
        `self.licenses.session.rollback()` actually cleared the
        pending-rollback state rather than leaving it for someone else to
        discover the hard way."""
        service = LicenseService(
            licenses=LicenseRepository(db_session),
            events=LicenseEventRepository(db_session),
            customers=CustomerRepository(db_session),
        )
        customer = make_customer(name="Dup Service Test")
        data = LicenseIssueRequest(customer_id=customer.id, tier="PRO", max_devices=3)

        first = service.issue(data)
        db_session.commit()

        with pytest.raises(ConflictError):
            service.issue(data)

        # If the session were left in SQLAlchemy's pending-rollback state,
        # this query would raise (e.g. PendingRollbackError), not just
        # return a possibly-wrong count.
        assert db_session.query(License).count() == 1
        assert db_session.query(LicenseEvent).count() == 1
        assert db_session.query(License).one().id == first.id

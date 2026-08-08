"""
tests/test_licensing.py — Unit tests for TrackIt offline licensing.

Run:
    cd trackit_fixed
    pytest tests/test_licensing.py -v
"""
import base64
import json
import sys
import tempfile
from pathlib import Path

import pytest

# Add project root so imports resolve
sys.path.insert(0, str(Path(__file__).parent.parent))


# ── Helpers ──────────────────────────────────────────────────────────────────

def _b64e(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def _b64d(s: str) -> bytes:
    s = s.replace("-", "+").replace("_", "/")
    pad = 4 - len(s) % 4
    if pad != 4:
        s += "=" * pad
    return base64.b64decode(s)


def _make_key(sk, tier="PRO", customer="Test User",
              version=1, issued="2026-06-22") -> str:
    payload = json.dumps(
        {"tier": tier, "customer": customer,
         "issued": issued, "version": version},
        separators=(",", ":"),
    ).encode("utf-8")
    signed = sk.sign(payload)
    return f"TRACKIT-{_b64e(payload)}.{_b64e(signed.signature)}"


# ── Fixtures ─────────────────────────────────────────────────────────────────

@pytest.fixture
def sk():
    from nacl.signing import SigningKey
    return SigningKey.generate()


@pytest.fixture
def patched(sk, monkeypatch):
    """Patch the trusted-keys list so the test signing key verifies."""
    monkeypatch.setattr(
        "core.licensing._TRUSTED_PUBLIC_KEYS_B64",
        [_b64e(bytes(sk.verify_key))])
    return sk


# ── Tests ─────────────────────────────────────────────────────────────────────

class TestValidLicenses:

    def test_valid_pro_license(self, patched):
        from core.licensing import License
        key = _make_key(patched, "PRO", "Akshay Jain")
        lic = License()
        lic._apply_key(key)
        assert lic.is_valid
        assert lic.tier == "pro"
        assert lic.customer == "Akshay Jain"
        assert lic.has("invoices")
        assert lic.has("reports")
        assert lic.has("exports")
        assert lic.has("tracker")
        assert lic.has("history")
        assert lic.has("settings")

    def test_valid_studio_license(self, patched):
        from core.licensing import License
        key = _make_key(patched, "STUDIO", "Studio User")
        lic = License()
        lic._apply_key(key)
        assert lic.is_valid
        assert lic.tier == "studio"
        assert lic.has("reports")
        assert not lic.has("invoices")
        assert not lic.has("exports")

    def test_valid_free_license(self, patched):
        from core.licensing import License
        key = _make_key(patched, "FREE", "Free User")
        lic = License()
        lic._apply_key(key)
        assert lic.tier == "free"
        assert not lic.has("reports")
        assert not lic.has("invoices")


class TestInvalidLicenses:

    def test_invalid_signature(self, patched):
        from core.licensing import License
        key = _make_key(patched, "PRO", "Test")
        payload_b64 = key.split("-", 1)[1].rsplit(".", 1)[0]
        tampered = (
            f"TRACKIT-{payload_b64}"
            ".AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
        )
        lic = License()
        lic._apply_key(tampered)
        assert not lic.is_valid
        assert lic.tier == "free"

    def test_tier_tampering(self, patched):
        """Sign a FREE payload, replace it with PRO payload, keep original sig → must fail."""
        from core.licensing import License
        # Get a valid signature for FREE
        free_payload = json.dumps(
            {"tier": "FREE", "customer": "Hacker",
             "issued": "2026-06-22", "version": 1},
            separators=(",", ":"),
        ).encode()
        signed = patched.sign(free_payload)

        # Swap payload to PRO but keep FREE's signature
        pro_payload = json.dumps(
            {"tier": "PRO", "customer": "Hacker",
             "issued": "2026-06-22", "version": 1},
            separators=(",", ":"),
        ).encode()
        tampered = f"TRACKIT-{_b64e(pro_payload)}.{_b64e(signed.signature)}"

        lic = License()
        lic._apply_key(tampered)
        assert not lic.is_valid
        assert lic.tier == "free"

    def test_wrong_prefix(self, patched):
        from core.licensing import License
        key = _make_key(patched, "PRO")
        lic = License()
        lic._apply_key(key.replace("TRACKIT-", "INVALID-"))
        assert not lic.is_valid

    def test_malformed_no_separator(self, patched):
        from core.licensing import License
        lic = License()
        lic._apply_key("TRACKIT-nodothere")
        assert not lic.is_valid

    def test_garbage_key(self, patched):
        from core.licensing import License
        lic = License()
        lic._apply_key("TRACKIT-!!!garbage!!!")
        assert not lic.is_valid


class TestFileOperations:

    def test_missing_file(self):
        from core.licensing import License
        with tempfile.TemporaryDirectory() as tmp:
            lic = License()
            lic.load(Path(tmp))
            assert not lic.is_valid
            assert lic.tier == "free"

    def test_corrupt_file(self):
        from core.licensing import License
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "license.dat").write_text("this-is-not-a-license", encoding="utf-8")
            lic = License()
            lic.load(Path(tmp))
            assert not lic.is_valid
            assert lic.tier == "free"

    def test_activate_saves_and_loads(self, patched):
        from core.licensing import License
        key = _make_key(patched, "PRO", "Save Test")
        with tempfile.TemporaryDirectory() as tmp:
            lic = License()
            ok, msg = lic.activate(key, Path(tmp))
            assert ok
            assert "PRO" in msg
            assert Path(tmp, "license.dat").exists()
            # Load fresh instance from same dir
            lic2 = License()
            lic2.load(Path(tmp))
            assert lic2.is_valid
            assert lic2.tier == "pro"
            assert lic2.customer == "Save Test"

    def test_deactivate_removes_file(self, patched):
        from core.licensing import License
        key = _make_key(patched, "STUDIO", "Deact Test")
        with tempfile.TemporaryDirectory() as tmp:
            lic = License()
            lic.activate(key, Path(tmp))
            assert lic.is_valid
            lic.deactivate(Path(tmp))
            assert not lic.is_valid
            assert lic.tier == "free"
            assert not Path(tmp, "license.dat").exists()


class TestFilterModules:

    def test_pro_filter(self, patched):
        from core.licensing import License
        lic = License()
        lic._apply_key(_make_key(patched, "PRO"))
        build_modules = ["tracker", "history", "reports", "exports", "invoices", "settings"]
        assert lic.filter_modules(build_modules) == build_modules

    def test_studio_filter_on_pro_build(self, patched):
        from core.licensing import License
        lic = License()
        lic._apply_key(_make_key(patched, "STUDIO"))
        build_modules = ["tracker", "history", "reports", "exports", "invoices", "settings"]
        result = lic.filter_modules(build_modules)
        assert "reports" in result
        assert "exports" not in result
        assert "invoices" not in result

    def test_free_filter_on_pro_build(self, patched):
        from core.licensing import License
        lic = License()
        lic._apply_key(_make_key(patched, "FREE"))
        build_modules = ["tracker", "history", "reports", "exports", "invoices", "settings"]
        result = lic.filter_modules(build_modules)
        assert result == ["tracker", "history", "settings"]


class TestDualKeyVerification:
    """M9: two throwaway test keypairs standing in for the real new/old
    signing keys -- never the production key, matching this project's
    established manual-verification rule for anything licensing-related."""

    @pytest.fixture
    def two_keys(self, monkeypatch):
        from nacl.signing import SigningKey
        sk_new = SigningKey.generate()
        sk_old = SigningKey.generate()
        monkeypatch.setattr(
            "core.licensing._TRUSTED_PUBLIC_KEYS_B64",
            [_b64e(bytes(sk_new.verify_key)), _b64e(bytes(sk_old.verify_key))])
        return sk_new, sk_old

    def test_new_key_verifies_when_listed_first(self, two_keys):
        from core.licensing import License
        sk_new, _sk_old = two_keys
        key = _make_key(sk_new, "PRO", "New Key User")
        lic = License()
        lic._apply_key(key)
        assert lic.is_valid
        assert lic.tier == "pro"

    def test_old_key_still_verifies_when_new_key_added(self, two_keys):
        from core.licensing import License
        _sk_new, sk_old = two_keys
        key = _make_key(sk_old, "STUDIO", "Old Key User")
        lic = License()
        lic._apply_key(key)
        assert lic.is_valid
        assert lic.tier == "studio"

    def test_key_not_in_trusted_list_is_rejected(self, two_keys):
        from core.licensing import License
        from nacl.signing import SigningKey
        untrusted = SigningKey.generate()
        key = _make_key(untrusted, "PRO", "Forger")
        lic = License()
        lic._apply_key(key)
        assert not lic.is_valid
        assert lic.tier == "free"

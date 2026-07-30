"""
tools/generate_license.py — TrackIt license key generator.

⚠️  KEEP THIS FILE PRIVATE.  It contains the private signing key.
    Never ship it inside TrackIt or commit it to a public repo.
    Add tools/keys/ to .gitignore.

Usage:
    python tools/generate_license.py

Requirements:
    pip install PyNaCl

First run — generates tools/keys/private_key.b64 and tools/keys/public_key.b64.
Subsequent runs — loads the existing private key from tools/keys/private_key.b64.

The public key must match _PUBLIC_KEY_B64 in core/licensing.py.
If you regenerate keys you must redeploy TrackIt with the new public key.
"""
import base64
import json
import sys
from datetime import date
from pathlib import Path

try:
    from nacl.signing import SigningKey
except ImportError:
    print("ERROR: PyNaCl not installed.")
    print("Run:   pip install PyNaCl")
    sys.exit(1)

# ── Paths ────────────────────────────────────────────────────────────────────
_HERE          = Path(__file__).parent
KEYS_DIR       = _HERE / "keys"
PRIVATE_KEY_FILE = KEYS_DIR / "private_key.b64"
PUBLIC_KEY_FILE  = KEYS_DIR / "public_key.b64"

KEY_PREFIX  = "TRACKIT-"
VALID_TIERS = ["FREE", "STUDIO", "PRO"]

TIER_MODULES = {
    "FREE":   ["tracker", "history", "settings"],
    "STUDIO": ["tracker", "history", "reports", "settings"],
    "PRO":    ["tracker", "history", "reports", "exports", "invoices", "settings"],
}


# ── Helpers ──────────────────────────────────────────────────────────────────

def _b64e(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode("ascii")


def _b64d(s: str) -> bytes:
    s = s.replace("-", "+").replace("_", "/")
    pad = 4 - len(s) % 4
    if pad != 4:
        s += "=" * pad
    return base64.b64decode(s)


# ── Key management ───────────────────────────────────────────────────────────

def load_or_create_signing_key() -> SigningKey:
    """Load existing private key or generate + save a new keypair."""
    KEYS_DIR.mkdir(parents=True, exist_ok=True)

    if PRIVATE_KEY_FILE.exists():
        raw = _b64d(PRIVATE_KEY_FILE.read_text("utf-8").strip())
        sk  = SigningKey(raw)
        print(f"Loaded private key from: {PRIVATE_KEY_FILE}")
        return sk

    print("Generating new Ed25519 keypair...")
    sk = SigningKey.generate()
    PRIVATE_KEY_FILE.write_text(_b64e(bytes(sk)),  encoding="utf-8")
    PUBLIC_KEY_FILE.write_text( _b64e(bytes(sk.verify_key)), encoding="utf-8")
    pub = _b64e(bytes(sk.verify_key))

    print()
    print("=" * 64)
    print(f"Private key saved:  {PRIVATE_KEY_FILE}")
    print(f"Public key saved:   {PUBLIC_KEY_FILE}")
    print()
    print("ACTION REQUIRED — paste this into core/licensing.py:")
    print()
    print(f'_PUBLIC_KEY_B64 = "{pub}"')
    print("=" * 64)
    print()
    return sk


# ── License generation ───────────────────────────────────────────────────────

def generate_key(sk: SigningKey, tier: str, customer: str) -> str:
    """Sign a license payload and return the TRACKIT-... key string."""
    tier = tier.upper()
    if tier not in VALID_TIERS:
        raise ValueError(f"Invalid tier {tier!r}. Choose: {VALID_TIERS}")
    if not customer.strip():
        raise ValueError("Customer name cannot be empty")

    payload = json.dumps(
        {
            "tier":     tier,
            "customer": customer.strip(),
            "issued":   date.today().isoformat(),
            "version":  1,
        },
        separators=(",", ":"),
    ).encode("utf-8")

    signed    = sk.sign(payload)
    sig_bytes = signed.signature          # first 64 bytes of signed output
    return f"{KEY_PREFIX}{_b64e(payload)}.{_b64e(sig_bytes)}"


# ── CLI ──────────────────────────────────────────────────────────────────────

def main() -> None:
    print()
    print("TrackIt License Generator")
    print("=" * 40)
    print()

    sk = load_or_create_signing_key()

    print()
    customer = input("Customer name : ").strip()
    if not customer:
        print("ERROR: Customer name cannot be empty.")
        sys.exit(1)

    print(f"Tier options  : {', '.join(VALID_TIERS)}")
    tier = input("Tier          : ").strip().upper()
    if tier not in VALID_TIERS:
        print(f"ERROR: Invalid tier. Choose from {VALID_TIERS}")
        sys.exit(1)

    key = generate_key(sk, tier, customer)

    print()
    print("=" * 64)
    print("LICENSE KEY  (send this to the customer):")
    print()
    print(key)
    print()
    print(f"  Tier     : {tier}")
    print(f"  Customer : {customer}")
    print(f"  Issued   : {date.today().isoformat()}")
    print(f"  Modules  : {', '.join(TIER_MODULES[tier])}")
    print("=" * 64)
    print()


if __name__ == "__main__":
    main()

"""
Shared enumerations for the licensing schema.

Defined once here (rather than inline per model) so `app.schemas` imports
the exact same enum the ORM models use — API-layer validation and the
database's CHECK constraints always agree on one vocabulary, with nothing to
keep in sync by hand.

`LicenseTier` mirrors the tiers already defined in the desktop app's
existing Ed25519 licensing payload (`core/licensing.py`, payload shape
`{"tier": "PRO", ...}`, tiers free/studio/pro per the project's licensing
model). This backend does not invent a new tier vocabulary — it records the
same one the desktop app already verifies offline.
"""
import enum


class LicenseTier(str, enum.Enum):
    FREE = "FREE"
    STUDIO = "STUDIO"
    PRO = "PRO"


class LicenseStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    DISABLED = "DISABLED"
    EXPIRED = "EXPIRED"
    REFUNDED = "REFUNDED"
    BLACKLISTED = "BLACKLISTED"


class LicenseEventType(str, enum.Enum):
    LICENSE_CREATED = "LICENSE_CREATED"
    ACTIVATED = "ACTIVATED"
    DEACTIVATED = "DEACTIVATED"
    DEVICE_RESET = "DEVICE_RESET"
    LICENSE_UPGRADED = "LICENSE_UPGRADED"
    LICENSE_DOWNGRADED = "LICENSE_DOWNGRADED"
    LICENSE_BLACKLISTED = "LICENSE_BLACKLISTED"
    LICENSE_REACTIVATED = "LICENSE_REACTIVATED"
    REFUND = "REFUND"
    ADMIN_NOTE = "ADMIN_NOTE"

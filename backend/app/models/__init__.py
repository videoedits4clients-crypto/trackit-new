"""
ORM model package.

Every model module is imported here so:
(1) `alembic/env.py`'s `import app.models` registers every table on
    `Base.metadata` before autogenerate runs, and
(2) cross-module `relationship()` string references (e.g. `License`
    referencing `"Machine"` without importing the `machine` module directly)
    resolve correctly once SQLAlchemy configures its mappers -- this is what
    lets `customer.py`, `license.py`, `machine.py`, etc. each stay ignorant
    of one another's modules and avoid circular imports.
"""
from app.models.activation import Activation
from app.models.app_version import AppVersion
from app.models.blacklisted_license import BlacklistedLicense
from app.models.customer import Customer
from app.models.license import License
from app.models.license_event import LicenseEvent
from app.models.machine import Machine

__all__ = [
    "Activation",
    "AppVersion",
    "BlacklistedLicense",
    "Customer",
    "License",
    "LicenseEvent",
    "Machine",
]

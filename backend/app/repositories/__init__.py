"""
Repository layer: pure data-access classes over the ORM models.

Each repository takes a `Session` (as yielded by `app.database.session.get_db`
/ `app.api.deps.get_db`) and exposes read/write methods scoped to one model.
Repositories must never contain business decisions -- only queries and
persistence (see `base.py`'s docstring). A future service layer composes
these to implement actual licensing behavior.

This is a new top-level package, sitting alongside `api/`, `core/`,
`database/`, `models/`, `schemas/`, `services/`, `utils/` from the original
backend foundation -- not nested under `database/`, so that `services/`
(when it starts being used) depends on a clearly-named layer rather than
reaching into `database.repositories`.
"""
from app.repositories.activation_repository import ActivationRepository
from app.repositories.app_version_repository import AppVersionRepository
from app.repositories.blacklist_repository import BlacklistRepository
from app.repositories.customer_repository import CustomerRepository
from app.repositories.license_event_repository import LicenseEventRepository
from app.repositories.license_repository import LicenseRepository
from app.repositories.machine_repository import MachineRepository

__all__ = [
    "ActivationRepository",
    "AppVersionRepository",
    "BlacklistRepository",
    "CustomerRepository",
    "LicenseEventRepository",
    "LicenseRepository",
    "MachineRepository",
]

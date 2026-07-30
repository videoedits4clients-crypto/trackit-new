"""
Shared FastAPI dependencies for the API layer.

Re-exports lower-level dependencies (currently just `get_db`) under
`app.api.deps` so endpoint modules import from one stable path instead of
reaching into `app.database.session` directly. If the underlying
session/engine implementation ever changes shape, only this file needs
updating — endpoint modules don't.

Phase 3 addendum: adds `PaginationParams`/`get_pagination` (shared by every
list endpoint) and one thin `get_x_repository` provider per repository used
so far, plus `get_license_service` for the one resource with a service
layer. Each provider is a one-line `Depends(get_db)` wrapper — endpoints
depend on `CustomerRepository`/`LicenseService`/etc. directly rather than
constructing them inline, which is what makes those constructions mockable
in tests via `app.dependency_overrides` if ever needed.
"""
from dataclasses import dataclass

from fastapi import Depends, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.repositories.activation_repository import ActivationRepository
from app.repositories.app_version_repository import AppVersionRepository
from app.repositories.blacklist_repository import BlacklistRepository
from app.repositories.customer_repository import CustomerRepository
from app.repositories.license_event_repository import LicenseEventRepository
from app.repositories.license_repository import LicenseRepository
from app.repositories.machine_repository import MachineRepository
from app.services.activation_service import ActivationService
from app.services.app_version_service import AppVersionService
from app.services.license_service import LicenseService
from app.services.stats_service import StatsService

__all__ = [
    "get_db",
    "PaginationParams",
    "get_pagination",
    "get_customer_repository",
    "get_license_repository",
    "get_license_event_repository",
    "get_license_service",
    "get_machine_repository",
    "get_app_version_repository",
    "get_app_version_service",
    "get_blacklist_repository",
    "get_stats_service",
    "get_activation_repository",
    "get_activation_service",
]


@dataclass
class PaginationParams:
    """Validated `?page=&page_size=` pair, exposing the `limit`/`offset` repositories expect."""

    page: int
    page_size: int

    @property
    def limit(self) -> int:
        return self.page_size

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


def get_pagination(
    page: int = Query(1, ge=1, description="1-indexed page number."),
    page_size: int = Query(25, ge=1, le=100, description="Items per page, capped at 100."),
) -> PaginationParams:
    return PaginationParams(page=page, page_size=page_size)


def get_customer_repository(db: Session = Depends(get_db)) -> CustomerRepository:
    return CustomerRepository(db)


def get_license_repository(db: Session = Depends(get_db)) -> LicenseRepository:
    return LicenseRepository(db)


def get_license_event_repository(db: Session = Depends(get_db)) -> LicenseEventRepository:
    return LicenseEventRepository(db)


def get_machine_repository(db: Session = Depends(get_db)) -> MachineRepository:
    return MachineRepository(db)


def get_license_service(
    licenses: LicenseRepository = Depends(get_license_repository),
    events: LicenseEventRepository = Depends(get_license_event_repository),
    customers: CustomerRepository = Depends(get_customer_repository),
) -> LicenseService:
    return LicenseService(licenses=licenses, events=events, customers=customers)


def get_app_version_repository(db: Session = Depends(get_db)) -> AppVersionRepository:
    return AppVersionRepository(db)


def get_app_version_service(
    versions: AppVersionRepository = Depends(get_app_version_repository),
) -> AppVersionService:
    return AppVersionService(versions)


def get_blacklist_repository(db: Session = Depends(get_db)) -> BlacklistRepository:
    return BlacklistRepository(db)


def get_stats_service(
    customers: CustomerRepository = Depends(get_customer_repository),
    licenses: LicenseRepository = Depends(get_license_repository),
    machines: MachineRepository = Depends(get_machine_repository),
    app_versions: AppVersionRepository = Depends(get_app_version_repository),
) -> StatsService:
    return StatsService(
        customers=customers, licenses=licenses, machines=machines, app_versions=app_versions
    )


def get_activation_repository(db: Session = Depends(get_db)) -> ActivationRepository:
    return ActivationRepository(db)


def get_activation_service(
    licenses: LicenseRepository = Depends(get_license_repository),
    machines: MachineRepository = Depends(get_machine_repository),
    activations: ActivationRepository = Depends(get_activation_repository),
    events: LicenseEventRepository = Depends(get_license_event_repository),
    blacklist: BlacklistRepository = Depends(get_blacklist_repository),
) -> ActivationService:
    return ActivationService(
        licenses=licenses, machines=machines, activations=activations, events=events, blacklist=blacklist
    )

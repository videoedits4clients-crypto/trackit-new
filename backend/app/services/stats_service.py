"""
Stats service.

Aggregates counts across Customers, Licenses, Machines, and the current
latest AppVersion into one summary -- the one thing this endpoint needs
that no single repository can answer alone. Placed last in Phase 3,
deliberately: written once against a settled set of repositories instead
of being extended at every intermediate milestone.

Read-only, no business decisions -- a thin orchestrator over four
repositories' own count/read methods. Kept as a service (not a bare
endpoint calling four repositories directly) so a future addition to this
summary has one place to change, and so it's consistent with the
established rule: a service exists wherever real orchestration is needed,
which cross-repository aggregation is.
"""
from app.models.enums import LicenseStatus
from app.repositories.app_version_repository import AppVersionRepository
from app.repositories.customer_repository import CustomerRepository
from app.repositories.license_repository import LicenseRepository
from app.repositories.machine_repository import MachineRepository


class StatsService:
    """Orchestrates read-only counts across four repositories for the dashboard summary."""

    def __init__(
        self,
        customers: CustomerRepository,
        licenses: LicenseRepository,
        machines: MachineRepository,
        app_versions: AppVersionRepository,
    ) -> None:
        self.customers = customers
        self.licenses = licenses
        self.machines = machines
        self.app_versions = app_versions

    def get_stats(self) -> dict:
        latest = self.app_versions.get_latest()
        return {
            "customers": self.customers.count_filtered(),
            "licenses": self.licenses.count_filtered(),
            "active_licenses": self.licenses.count_filtered(status=LicenseStatus.ACTIVE),
            "machines": self.machines.count_filtered(),
            "latest_version": latest.version if latest is not None else None,
        }

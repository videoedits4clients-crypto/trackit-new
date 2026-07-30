"""
AppVersion service.

Owns the one business rule App Versions need beyond plain persistence: at
most one row may have `is_latest=True` at a time. `AppVersionRepository`
deliberately doesn't enforce this itself (see its `get_latest()` docstring
from Phase 2) -- this service is where that invariant actually lives.

Also enforces `version` uniqueness with a clean 409 (`ConflictError`)
instead of letting the DB's unique constraint surface as a raw
`IntegrityError` / 500 -- the same pattern `LicenseService` uses for the
customer-existence check, reusing Phase 1's `AppError` hierarchy rather
than inventing new error-handling.

`DELETE` has no business rule (removing a row doesn't need to touch any
other row) and is not exposed here -- the endpoint calls
`AppVersionRepository.delete()` directly. Deleting the current latest
version is allowed and simply leaves no row flagged latest until a new one
is explicitly published; this service doesn't reassign it automatically,
since guessing a replacement would be inventing a rule nobody asked for.
"""
from app.core.exceptions import ConflictError
from app.models.app_version import AppVersion
from app.repositories.app_version_repository import AppVersionRepository
from app.schemas.app_version import AppVersionCreate, AppVersionUpdate


class AppVersionService:
    """Orchestrates `AppVersionRepository` writes, enforcing the single-latest invariant."""

    def __init__(self, versions: AppVersionRepository) -> None:
        self.versions = versions

    def create(self, data: AppVersionCreate) -> AppVersion:
        if self.versions.get_by_version(data.version) is not None:
            raise ConflictError(f"Version '{data.version}' already exists.")

        if data.is_latest:
            self._unset_current_latest()

        return self.versions.create(
            AppVersion(
                version=data.version,
                minimum_supported=data.minimum_supported,
                download_url=data.download_url,
                release_notes=data.release_notes,
                is_latest=data.is_latest,
            )
        )

    def update(self, version_: AppVersion, data: AppVersionUpdate) -> AppVersion:
        fields = data.model_dump(exclude_unset=True)

        new_version_string = fields.get("version")
        if new_version_string is not None and new_version_string != version_.version:
            existing = self.versions.get_by_version(new_version_string)
            if existing is not None and existing.id != version_.id:
                raise ConflictError(f"Version '{new_version_string}' already exists.")

        if fields.get("is_latest") is True:
            self._unset_current_latest(exclude_id=version_.id)

        return self.versions.update(version_, **fields)

    def _unset_current_latest(self, *, exclude_id=None) -> None:
        current = self.versions.get_latest()
        if current is not None and current.id != exclude_id:
            self.versions.update(current, is_latest=False)

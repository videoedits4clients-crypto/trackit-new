"""
Repository-level test for the append-only invariant on `LicenseEventRepository`.

No endpoint exposes update/delete for license events (there's no
`LicenseEventUpdate` schema and no DELETE route), so this is tested directly
against the repository rather than through the API.
"""
import pytest

from app.models.enums import LicenseEventType
from app.models.license_event import LicenseEvent
from app.repositories.license_event_repository import LicenseEventRepository


def test_update_raises_not_implemented(db_session, make_license):
    license_ = make_license()
    repo = LicenseEventRepository(db_session)
    event = repo.create(
        LicenseEvent(license_id=license_.id, event_type=LicenseEventType.LICENSE_CREATED)
    )

    with pytest.raises(NotImplementedError, match="append-only"):
        repo.update(event, description="edited after the fact")


def test_delete_raises_not_implemented(db_session, make_license):
    license_ = make_license()
    repo = LicenseEventRepository(db_session)
    event = repo.create(
        LicenseEvent(license_id=license_.id, event_type=LicenseEventType.LICENSE_CREATED)
    )

    with pytest.raises(NotImplementedError, match="append-only"):
        repo.delete(event)

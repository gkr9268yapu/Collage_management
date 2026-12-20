"""Standalone mode: the admin enters everything through the app, so there is nothing to sync."""
from app.integrations.base import CollegeDataProvider, SyncReport


class LocalProvider(CollegeDataProvider):
    name = "local"

    def sync_programs_and_subjects(self) -> SyncReport:
        return SyncReport()

    def sync_people(self) -> SyncReport:
        return SyncReport()

    def sync_enrollments(self) -> SyncReport:
        return SyncReport()


def get_provider() -> CollegeDataProvider:
    """Later: choose the provider from settings (e.g. MIT_DATA_PROVIDER=moodle)."""
    return LocalProvider()

"""The slot where a college portal (e.g. Moodle) plugs in later (Stage 9).

The app never talks to a portal directly. A provider's job is to bring the college's
people and classes INTO our database (matching rows by `source` + `external_id`),
so every screen and permission rule keeps working the same way.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class SyncReport:
    created: int = 0
    updated: int = 0
    skipped: int = 0


class CollegeDataProvider(ABC):
    """One implementation per data source."""

    name: str

    @abstractmethod
    def sync_programs_and_subjects(self) -> SyncReport: ...

    @abstractmethod
    def sync_people(self) -> SyncReport: ...

    @abstractmethod
    def sync_enrollments(self) -> SyncReport: ...

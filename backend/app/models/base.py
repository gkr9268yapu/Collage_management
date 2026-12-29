"""Base class for all table classes.

The tables themselves are created from docs/schema.sql (via the Alembic migration),
so these classes only describe what already exists. `FetchedValue()` means
"the database fills this in" (defaults like created_at or is_active).
"""
from datetime import datetime

from sqlalchemy import FetchedValue, String, TypeDecorator
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


NO_ID = "No ID yet"


class StudentNumber(TypeDecorator):
    """A login ID or student ID. A new student has none until Enrollment makes it (Stage 14): the database keeps
    NULL, and every page, file and message reads "No ID yet". Nobody can choose this text as an ID, it has spaces."""

    impl = String
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return None if value == NO_ID else value

    def process_result_value(self, value, dialect):
        return NO_ID if value is None else value


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())
    updated_at: Mapped[datetime] = mapped_column(
        server_default=FetchedValue(), server_onupdate=FetchedValue()
    )

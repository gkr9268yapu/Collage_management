"""Base class for all table classes.

The tables themselves are created from docs/schema.sql (via the Alembic migration),
so these classes only describe what already exists. `FetchedValue()` means
"the database fills this in" (defaults like created_at or is_active).
"""
from datetime import datetime

from sqlalchemy import FetchedValue
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())
    updated_at: Mapped[datetime] = mapped_column(
        server_default=FetchedValue(), server_onupdate=FetchedValue()
    )

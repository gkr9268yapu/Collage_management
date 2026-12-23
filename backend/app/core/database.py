"""Database connection. Every request gets its own session via `get_db`."""
from collections.abc import Iterator
from datetime import UTC, date, datetime

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

# Strict mode makes MySQL reject bad data instead of silently changing it.
# time_zone +00:00 makes CURRENT_TIMESTAMP store UTC.
_INIT_COMMAND = (
    "SET SESSION sql_mode='STRICT_TRANS_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,"
    "ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION', time_zone='+00:00'"
)


def make_engine(database: str | None = None) -> Engine:
    return create_engine(
        get_settings().db_url(database),
        pool_pre_ping=True,
        connect_args={"init_command": _INIT_COMMAND},
    )


engine = make_engine()
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session


def local_day(utc: datetime) -> date:
    """The college's date of a stored UTC time (just after midnight here it is still yesterday in UTC)."""
    return utc.replace(tzinfo=UTC).astimezone().date()


def utcnow() -> datetime:
    """Current UTC time without timezone info (MySQL DATETIME has none), to the whole
    second, because MySQL would otherwise round the fraction up or down when saving."""
    return datetime.now(UTC).replace(tzinfo=None, microsecond=0)

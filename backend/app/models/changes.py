"""The change history (Stage 11b). Written by app/services/change_log.py, never by hand."""
from datetime import datetime

from sqlalchemy import JSON, BigInteger, FetchedValue, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ChangeLog(Base):
    """One action of one person: everything that one save changed."""

    __tablename__ = "change_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    made_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())
    actor_id: Mapped[int] = mapped_column(BigInteger)
    actor_name: Mapped[str] = mapped_column(String(150))  # the name at that time
    level: Mapped[str] = mapped_column(String(20))  # as what the person did it: founder, admin, ...
    kind: Mapped[str] = mapped_column(String(20))
    class_offering_id: Mapped[int | None] = mapped_column(BigInteger)  # the work of this class; None = the office
    title: Mapped[str] = mapped_column(String(255))
    reason: Mapped[str | None] = mapped_column(String(500))
    revertable: Mapped[bool] = mapped_column(server_default=FetchedValue())
    reverts_id: Mapped[int | None] = mapped_column(ForeignKey("change_log.id"))


class ChangeRow(Base):
    """One row of the database: old_values empty = added, new_values empty = deleted, both = only what changed."""

    __tablename__ = "change_rows"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    change_id: Mapped[int] = mapped_column(ForeignKey("change_log.id"))
    table_name: Mapped[str] = mapped_column(String(40))
    row_key: Mapped[str] = mapped_column(String(80))
    label: Mapped[str] = mapped_column(String(255))
    old_values: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    new_values: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))

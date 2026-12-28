"""What Reception wrote after calling a student who was absent (Stage 12b). The rules are in app/services/absent.py."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import BigInteger, Date, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class AbsenceCall(TimestampMixin, Base):
    """One line for a student and a day (9.9), also when all classes were missed."""

    __tablename__ = "absence_calls"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    absent_on: Mapped[date] = mapped_column(Date)
    result: Mapped[str | None] = mapped_column(String(9))  # reason / no_answer; None = it was written by mistake and taken away
    reason: Mapped[str | None] = mapped_column(String(500))  # only with the result "reason"
    called_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    called_at: Mapped[datetime]

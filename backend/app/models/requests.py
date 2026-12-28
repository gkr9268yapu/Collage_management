"""What students ask the college for (Stage 12b). The rules are in app/services/requests.py."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import BigInteger, Column, Date, FetchedValue, ForeignKey, String, Table
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.academics import ClassOffering
from app.models.assignments import StoredFile
from app.models.base import Base, TimestampMixin
from app.models.users import User

request_classes = Table(
    "request_classes",
    Base.metadata,
    Column("request_id", ForeignKey("student_requests.id"), primary_key=True),
    Column("class_offering_id", ForeignKey("class_offerings.id"), primary_key=True),
)


class StudentRequest(TimestampMixin, Base):
    __tablename__ = "student_requests"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(14))  # leave (section_change and study_break: part 2)
    status: Mapped[str] = mapped_column(String(11), server_default=FetchedValue())  # waiting / approved / refused / taken_back
    reason: Mapped[str] = mapped_column(String(1000))
    first_day: Mapped[date] = mapped_column(Date)
    last_day: Mapped[date] = mapped_column(Date)
    whole_days: Mapped[bool] = mapped_column(server_default=FetchedValue())  # False: only `classes`, on one day
    sent_late: Mapped[bool] = mapped_column(server_default=FetchedValue())
    file_id: Mapped[int | None] = mapped_column(ForeignKey("files.id"))
    answer: Mapped[str | None] = mapped_column(String(500))
    answered_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    answered_at: Mapped[datetime | None]

    student: Mapped[User] = relationship(lazy="joined", foreign_keys=[student_id])
    file: Mapped[StoredFile | None] = relationship(lazy="joined")
    classes: Mapped[list[ClassOffering]] = relationship(secondary=request_classes, lazy="selectin")

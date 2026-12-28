"""What students ask the college for (Stage 12b). The rules are in app/services/requests.py."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import BigInteger, Column, Date, FetchedValue, ForeignKey, String, Table
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.academics import ClassOffering, Section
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
    kind: Mapped[str] = mapped_column(String(14))  # leave / section_change / study_break / come_back
    # waiting (for the admin) / with_office (for the founder or management) / approved / refused / taken_back
    status: Mapped[str] = mapped_column(String(11), server_default=FetchedValue())
    reason: Mapped[str] = mapped_column(String(1000))
    # leave: the days. study_break: the first day, and the day the student wants to come back. come_back: that day.
    # section_change: the day it was asked, twice
    first_day: Mapped[date] = mapped_column(Date)
    last_day: Mapped[date] = mapped_column(Date)
    whole_days: Mapped[bool] = mapped_column(server_default=FetchedValue())  # False: only `classes`, on one day
    sent_late: Mapped[bool] = mapped_column(server_default=FetchedValue())
    from_section_id: Mapped[int | None] = mapped_column(ForeignKey("sections.id"))
    to_section_id: Mapped[int | None] = mapped_column(ForeignKey("sections.id"))  # what the student wishes, then what the admin chose
    takes_effect: Mapped[str | None] = mapped_column(String(12))  # next_session / now
    marks_rule: Mapped[str | None] = mapped_column(String(15))  # only with "now": by_week / attendance_only
    last_session_id: Mapped[int | None] = mapped_column(ForeignKey("academic_sessions.id"))  # still in the old section there
    file_id: Mapped[int | None] = mapped_column(ForeignKey("files.id"))
    asked_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))  # the admin, when not the student asked
    advice: Mapped[str | None] = mapped_column(String(500))  # what the admin wrote to the student when sending it on
    checked_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    checked_at: Mapped[datetime | None]
    answer: Mapped[str | None] = mapped_column(String(500))
    answered_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    answered_at: Mapped[datetime | None]
    done_at: Mapped[datetime | None]  # when the section was changed, or the study break began

    student: Mapped[User] = relationship(lazy="joined", foreign_keys=[student_id])
    from_section: Mapped[Section | None] = relationship(lazy="joined", foreign_keys=[from_section_id])
    to_section: Mapped[Section | None] = relationship(lazy="joined", foreign_keys=[to_section_id])
    file: Mapped[StoredFile | None] = relationship(lazy="joined")
    classes: Mapped[list[ClassOffering]] = relationship(secondary=request_classes, lazy="selectin")

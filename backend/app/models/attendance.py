"""Attendance: one sheet per class per day, one record (P / LP / A) per student on it,
and an audit row for every change."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import BigInteger, Date, FetchedValue, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.users import User


class AttendanceSheet(TimestampMixin, Base):
    __tablename__ = "attendance_sheets"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    class_offering_id: Mapped[int] = mapped_column(ForeignKey("class_offerings.id"))
    sheet_date: Mapped[date] = mapped_column(Date)  # the day on which the class took place
    # the class day of the timetable it belongs to: another day only when the class was moved (Stage 15)
    for_day: Mapped[date] = mapped_column(Date, default=lambda c: c.get_current_parameters()["sheet_date"])
    taken_by: Mapped[int] = mapped_column(ForeignKey("users.id"))

    taken_by_user: Mapped[User] = relationship(lazy="joined")
    records: Mapped[list[AttendanceRecord]] = relationship(back_populates="sheet", lazy="selectin")


class AttendanceRecord(TimestampMixin, Base):
    __tablename__ = "attendance_records"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    sheet_id: Mapped[int] = mapped_column(ForeignKey("attendance_sheets.id"))
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(2))  # P / LP / A
    marked_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    client_marked_at: Mapped[datetime]
    client_uuid: Mapped[str | None] = mapped_column(String(36))
    version: Mapped[int] = mapped_column(server_default=FetchedValue())
    corrected_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))  # who corrected the teacher (1.27)

    sheet: Mapped[AttendanceSheet] = relationship(back_populates="records")


class AttendanceAudit(Base):
    __tablename__ = "attendance_audit"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    record_id: Mapped[int] = mapped_column(ForeignKey("attendance_records.id"))
    old_status: Mapped[str | None] = mapped_column(String(2))
    new_status: Mapped[str] = mapped_column(String(2))
    changed_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    source: Mapped[str] = mapped_column(String(12))  # online / offline_sync / admin
    changed_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())

"""Arrival times of employees by QR code (Stage 17). The rules: app/services/door.py, staff_times.py and
time_corrections.py. `at`, `arrived_at` and `left_at` are the clock of the college, not UTC."""
from __future__ import annotations

from datetime import date, datetime, time
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Date, FetchedValue, ForeignKey, String, Time
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.users import User


class QrScreen(TimestampMixin, Base):
    """A tablet at a door. Nobody is logged in on it: it only has a key, and can only ask for the code."""

    __tablename__ = "qr_screens"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    is_active: Mapped[bool] = mapped_column(server_default=FetchedValue())
    link_hash: Mapped[str | None] = mapped_column(String(64))  # the link that HR got; None = it was used
    key_hash: Mapped[str | None] = mapped_column(String(64))  # the tablet that opened it
    opened_at: Mapped[datetime | None]
    last_seen_at: Mapped[datetime | None]
    last_ip: Mapped[str | None] = mapped_column(String(45))  # the network of the college


class StaffScan(Base):
    """One scan as it happened. Never changed and never deleted."""

    __tablename__ = "staff_scans"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    day: Mapped[date] = mapped_column(Date)  # the work day; of a night guard it can be the day before
    at: Mapped[datetime]
    screen_id: Mapped[int] = mapped_column(ForeignKey("qr_screens.id"))
    phone_hash: Mapped[str] = mapped_column(String(64))
    phone_name: Mapped[str] = mapped_column(String(100))
    other_phone: Mapped[bool] = mapped_column(default=False)


class StaffPhone(Base):
    """The phone that this person usually scans with."""

    __tablename__ = "staff_phones"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    phone_hash: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(100))
    since: Mapped[date] = mapped_column(Date)


class TimeRequest(TimestampMixin, Base):
    """An employee says: I forgot to scan."""

    __tablename__ = "time_requests"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    day: Mapped[date] = mapped_column(Date)
    arrived_at: Mapped[datetime]
    left_at: Mapped[datetime | None]
    reason: Mapped[str] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(10), default="waiting")  # waiting / done / refused / taken_back
    answer: Mapped[str | None] = mapped_column(String(500))
    answered_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    answered_at: Mapped[datetime | None]

    user: Mapped[User] = relationship(lazy="joined", foreign_keys=[user_id])


class StaffDay(TimestampMixin, Base):
    """The day as it counts. No row = nobody scanned and nobody wrote something."""

    __tablename__ = "staff_days"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    arrived_at: Mapped[datetime | None]
    left_at: Mapped[datetime | None]
    absent: Mapped[bool] = mapped_column(default=False)  # HR: the person was not here
    reason: Mapped[str | None] = mapped_column(String(500))
    typed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))  # None = only from scans
    typed_at: Mapped[datetime | None]
    request_id: Mapped[int | None] = mapped_column(ForeignKey("time_requests.id"))  # what this correction answered
    # the hours as they were on this day. work_start is empty when nobody can be late: part time, or a free day
    work_start: Mapped[time | None] = mapped_column(Time)
    work_end: Mapped[time | None] = mapped_column(Time)
    allowed: Mapped[int] = mapped_column(default=0)
    reminded_at: Mapped[datetime | None]
    hr_told_at: Mapped[datetime | None]


class ClassTaught(Base):
    """HR confirmed that this class was taught, although nobody took its attendance in time (7.9)."""

    __tablename__ = "classes_taught"

    class_offering_id: Mapped[int] = mapped_column(ForeignKey("class_offerings.id"), primary_key=True)
    for_day: Mapped[date] = mapped_column(Date, primary_key=True)
    teacher_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    reason: Mapped[str] = mapped_column(String(500))
    confirmed_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    confirmed_at: Mapped[datetime]

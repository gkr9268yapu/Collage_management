"""Everybody who works at the college, and their leave (Stage 16). The rules: app/services/employees.py and
employee_leave.py. The name, phone, email and position stay where they were (users, teacher_profiles)."""
from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Date, FetchedValue, ForeignKey, Numeric, String, Time
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.users import User


class Department(TimestampMixin, Base):
    __tablename__ = "departments"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    is_active: Mapped[bool] = mapped_column(server_default=FetchedValue())  # False = taken off the list, but people are in it
    sort_order: Mapped[int] = mapped_column(default=0)


class Employee(TimestampMixin, Base):
    """The details of one teacher or office person. No row = nothing is written yet."""

    __tablename__ = "employees"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"))
    gender: Mapped[str | None] = mapped_column(String(10))
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    address: Mapped[str | None] = mapped_column(String(255))
    contact_name: Mapped[str | None] = mapped_column(String(150))
    contact_relationship: Mapped[str | None] = mapped_column(String(60))
    contact_phone: Mapped[str | None] = mapped_column(String(30))
    national_id: Mapped[str | None] = mapped_column(String(50))  # these two only for HR, the founder and the person
    pan: Mapped[str | None] = mapped_column(String(20))
    part_time: Mapped[bool | None]  # None = not written yet, counts as full time
    weekdays: Mapped[str | None] = mapped_column(String(20))  # "1,2,3"; None = the class days of the college
    work_start: Mapped[time | None] = mapped_column(Time)  # both or none; None = the hours of the college (Stage 17)
    work_end: Mapped[time | None] = mapped_column(Time)  # before work_start: works through the night
    first_day: Mapped[date | None] = mapped_column(Date)
    paid_days: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))  # None = the number of the college
    last_day: Mapped[date | None] = mapped_column(Date)  # left the college: the login closes after this day
    left_reason: Mapped[str | None] = mapped_column(String(500))

    department: Mapped[Department | None] = relationship(lazy="joined")


class EmployeeLeave(TimestampMixin, Base):
    __tablename__ = "employee_leaves"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    # waiting (HR checks it) / sent (waits for the founder or management) / approved / refused / taken_back
    status: Mapped[str] = mapped_column(String(10), default="waiting")
    asked_kind: Mapped[str | None] = mapped_column(String(6))  # paid / sick / unpaid; None = part time (rule 8: paid by class)
    kind: Mapped[str | None] = mapped_column(String(6))  # after the check of HR
    first_day: Mapped[date] = mapped_column(Date)
    last_day: Mapped[date] = mapped_column(Date)
    part: Mapped[str] = mapped_column(String(6), default="day")  # day / first / second (half a day)
    reason: Mapped[str] = mapped_column(String(1000))
    sent_late: Mapped[bool] = mapped_column(default=False)
    asked_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))  # HR, when not the employee asked
    extra_reason: Mapped[str | None] = mapped_column(String(500))  # why all days are paid, although too few are left (6.3)
    note: Mapped[str | None] = mapped_column(String(500))  # of HR, for who approves (6.9)
    checked_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    checked_at: Mapped[datetime | None]
    answer: Mapped[str | None] = mapped_column(String(500))
    answered_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    answered_level: Mapped[str | None] = mapped_column(String(20))  # founder / management: who may take the answer back
    answered_at: Mapped[datetime | None]
    admin_told_at: Mapped[datetime | None]  # the admins know that classes need a substitute
    reminded_at: Mapped[datetime | None]  # who must answer got the reminder one day before

    employee: Mapped[User] = relationship(lazy="joined", foreign_keys=[employee_id])
    days: Mapped[list[EmployeeLeaveDay]] = relationship(cascade="all, delete-orphan", order_by="EmployeeLeaveDay.day", lazy="selectin")


class EmployeeLeaveDay(Base):
    """One day as it was decided. A full day can be half paid and half with deduction, then it has two rows."""

    __tablename__ = "employee_leave_days"

    leave_id: Mapped[int] = mapped_column(ForeignKey("employee_leaves.id"), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    kind: Mapped[str] = mapped_column(String(6), primary_key=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(2, 1))

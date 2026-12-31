"""When and where a class meets, and what is different on one day (Stage 15). The rules: app/services/calendar.py
(which classes take place), class_times.py (the timetable) and class_control.py (move, cancel, substitute)."""
from __future__ import annotations

from datetime import date, datetime, time

from sqlalchemy import BigInteger, Date, FetchedValue, ForeignKey, String, Time
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.users import User


class ClassHour(TimestampMixin, Base):
    """One hour of the college's fixed list. A class that uses it follows when the time changes."""

    __tablename__ = "class_hours"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    shift: Mapped[str] = mapped_column(String(40))  # "Morning", "Day"
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    is_active: Mapped[bool] = mapped_column(server_default=FetchedValue())  # False = taken off the list, but classes use it


class ClassTime(TimestampMixin, Base):
    __tablename__ = "class_times"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    class_offering_id: Mapped[int] = mapped_column(ForeignKey("class_offerings.id"))
    weekday: Mapped[int]  # 0 = every class day, 1 = Monday ... 7 = Sunday
    hour_id: Mapped[int | None] = mapped_column(ForeignKey("class_hours.id"))
    start_time: Mapped[time | None] = mapped_column(Time)  # typed freely; empty when the time comes from the list
    end_time: Mapped[time | None] = mapped_column(Time)
    room: Mapped[str | None] = mapped_column(String(40))

    hour: Mapped[ClassHour | None] = relationship(lazy="joined")

    @property
    def starts(self) -> time:
        return self.hour.start_time if self.hour else self.start_time

    @property
    def ends(self) -> time:
        return self.hour.end_time if self.hour else self.end_time


class ClassAction(TimestampMixin, Base):
    """One decision of the page Class control, for one class or for the whole college."""

    __tablename__ = "class_actions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    kind: Mapped[str] = mapped_column(String(10))  # move / cancel / substitute
    day: Mapped[date] = mapped_column(Date)
    reason: Mapped[str | None] = mapped_column(String(300))
    warned: Mapped[bool]  # saved although the page warned
    made_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    made_at: Mapped[datetime]

    changes: Mapped[list[ClassChange]] = relationship(back_populates="action", lazy="select", order_by="ClassChange.id")
    maker: Mapped[User] = relationship(lazy="joined", foreign_keys=[made_by])


class ClassChange(TimestampMixin, Base):
    """One class on one class day of the timetable. Open until somebody cancels it or decides something new."""

    __tablename__ = "class_changes"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    action_id: Mapped[int] = mapped_column(ForeignKey("class_actions.id"))
    class_offering_id: Mapped[int] = mapped_column(ForeignKey("class_offerings.id"))
    day: Mapped[date] = mapped_column(Date)
    kind: Mapped[str] = mapped_column(String(10))
    to_day: Mapped[date | None] = mapped_column(Date)  # move: when it really takes place; None = chosen later
    start_time: Mapped[time | None] = mapped_column(Time)  # None = the usual time
    end_time: Mapped[time | None] = mapped_column(Time)
    room: Mapped[str | None] = mapped_column(String(40))  # None = the usual room
    teacher_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))  # substitute
    leave_id: Mapped[int | None] = mapped_column(ForeignKey("employee_leaves.id"))  # substitute: because of this leave
    ended_at: Mapped[datetime | None]
    ended_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    end_reason: Mapped[str | None] = mapped_column(String(300))

    action: Mapped[ClassAction] = relationship(back_populates="changes", lazy="joined")
    teacher: Mapped[User | None] = relationship(lazy="joined", foreign_keys=[teacher_id])

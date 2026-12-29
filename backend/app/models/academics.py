"""Programs, subjects, sections, academic sessions, class offerings, teachers and enrollments."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import JSON, BigInteger, Date, FetchedValue, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.users import User


class Program(TimestampMixin, Base):
    __tablename__ = "programs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    code: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(150))
    total_credits: Mapped[Decimal | None] = mapped_column(Numeric(5, 1))  # needed to finish, e.g. 120
    is_active: Mapped[bool] = mapped_column(server_default=FetchedValue())
    external_id: Mapped[str | None] = mapped_column(String(100))
    source: Mapped[str] = mapped_column(String(10), server_default=FetchedValue())


class Subject(TimestampMixin, Base):
    __tablename__ = "subjects"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    program_id: Mapped[int] = mapped_column(ForeignKey("programs.id"))
    code: Mapped[str] = mapped_column(String(30))
    name: Mapped[str] = mapped_column(String(150))
    credits: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    is_active: Mapped[bool] = mapped_column(server_default=FetchedValue())
    external_id: Mapped[str | None] = mapped_column(String(100))
    source: Mapped[str] = mapped_column(String(10), server_default=FetchedValue())

    program: Mapped[Program] = relationship(lazy="joined")


class Section(TimestampMixin, Base):
    __tablename__ = "sections"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    program_id: Mapped[int] = mapped_column(ForeignKey("programs.id"))
    name: Mapped[str] = mapped_column(String(20))
    batch_year: Mapped[int | None]
    seats: Mapped[int | None]  # None = no limit. More students are possible, but the page warns first
    is_active: Mapped[bool] = mapped_column(server_default=FetchedValue())
    external_id: Mapped[str | None] = mapped_column(String(100))
    source: Mapped[str] = mapped_column(String(10), server_default=FetchedValue())

    program: Mapped[Program] = relationship(lazy="joined")


class AcademicSession(TimestampMixin, Base):
    """A ~2-month teaching period. status: planned / current / completed."""

    __tablename__ = "academic_sessions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    weeks: Mapped[int]
    # weekdays with class, ISO numbers "1,2,3,4,5" (1 = Monday ... 7 = Sunday)
    class_weekdays: Mapped[str] = mapped_column(String(20), server_default=FetchedValue())
    status: Mapped[str] = mapped_column(String(10))

    holidays: Mapped[list[SessionHoliday]] = relationship(
        lazy="selectin", cascade="all, delete-orphan", order_by="SessionHoliday.holiday_date"
    )


class SessionHoliday(TimestampMixin, Base):
    """A date without class in a session (taken out of the total class days)."""

    __tablename__ = "session_holidays"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    academic_session_id: Mapped[int] = mapped_column(ForeignKey("academic_sessions.id"))
    holiday_date: Mapped[date] = mapped_column(Date)
    name: Mapped[str] = mapped_column(String(100))


class TeacherAssignment(Base):
    __tablename__ = "teacher_assignments"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    class_offering_id: Mapped[int] = mapped_column(ForeignKey("class_offerings.id"))
    teacher_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())


class ClassOffering(TimestampMixin, Base):
    """One subject taught to one section during one academic session."""

    __tablename__ = "class_offerings"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"))
    section_id: Mapped[int] = mapped_column(ForeignKey("sections.id"))
    academic_session_id: Mapped[int] = mapped_column(ForeignKey("academic_sessions.id"))
    # "100 % attendance = N marks" for this class; None = the college setting (68)
    attendance_max_marks: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    # students see attendance marks, typed marks and the total only after this (and the session ended)
    grades_published_at: Mapped[datetime | None]
    grades_published_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))

    subject: Mapped[Subject] = relationship(lazy="joined")
    section: Mapped[Section] = relationship(lazy="joined")
    academic_session: Mapped[AcademicSession] = relationship(lazy="joined")
    teachers: Mapped[list[User]] = relationship(
        secondary="teacher_assignments", lazy="selectin", viewonly=True, order_by="User.full_name"
    )


class Enrollment(TimestampMixin, Base):
    __tablename__ = "enrollments"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    class_offering_id: Mapped[int] = mapped_column(ForeignKey("class_offerings.id"))
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(10), server_default=FetchedValue())
    external_id: Mapped[str | None] = mapped_column(String(100))
    source: Mapped[str] = mapped_column(String(10), server_default=FetchedValue())

    student: Mapped[User] = relationship(lazy="joined")


class Setting(Base):
    __tablename__ = "settings"

    setting_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    setting_value: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(String(255))
    updated_at: Mapped[datetime] = mapped_column(
        server_default=FetchedValue(), server_onupdate=FetchedValue()
    )


class CollegeInfo(Base):
    """The college this server belongs to (one row, id = 1). Written by scripts/setup_college.py."""

    __tablename__ = "college_info"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    short_name: Mapped[str] = mapped_column(String(20))
    app_id: Mapped[str] = mapped_column(String(150))
    privacy_email: Mapped[str | None] = mapped_column(String(254))  # shown on /privacy
    import_columns: Mapped[dict | None] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(server_default=FetchedValue(), server_onupdate=FetchedValue())

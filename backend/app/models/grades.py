"""Mark parts of a subject, marks typed in for them, and the letter grade table."""
from __future__ import annotations

from decimal import Decimal

from sqlalchemy import BigInteger, FetchedValue, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class GradeComponent(TimestampMixin, Base):
    """One part of a subject's total, set by the admin, or an extra part of ONE class (class_offering_id).

    type: assignment / discussion = filled from assignment / DQ marks;
          exam / other            = typed in by the teacher (e.g. "Class activity").
    Attendance (100% = 68) is always a part and is not stored here.
    """

    __tablename__ = "grade_components"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"))
    class_offering_id: Mapped[int | None] = mapped_column(ForeignKey("class_offerings.id"))  # None = every class
    name: Mapped[str] = mapped_column(String(100))
    type: Mapped[str] = mapped_column(String(12))
    max_marks: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    sort_order: Mapped[int] = mapped_column(server_default=FetchedValue())


class ComponentMark(TimestampMixin, Base):
    """A typed-in mark of one student for one part, in one class."""

    __tablename__ = "component_marks"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    component_id: Mapped[int] = mapped_column(ForeignKey("grade_components.id"))
    class_offering_id: Mapped[int] = mapped_column(ForeignKey("class_offerings.id"))
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    marks: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    entered_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    corrected_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))  # who corrected the teacher (1.27)


class GradeScale(TimestampMixin, Base):
    """A letter: from min_percent up to the next letter's min_percent."""

    __tablename__ = "grade_scale"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    letter: Mapped[str] = mapped_column(String(5))
    min_percent: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    points: Mapped[Decimal] = mapped_column(Numeric(3, 2))
    description: Mapped[str | None] = mapped_column(String(255))

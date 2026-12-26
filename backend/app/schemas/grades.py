"""Request/response shapes for grades: mark parts, letter table, gradebook, a student's grades."""
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import Field, model_validator

from app.schemas.academics import OfferingOut
from app.schemas.attendance import ScoreOut
from app.schemas.common import Correction, InModel, OutModel

PartType = Literal["assignment", "discussion", "exam", "other"]


# ---------- admin: mark parts of a subject ----------
class ComponentIn(InModel):
    id: int | None = None  # None = a new part
    name: str = Field(min_length=1, max_length=100)
    type: PartType
    max_marks: Decimal = Field(gt=0, le=1000, decimal_places=2)


class ComponentsIn(InModel):
    components: list[ComponentIn] = Field(max_length=20)

    @model_validator(mode="after")
    def check(self):
        names = [c.name.strip().lower() for c in self.components]
        if "attendance" in names:
            raise ValueError("Attendance is always a part; don't add it")
        if len(set(names)) != len(names):
            raise ValueError("Two parts have the same name")
        for kind, word in (("assignment", "assignments"), ("discussion", "DQ")):
            if sum(1 for c in self.components if c.type == kind) > 1:
                raise ValueError(f"Only one part can be filled from {word}")
        return self


class ClassPartIn(InModel):
    """An extra part of one class, typed in by the teacher (e.g. Class participation)."""

    id: int | None = None  # None = a new part
    name: str = Field(min_length=1, max_length=100)
    max_marks: Decimal = Field(gt=0, le=1000, decimal_places=2)


class ClassPartsIn(InModel):
    parts: list[ClassPartIn] = Field(max_length=20)  # all extra parts of the class: a missing one is removed
    remove_marks: bool = False  # True = yes, also remove a part that has marks, with its marks

    @model_validator(mode="after")
    def check(self):
        names = [p.name.strip().lower() for p in self.parts]
        if len(set(names)) != len(names):
            raise ValueError("Two parts have the same name")
        return self


class ComponentOut(OutModel):
    id: int | None  # None = attendance, or the real DQ / assignment marks added up
    name: str
    type: Literal["attendance", "assignment", "discussion", "exam", "other"]
    max_marks: float
    typed: bool  # True = the teacher types the marks (exam / other)
    class_only: bool = False  # an extra part of this class; teachers may change it


class PartsOut(OutModel):
    subject_id: int
    parts: list[ComponentOut]  # attendance first
    total_max: float


# ---------- letter grades ----------
class ScaleRow(InModel):
    letter: str = Field(min_length=1, max_length=5)
    min_percent: Decimal = Field(ge=0, le=100, decimal_places=2)
    points: Decimal = Field(ge=0, le=10, decimal_places=2)
    description: str | None = Field(default=None, max_length=255)


class ScaleIn(InModel):
    rows: list[ScaleRow] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def check(self):
        letters = [r.letter.strip().upper() for r in self.rows]
        mins = [r.min_percent for r in self.rows]
        if len(set(letters)) != len(letters):
            raise ValueError("Each letter only once")
        if len(set(mins)) != len(mins):
            raise ValueError("Two letters start at the same percent")
        if 0 not in mins:
            raise ValueError("One letter must start at 0% (the lowest grade)")
        return self


class ScaleOut(OutModel):
    letter: str
    min_percent: float
    points: float
    description: str | None


# ---------- grades ----------
class ItemMark(OutModel):
    """One assignment or DQ in a student's grades."""

    assignment_id: int
    kind: Literal["assignment", "discussion"]
    label: str  # "W1 DQ2", "Week 3"
    week_no: int
    title: str
    max_marks: float
    marks: float | None  # after the late penalty; None = blank
    status: Literal["missing", "submitted", "late", "graded"]
    outside_app: bool
    counted: bool  # in the total (marked, or the closing date has passed -> 0)


class PartMark(OutModel):
    component_id: int | None  # None = attendance, or the real DQ / assignment marks added up
    name: str
    type: str
    max_marks: float
    earned: float | None  # None = nothing yet (counts 0)
    note: str | None = None  # e.g. "16 of 20 marks so far"


class SoFar(OutModel):
    """The running total: the marks given until now, of everything the class can earn until now."""

    total: float | None  # None = no marks at all yet
    max_total: float


class Grade(OutModel):
    total: float
    max_total: float
    percent: float
    letter: str | None
    points: float | None
    description: str | None


class StudentBrief(OutModel):
    id: int
    student_no: str
    full_name: str


class StudentGrades(OutModel):
    offering: OfferingOut
    student: StudentBrief
    dqs: list[ItemMark]
    assignments: list[ItemMark]
    parts: list[PartMark]  # attendance first, then the other parts
    attendance: ScoreOut
    so_far: SoFar
    grade: Grade | None  # None until the session is completed (students: and published)
    session_ended: bool
    published: bool


class GradebookRow(OutModel):
    student: StudentBrief
    parts: list[float | None]  # same order as Gradebook.parts
    corrections: list[Correction | None]  # same order: who corrected a typed mark
    so_far: SoFar
    grade: Grade | None  # None until the session is completed


class Gradebook(OutModel):
    offering: OfferingOut
    parts: list[ComponentOut]
    students: list[GradebookRow]
    can_edit: bool  # type or correct marks
    can_change_parts: bool  # add or remove the extra parts of the class
    session_ended: bool  # the admin marked the session completed: attendance and totals are in
    published: bool  # students can see the final total and the letter
    published_at: datetime | None
    can_publish: bool


class MyGradeSummary(OutModel):
    offering: OfferingOut
    so_far: SoFar
    grade: Grade | None  # None until published


class MarkEntry(InModel):
    student_id: int
    marks: Decimal | None = Field(default=None, ge=0, le=1000, decimal_places=2)  # None = clear


class MarksIn(InModel):
    """Typed marks of one part (e.g. Class activity) for many students at once."""

    component_id: int
    marks: list[MarkEntry] = Field(min_length=1, max_length=1000)

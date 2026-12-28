"""Request/response shapes for attendance."""
from datetime import date, datetime
from typing import Literal

from pydantic import Field

from app.schemas.academics import OfferingOut
from app.schemas.common import Correction, InModel, OutModel, StudyStatus

Status = Literal["P", "LP", "A"]


# ---------- one day ----------
class DayStudent(OutModel):
    student_id: int
    student_no: str
    full_name: str
    status: Status | None  # None = not marked yet on this day
    enrolled: bool  # False = has a mark from before but is no longer in the class
    study_status: StudyStatus = "studying"  # why a student is no longer in the class
    correction: Correction | None = None
    on_leave: bool = False  # the admin approved a leave for this day (without the reason: that is private)


class DayCounts(OutModel):
    P: int = 0
    LP: int = 0
    A: int = 0


class DayOut(OutModel):
    offering_id: int
    date: date
    today: date
    session_start: date  # the date picker allows session_start .. min(session_end, today)
    session_end: date
    saved: bool  # has this day been saved before?
    taken_by: str | None
    updated_at: datetime | None
    can_edit: bool
    reason: str | None  # why it can't be edited
    counts: DayCounts
    students: list[DayStudent]


class MarkIn(InModel):
    student_id: int
    status: Status


class DayIn(InModel):
    date: date
    records: list[MarkIn] = Field(min_length=1, max_length=1000)


# ---------- history ("See all") ----------
class HistoryDay(OutModel):
    date: date
    taken_by: str
    counts: DayCounts


# ---------- summary / marks ----------
class RuleOut(OutModel):
    lp_weight: float
    max_marks: float
    late_streak: int


class ScoreOut(OutModel):
    days: int
    present: int
    late: int
    absent: int
    late_as_absent: int
    class_days: int  # out of how many class days (the whole session, from the day the student joined)
    points: float
    percent: float
    # attendance marks (of 68): only after the session is completed, and never in a student's
    # Attendance tile (students see them in Grade once the grades are published)
    marks: float | None


class SummaryStudent(ScoreOut):
    student_id: int
    student_no: str
    full_name: str
    enrolled: bool
    study_status: StudyStatus = "studying"
    photo_id: int | None = None
    joined_on: date  # counted from this day (the first day of the session for whoever was there from the start)


class SummaryOut(OutModel):
    offering_id: int
    total_days: int
    session_start: date
    session_days: int  # class days of the whole session
    rule: RuleOut
    students: list[SummaryStudent]


# ---------- student's own view ----------
class MyClassAttendance(OutModel):
    offering: OfferingOut
    score: ScoreOut


class MyDay(OutModel):
    date: date
    status: Status
    on_leave: bool = False  # absent with an approved leave (9.3)


class HolidayDay(OutModel):
    date: date
    name: str


class DayByDay(OutModel):
    """One student's days in one class, with all that is needed to draw every week of the session."""

    session_start: date
    session_end: date
    today: date
    days: list[MyDay]
    class_weekdays: list[int]  # ISO 1 = Monday ... 7 = Sunday
    holidays: list[HolidayDay]
    joined_on: date  # class days before this don't count for this student


class MyClassDetail(MyClassAttendance, DayByDay):
    rule: RuleOut

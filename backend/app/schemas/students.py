"""Student details (Stage 6): one student's profile and their classes, as a teacher or the admin
may see them."""
from datetime import date, datetime
from typing import Literal

from app.schemas.academics import OfferingOut
from app.schemas.assignments import Result
from app.schemas.attendance import DayByDay, ScoreOut
from app.schemas.common import AcademicSessionBrief, OutModel, ProgramBrief, SectionBrief, StudyStatus
from app.schemas.grades import Grade, PartMark, SoFar


class DetailField(OutModel):
    """One detail with its name. The pages draw their forms and lists from these."""

    key: str  # what to send back to change it
    label: str
    column: str  # its name in an import file, clear without the group: "Permanent address: City"
    kind: Literal["text", "phone", "email", "date", "year", "choice"]
    max: int  # letters
    options: list[str]  # of a choice, or the provinces of Nepal
    country: str | None = None  # province and district: the box with the country. Empty or Nepal = choose from the list
    within: str | None = None  # district: the box with the province
    districts: dict[str, list[str]] = {}  # district: the names in each province
    value: str | None  # a date is 2006-05-14; None = nothing known


class DetailGroup(OutModel):
    key: str
    title: str
    fields: list[DetailField]


class StudentStatusOut(OutModel):
    """One change of the status: dropped out, passed out, study break, or studying again."""

    status: StudyStatus
    on_date: date
    back_on: date | None  # study break: the day the student wants to come back
    reason: str | None
    session: str | None  # the session of that day
    made_by: str
    made_at: datetime


class BreakOut(OutModel):
    first_day: date
    back_on: date | None  # what was planned
    ended_on: date | None  # None = the break goes on
    came_back: bool  # False with ended_on: the student left the college instead
    days: int  # until the end, or until today


class BreaksOut(OutModel):
    """The record of the study breaks (3.5)."""

    breaks: list[BreakOut]  # the newest first
    days: int  # of all together


class StudentPrivate(OutModel):
    """For the admin and Level 2 (student records): never sent to teachers."""

    breaks: BreaksOut

    statuses: list[StudentStatusOut]  # the newest first; empty = always studying
    details: list[DetailGroup]  # everything; the four below are for older versions of the app

    date_of_birth: date | None
    guardian_name: str | None
    guardian_phone: str | None
    address: str | None


class StudentProfile(OutModel):
    id: int
    login_id: str
    student_no: str
    full_name: str
    email: str | None
    phone: str | None
    program: ProgramBrief
    section: SectionBrief | None
    batch_year: int | None
    study_status: StudyStatus
    status_on: date | None  # the last day, or the day of passing out; None = studying
    is_active: bool
    no_login: bool = False  # waits for Enrollment (Stage 14)
    private: StudentPrivate | None  # None for teachers
    photo_id: int | None = None


class StudentWork(OutModel):
    """One published assignment or DQ of the class, and this student's result."""

    assignment_id: int
    kind: str
    week_no: int
    title: str
    max_marks: float
    due_at: datetime
    submission_id: int | None
    result: Result


class StudentAttendance(DayByDay):
    score: ScoreOut  # marks only once the session is completed


class StudentClass(OutModel):
    offering: OfferingOut
    enrolled: bool  # False = the student left the class (their records stay)
    attendance: StudentAttendance
    work: list[StudentWork]
    parts: list[PartMark]  # attendance first, then the other parts
    so_far: SoFar
    grade: Grade | None  # None until the session is completed


class StudentDetail(OutModel):
    student: StudentProfile
    sessions: list[AcademicSessionBrief]  # sessions with classes of this student that the caller may see
    academic_session_id: int | None  # the session shown
    classes: list[StudentClass]

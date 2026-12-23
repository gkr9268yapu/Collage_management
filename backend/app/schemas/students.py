"""Student details (Stage 6): one student's profile and their classes, as a teacher or the admin
may see them."""
from datetime import date, datetime

from app.schemas.academics import OfferingOut
from app.schemas.assignments import Result
from app.schemas.attendance import MyDay, ScoreOut
from app.schemas.common import AcademicSessionBrief, OutModel, ProgramBrief, SectionBrief
from app.schemas.grades import Grade, PartMark, SoFar


class StudentPrivate(OutModel):
    """Admin only: never sent to teachers."""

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
    is_active: bool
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


class StudentAttendance(OutModel):
    score: ScoreOut  # marks only once the session is completed
    days: list[MyDay]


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

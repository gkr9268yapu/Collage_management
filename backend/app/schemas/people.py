from datetime import date, datetime
from typing import Literal

from pydantic import EmailStr, Field

from app.schemas.common import CODE_PATTERN, InModel, OutModel, ProgramBrief, SectionBrief, StudyStatus
from app.schemas.students import DetailGroup

NAME = Field(min_length=1, max_length=150)
PHONE = Field(default=None, max_length=30)
# any of the details in app/core/student_fields.py: only the ones to change; null or "" empties it
DETAILS = Field(default={}, max_length=100)


# ---------- teachers ----------
class TeacherCreate(InModel):
    employee_no: str = Field(min_length=1, max_length=50, pattern=CODE_PATTERN)
    full_name: str = NAME
    email: EmailStr | None = None
    phone: str | None = PHONE
    program_id: int | None = None
    designation: str | None = Field(default=None, max_length=100)


class TeacherUpdate(InModel):
    employee_no: str | None = Field(default=None, min_length=1, max_length=50, pattern=CODE_PATTERN)
    full_name: str | None = Field(default=None, min_length=1, max_length=150)
    email: EmailStr | None = None
    phone: str | None = PHONE
    program_id: int | None = None
    designation: str | None = Field(default=None, max_length=100)


class TeacherOut(OutModel):
    id: int
    login_id: str
    employee_no: str
    full_name: str
    email: str | None
    phone: str | None
    program: ProgramBrief | None
    designation: str | None
    is_active: bool
    must_change_password: bool
    photo_id: int | None = None
    email_step: bool = False  # an admin, HR ...: needs a code by email on a new device (1.25)


# ---------- students ----------
class StudentCreate(InModel):
    student_no: str = Field(min_length=1, max_length=50, pattern=CODE_PATTERN)
    full_name: str = NAME
    email: EmailStr | None = None
    phone: str | None = PHONE
    program_id: int
    section_id: int | None = None
    batch_year: int | None = Field(default=None, ge=1900, le=2200)
    date_of_birth: date | None = None
    guardian_name: str | None = Field(default=None, max_length=150)
    guardian_phone: str | None = PHONE
    address: str | None = Field(default=None, max_length=255)
    details: dict[str, str | None] = DETAILS


class StudentUpdate(InModel):
    student_no: str | None = Field(default=None, min_length=1, max_length=50, pattern=CODE_PATTERN)
    full_name: str | None = Field(default=None, min_length=1, max_length=150)
    email: EmailStr | None = None
    phone: str | None = PHONE
    program_id: int | None = None
    section_id: int | None = None
    batch_year: int | None = Field(default=None, ge=1900, le=2200)
    date_of_birth: date | None = None
    guardian_name: str | None = Field(default=None, max_length=150)
    guardian_phone: str | None = PHONE
    address: str | None = Field(default=None, max_length=255)
    details: dict[str, str | None] = DETAILS


class StudentOut(OutModel):
    """As in a list: without the full details."""

    id: int
    login_id: str
    student_no: str
    full_name: str
    email: str | None
    phone: str | None
    program: ProgramBrief
    section: SectionBrief | None
    batch_year: int | None
    date_of_birth: date | None
    guardian_name: str | None
    guardian_phone: str | None
    address: str | None
    study_status: StudyStatus
    is_active: bool  # the login is on (a student who dropped out can't log in anyway)
    must_change_password: bool
    no_login: bool = False  # waits for Enrollment (Stage 14); then the ID can be "No ID yet"
    coming_back: bool = False  # dropped out, and waits for a section in the list New students. Only in the full details
    photo_id: int | None = None


class StudentFullOut(StudentOut):
    details: list[DetailGroup]


# ---------- studying, dropped out, passed out (Stage 12a) ----------
class StatusIn(InModel):
    student_ids: list[int] = Field(min_length=1, max_length=500)  # dropped out: one at a time
    status: Literal["dropped_out", "passed_out"]
    on_date: date  # the last day, or the day of passing out: today or earlier
    reason: str | None = Field(default=None, max_length=500)  # must be there for dropped out


class StatusCheck(OutModel):
    id: int
    login_id: str
    full_name: str
    classes: list[str]  # classes that are still running or planned: the student leaves them


class BringBackIn(InModel):
    section_id: int | None = None  # a must after a study break or passing out. After dropping out: chosen under New students
    reason: str = Field(min_length=1, max_length=500)


# ---------- shared ----------
class CreatedTeacherOut(OutModel):
    teacher: TeacherOut
    temporary_password: str  # shown once; give it to the teacher
    temporary_password_expires_at: datetime  # it stops working then (UTC)


class CreatedStudentOut(OutModel):
    student: StudentOut
    temporary_password: str  # shown once; give it to the student
    temporary_password_expires_at: datetime


class ImportedUser(OutModel):
    id: int | None  # None in a preview
    login_id: str
    full_name: str
    temporary_password: str | None  # None in a preview
    temporary_password_expires_at: datetime | None  # None in a preview


class ImportResult(OutModel):
    created: list[ImportedUser]  # in a preview: who WOULD be created
    preview: bool = False
    columns: dict[str, str] = {}  # our column -> the file's column it was read from


class ActiveIn(InModel):
    is_active: bool


class TemporaryPasswordOut(OutModel):
    temporary_password: str
    temporary_password_expires_at: datetime


class WaitingUser(OutModel):
    """Someone who still has a temporary password (never chose their own)."""
    id: int
    login_id: str
    full_name: str
    temporary_password_expires_at: datetime | None


class NewPasswordsIn(InModel):
    user_ids: list[int] = Field(min_length=1, max_length=1000)


class DeleteResult(OutModel):
    result: str  # "deleted" or "deactivated" (when the user already has records)


# ---------- enrollments ----------
class EnrollIdsIn(InModel):
    student_ids: list[int] = Field(min_length=1, max_length=1000)


class EnrollResult(OutModel):
    enrolled: int
    already_enrolled: int


class EnrollImportResult(EnrollResult):
    preview: bool = False
    columns: dict[str, str] = {}  # our column -> the file's column it was read from


class EnrollmentOut(OutModel):
    student_id: int
    student_no: str
    full_name: str
    status: str

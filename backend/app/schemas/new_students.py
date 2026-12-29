"""The pages New students (admin), Login waiting and Has a login (Enrollment). Stage 14 parts 2 and 3."""
from datetime import date, datetime

from pydantic import Field

from app.schemas.common import CODE_PATTERN, InModel, OutModel, ProgramBrief


# ---------- the admin: New students ----------
class WaitingProgram(ProgramBrief):
    waiting: int


class SectionChoice(OutModel):
    id: int
    program_id: int
    name: str
    students: int  # who studies in it now
    seats: int | None  # None = no limit
    classes: list[str]  # that somebody without a chosen session would join, one line for each session: "Jan-Feb 2027: Database, Statistics"


class NewStudent(OutModel):
    applicant_id: int | None  # accepted by admission
    student_id: int | None  # came back after dropping out, and keeps this ID
    student_no: str | None
    full_name: str
    phone: str | None
    program_id: int
    program: str
    session: str | None
    wish: str | None
    reason: str | None  # why the student came back
    old_section: str | None
    since: datetime


class PlacedStudent(OutModel):
    """Has a section, but no login yet: can still be put back in the list."""

    student_id: int
    full_name: str
    program: str
    section: str
    placed_at: datetime
    came_back: bool
    stays: str | None  # why not any more, for example because attendance was taken


class NewStudentsOut(OutModel):
    programs: list[WaitingProgram]
    sections: list[SectionChoice]
    students: list[NewStudent]
    placed: list[PlacedStudent]


class PlaceIn(InModel):
    applicant_ids: list[int] = Field([], max_length=200)
    student_ids: list[int] = Field([], max_length=200)
    section_id: int
    full_ok: bool = False  # True = the page showed that the section is full, and the admin wants it anyway


class PlacedOut(OutModel):
    section: str
    students: list[str]
    classes: list[str]  # that at least one of them joined, one line for each session


# ---------- Enrollment ----------
class LoginRow(OutModel):
    id: int
    full_name: str
    student_no: str | None  # None = no ID yet
    phone: str | None
    program: str
    section: str | None
    came_back: bool
    placed_at: datetime | None
    accounts_by: str | None
    accounts_at: datetime | None
    classes_start: date | None  # the first day of the first class that is not over
    made_by: str | None
    made_at: datetime | None
    password_until: datetime | None  # still the first password
    logged_in: bool  # at least once with this login: then only the admin changes the ID


class StudentLoginsOut(OutModel):
    waiting: int
    done: int
    total: int  # of the list that is shown
    programs: list[ProgramBrief]
    next_no: str | None  # the next free number. None = there is no number yet to count on from
    password_days: int
    students: list[LoginRow]


class AccountsIn(InModel):
    confirmed: bool


class StudentNoIn(InModel):
    student_no: str = Field(min_length=1, max_length=50, pattern=CODE_PATTERN)


class MakeLogin(InModel):
    id: int
    student_no: str | None = Field(None, min_length=1, max_length=50, pattern=CODE_PATTERN)  # only for who has no ID yet


class MakeLoginsIn(InModel):
    students: list[MakeLogin] = Field(min_length=1, max_length=200)

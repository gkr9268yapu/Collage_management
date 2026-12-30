from datetime import date
from decimal import Decimal

from typing import Annotated

from pydantic import AfterValidator, Field, model_validator

from app.schemas.common import (
    CODE_PATTERN,
    AcademicSessionBrief,
    InModel,
    OutModel,
    ProgramBrief,
    SectionBrief,
    SessionStatus,
    SubjectBrief,
    UserBrief,
)


# Codes are stored in capitals: "bit" -> "BIT"
Upper = AfterValidator(str.upper)


# ---------- programs ----------
class ProgramIn(InModel):
    code: Annotated[str, Upper] = Field(min_length=1, max_length=20, pattern=CODE_PATTERN)
    name: str = Field(min_length=1, max_length=150)
    total_credits: Decimal | None = Field(default=None, gt=0, le=999, decimal_places=1)


class ProgramUpdate(InModel):
    code: Annotated[str, Upper] | None = Field(default=None, min_length=1, max_length=20, pattern=CODE_PATTERN)
    name: str | None = Field(default=None, min_length=1, max_length=150)
    total_credits: Decimal | None = Field(default=None, gt=0, le=999, decimal_places=1)
    is_active: bool | None = None


class ProgramOut(OutModel):
    id: int
    code: str
    name: str
    total_credits: Decimal | None
    is_active: bool


# ---------- subjects ----------
class SubjectIn(InModel):
    program_id: int
    code: Annotated[str, Upper] = Field(min_length=1, max_length=30, pattern=CODE_PATTERN)
    name: str = Field(min_length=1, max_length=150)
    credits: Decimal | None = Field(default=None, ge=0, le=999, decimal_places=1)


class SubjectUpdate(InModel):
    code: Annotated[str, Upper] | None = Field(default=None, min_length=1, max_length=30, pattern=CODE_PATTERN)
    name: str | None = Field(default=None, min_length=1, max_length=150)
    credits: Decimal | None = Field(default=None, ge=0, le=999, decimal_places=1)
    is_active: bool | None = None


class SubjectOut(OutModel):
    id: int
    program_id: int
    code: str
    name: str
    credits: Decimal | None
    is_active: bool


class SubjectImportRow(OutModel):
    code: str
    name: str
    credits: Decimal | None


class SubjectImportResult(OutModel):
    created: list[SubjectImportRow]  # in a preview: what WOULD be added
    preview: bool = False
    columns: dict[str, str] = {}  # our column -> the file's column it was read from


# ---------- sections ----------
SEATS = Field(default=None, ge=1, le=1000)  # empty = no limit


class SectionIn(InModel):
    program_id: int
    name: Annotated[str, Upper] = Field(min_length=1, max_length=20, pattern=CODE_PATTERN)
    batch_year: int | None = Field(default=None, ge=1900, le=2200)
    seats: int | None = SEATS


class SectionUpdate(InModel):
    name: Annotated[str, Upper] | None = Field(default=None, min_length=1, max_length=20, pattern=CODE_PATTERN)
    batch_year: int | None = Field(default=None, ge=1900, le=2200)
    seats: int | None = SEATS
    is_active: bool | None = None


class SectionOut(OutModel):
    id: int
    program_id: int
    name: str
    batch_year: int | None
    seats: int | None = None
    is_active: bool


# ---------- academic sessions ----------
Weekday = Annotated[int, Field(ge=1, le=7)]  # ISO: 1 = Monday ... 7 = Sunday


def _unique_weekdays(days: list[int] | None) -> list[int] | None:
    if days is None:
        return None
    if not days:
        raise ValueError("pick at least one weekday with class")
    return sorted(set(days))


def _unique_holidays(rows: list["HolidayIn"] | None) -> list["HolidayIn"] | None:
    if rows is not None and len({h.date for h in rows}) != len(rows):
        raise ValueError("the same holiday date is listed twice")
    return rows


class HolidayIn(InModel):
    date: date
    name: str = Field(min_length=1, max_length=100)


class HolidayOut(OutModel):
    date: date
    name: str


class AcademicSessionIn(InModel):
    name: str = Field(min_length=1, max_length=100)
    start_date: date
    end_date: date
    weeks: int = Field(default=8, ge=1, le=52)
    status: SessionStatus = "planned"
    class_weekdays: Annotated[list[Weekday], AfterValidator(_unique_weekdays)] = [1, 2, 3, 4, 5]
    holidays: Annotated[list[HolidayIn], AfterValidator(_unique_holidays)] = Field(default=[], max_length=100)

    @model_validator(mode="after")
    def dates_in_order(self):
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        return self


class AcademicSessionUpdate(InModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    start_date: date | None = None
    end_date: date | None = None
    weeks: int | None = Field(default=None, ge=1, le=52)
    class_weekdays: Annotated[list[Weekday] | None, AfterValidator(_unique_weekdays)] = None
    holidays: Annotated[list[HolidayIn] | None, AfterValidator(_unique_holidays)] = Field(default=None, max_length=100)


class StatusIn(InModel):
    status: SessionStatus


class AcademicSessionOut(OutModel):
    id: int
    name: str
    start_date: date
    end_date: date
    weeks: int
    status: str
    class_weekdays: list[int]
    holidays: list[HolidayOut]
    class_days: int  # class days from start to end (weekdays with class, minus holidays)


class SessionImportRow(OutModel):
    name: str
    start_date: date
    end_date: date
    weeks: int
    class_weekdays: list[int]
    holidays: list[HolidayOut]
    class_days: int


class SessionImportResult(OutModel):
    created: list[SessionImportRow]  # in a preview: what WOULD be added
    preview: bool = False
    columns: dict[str, str] = {}  # our column -> the file's column it was read from


def session_out(s) -> AcademicSessionOut:
    from app.services.calendar import parse_weekdays, session_class_dates

    return AcademicSessionOut(
        id=s.id, name=s.name, start_date=s.start_date, end_date=s.end_date, weeks=s.weeks, status=s.status,
        class_weekdays=parse_weekdays(s.class_weekdays),
        holidays=[HolidayOut(date=h.holiday_date, name=h.name) for h in s.holidays],
        class_days=len(session_class_dates(s)),
    )


# ---------- class offerings ----------
class OfferingIn(InModel):
    subject_id: int
    section_id: int
    academic_session_id: int
    # "100 % attendance = N marks" for this class; None = the college setting (68)
    attendance_max_marks: float | None = Field(default=None, gt=0, le=1000)


class OfferingOut(OutModel):
    id: int
    program: ProgramBrief
    subject: SubjectBrief
    section: SectionBrief
    academic_session: AcademicSessionBrief
    teachers: list[UserBrief]
    attendance_max_marks: float | None = None  # None = the college setting


class TeacherAssignIn(InModel):
    teacher_id: int


def offering_out(o) -> OfferingOut:
    return OfferingOut(
        id=o.id,
        program=ProgramBrief.model_validate(o.subject.program),
        subject=SubjectBrief.model_validate(o.subject),
        section=SectionBrief.model_validate(o.section),
        academic_session=AcademicSessionBrief.model_validate(o.academic_session),
        teachers=[UserBrief.model_validate(t) for t in o.teachers],
        attendance_max_marks=None if o.attendance_max_marks is None else float(o.attendance_max_marks),
    )


class TimetableResultOut(OutModel):
    rows: int
    classes_created: int
    teachers_assigned: int
    students_enrolled: int
    times_set: int = 0  # classes that got a time or a room, or another one
    warnings: list[str] = []  # clashes of teacher, section or room; the import works all the same
    preview: bool = False
    columns: dict[str, str] = {}

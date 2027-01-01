"""Everybody who works at the college (Stage 16). The rules: app/services/employees.py."""
from datetime import date, datetime, time
from typing import Annotated, Literal

from pydantic import AfterValidator, Field

from app.schemas.academics import OfferingOut, Weekday
from app.schemas.common import InModel, OutModel, ProgramBrief
from app.schemas.people import DETAILS, NAME
from app.schemas.students import DetailGroup

EmployeeKind = Literal["teacher", "other"]
EmployeeState = Literal["working", "leaving", "left"]  # leaving = the last day is written, but it is not over
PaidDays = Annotated[float, Field(ge=0, le=366, multiple_of=0.5)]


def _some_days(days: list[int] | None) -> list[int] | None:
    return sorted(set(days)) if days else None  # none chosen = the class days of the college


class DepartmentIn(InModel):
    id: int | None = None  # None = a new one
    name: str = Field(min_length=1, max_length=80)


class DepartmentsIn(InModel):
    departments: list[DepartmentIn] = Field(max_length=100)


class DepartmentOut(OutModel):
    id: int
    name: str
    people: int = 0  # how many work there


class EmployeeOut(OutModel):
    """As in the list."""

    id: int
    login_id: str
    full_name: str
    photo_id: int | None
    kind: EmployeeKind
    position: str | None
    department: str | None
    program: str | None  # the code; only of a teacher
    part_time: bool | None  # None = not written yet, counts as full time
    phone: str | None
    email: str | None
    state: EmployeeState
    last_day: date | None
    is_active: bool  # the login is on
    waits_for_login: bool  # never chose an own password
    missing: list[str]  # details that nobody has written yet


class EmployeesOut(OutModel):
    employees: list[EmployeeOut]
    total: int  # with these filters
    teachers: int  # how many work here now
    others: int
    missing: int  # of the chosen list: people with missing details


class EmployeeFull(EmployeeOut):
    details: list[DetailGroup]
    department_id: int | None
    program_id: int | None
    weekdays: list[int] | None  # None = the class days of the college
    usual_weekdays: list[int]
    work_start: time | None  # both or none; None = the hours of the college
    work_end: time | None
    usual_start: time
    usual_end: time
    first_day: date | None
    paid_days: float | None  # None = the number of the college. Not for the admin
    college_paid_days: float
    left_reason: str | None
    classes: list[OfferingOut]  # of a teacher: in the running session, or in the next one
    tabs: list[Literal["overview", "timetable", "times", "leave", "salary"]]  # what the person who asks may open
    may_change: bool
    why_not_leave: str | None  # why this person can't be marked as left. None = possible
    may_give_password: bool


class EmployeeChoices(OutModel):
    departments: list[DepartmentOut]
    programs: list[ProgramBrief]
    usual_weekdays: list[int]
    usual_start: time
    usual_end: time
    details: list[DetailGroup]  # empty, for the form of a new person
    college_paid_days: float


Weekdays = Annotated[list[Weekday] | None, AfterValidator(_some_days)]


def _minutes(t: time | None) -> time | None:
    if t is not None and (t.tzinfo or t.second or t.microsecond):
        raise ValueError("a time like 10:00")
    return t


Clock = Annotated[time | None, AfterValidator(_minutes)]


class EmployeeIn(InModel):
    kind: EmployeeKind
    full_name: str = NAME
    position: str | None = Field(default=None, max_length=100)
    department_id: int | None = None
    program_id: int | None = None  # only of a teacher
    part_time: bool | None = None
    weekdays: Weekdays = None
    work_start: Clock = None  # both or none
    work_end: Clock = None
    first_day: date | None = None
    paid_days: PaidDays | None = None
    details: dict[str, str | None] = DETAILS


class EmployeeUpdate(InModel):
    """Only what changes."""

    full_name: str | None = Field(default=None, min_length=1, max_length=150)
    position: str | None = Field(default=None, max_length=100)
    department_id: int | None = None
    program_id: int | None = None
    part_time: bool | None = None
    weekdays: Weekdays = None
    work_start: Clock = None  # both together
    work_end: Clock = None
    first_day: date | None = None
    paid_days: PaidDays | None = None
    details: dict[str, str | None] = DETAILS


class NewEmployeeOut(OutModel):
    employee: EmployeeFull
    temporary_password: str  # shown once
    temporary_password_expires_at: datetime


class LeftIn(InModel):
    last_day: date
    reason: str = Field(min_length=3, max_length=500)


class LeavingOut(OutModel):
    """What to know before somebody is marked as left."""

    closes_now: bool
    classes: list[OfferingOut]  # they need another teacher


# ---------- the own page ----------
class MyEmployeeOut(OutModel):
    details: list[DetailGroup]
    may_change: list[str]  # the keys of the details that I change myself
    position: str | None
    department: str | None
    program: str | None
    part_time: bool | None
    weekdays: list[int]
    work_start: time
    work_end: time
    first_day: date | None
    last_day: date | None


class MyDetailsIn(InModel):
    details: dict[str, str | None] = DETAILS

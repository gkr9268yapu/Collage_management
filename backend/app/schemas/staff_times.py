"""Arrival times by QR code (Stage 17). The rules: app/services/door.py, staff_times.py and time_corrections.py."""
from datetime import date, datetime, time
from typing import Annotated, Literal

from pydantic import AfterValidator, Field

from app.schemas.common import InModel, OutModel, UserBrief
from app.schemas.employees import EmployeeKind
from app.schemas.leave import LeavePart


def _minutes(t: time | None) -> time | None:
    if t is not None and (t.tzinfo or t.second or t.microsecond):
        raise ValueError("a time like 10:00")
    return t


Clock = Annotated[time, AfterValidator(_minutes)]
Reason = Annotated[str, Field(min_length=3, max_length=500)]


# ---------- the screen at the door ----------
class DoorOpenIn(InModel):
    link: str = Field(min_length=20, max_length=100)


class DoorKeyOut(OutModel):
    key: str  # only this tablet keeps it
    name: str


class DoorCodeOut(OutModel):
    name: str
    college: str
    code: str  # what the QR code says
    now: datetime  # the clock of the college
    next_in: int  # milliseconds until there is a new code


class ScreenIn(InModel):
    name: str = Field(min_length=1, max_length=80)


class ScreenUpdate(InModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    is_active: bool | None = None


class ScreenOut(OutModel):
    id: int
    name: str
    is_active: bool
    state: Literal["off", "link", "on", "silent"]  # link = waits for its tablet; silent = the tablet does not ask any more
    opened_at: datetime | None
    last_seen_at: datetime | None
    network: str | None


class ScreensOut(OutModel):
    screens: list[ScreenOut]
    networks: list[str]  # more networks of the college, besides the one of the screen
    may_change: bool


class ScreenLinkOut(OutModel):
    screen: ScreenOut
    link: str  # shown once, works once


class NetworksIn(InModel):
    networks: list[Annotated[str, Field(min_length=2, max_length=49)]] = Field(max_length=5)


# ---------- a scan ----------
class ScanIn(InModel):
    code: str = Field(min_length=5, max_length=200)


class ScanOut(OutModel):
    kind: Literal["arrived", "left", "again"]  # again = a second scan within 2 minutes, nothing changed
    at: datetime
    day: date
    arrived: datetime
    late: int | None  # minutes; None = on time, or nobody can be late on this day
    other_phone: bool


# ---------- one day ----------
class TimeRequestOut(OutModel):
    id: int
    day: date
    arrived: datetime
    left: datetime | None
    reason: str
    status: Literal["waiting", "done", "refused", "taken_back"]
    asked_at: datetime
    answer: str | None


class StaffDayOut(OutModel):
    day: date
    # here = a time is saved; open = today, and still to come; missing = a working day without a time;
    # absent = HR says the person was not here; free = no working day
    state: Literal["here", "open", "missing", "absent", "leave", "holiday", "free"]
    arrived: datetime | None
    left: datetime | None
    starts: time | None  # when the person had to be here; None = no late mark on this day
    ends: time | None
    late: int | None  # minutes; None = on time
    leave: LeavePart | None
    holiday: str | None
    classes: int  # a teacher teaches so many classes on this day
    typed_by: str | None  # who corrected it
    typed_at: datetime | None
    reason: str | None
    scans: list[datetime]  # what was really scanned
    other_phone: bool
    request: TimeRequestOut | None  # the last one of this day
    may_ask: bool = False  # the person: "I forgot to scan"
    may_correct: bool = False


class TimesSum(OutModel):
    here: int
    late: int
    late_minutes: int
    missing: int
    absent: int
    leave: float


class MonthOut(OutModel):
    month: date  # the first day
    days: list[StaffDayOut]  # the last day first
    total: TimesSum
    starts: time  # the usual hours of this person
    ends: time
    part_time: bool
    allowed: int  # minutes late that are still on time
    since: date | None  # the first day that counts; None = nobody has scanned at the college yet


class UsualPhone(OutModel):
    name: str
    since: date


class MyTimesOut(MonthOut):
    today: StaffDayOut | None  # None = no scans for this person
    why_not_scan: str | None


class EmployeeTimesOut(MonthOut):
    phone: UsualPhone | None
    why_not_correct: str | None


class AskTimeIn(InModel):
    day: date
    arrived: Clock
    left: Clock | None = None
    reason: Reason


class CorrectIn(InModel):
    """HR writes the times of a day, or that the person was not here."""

    absent: bool = False
    arrived: Clock | None = None
    left: Clock | None = None
    reason: Reason


class TimeAnswerIn(InModel):
    accept: bool
    answer: str | None = Field(default=None, max_length=500)  # a must when it is refused


# ---------- the page Today ----------
class TodayPerson(OutModel):
    employee: UserBrief
    kind: EmployeeKind
    position: str | None
    department_id: int | None
    department: str | None
    part_time: bool
    state: Literal["here", "left", "late", "not_yet", "leave", "free"]  # late = should be here by now
    arrived: datetime | None
    left: datetime | None
    starts: time | None  # when the person has to be here; of a part-time teacher the first class
    late: int | None
    leave: LeavePart | None
    other_phone: bool
    may_correct: bool


class TodayOut(OutModel):
    day: date
    now: datetime
    people: list[TodayPerson]
    since: date | None


# ---------- the page Missing records ----------
class MissingClass(OutModel):
    offering_id: int
    for_day: date
    day: date
    start: time | None
    end: time | None
    subject: str
    section: str


class MissingDay(OutModel):
    employee: UserBrief
    kind: EmployeeKind
    day: date
    starts: time | None
    classes: list[MissingClass]  # whose attendance this teacher took
    may_correct: bool
    why_not: str | None


class WaitingTime(OutModel):
    employee: UserBrief
    request: TimeRequestOut
    scans: list[datetime]
    may_correct: bool
    why_not: str | None


class Taught(OutModel):
    teacher: UserBrief
    reason: str
    by: str
    at: datetime


class EmptyClass(MissingClass):
    teachers: list[UserBrief]
    until: date  # so long the teacher can still add the attendance
    taught: Taught | None  # HR confirmed it; the admin adds the attendance
    may_confirm: bool
    may_undo: bool
    why_not: str | None


class MissingOut(OutModel):
    month: date
    since: date | None
    asked: list[WaitingTime]  # of every month
    no_scan: list[MissingDay]
    taken: list[MissingDay]  # attendance taken, but no scan
    classes: list[EmptyClass]
    before: int  # how much is still open in the month before


class TaughtIn(InModel):
    offering_id: int
    for_day: date
    teacher_id: int | None = None  # needed when the class has several teachers
    reason: Reason


class ClassKeyIn(InModel):
    offering_id: int
    for_day: date

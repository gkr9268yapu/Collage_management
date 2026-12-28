"""The page "Absent today" of Reception (Stage 12b)."""
from datetime import date, datetime
from typing import Literal

from pydantic import Field

from app.schemas.common import InModel, OutModel

CallResult = Literal["reason", "no_answer"]


class CallIn(InModel):
    day: date
    result: CallResult
    reason: str | None = Field(None, max_length=500)  # a must with the result "reason"
    correct: bool = False  # true = the page showed a result already, and this one replaces it


class PhoneOut(OutModel):
    who: str  # "Mobile", "Ram Rai, father"
    phone: str


class MissedClass(OutModel):
    subject: str
    section: str
    leave: Literal["none", "waiting", "refused"]


class CallOut(OutModel):
    result: CallResult
    reason: str | None
    called_by: str
    called_at: datetime


class AbsentStudent(OutModel):
    """What Reception sees of a student (9.10). No marks, and not the reason of a leave request."""

    id: int
    login_id: str
    full_name: str
    program: str
    section: str | None
    phones: list[PhoneOut]
    missed: list[MissedClass]  # without an approved leave; empty = by now not absent any more (then `call` is set)
    state: Literal["to_call", "leave_waits", "called"]
    call: CallOut | None
    earlier: list[CallOut]  # what was written before, the newest first
    why_not: str | None  # why the person who looks can't change the result; None = they can


class AbsentDay(OutModel):
    day: date
    today: date
    classes_taken: int  # classes of this day with attendance: until all have it, the list still grows
    classes_total: int
    students: list[AbsentStudent]

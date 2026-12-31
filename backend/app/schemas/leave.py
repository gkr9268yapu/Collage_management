"""Leave of employees (Stage 16 parts 2 and 3). The rules: app/services/employee_leave.py."""
from datetime import date, datetime, time
from typing import Literal

from pydantic import Field

from app.schemas.common import InModel, OutModel, UserBrief
from app.schemas.employees import EmployeeKind
from app.schemas.timetable import MeetingOut

LeaveKind = Literal["paid", "sick", "unpaid"]
LeavePart = Literal["day", "first", "second"]
LeaveStatus = Literal["waiting", "sent", "approved", "refused", "taken_back"]


class LeaveSum(OutModel):
    """How many days of each kind."""

    paid: float = 0
    sick: float = 0
    unpaid: float = 0


class LeaveBalance(OutModel):
    """One leave year."""

    first: date
    last: date
    paid: float  # days a year
    paid_used: float  # approved
    paid_waiting: float  # sent for approval, so they can't be used twice
    paid_left: float
    sick: float  # 0 = sick days are part of the paid days
    sick_used: float
    sick_waiting: float
    sick_left: float
    unpaid: float  # approved days with deduction


class LeavePlan(OutModel):
    """What happens when this kind is chosen."""

    kind: LeaveKind
    days: LeaveSum
    enough: bool  # False: the days that are left are not enough (6.3, 6.6)


class LeavePreview(OutModel):
    days: float
    dates: list[date]
    plans: list[LeavePlan]  # empty for part time: there is no kind
    classes: int
    late: bool  # the first day is over
    problem: str | None  # why it can't be asked


class LeaveClass(OutModel):
    """A class of the employee on these days."""

    offering_id: int
    for_day: date
    day: date
    start: time | None
    end: time | None
    subject: str
    section: str
    substitute: str | None


class LeaveOut(OutModel):
    id: int
    employee: UserBrief
    employee_kind: EmployeeKind
    position: str | None
    part_time: bool
    status: LeaveStatus
    asked_kind: LeaveKind | None
    kind: LeaveKind | None
    first_day: date
    last_day: date
    part: LeavePart
    days: float  # leave days, as they are counted now or as they were decided
    split: LeaveSum  # as decided, or as sent for approval
    reason: str
    sent_late: bool
    asked_at: datetime
    asked_by: str | None  # HR, when not the employee asked
    extra_reason: str | None
    note: str | None
    checked_by: str | None
    checked_at: datetime | None
    answer: str | None
    answered_by: str | None
    answered_at: datetime | None
    may_take_back: bool = False  # the employee
    may_check: bool = False  # HR: choose the kind and send it for approval
    may_undo_check: bool = False
    may_answer: bool = False
    why_not_answer: str | None = None
    may_undo_answer: bool = False


class LeaveFull(LeaveOut):
    """One opened leave, for HR and for who approves."""

    balances: list[LeaveBalance]  # of each leave year that the leave touches
    plans: list[LeavePlan]
    classes: list[LeaveClass]


class LeaveBoard(OutModel):
    """The page Leave of HR."""

    check: list[LeaveOut]
    now: list[LeaveOut]
    coming: list[LeaveOut]
    sent: list[LeaveOut]


class MyLeaveOut(OutModel):
    part_time: bool
    kinds: list[LeaveKind]
    balance: LeaveBalance | None  # None for part time
    leaves: list[LeaveOut]
    why_not_ask: str | None


class EmployeeLeaveOut(OutModel):
    part_time: bool
    balance: LeaveBalance | None
    leaves: list[LeaveOut]


class _Days(InModel):
    first_day: date
    last_day: date
    part: LeavePart = "day"


class LeaveAskIn(_Days):
    kind: LeaveKind | None = None  # a must for full time
    reason: str = Field(min_length=3, max_length=1000)


class LeaveCheckIn(InModel):
    """HR has checked it."""

    kind: LeaveKind | None = None
    extra_reason: str | None = Field(default=None, max_length=500)  # all days are paid, although too few are left (6.3)
    note: str | None = Field(default=None, max_length=500)


class LeaveWriteIn(LeaveAskIn, LeaveCheckIn):
    """HR writes a leave for somebody. It goes straight to the founder and management."""

    employee_id: int


class LeaveAnswerIn(InModel):
    approve: bool
    answer: str | None = Field(default=None, max_length=500)  # a must when it is refused


class LeaveDaysIn(_Days):
    """The person who approved corrects the days, for example when somebody came back earlier."""


class LeaveClassesOut(OutModel):
    """For the admin: a teacher is on leave, and these classes need another teacher. Without the reason."""

    leave_id: int
    teacher: UserBrief
    first_day: date
    last_day: date
    part: LeavePart
    confirmed: bool  # False: nobody has approved it yet (4.11)
    classes: list[MeetingOut]

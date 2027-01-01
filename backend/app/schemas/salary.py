"""Salary (Stage 18). The rules: app/services/salary_calc.py and app/services/salary.py."""
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AfterValidator, Field

from app.schemas.common import InModel, OutModel, UserBrief
from app.schemas.employees import EmployeeKind

PayKind = Literal["month", "class", "day"]
LineKind = Literal["add", "deduct", "tax"]
# open = something is missing; ready = HR can send it; asked = the founder or management asked HR
SalaryState = Literal["open", "ready", "asked", "sent", "agreed", "paid"]
Month = Annotated[date, AfterValidator(lambda d: d.replace(day=1))]
Ids = Annotated[list[int], Field(min_length=1, max_length=500)]
Amount = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2)]
MoreThanNothing = Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=2)]
Text = Annotated[str, Field(min_length=3, max_length=500)]


# ---------- what is shown ----------
class SalaryDetail(OutModel):
    day: date | None
    text: str


class SalaryLineOut(OutModel):
    key: str
    kind: Literal["base", "leave", "absent", "late", "add", "deduct", "tax", "correction", "carry"]
    name: str
    amount: float  # below 0 = taken away
    note: str | None
    details: list[SalaryDetail]  # the days or classes behind it


class SalaryOpenQuestion(OutModel):
    kind: Literal["no_amount", "other_kind", "asked", "time_request", "scan", "leave", "class", "choose"]
    text: str
    days: list[date]
    must: bool  # must be answered first; the others can be sent as they are


class SalaryTeacher(OutModel):
    id: int
    full_name: str


class SalaryChoice(OutModel):
    """A class of two teachers, whose attendance the admin took."""

    offering_id: int
    for_day: date
    day: date
    text: str
    teachers: list[SalaryTeacher]
    teacher_id: int | None


class SalaryQuestionOut(OutModel):
    id: int
    of_employee: bool
    question: str
    asked_by: str
    asked_at: datetime
    answer: str | None
    answered_by: str | None
    answered_at: datetime | None


class SalaryPerson(OutModel):
    """One person in one month."""

    employee: UserBrief
    kind: EmployeeKind
    position: str | None
    department: str | None
    slip_id: int | None
    month: date
    state: SalaryState
    pay_kind: PayKind | None
    lines: list[SalaryLineOut]
    tax: float
    total: float
    carry: float  # below 0: this part goes to a later month
    open: list[SalaryOpenQuestion]
    special: list[str]  # the founder looks at these first
    choices: list[SalaryChoice]
    questions: list[SalaryQuestionOut]
    sent_by: str | None
    sent_at: datetime | None
    agreed_by: str | None
    agreed_at: datetime | None
    paid_on: date | None
    may_send: bool = False
    may_take_back: bool = False
    may_pay: bool = False
    may_undo_paid: bool = False
    may_agree: bool = False
    why_not_agree: str | None = None
    may_undo_agree: bool = False


class SalaryMonthOut(OutModel):
    month: date
    over: bool  # only then the month can be sent
    people: list[SalaryPerson]
    may_prepare: bool
    may_download: bool


class SalaryApprovalMonth(OutModel):
    month: date
    people: list[SalaryPerson]  # the special cases first


class SalaryAsked(OutModel):
    """A question of an employee about the own salary."""

    employee: UserBrief
    month: date
    question: SalaryQuestionOut
    may_answer: bool


# ---------- the page of one employee ----------
class SalaryRateOut(OutModel):
    subject_id: int
    subject: str
    amount: float


class SalaryTermOut(OutModel):
    id: int
    from_month: date
    pay_kind: PayKind
    amount: float
    rates: list[SalaryRateOut]
    may_delete: bool


class SalaryFixedOut(OutModel):
    id: int
    kind: LineKind
    name: str
    amount: float
    first_month: date
    last_month: date | None
    may_delete: bool  # not any more when it is in a salary that was sent


class SalaryAccountOut(OutModel):
    bank: str
    account_name: str
    account_number: str


class SalarySubject(OutModel):
    id: int
    name: str
    code: str


class EmployeeSalaryOut(OutModel):
    employee: UserBrief
    pay_kind: PayKind  # what fits this person now
    terms: list[SalaryTermOut]  # the last one first
    fixed: list[SalaryFixedOut]
    account: SalaryAccountOut | None
    shows_account: bool  # management does not see it
    months: list[SalaryPerson]  # the last one first
    sent_until: date | None  # a change up to this month gives a correction
    subjects: list[SalarySubject]
    why_not_change: str | None


class MySalaryOut(OutModel):
    account: SalaryAccountOut | None
    months: list[SalaryPerson]  # only what is paid


# ---------- what is sent ----------
class RateIn(InModel):
    subject_id: int
    amount: Amount


class TermIn(InModel):
    from_month: Month
    amount: Amount
    rates: list[RateIn] = Field(default_factory=list, max_length=50)


class AccountIn(InModel):
    bank: str = Field(min_length=2, max_length=100)
    account_name: str = Field(min_length=2, max_length=150)
    account_number: str = Field(min_length=4, max_length=40, pattern=r"^[0-9A-Za-z][0-9A-Za-z \-]*$")


class FixedIn(InModel):
    """A line for one person or for many at once."""

    user_ids: Ids
    kind: LineKind
    name: str = Field(min_length=2, max_length=80)
    amount: MoreThanNothing
    first_month: Month
    last_month: Month | None = None


class FixedUpdate(InModel):
    name: str | None = Field(default=None, min_length=2, max_length=80)
    amount: MoreThanNothing | None = None
    last_month: Month | None = None  # sent as null: every month again


class SendIn(InModel):
    month: Month
    user_ids: Ids
    total: Decimal  # what the page shows; another one = the numbers changed in between
    anyway: bool = False  # also with open questions


class SlipsIn(InModel):
    slip_ids: Ids


class AgreeIn(SlipsIn):
    total: Decimal


class PaidIn(SlipsIn):
    paid_on: date


class UndoPaidIn(SlipsIn):
    reason: Text


class AskIn(InModel):
    question: Text


class AnswerIn(InModel):
    answer: Annotated[str, Field(min_length=2, max_length=500)]


class ChooseTeacherIn(InModel):
    offering_id: int
    for_day: date
    teacher_id: int

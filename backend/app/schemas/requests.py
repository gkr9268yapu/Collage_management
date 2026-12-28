"""Requests of students (Stage 12b)."""
from datetime import date, datetime
from typing import Literal

from pydantic import Field

from app.schemas.assignments import FileOut
from app.schemas.common import InModel, OutModel, SectionBrief, StudyStatus
from app.schemas.students import BreaksOut

RequestKind = Literal["leave", "section_change", "study_break", "come_back"]
TakesEffect = Literal["next_session", "now"]
MarksRule = Literal["by_week", "attendance_only"]
RequestStatus = Literal["waiting", "with_office", "approved", "refused", "taken_back"]


class RequestClass(OutModel):
    offering_id: int
    subject: str
    section: str


class RequestOut(OutModel):
    id: int
    kind: RequestKind
    status: RequestStatus
    reason: str
    first_day: date  # study_break: the first day; come_back: the day the student wants to come back
    last_day: date  # study_break: the day the student wants to come back
    whole_days: bool
    classes: list[RequestClass]  # only when whole_days is false
    sent_at: datetime
    sent_late: bool
    file: FileOut | None
    answer: str | None
    answered_at: datetime | None
    from_section: str | None
    to_section: str | None  # None = the student left it to the college
    takes_effect: TakesEffect | None
    by_office: bool  # the admin asked for the student
    advice: str | None  # what the admin wrote when sending it on
    started: bool  # the section was changed, or the study break has begun


class MyRequestsOut(OutModel):
    requests: list[RequestOut]  # newest first
    may_ask: list[RequestKind]
    sections: list[SectionBrief]  # to choose from for a section change
    max_break_days: int | None  # None = no limit
    today: date
    earliest: date  # the first day a leave can be asked for


class RequestStudent(OutModel):
    id: int
    login_id: str
    full_name: str
    photo_id: int | None
    program: str
    section: str | None
    study_status: StudyStatus


class AdminRequestOut(RequestOut):
    student: RequestStudent
    asked_by: str | None  # the admin, when the student did not ask themself
    checked_by: str | None  # the admin who sent it on
    checked_at: datetime | None
    to_section_id: int | None
    marks_rule: MarksRule | None
    breaks: BreaksOut | None  # study_break: the record of the student (3.5)
    why_not: str | None  # why the person who looks can't answer it now
    answered_by: str | None
    change_id: int | None  # the line of the change history with the answer: there it can be reverted


class ComingRequest(OutModel):
    """A request that is still with the admin. The founder and management see that it came, not the reason or a file."""

    id: int
    kind: RequestKind
    student: RequestStudent
    sent_at: datetime
    first_day: date
    last_day: date
    from_section: str | None
    to_section: str | None


class ApprovalsBoardOut(OutModel):
    """For Home of the founder and of management with this right. The lists are short; the page Approvals has all."""

    waiting: list[AdminRequestOut]  # what I can answer
    waiting_total: int
    for_others: int  # checked too, but somebody else must answer
    with_admin: list[ComingRequest]
    with_admin_total: int
    answered: list[AdminRequestOut]  # the last answer first


class DecisionIn(InModel):
    approve: bool
    answer: str | None = Field(None, max_length=500)  # what the student reads; a refusal needs it
    section_id: int | None = None  # come_back: the section the student comes back to


class SectionChangeIn(InModel):
    section_id: int | None = None
    reason: str = Field(min_length=1, max_length=1000)


class StudyBreakIn(InModel):
    first_day: date
    back_on: date
    reason: str = Field(min_length=1, max_length=1000)


class ComeBackIn(InModel):
    back_on: date
    reason: str = Field(min_length=1, max_length=1000)


class SendOnIn(InModel):
    """The admin has checked it (9.6). A section change also needs the section, and from when."""

    advice: str | None = Field(None, max_length=500)
    section_id: int | None = None
    takes_effect: TakesEffect | None = None
    marks_rule: MarksRule | None = None  # only with "now"


class AskForIn(SendOnIn):
    """The admin asks for a student (3.1). It goes straight to the founder and management."""

    student_id: int
    kind: Literal["section_change", "study_break"]
    reason: str = Field(min_length=1, max_length=1000)
    first_day: date | None = None  # study_break
    back_on: date | None = None


class MovedMark(OutModel):
    what: str
    old: float
    old_max: float
    new: float
    new_max: float


class SectionMove(OutModel):
    """What happens with one class of the student."""

    subject: str
    session: str
    planned: bool  # it has not started: it always changes. Else only with "now"
    from_section: str
    moves: bool  # False: the new section does not have this subject, so the student stays in this class
    attendance_days: int
    marks: list[MovedMark]  # with "by_week"
    left: list[str]  # work that can't go along, and why
    to_type: list[str]  # closed work of the new class without a mark: the new teacher types it


class SectionMoves(OutModel):
    to_section: str
    classes: list[SectionMove]
    also: list[str]  # classes the new section has and the student does not: the admin adds them by hand

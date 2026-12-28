"""Requests of students (Stage 12b)."""
from datetime import date, datetime
from typing import Literal

from pydantic import Field

from app.schemas.assignments import FileOut
from app.schemas.common import InModel, OutModel, StudyStatus

RequestKind = Literal["leave", "section_change", "study_break"]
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
    first_day: date
    last_day: date
    whole_days: bool
    classes: list[RequestClass]  # only when whole_days is false
    sent_at: datetime
    sent_late: bool
    file: FileOut | None
    answer: str | None
    answered_at: datetime | None


class MyRequestsOut(OutModel):
    requests: list[RequestOut]  # newest first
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
    answered_by: str | None
    change_id: int | None  # the line of the change history with the answer: there it can be reverted


class DecisionIn(InModel):
    approve: bool
    answer: str | None = Field(None, max_length=500)  # what the student reads; a refusal needs it

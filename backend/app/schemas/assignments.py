"""Request/response shapes for assignments, DQ (discussion questions) and submissions.

Times: the app sends ISO times with a time zone; the server stores and returns UTC
without a time zone (like every other time in this API)."""
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import Field, model_validator

from app.schemas.common import Correction, InModel, OutModel, StudyStatus

Kind = Literal["assignment", "discussion"]  # discussion = DQ (class forum)
SubmissionStatus = Literal["missing", "submitted", "late", "graded"]


class RulesOut(OutModel):
    """The weekly plan and late rule (from settings), shown in the app."""

    assignments_per_week: int
    dq_per_week_min: int
    dq_per_week_max: int
    late_penalty_percent: float
    late_days: int


class AssignmentIn(InModel):
    kind: Kind
    week_no: int = Field(ge=1, le=52)
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=20000)
    max_marks: Decimal = Field(gt=0, le=1000, decimal_places=2)
    due_at: datetime | None = None
    end_at: datetime | None = None  # empty = due date + late_days (setting)
    questions: list[str] = Field(default_factory=list, max_length=50)
    publish: bool = False  # False = draft, students can't see it

    @model_validator(mode="after")
    def check(self):
        if self.end_at and not self.due_at:
            raise ValueError("Set a due date before the end date")
        if self.end_at and self.due_at and self.end_at < self.due_at:
            raise ValueError("The end date can't be before the due date")
        if any(not q.strip() or len(q) > 5000 for q in self.questions):
            raise ValueError("Each question needs text (at most 5000 characters)")
        return self


class AssignmentUpdate(AssignmentIn):
    publish: bool | None = None  # None = leave as it is


class FileOut(OutModel):
    id: int
    name: str
    mime_type: str
    size_bytes: int


class PersonOut(OutModel):
    id: int
    login_id: str
    full_name: str
    role: str
    photo_id: int | None = None


class Counts(OutModel):
    """For teachers/admin: how the class is doing on one assignment."""

    students: int
    submitted: int  # on time or late
    late: int
    graded: int


class Result(OutModel):
    """The marks of one submission. final = given minus the late penalty (unless removed)."""

    status: SubmissionStatus
    submitted_at: datetime | None = None
    late_days: int = 0
    marks: float | None = None  # what the teacher gave
    penalty_percent: float = 0  # e.g. 20 for 2 days late
    penalty_waived: bool = False
    waive_reason: str | None = None
    final_marks: float | None = None
    feedback: str | None = None
    outside_app: bool = False  # mark typed for work sent outside the app (no late penalty)
    correction: Correction | None = None  # only for teachers and the admin
    returned: bool = False  # given back: the student may hand in again
    return_note: str | None = None


class AssignmentOut(OutModel):
    id: int
    offering_id: int
    kind: Kind
    week_no: int
    title: str
    description: str | None
    max_marks: float
    due_at: datetime | None
    end_at: datetime | None
    published: bool
    questions: list[str]
    now: datetime  # the server's time (UTC), so the app can say "2 days late"
    open: bool  # can students still submit?
    penalty_per_day: float  # % of the given mark cut per late day (setting)
    counts: Counts | None = None  # teachers / admin
    mine: Result | None = None  # students


class ReplyIn(InModel):
    body: str = Field(min_length=1, max_length=5000)


class ReplyOut(OutModel):
    id: int
    submission_id: int
    author: PersonOut
    body: str
    created_at: datetime
    removed: bool = False  # I removed my own reply: only I still see it, and can put it back


class GiveBackIn(InModel):
    note: str | None = Field(default=None, max_length=500)  # for the student, e.g. "This is the wrong file"


class VersionOut(OutModel):
    """What I had handed in before."""

    id: int
    answer_text: str | None
    answer_format: list[dict] | None
    files: list[FileOut]
    submitted_at: datetime


class SubmissionOut(OutModel):
    id: int
    assignment_id: int
    student: PersonOut
    answer_text: str | None
    answer_format: list[dict] | None = None  # the same text with its formatting; None = plain
    files: list[FileOut]
    result: Result
    replies: list[ReplyOut] = []  # replies under this answer (DQ)
    replies_written: list[ReplyOut] = []  # replies this student wrote to classmates (DQ; teachers)
    can_change: bool = False  # the student who wrote it: may I hand in again now?
    versions: list[VersionOut] = []  # only for the student who wrote it, the newest first


class RosterRow(OutModel):
    """One student on the teacher's submissions list (with or without a submission)."""

    student: PersonOut
    enrolled: bool
    study_status: StudyStatus = "studying"
    submission_id: int | None
    result: Result


class GradeIn(InModel):
    marks: Decimal = Field(ge=0, le=1000, decimal_places=2)
    feedback: str | None = Field(default=None, max_length=5000)
    waive_penalty: bool = False  # remove the late penalty for a genuine reason
    waive_reason: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def reason_needed(self):
        if self.waive_penalty and not (self.waive_reason or "").strip():
            raise ValueError("Write the reason for removing the late penalty")
        return self


class DueSoonOut(OutModel):
    """Not handed in, and the due date (stage 'due') or the end date (stage 'end') is within 24 hours."""
    assignment_id: int
    offering_id: int
    subject_code: str
    title: str
    kind: str
    stage: str
    deadline: datetime

"""The pages Inquiries and Applications (Stage 14)."""
from datetime import date, datetime
from typing import Literal

from pydantic import Field

from app.schemas.common import InModel, OutModel, ProgramBrief
from app.schemas.students import DetailGroup

ApplicantStatus = Literal["asked", "not_coming", "applied", "accepted", "refused"]
LeftWhy = Literal["other_college", "too_expensive", "too_far", "other"]
NAME = Field(min_length=1, max_length=150)


# ---------- what the forms need ----------
class SessionChoice(OutModel):
    id: int
    name: str
    open: bool  # planned or current: a new person can choose it


class ApplicantChoices(OutModel):
    programs: list[ProgramBrief]
    sessions: list[SessionChoice]  # the newest first
    next_session_id: int | None  # the first one that has not begun
    provinces: dict[str, list[str]]  # province: its districts


# ---------- both pages ----------
class ApplicantIn(InModel):
    full_name: str = NAME
    phone: str = Field(min_length=5, max_length=30)
    program_id: int
    gender: str | None = Field(None, max_length=10)
    province: str | None = Field(None, max_length=80)
    district: str | None = Field(None, max_length=80)
    academic_session_id: int | None = None
    wish: str | None = Field(None, max_length=200)
    same_phone_ok: bool = False  # True = the page showed who has the same number, and it is another person


class StepsOut(OutModel):
    """How far the people of the chosen session and program came."""

    asked: int  # everybody
    direct: int  # of them: came to admission without an inquiry
    open: int  # asked, and not decided yet
    not_coming: int
    applied: int  # everybody who went to admission
    waiting: int
    refused: int
    accepted: int
    no_section: int  # accepted, and the admin has not chosen a section yet
    no_login: int  # has a section, and Enrollment has not made the login yet
    enrolled: int  # has a login


class NoteOut(OutModel):
    id: int
    text: str
    by: str
    at: datetime


# ---------- inquiries ----------
class InquiryIn(ApplicantIn):
    how: Literal["phone", "college"] | None = None


class InquiryCreate(InquiryIn):
    note: str | None = Field(None, max_length=1000)  # what they asked
    next_call: date | None = None


class CallNoteIn(InModel):
    text: str | None = Field(None, max_length=1000)  # empty = only another day
    next_call: date | None  # null = no call is planned


class NoteTextIn(InModel):
    text: str = Field(min_length=1, max_length=1000)


class NotComingIn(InModel):
    why: LeftWhy
    text: str | None = Field(None, max_length=300)  # a must with "other"


class InquiryRow(OutModel):
    id: int
    full_name: str
    phone: str
    program: str
    place: str | None
    status: ApplicantStatus
    asked_on: date
    next_call: date | None


class InquiryOut(InquiryRow):
    program_id: int
    gender: str | None
    province: str | None
    district: str | None
    academic_session_id: int | None
    session: str | None
    wish: str | None
    how: Literal["phone", "college"] | None
    left_why: LeftWhy | None
    left_text: str | None
    applied_at: datetime | None
    notes: list[NoteOut]  # the newest first
    can_take_back: bool  # admission has not started yet
    can_delete: bool


class InquiriesOut(OutModel):
    today: date
    call_today: int
    later: int
    all: int
    steps: StepsOut
    total: int  # of the list that is shown, all pages together
    inquiries: list[InquiryRow]


# ---------- applications ----------
class ApplicationIn(InModel):
    full_name: str = NAME
    program_id: int
    academic_session_id: int | None = None
    wish: str | None = Field(None, max_length=200)
    details: dict[str, str | None] = Field({}, max_length=100)  # only the ones to change; null or "" empties it


class RightIn(InModel):
    right: bool


class AskedIn(InModel):
    asked: bool


class ReasonIn(InModel):
    reason: str = Field(min_length=1, max_length=500)


class ApplicantFile(OutModel):
    id: int  # of the paper, not of the file: /applications/{person}/documents/{id}/file
    name: str
    mime_type: str
    size_bytes: int
    right: bool
    checked_by: str | None
    removed_at: datetime | None


class PaperOut(OutModel):
    """One line of the list: "Citizenship copy" with its files."""

    kind_id: int
    name: str
    needed: bool  # False = the admin took it off the list, but this person has a file of it
    right: bool  # it has a file, and all its files are ticked
    files: list[ApplicantFile]


class ApplicationRow(OutModel):
    id: int
    full_name: str
    program: str
    applied_at: datetime
    status: ApplicantStatus
    missing: int  # papers without a file
    unchecked: int  # papers with a file that are not ticked
    papers_asked: bool


class ApplicationOut(ApplicationRow):
    program_id: int
    phone: str
    asked_on: date
    academic_session_id: int | None
    session: str | None
    wish: str | None
    direct: bool
    notes: list[NoteOut]
    papers: list[PaperOut]
    removed: list[ApplicantFile]  # can be put back
    removed_from: dict[int, str]  # id of a removed file: the paper it belongs to
    details: list[DetailGroup]
    answer: str | None  # refused: why. applied: why the answer was taken back
    answered_by: str | None
    answered_at: datetime | None
    can_delete: bool
    is_student: bool  # the admin chose a section: the details are in the record of the student now


class ApplicationsOut(OutModel):
    waiting: int
    accepted: int
    refused: int
    steps: StepsOut
    total: int
    applications: list[ApplicationRow]


# ---------- the page Results ----------
class ResultRow(OutModel):
    session: str | None  # None = no session was chosen
    program: str
    asked: int
    applied: int
    accepted: int
    enrolled: int


# ---------- the list of papers (College settings) ----------
class DocumentKindIn(InModel):
    id: int | None = None  # None = new
    name: str = Field(min_length=2, max_length=80)


class DocumentKindsIn(InModel):
    kinds: list[DocumentKindIn] = Field(max_length=20)


class DocumentKindOut(OutModel):
    id: int
    name: str

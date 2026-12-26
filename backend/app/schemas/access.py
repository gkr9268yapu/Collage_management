"""The page People and access (Stage 11a)."""
from datetime import datetime
from typing import Literal

from pydantic import Field

from app.schemas.common import InModel, OutModel, ProgramBrief
from app.schemas.people import NAME

Level = Literal["founder", "management", "admin", "head", "numbers", "records", "inquiry", "admission", "enrollment",
                "reception", "hr"]
Right = Literal["see_reports", "see_students", "see_employees", "see_salaries", "see_ratings",
                "decide_leave", "decide_section", "decide_salaries", "decide_access"]
HeadTick = Literal["see", "correct", "teachers", "move"]
Answers = Literal["both", "management"]
TITLE = Field(min_length=1, max_length=100)


class HeadIn(InModel):
    program_id: int
    may: list[HeadTick] = []


class AccessIn(InModel):
    levels: list[Level]
    rights: list[Right] = []  # only for the level management
    head: HeadIn | None = None  # only for the level head


class PersonIn(InModel):
    full_name: str = NAME
    job_title: str = TITLE


class AnswersIn(InModel):
    answered_by: Answers


class HeadOut(OutModel):
    program: ProgramBrief
    may: list[str]


class PersonAccess(OutModel):
    id: int
    login_id: str
    full_name: str
    role: str
    job_title: str | None
    is_active: bool
    must_change_password: bool
    levels: list[str]
    rights: list[str]
    head: HeadOut | None
    email_step: bool  # needs a code by email on a new device (1.25)
    why_not_change: str | None  # why the person who asks can't change this access; None = they can
    why_not_login: str | None  # the same for a new password, and turning the login off and on


class LevelOut(OutModel):
    key: str
    name: str
    why_not: str | None  # why the person who asks can't give it; None = they can


class AccessOut(OutModel):
    people: list[PersonAccess]
    levels: list[LevelOut]
    programs: list[ProgramBrief]
    answered_by: str
    can_choose_answers: bool


class NewPersonOut(OutModel):
    person: PersonAccess
    temporary_password: str
    temporary_password_expires_at: datetime

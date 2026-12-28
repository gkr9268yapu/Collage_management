"""Shared building blocks for request/response shapes."""
from typing import Literal

from pydantic import BaseModel, ConfigDict

Role = Literal["admin", "teacher", "student"]
SessionStatus = Literal["planned", "current", "completed"]
StudyStatus = Literal["studying", "dropped_out", "passed_out", "on_break"]

# Codes and numbers: letters, digits, dot, dash, underscore, slash.
CODE_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._/\-]*$"


class InModel(BaseModel):
    """Base for request bodies: trims spaces, rejects unknown fields."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class OutModel(BaseModel):
    """Base for responses: can be built straight from database objects."""

    model_config = ConfigDict(from_attributes=True)


class ProgramBrief(OutModel):
    id: int
    code: str
    name: str


class SubjectBrief(OutModel):
    id: int
    code: str
    name: str


class SectionBrief(OutModel):
    id: int
    name: str
    batch_year: int | None


class AcademicSessionBrief(OutModel):
    id: int
    name: str
    status: str
    weeks: int = 8


class UserBrief(OutModel):
    id: int
    login_id: str
    full_name: str
    photo_id: int | None = None


class Correction(OutModel):
    """A mark or an attendance that somebody above the teacher set last (rule 1.27)."""

    by: str  # the name
    locked: bool  # True = the person who asks can't change it

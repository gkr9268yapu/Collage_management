"""The page Change history (Stage 11b)."""
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints

ChangeKind = Literal["access", "people", "programs", "sessions", "classes", "enrollments", "grades", "settings",
                     "attendance", "marks", "work", "resources", "notices", "requests", "leave", "times", "salary", "calls", "applicants",
                     "timetable"]


class ChangeLink(BaseModel):
    """The change that reverted this one, or that this one reverts."""

    id: int
    title: str
    actor_name: str
    made_at: datetime


class ChangeOut(BaseModel):
    id: int
    made_at: datetime
    actor_name: str
    level: str  # as what the person did it, in words: Founder, Admin, ...
    kind: ChangeKind
    offering_id: int | None  # the class, when it is the work in a class; None = the office
    title: str
    reason: str | None
    reverted_by: ChangeLink | None


class ChangeField(BaseModel):
    name: str
    old: str | None  # None: the row is new
    new: str | None  # None: the row was deleted


class ChangeItem(BaseModel):
    what: str
    label: str
    action: Literal["added", "changed", "deleted"]
    fields: list[ChangeField]


class ChangeDetail(BaseModel):
    change: ChangeOut
    reverts: ChangeLink | None
    items: list[ChangeItem]  # the first 100
    items_total: int
    can_revert: bool
    why_not: str | None  # why this person can't revert it, or why nobody can
    warnings: list[str]  # to read before reverting
    also: list[ChangeItem]  # what else a revert changes


class RevertIn(BaseModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]

"""Notices (Stage 19): the chat "Notices", writing one, and who has opened it."""
from datetime import date, datetime
from typing import Literal

from pydantic import Field

from app.schemas.assignments import FileOut, PersonOut
from app.schemas.common import InModel, OutModel

Audience = Literal["all", "programs", "sections", "subjects", "classes"]


class NoticeOut(OutModel):
    id: int
    body: str
    file: FileOut | None
    event_date: date | None  # stands on Home until this day is over
    sent_to: str  # "Everybody", "BIT-N", "Information Technology (IT101)"
    writer: PersonOut
    as_admin: bool  # False: a teacher, for the own classes
    created_at: datetime
    changed_at: datetime | None
    is_new: bool  # I have not opened it yet
    can_change: bool  # change and remove
    people: int | None  # how many got it; only for the writer and the admin
    opened: int | None


class NoticesPage(OutModel):
    notices: list[NoticeOut]  # newest first
    has_more: bool  # older ones exist: ask again with before=<last id>
    can_write: Literal["college", "classes"] | None  # the admin: everybody; a teacher: the own classes


class NoticesChat(OutModel):
    """The line "Notices" on top of the chats."""

    unread: int
    last_text: str | None
    last_at: datetime | None
    can_write: Literal["college", "classes"] | None


class Choice(OutModel):
    id: int
    name: str
    program_id: int | None  # to show only the ones of one program


class NoticeChoices(OutModel):
    """To whom I may write. A teacher gets only `classes`."""

    programs: list[Choice]
    sections: list[Choice]
    subjects: list[Choice]
    classes: list[Choice]


class AudienceIn(InModel):
    audience: Audience
    ids: list[int] = Field([], max_length=300)
    with_staff: bool = False  # only for "all": HR, Reception and the others too


class NoticeCount(OutModel):
    students: int
    teachers: int
    others: int


class NoticeEdit(InModel):
    body: str = Field(max_length=4000)
    event_date: date | None = None


class NoticesOpened(InModel):
    ids: list[int] = Field(max_length=200)


class NoticeReader(OutModel):
    person: PersonOut
    opened_at: datetime | None


class NoticeReaders(OutModel):
    opened: list[NoticeReader]
    not_opened: list[NoticeReader]


class ComingUp(OutModel):
    """A notice with a date, on Home."""

    id: int
    text: str
    event_date: date
    sent_to: str

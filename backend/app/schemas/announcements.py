"""Announcements (Stage 7): class chats, messages, files and polls."""
from datetime import datetime

from pydantic import Field, field_validator

from app.schemas.academics import OfferingOut
from app.schemas.assignments import FileOut, PersonOut
from app.schemas.common import InModel, OutModel


class LastMessage(OutModel):
    sender: str
    preview: str  # "Exam on Friday", "📎 notes.pdf", "📊 Poll: ..."
    at: datetime


class ChatOut(OutModel):
    offering: OfferingOut
    unread: int
    last_message: LastMessage | None
    can_post: bool  # False once the session is no longer current


class PollOptionOut(OutModel):
    id: int
    text: str
    votes: int


class PollOut(OutModel):
    id: int
    question: str
    allow_multiple: bool
    closes_at: datetime | None
    is_open: bool
    options: list[PollOptionOut]
    voters: int  # how many students voted
    my_votes: list[int]  # the option ids I picked (students)
    can_vote: bool


class MessageOut(OutModel):
    id: int
    offering_id: int
    sender: PersonOut
    type: str  # text / file / image / poll
    body: str | None  # None when removed
    file: FileOut | None
    poll: PollOut | None
    created_at: datetime
    removed: bool
    removed_by: str | None  # "Sita Sharma" / "the admin"
    can_delete: bool


class MessagesPage(OutModel):
    messages: list[MessageOut]  # oldest first
    has_more: bool  # older messages exist (ask again with before=<first id>)
    can_post: bool
    can_poll: bool
    read_only_reason: str | None


class PollIn(InModel):
    question: str = Field(min_length=1, max_length=500)
    options: list[str] = Field(min_length=2, max_length=10)
    allow_multiple: bool = False
    closes_at: datetime | None = None

    @field_validator("question")
    @classmethod
    def _question(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Write the question")
        return v.strip()

    @field_validator("options")
    @classmethod
    def _options(cls, v: list[str]) -> list[str]:
        cleaned = [o.strip() for o in v]
        if any(not o for o in cleaned):
            raise ValueError("Options cannot be empty")
        if any(len(o) > 200 for o in cleaned):
            raise ValueError("An option can be at most 200 characters")
        if len({o.lower() for o in cleaned}) != len(cleaned):
            raise ValueError("Two options are the same")
        return cleaned


class VoteIn(InModel):
    option_ids: list[int] = Field(min_length=1, max_length=10)


class ReadIn(InModel):
    last_message_id: int


class VoterOut(OutModel):
    option_id: int
    text: str
    students: list[PersonOut]

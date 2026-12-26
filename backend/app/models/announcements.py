"""Announcements (Stage 7): one chat per class (subject + section + session), with files,
photos and polls. The tables messages/polls/poll_options/poll_votes come from docs/schema.sql;
chat_reads (who has read up to which message) from migration 0008; message_hides from 0023."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, FetchedValue, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.assignments import StoredFile
from app.models.base import Base
from app.models.users import User


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    class_offering_id: Mapped[int] = mapped_column(ForeignKey("class_offerings.id"))
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    type: Mapped[str] = mapped_column(String(10))  # text / file / image / poll
    body: Mapped[str | None] = mapped_column(Text)  # the text, or a file's caption
    file_id: Mapped[int | None] = mapped_column(ForeignKey("files.id"))
    deleted_at: Mapped[datetime | None]  # removed: the message stays, its content is hidden
    deleted_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime] = mapped_column(server_default=FetchedValue(), server_onupdate=FetchedValue())

    sender: Mapped[User] = relationship(lazy="joined", foreign_keys=[sender_id])
    remover: Mapped[User | None] = relationship(lazy="joined", foreign_keys=[deleted_by])
    file: Mapped[StoredFile | None] = relationship(lazy="joined")
    poll: Mapped[Poll | None] = relationship(lazy="selectin", back_populates="message")


class Poll(Base):
    __tablename__ = "polls"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id"))
    question: Mapped[str] = mapped_column(String(500))
    allow_multiple: Mapped[bool]
    closes_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())

    message: Mapped[Message] = relationship(back_populates="poll")
    options: Mapped[list[PollOption]] = relationship(lazy="selectin", order_by="PollOption.sort_order",
                                                     cascade="all, delete-orphan")
    votes: Mapped[list[PollVote]] = relationship(lazy="selectin", cascade="all, delete-orphan")


class PollOption(Base):
    __tablename__ = "poll_options"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    poll_id: Mapped[int] = mapped_column(ForeignKey("polls.id"))
    option_text: Mapped[str] = mapped_column(String(200))
    sort_order: Mapped[int]


class PollVote(Base):
    __tablename__ = "poll_votes"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    poll_id: Mapped[int] = mapped_column(ForeignKey("polls.id"))
    poll_option_id: Mapped[int] = mapped_column(ForeignKey("poll_options.id"))
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    voted_at: Mapped[datetime]

    student: Mapped[User] = relationship(lazy="joined")


class MessageHide(Base):
    """"Remove for me": this person does not see this message any more."""

    __tablename__ = "message_hides"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("messages.id"), primary_key=True)


class ChatRead(Base):
    """How far a user has read a class chat (for the "3 new" badge)."""

    __tablename__ = "chat_reads"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    class_offering_id: Mapped[int] = mapped_column(ForeignKey("class_offerings.id"), primary_key=True)
    last_read_message_id: Mapped[int] = mapped_column(BigInteger)
    updated_at: Mapped[datetime] = mapped_column(server_default=FetchedValue(), server_onupdate=FetchedValue())

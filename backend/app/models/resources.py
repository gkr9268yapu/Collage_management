"""Resources: the documents and links of a class. A row has either a file or a url, never both.
And what the class does with them (Stage 19): who opened one, the emojis, and the questions with their answers."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, FetchedValue, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.assignments import StoredFile
from app.models.base import Base
from app.models.users import User


class Resource(Base):
    __tablename__ = "resources"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    class_offering_id: Mapped[int] = mapped_column(ForeignKey("class_offerings.id"))
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(String(500))
    file_id: Mapped[int | None] = mapped_column(ForeignKey("files.id"))
    url: Mapped[str | None] = mapped_column(String(2000))
    added_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime]
    removed_at: Mapped[datetime | None]  # the row stays, so its questions come back with it
    reminded_at: Mapped[datetime | None]  # the students who had not opened it were reminded
    updated_at: Mapped[datetime] = mapped_column(server_default=FetchedValue(), server_onupdate=FetchedValue())

    file: Mapped[StoredFile | None] = relationship(lazy="joined")


class ResourceView(Base):
    """A student opened it. "Opened", not "read": the system can't know that."""

    __tablename__ = "resource_views"

    resource_id: Mapped[int] = mapped_column(ForeignKey("resources.id"), primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    first_at: Mapped[datetime]
    last_at: Mapped[datetime]


class ResourceReaction(Base):
    __tablename__ = "resource_reactions"

    resource_id: Mapped[int] = mapped_column(ForeignKey("resources.id"), primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    emoji: Mapped[str] = mapped_column(String(10))  # like / heart / idea / thanks / wow / think


class ResourceQuestion(Base):
    """A question (answer_to is empty) or an answer to one."""

    __tablename__ = "resource_questions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    resource_id: Mapped[int] = mapped_column(ForeignKey("resources.id"))
    answer_to: Mapped[int | None] = mapped_column(ForeignKey("resource_questions.id"))
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(String(1000))
    is_right: Mapped[bool] = mapped_column(default=False)  # the teacher marked this answer as right
    created_at: Mapped[datetime]
    changed_at: Mapped[datetime | None]
    removed_at: Mapped[datetime | None]
    removed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))

    author: Mapped[User] = relationship(lazy="joined", foreign_keys=[author_id])

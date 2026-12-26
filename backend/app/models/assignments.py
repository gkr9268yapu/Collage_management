"""Assignments and DQ (discussion questions), their questions, students' submissions,
uploaded files and the DQ forum replies. Earlier versions of handed-in work are kept too."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import BigInteger, Column, FetchedValue, ForeignKey, Numeric, String, Table, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin
from app.models.users import User

submission_files = Table(
    "submission_files",
    Base.metadata,
    Column("submission_id", ForeignKey("submissions.id"), primary_key=True),
    Column("file_id", ForeignKey("files.id"), primary_key=True),
)

version_files = Table(
    "submission_version_files",
    Base.metadata,
    Column("version_id", ForeignKey("submission_versions.id"), primary_key=True),
    Column("file_id", ForeignKey("files.id"), primary_key=True),
)


class StoredFile(Base):
    """A file saved in backend/uploads/ (storage_path is relative to that folder)."""

    __tablename__ = "files"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    storage_path: Mapped[str] = mapped_column(String(500))
    original_name: Mapped[str] = mapped_column(String(255))
    mime_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())
    unused_since: Mapped[datetime | None]  # nothing shows it any more; deleted later (services/files.py)


class Assignment(TimestampMixin, Base):
    __tablename__ = "assignments"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    class_offering_id: Mapped[int] = mapped_column(ForeignKey("class_offerings.id"))
    component_id: Mapped[int | None] = mapped_column(BigInteger)  # used in Stage 5b (grades)
    week_no: Mapped[int]
    kind: Mapped[str] = mapped_column(String(12))  # assignment / discussion
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    max_marks: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    due_at: Mapped[datetime | None]
    end_at: Mapped[datetime | None]
    published_at: Mapped[datetime | None]  # None = draft, students can't see it
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))

    questions: Mapped[list[AssignmentQuestion]] = relationship(
        lazy="selectin", order_by="AssignmentQuestion.order_no", cascade="all, delete-orphan"
    )


class AssignmentQuestion(Base):
    __tablename__ = "assignment_questions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    assignment_id: Mapped[int] = mapped_column(ForeignKey("assignments.id"))
    order_no: Mapped[int]
    question_text: Mapped[str] = mapped_column(Text)


class Submission(TimestampMixin, Base):
    """A student's answer (for a DQ: their forum post)."""

    __tablename__ = "submissions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    assignment_id: Mapped[int] = mapped_column(ForeignKey("assignments.id"))
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    answer_text: Mapped[str | None] = mapped_column(Text)  # the plain words
    answer_format: Mapped[str | None] = mapped_column(Text)  # the same with bold, lists... (services/rich_text.py)
    outside_app: Mapped[bool] = mapped_column(server_default=FetchedValue())  # mark typed for work sent elsewhere
    submitted_at: Mapped[datetime]
    status: Mapped[str] = mapped_column(String(10))  # submitted / late / graded
    marks: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))  # what the teacher gave
    penalty_waived: Mapped[bool] = mapped_column(server_default=FetchedValue())
    waive_reason: Mapped[str | None] = mapped_column(String(255))
    waived_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    feedback: Mapped[str | None] = mapped_column(Text)
    graded_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    graded_at: Mapped[datetime | None]
    corrected_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))  # who corrected the teacher (1.27)
    returned_at: Mapped[datetime | None]  # given back: the student may hand in again
    returned_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    return_note: Mapped[str | None] = mapped_column(String(500))

    student: Mapped[User] = relationship(lazy="joined", foreign_keys=[student_id])
    files: Mapped[list[StoredFile]] = relationship(secondary=submission_files, lazy="selectin")
    replies: Mapped[list[DiscussionReply]] = relationship(
        lazy="selectin", order_by="DiscussionReply.id", back_populates="submission"
    )


class SubmissionVersion(Base):
    """What a student had handed in before they handed in again. Only the student sees it, and can put it back."""

    __tablename__ = "submission_versions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    submission_id: Mapped[int] = mapped_column(ForeignKey("submissions.id"))
    answer_text: Mapped[str | None] = mapped_column(Text)
    answer_format: Mapped[str | None] = mapped_column(Text)
    submitted_at: Mapped[datetime]
    replaced_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())
    last_change_id: Mapped[int | None] = mapped_column(BigInteger)  # changes up to here belong to this older version

    files: Mapped[list[StoredFile]] = relationship(secondary=version_files, lazy="selectin")


class DiscussionReply(TimestampMixin, Base):
    __tablename__ = "discussion_replies"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    submission_id: Mapped[int] = mapped_column(ForeignKey("submissions.id"))
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    body: Mapped[str] = mapped_column(Text)
    deleted_at: Mapped[datetime | None]
    deleted_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))  # only this person puts it back

    author: Mapped[User] = relationship(lazy="joined", foreign_keys=[author_id])
    submission: Mapped[Submission] = relationship(back_populates="replies")


class ReminderSent(Base):
    """A "not submitted" reminder that was already sent (kind: 'due' or 'end')."""

    __tablename__ = "reminders_sent"

    assignment_id: Mapped[int] = mapped_column(ForeignKey("assignments.id"), primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    kind: Mapped[str] = mapped_column(String(3), primary_key=True)
    sent_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())

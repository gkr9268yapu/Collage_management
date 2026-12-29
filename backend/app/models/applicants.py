"""A person on the way to the college, from the first question to the answer (Stage 14).
The rules are in app/services/applicants.py (all), inquiries.py and applications.py."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import JSON, BigInteger, Date, FetchedValue, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.academics import AcademicSession, Program
from app.models.assignments import StoredFile
from app.models.base import Base, TimestampMixin
from app.models.users import User


class DocumentKind(TimestampMixin, Base):
    """A paper that every application needs, like "Citizenship copy". The admin changes the list."""

    __tablename__ = "document_kinds"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    sort_order: Mapped[int]
    is_active: Mapped[bool] = mapped_column(server_default=FetchedValue())  # False = taken off the list, but files belong to it


class Applicant(TimestampMixin, Base):
    __tablename__ = "applicants"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    full_name: Mapped[str] = mapped_column(String(150))
    phone: Mapped[str] = mapped_column(String(30))
    phone_key: Mapped[str] = mapped_column(String(30))  # only its digits, without 977: to find the same number again
    gender: Mapped[str | None] = mapped_column(String(10))
    province: Mapped[str | None] = mapped_column(String(80))
    district: Mapped[str | None] = mapped_column(String(80))
    program_id: Mapped[int] = mapped_column(ForeignKey("programs.id"))
    academic_session_id: Mapped[int | None] = mapped_column(ForeignKey("academic_sessions.id"))  # wants to start in this one
    wish: Mapped[str | None] = mapped_column(String(200))  # "morning classes"
    how: Mapped[str | None] = mapped_column(String(7))  # asked by phone / at the college
    direct: Mapped[bool] = mapped_column(server_default=FetchedValue())  # came to admission without an inquiry
    asked_on: Mapped[date] = mapped_column(Date)
    next_call: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(10))  # asked / not_coming / applied / accepted / refused
    left_why: Mapped[str | None] = mapped_column(String(13))  # not_coming: other_college / too_expensive / too_far / other
    left_text: Mapped[str | None] = mapped_column(String(300))
    applied_at: Mapped[datetime | None]
    papers_asked_at: Mapped[datetime | None]  # somebody told the person which papers are missing
    answer: Mapped[str | None] = mapped_column(String(500))  # why refused, or why the answer was taken back
    answered_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    answered_at: Mapped[datetime | None]
    details: Mapped[dict] = mapped_column(JSON)  # {key: text} of app/core/student_fields.py; later the record of the student
    student_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))  # the admin chose a section: now a student
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))

    program: Mapped[Program] = relationship(lazy="joined")
    session: Mapped[AcademicSession | None] = relationship(lazy="joined")
    notes: Mapped[list[ApplicantNote]] = relationship(lazy="select", order_by="ApplicantNote.id.desc()", passive_deletes="all")
    documents: Mapped[list[ApplicantDocument]] = relationship(lazy="select", order_by="ApplicantDocument.id", passive_deletes="all")


class ApplicantNote(TimestampMixin, Base):
    __tablename__ = "applicant_notes"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    applicant_id: Mapped[int] = mapped_column(ForeignKey("applicants.id"))
    body: Mapped[str] = mapped_column(String(1000))
    written_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    written_at: Mapped[datetime]

    writer: Mapped[User] = relationship(lazy="joined")


class ApplicantDocument(TimestampMixin, Base):
    """One file of an application. A paper can have several, like the two sides of a citizenship card."""

    __tablename__ = "applicant_documents"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    applicant_id: Mapped[int] = mapped_column(ForeignKey("applicants.id"))
    kind_id: Mapped[int] = mapped_column(ForeignKey("document_kinds.id"))
    file_id: Mapped[int | None] = mapped_column(ForeignKey("files.id"))  # None = deleted for good by now
    is_right: Mapped[bool] = mapped_column(server_default=FetchedValue())
    checked_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    checked_at: Mapped[datetime | None]
    removed_at: Mapped[datetime | None]

    kind: Mapped[DocumentKind] = relationship(lazy="joined")
    file: Mapped[StoredFile | None] = relationship(lazy="joined")

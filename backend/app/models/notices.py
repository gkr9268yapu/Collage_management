"""Notices (Stage 19): one message to everybody, programs, sections, subjects or classes."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import JSON, BigInteger, Date, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.assignments import StoredFile
from app.models.base import Base
from app.models.users import User


class Notice(Base):
    __tablename__ = "notices"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    written_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    as_admin: Mapped[bool]  # False: a teacher, for the own classes
    audience: Mapped[str] = mapped_column(String(10))  # all / programs / sections / subjects / classes
    target_ids: Mapped[list] = mapped_column(JSON, default=list)
    with_staff: Mapped[bool] = mapped_column(default=False)  # "everybody" also means the office
    sent_to: Mapped[str] = mapped_column(String(300))  # in words, as it was called on that day
    body: Mapped[str] = mapped_column(Text)
    file_id: Mapped[int | None] = mapped_column(ForeignKey("files.id"))
    event_date: Mapped[date | None] = mapped_column(Date)  # stands on Home until this day is over
    created_at: Mapped[datetime]
    changed_at: Mapped[datetime | None]
    removed_at: Mapped[datetime | None]

    writer: Mapped[User] = relationship(lazy="joined", foreign_keys=[written_by])
    file: Mapped[StoredFile | None] = relationship(lazy="joined")


class NoticePerson(Base):
    """Somebody who got the notice. opened_at empty = not opened yet (or not since it was changed)."""

    __tablename__ = "notice_people"

    notice_id: Mapped[int] = mapped_column(ForeignKey("notices.id"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    opened_at: Mapped[datetime | None]

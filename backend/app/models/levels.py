"""Access levels (Stage 11a). What each level opens is in app/core/levels.py."""
from datetime import datetime

from sqlalchemy import BigInteger, FetchedValue, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.academics import Program
from app.models.base import Base


class UserLevel(Base):
    __tablename__ = "user_levels"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    level: Mapped[str] = mapped_column(String(20), primary_key=True)
    given_by: Mapped[int | None] = mapped_column(BigInteger)  # None: made by a command on the server
    given_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())


class ManagementRight(Base):
    """One tick of the founder for one person in management."""

    __tablename__ = "management_rights"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    right_key: Mapped[str] = mapped_column(String(30), primary_key=True)


class ProgramHead(Base):
    """The one program of a head of program, and what the founder ticked for it."""

    __tablename__ = "program_heads"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    program_id: Mapped[int] = mapped_column(ForeignKey("programs.id"))
    may_see: Mapped[bool]
    may_correct: Mapped[bool]
    may_teachers: Mapped[bool]
    may_move: Mapped[bool]

    program: Mapped[Program] = relationship(lazy="joined")

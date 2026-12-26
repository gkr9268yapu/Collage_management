"""Users, their profiles and refresh tokens. What a person may do: app/core/levels.py."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import BigInteger, Date, FetchedValue, ForeignKey, SmallInteger, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.student_fields import DETAILS, IN_USERS
from app.models.academics import Program, Section
from app.models.base import Base, TimestampMixin
from app.models.levels import ManagementRight, ProgramHead, UserLevel


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    role: Mapped[str] = mapped_column(String(10))  # admin / teacher / student / staff (everybody else)
    login_id: Mapped[str] = mapped_column(String(50))
    email: Mapped[str | None] = mapped_column(String(190))
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(150))
    job_title: Mapped[str | None] = mapped_column(String(100))  # a teacher's is teacher_profile.designation
    phone: Mapped[str | None] = mapped_column(String(30))
    avatar_file_id: Mapped[int | None] = mapped_column(BigInteger)
    is_active: Mapped[bool] = mapped_column(server_default=FetchedValue())
    must_change_password: Mapped[bool] = mapped_column(server_default=FetchedValue())
    temp_password_expires_at: Mapped[datetime | None]  # the temporary password stops working then (UTC)
    last_login_at: Mapped[datetime | None]
    failed_logins: Mapped[int] = mapped_column(server_default=FetchedValue())  # wrong passwords in a row
    locked_until: Mapped[datetime | None]  # login locked until this time (UTC)
    external_id: Mapped[str | None] = mapped_column(String(100))
    source: Mapped[str] = mapped_column(String(10), server_default=FetchedValue())

    @property
    def photo_id(self) -> int | None:
        """The profile photo (Stage 10d); the app asks for /users/<id>/photo?v=<photo_id>."""
        return self.avatar_file_id

    @property
    def levels(self) -> frozenset[str]:
        """The access levels. A student never has one, so no question to the database is needed."""
        return frozenset() if self.role == "student" else frozenset(r.level for r in self.level_rows)

    # read only when somebody asks (that is: for the person who is logged in, not for a whole class list)
    level_rows: Mapped[list[UserLevel]] = relationship(cascade="all, delete-orphan", passive_deletes=True)
    right_rows: Mapped[list[ManagementRight]] = relationship(cascade="all, delete-orphan", passive_deletes=True)
    head_row: Mapped[ProgramHead | None] = relationship(cascade="all, delete-orphan", passive_deletes=True)

    # passive_deletes: the database removes the profile itself (ON DELETE CASCADE)
    student_profile: Mapped[StudentProfile | None] = relationship(
        back_populates="user", lazy="selectin", passive_deletes=True, cascade="all, delete-orphan"
    )
    teacher_profile: Mapped[TeacherProfile | None] = relationship(
        back_populates="user", lazy="selectin", passive_deletes=True, cascade="all, delete-orphan"
    )


class StudentProfile(TimestampMixin, Base):
    """More columns are added below: one for each detail in app/core/student_fields.py."""

    __tablename__ = "student_profiles"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    student_no: Mapped[str] = mapped_column(String(50))
    program_id: Mapped[int] = mapped_column(ForeignKey("programs.id"))
    section_id: Mapped[int | None] = mapped_column(ForeignKey("sections.id"))
    batch_year: Mapped[int | None]
    date_of_birth: Mapped[date | None]
    guardian_name: Mapped[str | None] = mapped_column(String(150))
    guardian_phone: Mapped[str | None] = mapped_column(String(30))
    address: Mapped[str | None] = mapped_column(String(255))

    user: Mapped[User] = relationship(back_populates="student_profile")
    program: Mapped[Program] = relationship(lazy="joined")
    section: Mapped[Section | None] = relationship(lazy="joined")


for _d in DETAILS.values():
    if _d.key not in IN_USERS and _d.key not in StudentProfile.__table__.c:
        _type = {"date": Date(), "year": SmallInteger()}.get(_d.kind) or String(_d.max)
        setattr(StudentProfile, _d.key, mapped_column(_type, nullable=True))


class TeacherProfile(TimestampMixin, Base):
    __tablename__ = "teacher_profiles"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    employee_no: Mapped[str] = mapped_column(String(50))
    program_id: Mapped[int | None] = mapped_column(ForeignKey("programs.id"))
    designation: Mapped[str | None] = mapped_column(String(100))

    user: Mapped[User] = relationship(back_populates="teacher_profile")
    program: Mapped[Program | None] = relationship(lazy="joined")


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    token_hash: Mapped[str] = mapped_column(String(64))
    device_name: Mapped[str | None] = mapped_column(String(100))
    expires_at: Mapped[datetime]
    revoked_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())


class DeviceToken(Base):
    """A phone that receives this user's push notifications (Stage 8c)."""

    __tablename__ = "device_tokens"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    token: Mapped[str] = mapped_column(String(512))
    platform: Mapped[str] = mapped_column(String(10), server_default=FetchedValue())
    created_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())
    last_seen_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())

"""Users, their profiles and refresh tokens. What a person may do: app/core/levels.py."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import JSON, BigInteger, Date, FetchedValue, ForeignKey, SmallInteger, String, event
from sqlalchemy.orm import NO_VALUE, Mapped, mapped_column, relationship

from app.core.student_fields import DETAILS, DROPPED_OUT, IN_USERS
from app.models.academics import Program, Section
from app.models.base import Base, StudentNumber, TimestampMixin
from app.models.employees import Employee
from app.models.levels import ManagementRight, ProgramHead, UserLevel


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    role: Mapped[str] = mapped_column(String(10))  # admin / teacher / student / staff (everybody else)
    login_id: Mapped[str] = mapped_column(StudentNumber(50))
    email: Mapped[str | None] = mapped_column(String(190))
    email_confirmed_at: Mapped[datetime | None]  # a code that was sent to this address was typed (Stage 11d)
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

    @property
    def may_log_in(self) -> bool:
        """Login on, not a student who dropped out (Stage 12a), not one whose login is still to be made (14), and not
        an employee after the last day (16)."""
        p = self.student_profile
        return self.is_active and not (p is not None and (p.study_status == DROPPED_OUT or p.no_login)) and not self.has_left

    @property
    def has_left(self) -> bool:
        """An employee whose last day at the college is over."""
        from app.services.attendance import today  # the date of the college, which the tests replace

        e = self.employee if self.role != "student" else None
        return e is not None and e.last_day is not None and e.last_day < today()

    # read only when somebody asks (that is: for the person who is logged in, not for a whole class list)
    level_rows: Mapped[list[UserLevel]] = relationship(cascade="all, delete-orphan", passive_deletes=True)
    right_rows: Mapped[list[ManagementRight]] = relationship(cascade="all, delete-orphan", passive_deletes=True)
    head_row: Mapped[ProgramHead | None] = relationship(cascade="all, delete-orphan", passive_deletes=True)

    employee: Mapped[Employee | None] = relationship(cascade="all, delete-orphan", passive_deletes=True)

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
    student_no: Mapped[str] = mapped_column(StudentNumber(50))
    program_id: Mapped[int] = mapped_column(ForeignKey("programs.id"))
    section_id: Mapped[int | None] = mapped_column(ForeignKey("sections.id"))
    batch_year: Mapped[int | None]
    study_status: Mapped[str] = mapped_column(String(15), server_default=FetchedValue())  # see StudentStatus
    no_login: Mapped[bool] = mapped_column(default=False)  # waits for Enrollment, see StudentLogin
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


class StudentStatus(Base):
    """One change of studying / dropped out / passed out / study break. Rules: app/services/student_status.py."""

    __tablename__ = "student_statuses"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(15))
    on_date: Mapped[date]  # the last day, the day of passing out, the first day of the break, or the day of coming back
    back_on: Mapped[date | None]  # study break: the day the student wants to come back
    reason: Mapped[str | None] = mapped_column(String(500))  # only for the office
    academic_session_id: Mapped[int | None] = mapped_column(ForeignKey("academic_sessions.id"))  # the one of that day
    made_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    reminded_at: Mapped[datetime | None]  # the admins were told that the break ends soon
    created_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())


class StudentLogin(TimestampMixin, Base):
    """The way of one student to the login: section chosen, accounts office confirmed, login made. A new row when
    somebody comes back after dropping out. Rules: app/services/new_students.py and student_logins.py."""

    __tablename__ = "student_logins"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    came_back: Mapped[bool] = mapped_column(default=False)
    reason: Mapped[str | None] = mapped_column(String(500))  # came_back: why
    old_section_id: Mapped[int | None] = mapped_column(ForeignKey("sections.id"))  # came_back: to put it back
    placed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    placed_at: Mapped[datetime | None]  # None: came_back, and waits for a section
    joined_classes: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))  # class -> what it was before (None: not in it), to put it back
    accounts_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    accounts_at: Mapped[datetime | None]
    made_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    made_at: Mapped[datetime | None]


class TeacherProfile(TimestampMixin, Base):
    __tablename__ = "teacher_profiles"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    employee_no: Mapped[str] = mapped_column(String(50))
    program_id: Mapped[int | None] = mapped_column(ForeignKey("programs.id"))
    designation: Mapped[str | None] = mapped_column(String(100))

    user: Mapped[User] = relationship(back_populates="teacher_profile")
    program: Mapped[Program | None] = relationship(lazy="joined")


@event.listens_for(User.email, "set", active_history=True)
def _new_address(user: User, value: str | None, old, _initiator) -> None:
    """Another address must be confirmed again, whoever changes it: the person, the office or a revert."""
    if old is not NO_VALUE and value != old:
        user.email_confirmed_at = None


class LoginDevice(Base):
    """A phone or browser where this person logged in (Stage 11d). Rules: app/services/logins.py."""

    __tablename__ = "login_devices"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    key_hash: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(100))
    kind: Mapped[str] = mapped_column(String(10))
    last_ip: Mapped[str | None] = mapped_column(String(45))
    trusted_until: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())
    last_used_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())


class LoginCode(Base):
    """A code sent by email that waits to be typed: for a login on a new device, or for a new address."""

    __tablename__ = "login_codes"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    purpose: Mapped[str] = mapped_column(String(10))
    ticket_hash: Mapped[str] = mapped_column(String(64))
    key_hash: Mapped[str | None] = mapped_column(String(64))
    device_name: Mapped[str | None] = mapped_column(String(100))
    kind: Mapped[str | None] = mapped_column(String(10))
    email: Mapped[str | None] = mapped_column(String(190))
    code_hash: Mapped[str | None] = mapped_column(String(64))
    old_code_hash: Mapped[str | None] = mapped_column(String(64))
    tries: Mapped[int] = mapped_column(default=0)  # with the code that was sent last
    all_tries: Mapped[int] = mapped_column(default=0)
    sends: Mapped[int] = mapped_column(default=0)
    sent_at: Mapped[datetime | None]
    done_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())


class BackupCode(Base):
    __tablename__ = "backup_codes"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    code_hash: Mapped[str] = mapped_column(String(64))
    used_at: Mapped[datetime | None]


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    device_id: Mapped[int | None] = mapped_column(ForeignKey("login_devices.id"))  # empty: a login from before 11d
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
    login_device_id: Mapped[int | None] = mapped_column(ForeignKey("login_devices.id"))
    token: Mapped[str] = mapped_column(String(512))
    platform: Mapped[str] = mapped_column(String(10), server_default=FetchedValue())
    created_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())
    last_seen_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())

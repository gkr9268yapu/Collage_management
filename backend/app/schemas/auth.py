from datetime import date, datetime
from typing import Literal

from pydantic import EmailStr, Field, model_validator

from app.schemas.common import InModel, OutModel, ProgramBrief, SectionBrief, StudyStatus

PASSWORD_MIN = 8
PASSWORD_MAX = 128


class LoginIn(InModel):
    login_id: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=PASSWORD_MAX)
    # No role: each login ID belongs to exactly one user, so the server knows the role.
    device_name: str | None = Field(default=None, max_length=100)
    device_key: str | None = Field(default=None, max_length=200)  # only the app; the website has a cookie


class RefreshIn(InModel):
    refresh_token: str = Field(min_length=1, max_length=200)


class LogoutIn(RefreshIn):
    device_token: str | None = Field(default=None, max_length=512)  # this phone stops getting notifications


class DeviceIn(InModel):
    token: str = Field(min_length=10, max_length=512)  # the phone's Firebase token
    platform: Literal["android", "ios"] = "android"


class ChangePasswordIn(InModel):
    current_password: str = Field(min_length=1, max_length=PASSWORD_MAX)
    new_password: str = Field(min_length=PASSWORD_MIN, max_length=PASSWORD_MAX)

    @model_validator(mode="after")
    def must_differ(self):
        if self.new_password == self.current_password:
            raise ValueError("New password must be different from the current one")
        return self


class TokenOut(OutModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds until the access token expires
    session_expires_at: datetime  # UTC; after this the user must log in again (app uses it offline)
    must_change_password: bool


class StudentInfo(OutModel):
    student_no: str
    program: ProgramBrief
    section: SectionBrief | None
    batch_year: int | None
    study_status: StudyStatus = "studying"  # passed_out = this login only reads
    date_of_birth: date | None
    guardian_name: str | None
    guardian_phone: str | None
    address: str | None


class TeacherInfo(OutModel):
    employee_no: str
    program: ProgramBrief | None
    designation: str | None


class HeadInfo(OutModel):
    """A head of program: which one, and what the founder ticked (see, correct, teachers, move)."""

    program: ProgramBrief
    may: list[str]


class MeOut(OutModel):
    id: int
    role: str
    login_id: str
    full_name: str
    email: str | None
    phone: str | None
    photo_id: int | None = None  # None = no photo (show the initials)
    must_change_password: bool
    student: StudentInfo | None = None
    teacher: TeacherInfo | None = None
    job_title: str | None = None  # of a person who is not a teacher
    # what this person may do (Stage 11a); the server checks it again on every request
    levels: list[str] = []
    email_step: bool = False  # needs a code on a new device, and to change the email address
    rights: list[str] = []
    head: HeadInfo | None = None


class LoginOut(TokenOut):
    user: MeOut
    device_key: str  # the app keeps it, so this phone is known the next time
    backup_codes: list[str] | None = None  # only after the first login with a code


class ContactIn(InModel):
    """My own phone and email (Stage 10d). Send only what changes; null clears it."""

    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=30, pattern=r"^\+?[0-9][0-9 \-()]{4,28}$")

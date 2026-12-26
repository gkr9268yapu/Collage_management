"""The second step of the login, and "Where I am logged in" (Stage 11d)."""
from datetime import datetime

from pydantic import EmailStr, Field

from app.schemas.common import InModel, OutModel

_TICKET = Field(min_length=20, max_length=200)


class StepOut(OutModel):
    """The password was right, but this device is new: a code is needed too."""

    ticket: str
    first: bool  # the first time: the code also confirms the email address
    needs_email: bool  # no address yet: the person types it
    may_change_email: bool  # the address was typed just now, so a mistake can be corrected
    email: str | None  # where the code went (partly hidden)
    problem: str | None = None  # why no code was sent
    backup: bool  # a backup code works too
    wait_seconds: int  # until a new code can be sent
    minutes: int  # how long the code works


class StepIn(InModel):
    ticket: str = _TICKET


class StepEmailIn(StepIn):
    email: EmailStr


class StepCodeIn(StepIn):
    code: str = Field(min_length=6, max_length=20)  # six digits, or a backup code like ABCD-2345


class AppStepCodeIn(StepCodeIn):
    device_key: str = _TICKET


class NewEmailIn(InModel):
    password: str = Field(min_length=1, max_length=128)
    email: EmailStr


class NewEmailCodesIn(StepIn):
    new_code: str = Field(min_length=6, max_length=20)
    old_code: str | None = Field(default=None, max_length=20)  # from the old address, or a backup code


class PasswordIn(InModel):
    password: str = Field(min_length=1, max_length=128)


class BackupCodesOut(OutModel):
    codes: list[str]  # shown once


class LoginDeviceOut(OutModel):
    id: int
    name: str
    kind: str  # web or app
    ip: str | None
    first_at: datetime
    last_at: datetime
    current: bool  # the device that is asking
    logged_in: bool  # false: logged out there, but still known
    known_until: datetime | None  # only for people who need a code


class LoginsOut(OutModel):
    email_step: bool  # this person needs a code on a new device
    email: str | None
    known_days: int
    backup_left: int
    devices: list[LoginDeviceOut]

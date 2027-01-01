"""The bell list and the notification switches (Stage 10b)."""
from datetime import datetime
from typing import Literal

from pydantic import Field

from app.schemas.common import InModel, OutModel


class NotificationOut(OutModel):
    id: int
    kind: str  # messages / work / grades / submitted / requests
    title: str
    body: str
    data: dict[str, str]  # which screen to open (same as the push notification)
    created_at: datetime
    read: bool


class NotificationsOut(OutModel):
    items: list[NotificationOut]  # newest first
    unread: int  # all unread, not only the ones in this page
    more: bool  # older ones exist: ask again with before_id = the last id


class UnreadOut(OutModel):
    unread: int


class OpenedIn(InModel):
    page: Literal["work", "grades", "resources", "questions", "requests", "approvals", "student", "logins", "timetable",
                  "leave", "leave_approvals", "my_leave", "class_control", "employee", "my_times", "missing", "attendance",
                  "salary", "salary_approvals", "my_salary"]
    ids: list[int] | None = Field(None, max_length=200)  # which work / class / request / student; empty = the page shows all


class NotificationSettingsOut(OutModel):
    messages: bool = True  # class messages, files, photos, polls
    work: bool = True  # new assignments and DQs, and "not submitted" reminders
    grades: bool = True  # grades published


class NotificationSettingsIn(InModel):
    messages: bool | None = None
    work: bool | None = None
    grades: bool | None = None

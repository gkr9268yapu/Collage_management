"""The bell list and the notification switches (Stage 10b)."""
from datetime import datetime

from sqlalchemy import BigInteger, FetchedValue, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(12))  # messages / work / grades / submitted / requests
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(String(300))
    data: Mapped[str] = mapped_column(String(500), server_default=FetchedValue())  # JSON: which screen
    created_at: Mapped[datetime] = mapped_column(server_default=FetchedValue())
    read_at: Mapped[datetime | None]


class NotificationSettings(Base):
    """Which phone pop-ups the user wants. No row = everything on."""

    __tablename__ = "notification_settings"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    messages: Mapped[bool] = mapped_column(server_default=FetchedValue())
    work: Mapped[bool] = mapped_column(server_default=FetchedValue())
    grades: Mapped[bool] = mapped_column(server_default=FetchedValue())

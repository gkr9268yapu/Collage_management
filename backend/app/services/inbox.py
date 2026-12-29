"""The bell list (Stage 10b): a person sees only their own notifications, newest first, for 30 days."""
import json
from datetime import timedelta

from fastapi import HTTPException, status
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.core.database import utcnow
from app.models import Notification, NotificationSettings, User
from app.schemas.notifications import (
    NotificationOut,
    NotificationSettingsIn,
    NotificationSettingsOut,
    NotificationsOut,
)

KEEP_DAYS = 30
PAGE = 30


def _out(n: Notification) -> NotificationOut:
    try:
        data = {str(k): str(v) for k, v in json.loads(n.data or "{}").items()}
    except (ValueError, AttributeError):
        data = {}
    return NotificationOut(id=n.id, kind=n.kind, title=n.title, body=n.body, data=data,
                           created_at=n.created_at, read=n.read_at is not None)


def forget_old(db: Session) -> int:
    """Deletes notifications older than 30 days (everyone's). Returns how many."""
    r = db.execute(delete(Notification).where(Notification.created_at < utcnow() - timedelta(days=KEEP_DAYS)))
    db.commit()
    return r.rowcount


def unread(db: Session, user: User) -> int:
    since = utcnow() - timedelta(days=KEEP_DAYS)
    return db.scalar(select(func.count()).select_from(Notification).where(
        Notification.user_id == user.id, Notification.read_at.is_(None), Notification.created_at >= since)) or 0


def page(db: Session, user: User, before_id: int | None, limit: int = PAGE) -> NotificationsOut:
    forget_old(db)
    stmt = select(Notification).where(Notification.user_id == user.id)
    if before_id is not None:
        stmt = stmt.where(Notification.id < before_id)
    rows = list(db.scalars(stmt.order_by(Notification.id.desc()).limit(limit + 1)))
    return NotificationsOut(items=[_out(n) for n in rows[:limit]], unread=unread(db, user), more=len(rows) > limit)


def mark_read(db: Session, user: User, notification_id: int) -> None:
    n = db.get(Notification, notification_id)
    if n is None or n.user_id != user.id:  # someone else's: as if it didn't exist
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Notification not found")
    if n.read_at is None:
        n.read_at = utcnow()
        db.commit()


def mark_all_read(db: Session, user: User) -> None:
    db.execute(update(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
               .values(read_at=utcnow()))
    db.commit()


def chat_was_read(db: Session, user_id: int, offering_id: int, up_to: int) -> None:
    """This person read the class chat up to message `up_to`: its notifications are read too. Newer ones stay."""
    rows = db.execute(select(Notification.id, Notification.data).where(
        Notification.user_id == user_id, Notification.read_at.is_(None), Notification.kind == "messages",
        Notification.data.contains(f'"offering_id": "{offering_id}"', autoescape=True))).all()
    seen = [i for i, data in rows if int(json.loads(data).get("message_id", 0)) <= up_to]  # older ones have no message_id
    if seen:
        db.execute(update(Notification).where(Notification.id.in_(seen)).values(read_at=utcnow()))


def get_settings(db: Session, user: User) -> NotificationSettingsOut:
    row = db.get(NotificationSettings, user.id)
    if row is None:
        return NotificationSettingsOut()
    return NotificationSettingsOut(messages=row.messages, work=row.work, grades=row.grades)


def change_settings(db: Session, user: User, body: NotificationSettingsIn) -> NotificationSettingsOut:
    row = db.get(NotificationSettings, user.id)
    if row is None:
        row = NotificationSettings(user_id=user.id, messages=True, work=True, grades=True)
        db.add(row)
    for key, value in body.model_dump(exclude_none=True).items():
        setattr(row, key, value)
    db.commit()
    return get_settings(db, user)

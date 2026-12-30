"""Announcements (Stage 7): one chat per class (subject + section + session).

Who may do what (checked here, on the server):
- Read the chat and download its files: the class's teachers, its students (active enrollment)
  and the admin. Anyone else gets 403 (app.core.access decides who belongs to a class).
- Send text, files and photos: the same people, but only while the session is CURRENT.
  A completed session's chat is read-only for everyone.
- Create a poll: teachers of the class and the admin. Vote: students of the class.
- Polls: one choice or several (allow_multiple), an optional closing time, students can change
  their vote while it is open, everyone sees the counts, only staff see who voted for what.
- Remove for everyone: the sender; a teacher may also remove a student's message in their class;
  the admin may remove any. The message stays as "Message removed" (content hidden, file locked).
- Remove for me: every message, any time; only this person does not see it any more.
  Like in WhatsApp neither of the two can be undone, and they are not in the Change history (rule 1.28).
"""
from datetime import datetime

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import func, insert, select
from sqlalchemy.orm import Session

from app.core.access import get_offering_for_user, in_academic_session, my_offerings_stmt
from app.core.levels import is_admin
from app.core.database import utcnow
from app.models import ChatRead, ClassOffering, Message, MessageHide, Poll, PollOption, PollVote, User
from app.schemas.academics import offering_out
from app.schemas.announcements import (
    ChatOut,
    LastMessage,
    MessageOut,
    MessagesPage,
    PollIn,
    PollOptionOut,
    PollOut,
    VoterOut,
)
from app.services import assignments as assignment_svc
from app.services import inbox
from app.services.files import note_use

MAX_TEXT = 4000
PAGE = 30


def now() -> datetime:
    """UTC now (tests replace this)."""
    return utcnow().replace(microsecond=0)


def _error(code: int, message: str) -> HTTPException:
    return HTTPException(code, message)


def _is_current(offering: ClassOffering) -> bool:
    return offering.academic_session.status == "current"


def _read_only_reason(offering: ClassOffering) -> str | None:
    if _is_current(offering):
        return None
    if offering.academic_session.status == "completed":
        return "This session is completed: the chat is read-only."
    return "This session has not started yet."


def _require_open(offering: ClassOffering) -> None:
    reason = _read_only_reason(offering)
    if reason:
        raise _error(status.HTTP_409_CONFLICT, reason)


# ---------- output ----------
def _poll_open(poll: Poll) -> bool:
    return poll.closes_at is None or now() < poll.closes_at


def poll_out(user: User, poll: Poll, offering: ClassOffering, removed: bool) -> PollOut:
    counts = {o.id: 0 for o in poll.options}
    for v in poll.votes:
        counts[v.poll_option_id] = counts.get(v.poll_option_id, 0) + 1
    is_open = _poll_open(poll) and not removed and _is_current(offering)
    return PollOut(
        id=poll.id, question=poll.question, allow_multiple=poll.allow_multiple, closes_at=poll.closes_at,
        is_open=is_open,
        options=[PollOptionOut(id=o.id, text=o.option_text, votes=counts[o.id]) for o in poll.options],
        voters=len({v.student_id for v in poll.votes}),
        my_votes=sorted(v.poll_option_id for v in poll.votes if v.student_id == user.id),
        can_vote=is_open and user.role == "student",
    )


def _can_delete(user: User, m: Message, offering: ClassOffering) -> bool:
    if m.deleted_at is not None or not _is_current(offering):
        return False
    if is_admin(user) or m.sender_id == user.id:
        return True
    return user.role == "teacher" and m.sender.role == "student"


def message_out(user: User, m: Message, offering: ClassOffering) -> MessageOut:
    removed = m.deleted_at is not None
    remover = None
    if removed and m.remover is not None:
        remover = "the admin" if m.remover.role == "admin" and m.remover.id != m.sender_id else m.remover.full_name
    return MessageOut(
        id=m.id, offering_id=m.class_offering_id, sender=assignment_svc.person(m.sender), type=m.type,
        body=None if removed else m.body,
        file=None if removed or m.file is None else assignment_svc.file_out(m.file),
        poll=None if removed or m.poll is None else poll_out(user, m.poll, offering, removed),
        created_at=m.created_at, removed=removed, removed_by=remover, can_delete=_can_delete(user, m, offering),
    )


def _preview(m: Message) -> str:
    if m.deleted_at is not None:
        return "Message removed"
    if m.type == "poll" and m.poll is not None:
        return f"📊 Poll: {m.poll.question}"
    if m.type in ("file", "image") and m.file is not None:
        icon = "📷" if m.type == "image" else "📎"
        return f"{icon} {m.body or m.file.original_name}"
    return (m.body or "")[:120]


def _shown_to(user: User):
    """Not the messages this person removed for themself."""
    return Message.id.not_in(select(MessageHide.message_id).where(MessageHide.user_id == user.id))


# ---------- the chat list ----------
def chats(db: Session, user: User, academic_session: str) -> list[ChatOut]:
    stmt = in_academic_session(my_offerings_stmt(user), academic_session)
    offerings = list(db.scalars(stmt).unique())
    ids = [o.id for o in offerings] or [0]
    reads = {r.class_offering_id: r.last_read_message_id for r in db.scalars(
        select(ChatRead).where(ChatRead.user_id == user.id, ChatRead.class_offering_id.in_(ids)))}
    last_ids = dict(db.execute(
        select(Message.class_offering_id, func.max(Message.id))
        .where(Message.class_offering_id.in_(ids), _shown_to(user)).group_by(Message.class_offering_id)).all())
    last = {m.class_offering_id: m for m in db.scalars(
        select(Message).where(Message.id.in_(list(last_ids.values()) or [0])))}
    out = []
    for o in sorted(offerings, key=lambda o: (o.subject.name, o.section.name)):
        unread = db.scalar(select(func.count(Message.id)).where(
            Message.class_offering_id == o.id, Message.id > reads.get(o.id, 0),
            Message.sender_id != user.id, Message.deleted_at.is_(None), _shown_to(user))) or 0
        m = last.get(o.id)
        out.append(ChatOut(
            offering=offering_out(o), unread=unread, can_post=_is_current(o),
            last_message=None if m is None else LastMessage(sender=m.sender.full_name, preview=_preview(m),
                                                            at=m.created_at),
        ))
    return out


# ---------- one chat ----------
def page(db: Session, user: User, offering: ClassOffering, before: int | None, limit: int) -> MessagesPage:
    limit = max(1, min(limit, 100))
    stmt = select(Message).where(Message.class_offering_id == offering.id, _shown_to(user))
    if before is not None:
        stmt = stmt.where(Message.id < before)
    rows = list(db.scalars(stmt.order_by(Message.id.desc()).limit(limit + 1)).unique())
    has_more = len(rows) > limit
    rows = list(reversed(rows[:limit]))
    reason = _read_only_reason(offering)
    return MessagesPage(
        messages=[message_out(user, m, offering) for m in rows], has_more=has_more,
        can_post=reason is None, can_poll=reason is None and user.role in ("admin", "teacher"),
        read_only_reason=reason,
    )


def _new_message(db: Session, user: User, offering: ClassOffering, kind: str, body: str | None,
                 file_id: int | None = None) -> Message:
    m = Message(class_offering_id=offering.id, sender_id=user.id, type=kind, body=body, file_id=file_id,
                created_at=now())
    db.add(m)
    db.flush()
    return m  # (my own messages never count as "new" for me; the app marks the chat read when opened)


def notice(db: Session, admin: User, offering: ClassOffering, text: str) -> None:
    """A formal message of Class control. The caller saves, and each person gets one notification for all classes."""
    _new_message(db, admin, offering, "text", text)


def send(db: Session, user: User, offering: ClassOffering, body: str | None, upload: UploadFile | None) -> Message:
    _require_open(offering)
    text = (body or "").strip() or None
    if text and len(text) > MAX_TEXT:
        raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT, f"A message can be at most {MAX_TEXT} characters")
    if upload is None and text is None:
        raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT, "Write a message or add a file")
    if upload is None:
        m = _new_message(db, user, offering, "text", text)
    else:
        f = assignment_svc.save_file(user, upload)
        db.add(f)
        db.flush()
        kind = "image" if f.mime_type.startswith("image/") else "file"
        m = _new_message(db, user, offering, kind, text, f.id)
    db.commit()
    db.refresh(m)
    return m


def create_poll(db: Session, user: User, offering: ClassOffering, body: PollIn) -> Message:
    if user.role not in ("admin", "teacher"):
        raise _error(status.HTTP_403_FORBIDDEN, "Only teachers and the admin can create polls")
    _require_open(offering)
    closes = assignment_svc.to_utc(body.closes_at)
    if closes is not None and closes <= now():
        raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT, "The closing time must be in the future")
    m = _new_message(db, user, offering, "poll", None)
    poll = Poll(message_id=m.id, question=body.question, allow_multiple=body.allow_multiple, closes_at=closes)
    poll.options = [PollOption(option_text=t, sort_order=i) for i, t in enumerate(body.options)]
    db.add(poll)
    db.commit()
    db.refresh(m)
    return m


def get_message(db: Session, user: User, message_id: int) -> tuple[Message, ClassOffering]:
    m = db.get(Message, message_id)
    if m is None:
        raise _error(status.HTTP_404_NOT_FOUND, "Message not found")
    return m, get_offering_for_user(db, user, m.class_offering_id)


def remove_for_me(db: Session, user: User, message_id: int) -> None:
    get_message(db, user, message_id)  # 403 when it is not my class
    db.execute(insert(MessageHide).prefix_with("IGNORE").values(user_id=user.id, message_id=message_id))  # twice is fine
    db.commit()


def remove(db: Session, user: User, message_id: int) -> None:
    """For everyone."""
    m, offering = get_message(db, user, message_id)
    if m.deleted_at is not None:
        return
    _require_open(offering)
    if not _can_delete(user, m, offering):
        raise _error(status.HTTP_403_FORBIDDEN, "You can only remove your own messages"
                     + (" and students' messages" if user.role == "teacher" else ""))
    m.deleted_at, m.deleted_by = now(), user.id
    note_use(db, [m.file_id])
    db.commit()


def get_poll(db: Session, user: User, poll_id: int) -> tuple[Poll, Message, ClassOffering]:
    poll = db.get(Poll, poll_id)
    if poll is None:
        raise _error(status.HTTP_404_NOT_FOUND, "Poll not found")
    m, offering = get_message(db, user, poll.message_id)
    if m.deleted_at is not None:
        raise _error(status.HTTP_404_NOT_FOUND, "This poll was removed")
    return poll, m, offering


def vote(db: Session, user: User, poll_id: int, option_ids: list[int]) -> Message:
    poll, m, offering = get_poll(db, user, poll_id)
    _require_open(offering)
    if not _poll_open(poll):
        raise _error(status.HTTP_409_CONFLICT, "This poll is closed")
    chosen = set(option_ids)
    if not chosen <= {o.id for o in poll.options}:
        raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT, "That option is not in this poll")
    if len(chosen) > 1 and not poll.allow_multiple:
        raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT, "Pick only one option")
    poll.votes = [v for v in poll.votes if v.student_id != user.id] + [
        PollVote(poll_option_id=i, student_id=user.id, voted_at=now()) for i in sorted(chosen)
    ]
    db.commit()
    db.refresh(m)
    return m


def voters(db: Session, user: User, poll_id: int) -> list[VoterOut]:
    poll, _, _ = get_poll(db, user, poll_id)
    return [
        VoterOut(option_id=o.id, text=o.option_text, students=sorted(
            (assignment_svc.person(v.student) for v in poll.votes if v.poll_option_id == o.id),
            key=lambda p: p.full_name))
        for o in poll.options
    ]


# ---------- unread ----------
def _mark_read(db: Session, user: User, offering: ClassOffering, message_id: int) -> None:
    row = db.get(ChatRead, (user.id, offering.id))
    if row is None:
        db.add(ChatRead(user_id=user.id, class_offering_id=offering.id, last_read_message_id=message_id))
    elif message_id > row.last_read_message_id:
        row.last_read_message_id = message_id
    inbox.chat_was_read(db, user.id, offering.id, message_id)  # the bell too


def mark_read(db: Session, user: User, offering: ClassOffering, message_id: int) -> None:
    newest = db.scalar(select(func.max(Message.id)).where(Message.class_offering_id == offering.id)) or 0
    _mark_read(db, user, offering, min(message_id, newest))
    db.commit()


def chat_file_readable(db: Session, user: User, file_id: int) -> bool:
    """A chat file: anyone who may read that class chat, unless the message was removed."""
    for m in db.scalars(select(Message).where(Message.file_id == file_id, Message.deleted_at.is_(None))).unique():
        try:
            get_offering_for_user(db, user, m.class_offering_id)
            return True
        except HTTPException:
            continue
    return False



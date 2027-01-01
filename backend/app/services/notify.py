"""Who gets which push notification, and what it says (Stage 8c).

| Event                               | To                                                  |
|-------------------------------------|-----------------------------------------------------|
| a message / file / photo / poll     | the class's students and teachers, not the sender   |
| an assignment or DQ is published    | the class's students                                |
| grades are published                | the class's students                                |
| a document or link is added         | the class's students (follows the Work switch)      |
| a teacher marks work (new/changed)  | that student (pop-up follows their Grades switch)   |
| a teacher gives work back           | that student (follows their Work switch)            |
| not submitted, due within 24 hours  | that student (scripts/send_reminders.py)            |
| a student hands in (first time)     | the class's teachers: bell only, no phone pop-up    |
| a student asks for leave            | the admins: bell only (services/requests.py)        |
| a request is answered               | that student (always a pop-up, it has no switch)    |
| a class is moved, cancelled, or     | its students and teachers and the substitute: one   |
| taken by another teacher            | for each person, always a pop-up (class_control.py) |
| an employee asks for leave          | HR, then who approves; the employee gets the answer |
| a teacher on leave has classes, or  | the admins (employee_leave.py, employees.py)        |
| leaves the college                  |                                                     |
| no scan although the class or the   | that employee; HR when attendance was taken without |
| work has started                    | a scan (time_corrections.py, every few minutes)     |
| "I forgot to scan"                  | who corrects the times; the employee gets the answer|
| a notice                            | everybody it was sent to, once: of the admin always |
|                                     | a pop-up, of a teacher it follows the Messages switch|
| a question under a document         | the class's teachers (Work switch)                  |
| an answer to it                     | the student who asked (Work switch)                 |
| "not opened yet" (the teacher       | the students of the class who have not opened that  |
| pressed Remind)                     | document (Work switch)                              |

Every notification is also saved for the bell list (Stage 10b), even when the person has no phone
registered or turned that kind of pop-up off; admins also get class messages in the bell (no pop-up).
Pop-ups follow the person's notification settings (messages / work / grades).

Only active accounts, active enrollments and the current session (grades: the completed one) count.
The texts never contain marks. Sending happens after the answer has gone back to the phone
(FastAPI BackgroundTasks), so posting is not slowed down; a failed push never fails the request.
"""
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from fastapi import BackgroundTasks
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, utcnow
from app.core.push import GONE, Push, get_sender
from app.models import (
    Assignment,
    ChatRead,
    ClassOffering,
    DeviceToken,
    Enrollment,
    Message,
    Notification,
    NotificationSettings,
    Notice,
    Resource,
    ResourceQuestion,
    TeacherAssignment,
    User,
    UserLevel,
)
from app.services import inbox

session_factory = SessionLocal  # tests point this at the test database
PREVIEW = 80  # characters of a message shown on the lock screen


# ---------- phones ----------
def register_device(db: Session, user: User, token: str, platform: str, login_device_id: int | None = None) -> None:
    """This phone now gets this user's notifications (a shared phone moves to the last login)."""
    row = db.scalar(select(DeviceToken).where(DeviceToken.token == token))
    if row is None:
        db.add(DeviceToken(user_id=user.id, token=token, platform=platform, login_device_id=login_device_id))
    else:
        row.user_id, row.platform, row.last_seen_at = user.id, platform, utcnow()
        row.login_device_id = login_device_id
    db.commit()


def forget_device(db: Session, token: str) -> None:
    db.execute(delete(DeviceToken).where(DeviceToken.token == token))


def forget_all_devices(db: Session, user_id: int) -> None:
    """After a password reset or deactivation: no more notifications on any phone."""
    db.execute(delete(DeviceToken).where(DeviceToken.user_id == user_id))


def tokens_for(db: Session, user_ids) -> list[str]:
    ids = list(set(user_ids))
    if not ids:
        return []
    return list(db.scalars(
        select(DeviceToken.token).join(User, User.id == DeviceToken.user_id)
        .where(DeviceToken.user_id.in_(ids), User.is_active.is_(True))
    ))


# ---------- sending ----------
def deliver(tokens: list[str], push: Push) -> dict[str, int]:
    """Send to every phone (8 at a time); forget phones Firebase says are gone. Returns counts."""
    sender = get_sender()
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda t: sender.send(t, push), tokens))
    gone = [t for t, r in zip(tokens, results) if r == GONE]
    if gone:
        with session_factory() as db:
            db.execute(delete(DeviceToken).where(DeviceToken.token.in_(gone)))
            db.commit()
    counts: dict[str, int] = {}
    for r in results:
        counts[r] = counts.get(r, 0) + 1
    return counts


# ---------- the bell list and the switches ----------
KIND_FOR_TYPE = {"chat": "messages", "assignment": "work", "grades": "grades", "marked": "grades",
                 "resource": "work", "given_back": "work", "submitted": "submitted",
                 "request": "requests", "my_request": "requests", "approval": "requests", "break_ends": "requests",
                 "new_login": "requests", "class_change": "classes", "notice": "notices", "class_notice": "messages", "question": "work", "answer": "work",
                 "leave_check": "requests", "leave_approval": "requests", "my_leave": "requests",
                 "leave_classes": "classes", "teacher_left": "classes",
                 "scan_reminder": "requests", "my_times": "requests", "time_request": "requests", "scan_missing": "requests",
                 "class_taught": "classes",
                 "salary_approval": "requests", "salary_hr": "requests", "salary_question": "requests", "my_salary": "requests"}
SWITCHES = ("messages", "work", "grades")  # the kinds a person can turn off (pop-ups only)
# always a pop-up: the answer to something the student asked for, a request that waits, or a class at another time
ALWAYS = ("requests", "classes", "notices")


def kind_of(push: Push) -> str:
    return KIND_FOR_TYPE.get(push.data.get("type", ""), "work")


def record(db: Session, user_ids, push: Push) -> None:
    """Save the notification in each person's bell list."""
    ids = set(user_ids)
    if not ids:
        return
    data, moment, kind = json.dumps(push.data), utcnow(), kind_of(push)
    db.add_all(Notification(user_id=i, kind=kind, title=push.title[:200], body=push.body[:300], data=data,
                            created_at=moment) for i in ids)
    db.commit()


def wants_popup(db: Session, user_ids, kind: str) -> list[int]:
    """The people who want a phone pop-up for this kind (no settings row = everything on)."""
    ids = set(user_ids)
    if kind in ALWAYS:
        return list(ids)
    if kind not in SWITCHES:
        return []  # e.g. "submitted": bell only
    if not ids:
        return []
    off = set(db.scalars(select(NotificationSettings.user_id).where(
        NotificationSettings.user_id.in_(ids), getattr(NotificationSettings, kind).is_(False))))
    return list(ids - off)


def queue(background: BackgroundTasks, db: Session, user_ids, push: Push, bell_only=()) -> None:
    """Save in the bell lists now; send the pop-ups after the answer has gone back to the phone."""
    record(db, set(user_ids) | set(bell_only), push)
    if not get_sender().enabled:
        return
    tokens = tokens_for(db, wants_popup(db, user_ids, kind_of(push)))
    if tokens:
        background.add_task(deliver, tokens, push)


# ---------- who is in a class ----------
def class_students(db: Session, offering_id: int) -> list[int]:
    return list(db.scalars(
        select(Enrollment.student_id).join(User, User.id == Enrollment.student_id).where(
            Enrollment.class_offering_id == offering_id, Enrollment.status == "active", User.is_active.is_(True))
    ))


def admins(db: Session) -> list[int]:
    return list(db.scalars(select(User.id).join(UserLevel, UserLevel.user_id == User.id)
                           .where(UserLevel.level == "admin", User.is_active.is_(True))))


def on_placed(background: BackgroundTasks, db: Session, actor: User, names: list[str], section: str) -> None:
    """The admin chose the section of new students: Enrollment makes their logins (2.3)."""
    people = set(db.scalars(select(User.id).join(UserLevel, UserLevel.user_id == User.id)
                            .where(UserLevel.level == "enrollment", User.is_active.is_(True)))) - {actor.id}
    title = "A new student needs a login" if len(names) == 1 else f"{len(names)} new students need a login"
    queue(background, db, people, Push(title=title, body=_short(f"{section}: {', '.join(names)}"), data={"type": "new_login"}))


CHANGED = {"move": "moved", "cancel": "cancelled", "substitute": "with another teacher", "usual": "as planned again"}


def on_class_change(background: BackgroundTasks, db: Session, people: list[int], kind: str, classes: list[tuple]) -> None:
    """These people have the same changed classes: (before, after) of app.services.schedule.Meeting."""
    def day(d) -> str:
        return f"{d:%a} {d.day} {d:%b}"

    def when(m) -> str:
        return day(m.day or m.for_day) + (f", {m.start:%H:%M}" if m.start else "") + (f", {m.room}" if m.room else "")

    before, after = classes[0]
    if kind == "substitute":
        to = after.substitute.teacher.full_name if after.substitute.teacher else db.get(User, after.substitute.teacher_id).full_name
        text = f"{when(before)}: {to} takes the class"
    elif after.day is None:
        text = f"{when(before)}: no class" + (". The new day comes later" if kind == "move" else "")
    else:
        text = f"{when(before)} → {when(after)}" if kind == "move" else when(after)
    if len(classes) == 1:
        title = f"{_class_name(before.offering)}: class {CHANGED[kind]}"
    else:
        title = f"{len(classes)} classes {CHANGED[kind]}"
        text = _short(f"{day(before.day or before.for_day)}{f' → {day(after.day)}' if kind == 'move' and after.day else ''}: "
                      + ", ".join(dict.fromkeys(b.offering.subject.name for b, _ in classes)), 200)
    queue(background, db, people, Push(title=title, body=text, data={
        "type": "class_change", "offering_id": str(before.offering.id), "day": str(after.day or before.day or before.for_day)}))


def class_teachers(db: Session, offering_id: int) -> list[int]:
    return list(db.scalars(
        select(TeacherAssignment.teacher_id).where(TeacherAssignment.class_offering_id == offering_id)
    ))


def _class_name(offering: ClassOffering) -> str:
    return f"{offering.subject.code} · {offering.section.name}"


def _short(text: str, limit: int = PREVIEW) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def time_left(moment: datetime, now: datetime) -> str:
    """'5 h', '2 days', '40 min' (relative, so the phone's time zone doesn't matter)."""
    minutes = max(0, int((moment - now).total_seconds() // 60))
    if minutes < 60:
        return f"{minutes} min"
    if minutes < 48 * 60:
        return f"{round(minutes / 60)} h"
    return f"{round(minutes / 1440)} days"


# ---------- the events ----------
def chat_push(offering: ClassOffering, message: Message, sender: User, file_name: str | None = None,
              poll_question: str | None = None) -> Push:
    if message.type == "poll":
        text = f"📊 Poll: {poll_question or ''}"
    elif message.type == "image":
        text = "📷 Photo" + (f": {message.body}" if message.body else "")
    elif message.type == "file":
        text = f"📎 {file_name or 'File'}" + (f": {message.body}" if message.body else "")
    else:
        text = message.body or ""
    return Push(title=_class_name(offering), body=_short(f"{sender.full_name}: {text}"),
                data={"type": "chat", "offering_id": str(offering.id), "message_id": str(message.id)}, group=f"chat-{offering.id}")


def on_message(background: BackgroundTasks, db: Session, offering: ClassOffering, message: Message,
               sender: User, **kw) -> None:
    people = set(class_students(db, offering.id)) | set(class_teachers(db, offering.id))
    people.discard(sender.id)
    watching = set(admins(db)) - people - {sender.id}  # admins see every class: bell only
    queue(background, db, people, chat_push(offering, message, sender, **kw), bell_only=watching)
    # somebody with the chat open can have read it before the bell got it
    for reader in db.scalars(select(ChatRead.user_id).where(
            ChatRead.class_offering_id == offering.id, ChatRead.last_read_message_id >= message.id,
            ChatRead.user_id != sender.id)).all():
        inbox.chat_was_read(db, reader, offering.id, message.id)
    db.commit()


def work_push(a: Assignment, offering: ClassOffering, now: datetime) -> Push:
    what = "DQ" if a.kind == "discussion" else "assignment"
    due = f" · due in {time_left(a.due_at, now)}" if a.due_at and a.due_at > now else ""
    return Push(title=f"New {what} in {offering.subject.code}", body=_short(a.title) + due,
                data={"type": "assignment", "offering_id": str(offering.id), "assignment_id": str(a.id)})


def on_published_work(background: BackgroundTasks, db: Session, a: Assignment, offering: ClassOffering) -> None:
    if offering.academic_session.status != "current":  # students only see current and past sessions
        return
    from app.services.assignments import now  # the same clock as the assignment rules (tests move it)
    queue(background, db, class_students(db, offering.id), work_push(a, offering, now()))


def on_resource(background: BackgroundTasks, db: Session, r: Resource, offering: ClassOffering) -> None:
    """A document or link was added to the class's Resources."""
    if offering.academic_session.status != "current":  # e.g. the admin adds to an old session
        return
    push = Push(title=f"New resource in {offering.subject.code}", body=_short(r.title),
                data={"type": "resource", "offering_id": str(offering.id)})
    queue(background, db, class_students(db, offering.id), push)


def on_notice(background: BackgroundTasks, db: Session, n: Notice, people: list[int]) -> None:
    """One for each person, also when two of the chosen groups have them."""
    push = Push(title=_short(f"Notice for {n.sent_to[:1].lower() + n.sent_to[1:] if n.audience == 'all' else n.sent_to}", 120),
                body=_short(n.body), data={"type": "notice" if n.as_admin else "class_notice", "notice_id": str(n.id)})
    queue(background, db, people, push)


def on_question(background: BackgroundTasks, db: Session, q: ResourceQuestion, r: Resource, offering: ClassOffering,
                asked_by: int | None) -> None:
    """A question: the teachers of the class. An answer: only who asked. Nobody else is disturbed."""
    data = {"type": "answer" if q.answer_to else "question", "offering_id": str(offering.id), "resource_id": str(r.id)}
    if q.answer_to is None:
        people, title = set(class_teachers(db, offering.id)), f"Question in {_class_name(offering)}"
    else:
        people, title = {asked_by}, f"Answer to your question in {offering.subject.code}"
    queue(background, db, people - {q.author_id, None}, Push(title=title, body=_short(f"{r.title}: {q.body}"), data=data))


def on_not_opened(background: BackgroundTasks, db: Session, r: Resource, offering: ClassOffering, people: list[int]) -> None:
    push = Push(title=f"Please open this for {offering.subject.code}", body=_short(r.title),
                data={"type": "resource", "offering_id": str(offering.id)})
    queue(background, db, people, push)


def on_grades_published(background: BackgroundTasks, db: Session, offering: ClassOffering) -> None:
    push = Push(title="Grades published", body=f"{_class_name(offering)} {offering.subject.name}: your total is ready",
                data={"type": "grades", "offering_id": str(offering.id)})
    queue(background, db, class_students(db, offering.id), push)


def on_submitted(db: Session, a: Assignment, offering: ClassOffering, student: User, late: bool) -> None:
    """A student handed in for the first time: the class's teachers see it in the bell (no pop-up)."""
    what = "DQ" if a.kind == "discussion" else "assignment"
    push = Push(title=_short(f"{student.full_name} submitted {a.title}", 120),
                body=f"{_class_name(offering)} {what}" + (" · late" if late else ""),
                data={"type": "submitted", "offering_id": str(offering.id), "assignment_id": str(a.id)})
    record(db, class_teachers(db, offering.id), push)


def on_given_back(background: BackgroundTasks, db: Session, a: Assignment, offering: ClassOffering, student_id: int) -> None:
    push = Push(title=_short(f"Hand in again: {a.title}", 120),
                body=f"{_class_name(offering)} · your teacher gave your work back, open it to see why",
                data={"type": "given_back", "offering_id": str(offering.id), "assignment_id": str(a.id)})
    queue(background, db, [student_id], push)


def on_marked(background: BackgroundTasks, db: Session, a: Assignment, offering: ClassOffering, student_id: int) -> None:
    """A teacher gave (or changed) a mark: tell that student. Never the mark itself."""
    what = "DQ" if a.kind == "discussion" else "assignment"
    push = Push(title=_short(f"Your work was marked: {a.title}", 120),
                body=f"{_class_name(offering)} {what} · open it to see your mark and feedback",
                data={"type": "marked", "offering_id": str(offering.id), "assignment_id": str(a.id)},
                group=f"marked-{a.id}")
    queue(background, db, [student_id], push)

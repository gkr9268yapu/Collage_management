""""Not submitted" reminders (Stage 8c).

A student is reminded about a published assignment or DQ of a current class they haven't handed in:
  - 'due': within 24 hours before the due date,
  - 'end': if still not handed in, within 24 hours before the end date (last chance, the late cut applies).
Each reminder is sent at most once (table reminders_sent). The same list feeds the banner the app shows
on the home screen (GET /me/due-soon), which works even without push notifications.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.push import Push, get_sender
from app.models import (
    AcademicSession,
    Assignment,
    ClassOffering,
    Enrollment,
    ReminderSent,
    Submission,
    User,
)
from app.services import notify

WINDOW = timedelta(hours=24)


@dataclass
class DueSoon:
    student_id: int
    assignment: Assignment
    offering: ClassOffering
    stage: str  # 'due' (before the due date) or 'end' (late window: before the end date)
    deadline: datetime


def _open_work(db: Session, now: datetime, student_id: int | None = None):
    """(assignment, offering, student id) for published work of current classes that a student hasn't handed in."""
    handed_in = select(Submission.id).where(
        Submission.assignment_id == Assignment.id, Submission.student_id == Enrollment.student_id,
        Submission.returned_at.is_(None)).exists()  # given back: hand in again
    stmt = (
        select(Assignment, ClassOffering, Enrollment.student_id)
        .join(ClassOffering, ClassOffering.id == Assignment.class_offering_id)
        .join(AcademicSession, AcademicSession.id == ClassOffering.academic_session_id)
        .join(Enrollment, Enrollment.class_offering_id == ClassOffering.id)
        .join(User, User.id == Enrollment.student_id)
        .where(
            AcademicSession.status == "current",
            Assignment.published_at.is_not(None),
            Assignment.due_at.is_not(None),
            Enrollment.status == "active",
            User.is_active.is_(True),
            Assignment.due_at <= now + WINDOW,  # due soon, or already past due (late window)
            ~handed_in,
        )
    )
    if student_id is not None:
        stmt = stmt.where(Enrollment.student_id == student_id)
    return db.execute(stmt).all()


def due_soon(db: Session, now: datetime, student_id: int | None = None) -> list[DueSoon]:
    found = []
    for a, offering, sid in _open_work(db, now, student_id):
        if now < a.due_at <= now + WINDOW:
            found.append(DueSoon(sid, a, offering, "due", a.due_at))
        elif a.due_at <= now and a.end_at is not None and now < a.end_at <= now + WINDOW:
            found.append(DueSoon(sid, a, offering, "end", a.end_at))
    return sorted(found, key=lambda d: (d.deadline, d.assignment.id))


def reminder_push(d: DueSoon, now: datetime) -> Push:
    what = "DQ" if d.assignment.kind == "discussion" else "assignment"
    left = notify.time_left(d.deadline, now)
    if d.stage == "due":
        title, body = f"Not submitted: {d.assignment.title}", f"{d.offering.subject.code} {what} · due in {left}"
    else:
        title = f"Last chance: {d.assignment.title}"
        body = f"{d.offering.subject.code} {what} · closes in {left} (late cut applies)"
    return Push(title=notify._short(title, 65), body=body,
                data={"type": "assignment", "offering_id": str(d.offering.id), "assignment_id": str(d.assignment.id)})


def send_reminders(db: Session, now: datetime) -> int:
    """Send every reminder that is due and not sent yet. Returns how many students were reminded.
    It always goes into the bell list; the phone pop-up needs Firebase and the student's "work" switch."""
    sent = {(r.assignment_id, r.student_id, r.kind) for r in db.scalars(select(ReminderSent))}
    todo = [d for d in due_soon(db, now) if (d.assignment.id, d.student_id, d.stage) not in sent]
    if not todo:
        return 0
    for d in todo:  # saved first, so a crash halfway never sends one twice
        db.add(ReminderSent(assignment_id=d.assignment.id, student_id=d.student_id, kind=d.stage, sent_at=now))
    db.commit()
    for d in todo:
        push = reminder_push(d, now)
        notify.record(db, [d.student_id], push)  # the bell list, even if pop-ups are off
        tokens = notify.tokens_for(db, notify.wants_popup(db, [d.student_id], "work")) if get_sender().enabled else []
        if tokens:
            notify.deliver(tokens, push)
    return len(todo)

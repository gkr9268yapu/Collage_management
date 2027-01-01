"""Data for the blue "Upcoming activities" card on the home screen (Stage 10a).

- Student: published work of my current classes that I haven't handed in, still open (before the
  due date, or late but before the end date), soonest first.
- Teacher: my classes that take place today (also moved ones, and those I take for another teacher), when and where,
  and whether the attendance is taken.
- Admin: the same for every class (how many taken, and the ones not taken yet), plus work due in the
  next 7 days across all classes.
- Everybody: the notices with a date that is not over yet (Stage 19); a teacher also the open questions of students.
Every list starts from access.my_offerings_stmt, so nobody sees a class that isn't theirs.
"""
from datetime import date, datetime, time, timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.access import my_offerings_stmt
from app.models import AcademicSession, Assignment, AttendanceSheet, ClassChange, ClassOffering, Submission, User
from app.schemas.home import HomeOut, TodayClassOut, UpcomingWorkOut
from app.services import notices, resource_questions, schedule
from app.services.schedule import Schedule

ADMIN_WORK_DAYS = 7


def _work_out(a: Assignment, offering: ClassOffering, now: datetime) -> UpcomingWorkOut:
    return UpcomingWorkOut(
        assignment_id=a.id, offering_id=offering.id, subject_code=offering.subject.code,
        section_name=offering.section.name if offering.section else None, title=a.title, kind=a.kind,
        due_at=a.due_at, end_at=a.end_at, late=a.due_at <= now,
    )


def _current_offerings(user: User):
    return my_offerings_stmt(user).where(AcademicSession.status == "current")


def student_work(db: Session, user: User, now: datetime) -> list[UpcomingWorkOut]:
    handed_in = select(Submission.id).where(
        Submission.assignment_id == Assignment.id, Submission.student_id == user.id,
        Submission.returned_at.is_(None)).exists()  # given back: hand in again
    given_back = select(Submission.id).where(Submission.assignment_id == Assignment.id, Submission.student_id == user.id,
                                             Submission.returned_at.is_not(None)).exists()
    offerings = _current_offerings(user).with_only_columns(ClassOffering.id)
    rows = db.execute(
        select(Assignment, ClassOffering)
        .join(ClassOffering, ClassOffering.id == Assignment.class_offering_id)
        .where(
            Assignment.class_offering_id.in_(offerings),
            Assignment.published_at.is_not(None),
            Assignment.due_at.is_not(None),
            or_(given_back, Assignment.due_at > now, Assignment.end_at > now),  # still open (maybe late)
            ~handed_in,
        )
        .order_by(Assignment.due_at, Assignment.id)
    ).all()
    return [_work_out(a, o, now) for a, o in rows]


def _due_this_week(db: Session, user: User, now: datetime) -> list[UpcomingWorkOut]:
    offerings = _current_offerings(user).with_only_columns(ClassOffering.id)
    rows = db.execute(
        select(Assignment, ClassOffering)
        .join(ClassOffering, ClassOffering.id == Assignment.class_offering_id)
        .where(
            Assignment.class_offering_id.in_(offerings),
            Assignment.published_at.is_not(None),
            Assignment.due_at > now,
            Assignment.due_at <= now + timedelta(days=ADMIN_WORK_DAYS),
        )
        .order_by(Assignment.due_at, Assignment.id)
    ).all()
    return [_work_out(a, o, now) for a, o in rows]


def taken_for_others(db: Session, user: User) -> list[ClassOffering]:
    """The classes of the running session that this teacher takes for somebody else on some day."""
    return list(db.scalars(select(ClassOffering).join(AcademicSession, AcademicSession.id == ClassOffering.academic_session_id).where(
        AcademicSession.status == "current", ClassOffering.id.in_(select(ClassChange.class_offering_id).where(
            ClassChange.teacher_id == user.id, schedule.is_open())))).unique())


def classes_today(db: Session, user: User, day: date) -> list[TodayClassOut]:
    mine = {o.id: o for o in db.scalars(_current_offerings(user)).unique()}
    others = {o.id: o for o in taken_for_others(db, user) if o.id not in mine} if user.role == "teacher" else {}
    held = [m for m in Schedule(db, [*mine.values(), *others.values()]).held(day, day)
            if m.offering.id in mine or user.id in m.teacher_ids]
    if not held:
        return []
    taken = {tuple(r) for r in db.execute(select(AttendanceSheet.class_offering_id, AttendanceSheet.for_day).where(
        AttendanceSheet.sheet_date == day, AttendanceSheet.class_offering_id.in_([m.offering.id for m in held])))}
    held.sort(key=lambda m: (m.key in taken, m.start is None, m.start or time(0), m.offering.subject.code, m.offering.section.name))
    return [
        TodayClassOut(offering_id=o.id, subject_code=o.subject.code, subject_name=o.subject.name,
                      section_name=o.section.name if o.section else None, taken=m.key in taken, for_day=m.for_day,
                      start=m.start, end=m.end, room=m.room, moved=m.state == "moved",
                      teacher=m.substitute.teacher.full_name if m.substitute else None,
                      substitute=m.substitute is not None and o.id not in mine)
        for m in held for o in (m.offering,)
    ]


def home(db: Session, user: User, now: datetime, day: date) -> HomeOut:
    out = _work(db, user, now, day)
    out.coming_up = notices.coming_up(db, user)
    if user.role == "teacher":
        out.questions = resource_questions.open_questions(db, user)
    return out


def _work(db: Session, user: User, now: datetime, day: date) -> HomeOut:
    if user.role == "student":
        return HomeOut(work=student_work(db, user, now))
    today = classes_today(db, user, day)
    taken = sum(c.taken for c in today)
    if user.role == "teacher":
        return HomeOut(classes_today=today, classes_total=len(today), classes_taken=taken)
    return HomeOut(  # admin
        work=_due_this_week(db, user, now),
        classes_today=[c for c in today if not c.taken],
        classes_total=len(today), classes_taken=taken,
    )

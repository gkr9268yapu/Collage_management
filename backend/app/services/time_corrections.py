"""Correcting arrival times, classes without attendance, and the reminders (Stage 17). The numbers are the rules of the
college paper.

- An employee who forgot to scan sends the time and a reason. Who corrects their times confirms it, writes another time,
  or refuses it with a reason (7.3). They can also write a day alone; the person is told.
- A corrected day can go back to what was scanned. The scans themselves are never changed.
- A class without attendance: the teacher can add it for some days (setting past_edit_days). After that HR confirms with
  a reason that it was taught, and the admin adds the attendance of the students (7.9).
- Reminders (scripts/send_reminders.py): the person who teaches, some minutes after the first class began (7.2, 7.4);
  other employees after the start of their work; and HR, when attendance was taken without a scan (7.3).
"""
from collections.abc import Iterable
from datetime import date, datetime, time, timedelta

from fastapi import BackgroundTasks, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import levels as lv
from app.core.database import local_day, utcnow
from app.models import AcademicSession, AttendanceSheet, ClassOffering, ClassTaught, StaffDay, StaffScan, TimeRequest, User
from app.schemas.staff_times import (
    AskTimeIn,
    CorrectIn,
    EmptyClass,
    MissingClass,
    MissingDay,
    MissingOut,
    Taught,
    TaughtIn,
    TimeAnswerIn,
    WaitingTime,
)
from app.services import attendance, class_control, employees, notify, schedule
from app.services import staff_times as st
from app.services.change_log import acting
from app.services.class_control import short_day
from app.services.class_times import brief, saved_keys, section_name
from app.services.schedule import Meeting, Schedule
from app.services.settings import get_int
from app.services.staff_times import FAR, Book, Rights

WAITING, DONE, REFUSED, TAKEN_BACK = "waiting", "done", "refused", "taken_back"
TOO_LATE = timedelta(hours=4)  # after that a reminder does not help any more (the server was off)


def _error(code: int, message: str) -> HTTPException:
    return HTTPException(code, message)


def _bad(message: str) -> HTTPException:
    return _error(status.HTTP_422_UNPROCESSABLE_CONTENT, message)


def _push(background: BackgroundTasks, db: Session, people: Iterable[int], kind: str, title: str, body: str, **data) -> None:
    if people := set(people):
        notify.queue(background, db, people, notify.Push(
            title=notify._short(title, 120), body=notify._short(body, 250), data={"type": kind, **{k: str(v) for k, v in data.items()}}))


def _words(day: date, arrived: datetime | None, left: datetime | None = None) -> str:
    return short_day(day) + (f", arrived {arrived:%H:%M}" if arrived else "") + (f", left {left:%H:%M}" if left else "")


# ---------- writing a day ----------
def _check_day(db: Session, u: User, day: date) -> None:
    today, e = attendance.today(), u.employee
    if why := st.why_not_scan(u):
        raise _bad(why)
    if day > st.work_day(db, u, class_control.now()):
        raise _bad("This day is still to come")
    if (today - day).days > FAR:
        raise _bad("This day is more than a year ago")
    if e is not None and ((e.first_day and day < e.first_day) or (e.last_day and day > e.last_day)):
        raise _bad("This person did not work at the college on this day")


def _times(db: Session, u: User, day: date, arrived: time, left: time | None) -> tuple[datetime, datetime | None]:
    a, b = st.moment(db, u, day, arrived), None if left is None else st.moment(db, u, day, left)
    if a > class_control.now() or (b is not None and b > class_control.now()):
        raise _bad("This time is still to come")
    if b is not None and b <= a:
        raise _bad("The leaving time must be after the arrival")
    return a, b


def _waiting(db: Session, user_id: int, day: date) -> TimeRequest | None:
    return db.scalar(select(TimeRequest).where(TimeRequest.user_id == user_id, TimeRequest.day == day, TimeRequest.status == WAITING))


def _may(db: Session, actor: User, u: User) -> Rights:
    rights = Rights(db, actor)
    if why := rights.why_not(u):
        raise _error(status.HTTP_403_FORBIDDEN, why)
    acting(db, actor, rights.level(u))
    return rights


def _answered(r: TimeRequest, actor: User, new: str, answer: str | None = None) -> None:
    r.status, r.answer, r.answered_by, r.answered_at = new, answer, actor.id, utcnow()


def _write(db: Session, actor: User, u: User, day: date, arrived: datetime | None, left: datetime | None, reason: str, request: TimeRequest | None) -> None:
    row = st.day_row(db, u, day)
    row.arrived_at, row.left_at, row.absent, row.reason = arrived, left, arrived is None, reason
    row.typed_by, row.typed_at = actor.id, utcnow()
    if request is not None:
        row.request_id = request.id


def correct(background: BackgroundTasks, db: Session, actor: User, u: User, day: date, body: CorrectIn) -> None:
    """HR writes the times, or that the person was not here. A question of this day is answered with it."""
    st.lock(db, u.id)
    _may(db, actor, u)
    _check_day(db, u, day)
    if body.absent:
        if day >= st.work_day(db, u, class_control.now()):
            raise _bad("This day is not over. The person can still come")
        arrived = left = None
    else:
        if body.arrived is None:
            raise _bad("Write when the person arrived")
        arrived, left = _times(db, u, day, body.arrived, body.left)
    request = _waiting(db, u.id, day)
    if request is not None:
        _answered(request, actor, DONE)
    _write(db, actor, u, day, arrived, left, body.reason, request)
    db.commit()
    _push(background, db, {u.id}, "my_times", "You are marked as not here" if body.absent else "Your times were corrected",
          _words(day, arrived, left), day=day)


def undo(background: BackgroundTasks, db: Session, actor: User, u: User, day: date) -> None:
    """Back to what was scanned. A question that was answered with this correction waits again."""
    st.lock(db, u.id)
    _may(db, actor, u)
    row = db.get(StaffDay, (u.id, day), populate_existing=True)
    if row is None or row.typed_by is None:
        raise _error(status.HTTP_409_CONFLICT, "Nobody has corrected this day")
    scans = list(db.scalars(select(StaffScan.at).where(StaffScan.user_id == u.id, StaffScan.day == day).order_by(StaffScan.at)))
    row.arrived_at, row.left_at = scans[0] if scans else None, scans[-1] if len(scans) > 1 else None
    row.absent, row.reason, row.typed_by, row.typed_at = False, None, None, None
    if row.request_id is not None:
        r = db.get(TimeRequest, row.request_id)
        row.request_id = None
        if r.status == DONE and _waiting(db, u.id, day) is None:
            r.status, r.answer, r.answered_by, r.answered_at = WAITING, None, None, None
    db.commit()
    _push(background, db, {u.id}, "my_times", "The correction of your times was taken back", _words(day, row.arrived_at, row.left_at), day=day)


# ---------- "I forgot to scan" ----------
def ask(background: BackgroundTasks, db: Session, u: User, body: AskTimeIn) -> None:
    _check_day(db, u, body.day)
    st.lock(db, u.id)
    arrived, left = _times(db, u, body.day, body.arrived, body.left)
    if _waiting(db, u.id, body.day):
        raise _error(status.HTTP_409_CONFLICT, "You have asked for this day already")
    r = TimeRequest(user_id=u.id, user=u, day=body.day, arrived_at=arrived, left_at=left, reason=body.reason, status=WAITING, created_at=utcnow())
    db.add(r)
    db.commit()
    _push(background, db, Rights(db).correctors(u), "time_request", f"Forgot to scan: {u.full_name}", _words(body.day, arrived, left), request_id=r.id)


def _request(db: Session, request_id: int) -> TimeRequest:
    r = db.get(TimeRequest, request_id)
    if r is None:
        raise _error(status.HTTP_404_NOT_FOUND, "Not found")
    st.lock(db, r.user_id)
    db.refresh(r)
    return r


def take_back(db: Session, u: User, request_id: int) -> None:
    r = _request(db, request_id)
    if r.user_id != u.id:
        raise _error(status.HTTP_404_NOT_FOUND, "Not found")
    if r.status != WAITING:
        raise _error(status.HTTP_409_CONFLICT, "This was answered already")
    r.status = TAKEN_BACK
    db.commit()


def answer(background: BackgroundTasks, db: Session, actor: User, request_id: int, body: TimeAnswerIn) -> None:
    r = _request(db, request_id)
    u = st.get(db, actor, r.user_id)
    _may(db, actor, u)
    if r.status != WAITING:
        raise _error(status.HTTP_409_CONFLICT, "This was answered or taken back already")
    text = (body.answer or "").strip() or None
    if not body.accept and (text is None or len(text) < 3):
        raise _bad("Write the reason")
    _answered(r, actor, DONE if body.accept else REFUSED, text)
    if body.accept:
        _write(db, actor, u, r.day, r.arrived_at, r.left_at, r.reason, r)
    db.commit()
    _push(background, db, {u.id}, "my_times", "Your times were confirmed" if body.accept else "Your times were not confirmed",
          _words(r.day, r.arrived_at, r.left_at) + (f": {text}" if text else ""), day=r.day)


def ask_again(db: Session, actor: User, request_id: int) -> None:
    """The way back of a refusal: it waits again."""
    r = _request(db, request_id)
    _may(db, actor, st.get(db, actor, r.user_id))
    if r.status != REFUSED or _waiting(db, r.user_id, r.day) is not None:
        raise _error(status.HTTP_409_CONFLICT, "Only a refused question can be opened again")
    r.status, r.answer, r.answered_by, r.answered_at = WAITING, None, None, None
    db.commit()


# ---------- classes without attendance ----------
def _offerings(db: Session, first: date, last: date) -> list[ClassOffering]:
    return list(db.scalars(select(ClassOffering).join(AcademicSession, AcademicSession.id == ClassOffering.academic_session_id).where(
        AcademicSession.status != "planned", AcademicSession.start_date <= last, AcademicSession.end_date >= first)).unique())


def _class(m: Meeting) -> dict:
    return {"offering_id": m.offering.id, "for_day": m.for_day, "day": m.day, "start": m.start, "end": m.end,
            "subject": m.offering.subject.name, "section": section_name(m.offering)}


def _teachers(db: Session, m: Meeting) -> list[User]:
    return [m.substitute.teacher] if m.substitute else sorted(m.offering.teachers, key=lambda t: t.full_name)


def _empty_classes(db: Session, rights: Rights, first: date, last: date) -> list[EmptyClass]:
    """Classes of days that are over, whose attendance nobody took."""
    last = min(last, attendance.today() - st.ONE_DAY)
    if last < first:
        return []
    meetings = Schedule(db, _offerings(db, first, last)).held(first, last)
    saved, days = saved_keys(db, meetings), get_int(db, "past_edit_days", 7)
    taught = {(t.class_offering_id, t.for_day): t for t in db.scalars(select(ClassTaught).where(
        ClassTaught.class_offering_id.in_({m.offering.id for m in meetings})))} if meetings else {}
    names = {i: db.get(User, i) for t in taught.values() for i in (t.teacher_id, t.confirmed_by)}
    out = []
    for m in meetings:
        teachers = _teachers(db, m)
        if m.key in saved or not teachers:
            continue
        t, until = taught.get(m.key), m.day + timedelta(days=days)
        whys = [rights.why_not(u) for u in teachers]
        why = None if None in whys else whys[0]
        out.append(EmptyClass(
            **_class(m), teachers=[brief(u) for u in teachers], until=until,
            taught=Taught(teacher=brief(names[t.teacher_id]), reason=t.reason, by=names[t.confirmed_by].full_name, at=t.confirmed_at) if t else None,
            may_confirm=t is None and why is None and attendance.today() > until,
            may_undo=t is not None and rights.why_not(names[t.teacher_id]) is None, why_not=why))
    return out


def _meeting(db: Session, offering_id: int, for_day: date) -> Meeting:
    o = db.get(ClassOffering, offering_id)
    m = Schedule(db, [o]).meeting(o, for_day) if o is not None and o.academic_session.status != "planned" else None
    if m is None or m.day is None or m.day >= attendance.today():
        raise _error(status.HTTP_404_NOT_FOUND, "There was no class then")
    return m


def confirm_taught(background: BackgroundTasks, db: Session, actor: User, body: TaughtIn) -> None:
    m = _meeting(db, body.offering_id, body.for_day)
    teachers = {u.id: u for u in _teachers(db, m)}
    if body.teacher_id is None and len(teachers) != 1:
        raise _bad("Choose who taught the class")
    teacher = teachers.get(body.teacher_id or next(iter(teachers)))
    if teacher is None:
        raise _bad("This person does not teach this class")
    _may(db, actor, teacher)
    if m.key in saved_keys(db, [m]):
        raise _error(status.HTTP_409_CONFLICT, "The attendance of this class was taken by now")
    if db.get(ClassTaught, m.key):
        raise _error(status.HTTP_409_CONFLICT, "This class was confirmed already")
    until = m.day + timedelta(days=get_int(db, "past_edit_days", 7))
    if attendance.today() <= until:
        raise _bad(f"The teacher can add the attendance until {short_day(until)}")
    db.add(ClassTaught(class_offering_id=m.offering.id, for_day=m.for_day, teacher_id=teacher.id, reason=body.reason,
                       confirmed_by=actor.id, confirmed_at=utcnow()))
    try:
        db.commit()
    except IntegrityError:  # two people at the same moment
        db.rollback()
        raise _error(status.HTTP_409_CONFLICT, "This class was confirmed already") from None
    _push(background, db, set(notify.admins(db)) - {actor.id}, "class_taught", "Please add the attendance of a class",
          f"{m.offering.subject.name}, {section_name(m.offering)}, {short_day(m.day)}. HR confirmed that {teacher.full_name} taught it",
          offering_id=m.offering.id, day=m.day, for_day=m.for_day)


def undo_taught(db: Session, actor: User, offering_id: int, for_day: date) -> None:
    t = db.get(ClassTaught, (offering_id, for_day))
    if t is None:
        raise _error(status.HTTP_404_NOT_FOUND, "This class is not confirmed")
    _may(db, actor, db.get(User, t.teacher_id))
    db.delete(t)
    db.commit()


# ---------- the page Missing records ----------
def _took(db: Session, first: date, last: date) -> dict[tuple[int, date], list[MissingClass]]:
    """Whose attendance was taken by whom. Only the teacher of the class: an admin can add it from everywhere. The
    attendance must be from the same day, because an older one says nothing about where the teacher was."""
    sheets = [s for s in db.scalars(select(AttendanceSheet).where(AttendanceSheet.sheet_date.between(first, last), schedule.counts()))
              if local_day(s.created_at) == s.sheet_date]
    offerings = {o.id: o for o in db.scalars(select(ClassOffering).where(ClassOffering.id.in_({s.class_offering_id for s in sheets}))).unique()} if sheets else {}
    plan, out = Schedule(db, offerings.values()), {}
    for s in sheets:
        m = plan.meeting(offerings[s.class_offering_id], s.for_day)
        if m is not None and m.day == s.sheet_date and s.taken_by in m.teacher_ids:
            out.setdefault((s.taken_by, s.sheet_date), []).append(MissingClass(**_class(m)))
    return out


def _lists(db: Session, viewer: User, month: date) -> tuple[list[MissingDay], list[MissingDay], list[EmptyClass]]:
    first, last = st.month_of(month)
    start, today = st.since(db), attendance.today()
    if start is None or start > last or first > today:
        return [], [], []
    first, last = max(first, start), min(last, today)
    users, rights = st.people(db, viewer), Rights(db, viewer)
    book, took = Book(db, users, first, last), _took(db, first, last)
    no_scan, taken = [], []
    for u in users:
        why = rights.why_not(u)
        for i in range((last - first).days, -1, -1):
            day = first + timedelta(days=i)
            classes = took.get((u.id, day), [])
            row = book.rows.get((u.id, day))
            if row is not None and (row.arrived_at or row.absent):
                continue
            d = book.day(u, day)
            if d.request is not None and d.request.status == WAITING:
                continue  # it stands in the first list
            if classes or d.state == "missing":
                (taken if classes else no_scan).append(MissingDay(
                    employee=brief(u), kind=employees.kind_of(u), day=day, starts=d.starts, classes=classes, may_correct=why is None, why_not=why))
    empty = _empty_classes(db, rights, first, last)
    if lv.only_theirs(viewer):  # management with only the tick "Leave" sees only the classes of these teachers
        ids = {u.id for u in users}
        empty = [c for c in empty if ids & {t.id for t in c.teachers}]
    key = lambda d: (-d.day.toordinal(), d.employee.full_name)  # noqa: E731
    return sorted(no_scan, key=key), sorted(taken, key=key), empty[::-1]


def missing(db: Session, viewer: User, month: date | None) -> MissingOut:
    first, _ = st.month_of(month or attendance.today())
    no_scan, taken, empty = _lists(db, viewer, first)
    rights, visible = Rights(db, viewer), {u.id for u in st.people(db, viewer)}
    waiting = [r for r in db.scalars(select(TimeRequest).where(TimeRequest.status == WAITING).order_by(TimeRequest.day, TimeRequest.id)) if r.user_id in visible]
    scans: dict[tuple[int, date], list[datetime]] = {}
    for s in db.scalars(select(StaffScan).where(StaffScan.user_id.in_({r.user_id for r in waiting}), StaffScan.day.in_({r.day for r in waiting})).order_by(
            StaffScan.at)) if waiting else ():
        scans.setdefault((s.user_id, s.day), []).append(s.at)
    before = _lists(db, viewer, first - st.ONE_DAY)
    return MissingOut(
        month=first, since=st.since(db), no_scan=no_scan, taken=taken, classes=empty, before=sum(len(x) for x in before),
        asked=[WaitingTime(employee=brief(r.user), request=st.request_out(r), scans=scans.get((r.user_id, r.day), []),
                           may_correct=(why := rights.why_not(r.user)) is None, why_not=why) for r in waiting])


# ---------- every few minutes ----------
def daily(db: Session) -> int:
    """The reminders. Returns how many employees were reminded to scan."""
    db.commit()  # so that the reads are fresh
    if st.since(db) is None:
        return 0
    now, today, wait = class_control.now(), attendance.today(), timedelta(minutes=get_int(db, "scan_reminder_minutes", 10))
    users, tasks, n = st.people(db), BackgroundTasks(), 0
    book, took, rights = Book(db, users, today - st.ONE_DAY, today), _took(db, today, today), Rights(db)
    for u in users:
        day = st.work_day(db, u, now)
        row = book.rows.get((u.id, day))
        if row is not None and (row.arrived_at or row.absent):
            continue
        if (row is None or row.reminded_at is None) and (begin := _begins(book, u, day)) and begin + wait <= now <= begin + wait + TOO_LATE \
                and _mark(db, u, day, "reminded_at"):
            _push(tasks, db, {u.id}, "scan_reminder", "Please scan the QR code at the door",
                  "Your class has started, and you have not scanned today" if u.role == "teacher" else "Your work has started, and you have not scanned today", day=day)
            n += 1
        classes = [c for c in took.get((u.id, today), []) if now >= (datetime.combine(today, c.end) if c.end else now)]
        if classes and (row is None or row.hr_told_at is None) and _mark(db, u, today, "hr_told_at"):
            _push(tasks, db, rights.correctors(u), "scan_missing", f"Attendance taken, but no scan: {u.full_name}",
                  f"{short_day(today)}, " + ", ".join(f"{c.subject} ({c.section})" for c in classes), employee_id=u.id, day=today)
    for task in tasks.tasks:
        task.func(*task.args, **task.kwargs)
    return n


def _begins(book: Book, u: User, day: date) -> datetime | None:
    """When this person had to be here. A teacher: the first class that really takes place (7.4)."""
    if u.role == "teacher":
        starts = [m.start for m in book.classes[u.id, day] if m.start is not None]
        return datetime.combine(day, min(starts)) if starts else None
    if not book.is_work_day(u, day) or day in book.holidays or (leave := book.leave(u, day)) == "day":
        return None
    start = st.hours_of(book.db, u)[0]
    return datetime.combine(day, max(start, book.half) if leave == "first" else start)


def _mark(db: Session, u: User, day: date, column: str) -> bool:
    """Once a day. False: this person has scanned by now."""
    st.lock(db, u.id)
    row = st.day_row(db, u, day)
    if row.arrived_at is not None or row.absent:
        db.rollback()
        return False
    setattr(row, column, utcnow())
    db.commit()
    return True

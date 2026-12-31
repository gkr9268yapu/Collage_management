"""Leave of employees (Stage 16 parts 2 and 3). The numbers are the rules of the college paper.

1. The employee asks: whole days or half a day, paid or with deduction, and why (6.4). HR can write it for somebody.
2. HR checks it, chooses the kind, and sends it on (6.8). HR does not refuse (6.9). The leave of a person of HR goes
   directly to step 3 (6.7), and so does every leave while the college has no HR.
3. The founder, or management with the tick "Leave", approves or refuses. One answer is enough (1.7). Nobody answers the
   own leave, or one that they checked (6.10).

Part-time employees have no kind: a class that is not taught is not paid.

Classes of a teacher on leave: the admin is told when the leave is approved (4.8), or when it is still open one day
before the first class (4.11, 4.12). When the leave is refused or taken back, the classes go back by themselves (4.13).
What a substitute has taught already stays, and the teacher gets these days with deduction (4.14).

The way back: the employee takes the leave back until its first day, HR takes back what was sent, and who answered takes
the answer back or corrects the days.
"""
from collections.abc import Iterable
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from fastapi import BackgroundTasks, HTTPException, status
from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.core import levels as lv
from app.core.database import utcnow
from app.models import AcademicSession, ClassChange, ClassOffering, EmployeeLeave, EmployeeLeaveDay, ManagementRight, TeacherAssignment, User, UserLevel
from app.schemas.leave import (
    EmployeeLeaveOut,
    LeaveAnswerIn,
    LeaveAskIn,
    LeaveBoard,
    LeaveCheckIn,
    LeaveClass,
    LeaveClassesOut,
    LeaveDaysIn,
    LeaveFull,
    LeaveOut,
    LeavePlan,
    LeavePreview,
    LeaveWriteIn,
    MyLeaveOut,
)
from app.schemas.timetable import ClassKey, DecisionIn
from app.services import access, attendance, class_control, employees, notify, schedule
from app.services import leave_days as ld
from app.services.class_times import brief, meeting_out, section_name
from app.services.leave_days import APPROVED, LIVE, PAID, REFUSED, SENT, SICK, TAKEN_BACK, UNPAID, WAITING
from app.services.schedule import Meeting, Schedule

FAR = 366  # days, back and ahead
KIND_WORDS = {PAID: "paid leave", SICK: "paid sick leave", UNPAID: "leave with deduction", None: "leave"}
PART_WORDS = {"day": "", "first": ", first half of the day", "second": ", second half of the day"}
ONE_DAY = timedelta(days=1)


def _error(code: int, message: str) -> HTTPException:
    return HTTPException(code, message)


def _bad(message: str) -> HTTPException:
    return _error(status.HTTP_422_UNPROCESSABLE_CONTENT, message)


def _conflict(message: str) -> HTTPException:
    return _error(status.HTTP_409_CONFLICT, message)


def words(l: EmployeeLeave) -> str:
    """Thu 7 Jan to Mon 11 Jan"""
    days = dict.fromkeys(class_control.short_day(d) for d in (l.first_day, l.last_day))
    return " to ".join(days) + PART_WORDS[l.part]


# ---------- who ----------
def _hr(db: Session, but: int) -> set[int]:
    return set(db.scalars(select(UserLevel.user_id).join(User, User.id == UserLevel.user_id).where(
        UserLevel.level == lv.HR, User.is_active.is_(True), User.id != but)))


def _direct(db: Session, u: User) -> bool:
    """6.7, and nothing gets stuck while nobody works in HR."""
    return lv.is_hr(u) or not _hr(db, u.id)


def _management(db: Session) -> set[int]:
    return set(db.scalars(select(ManagementRight.user_id).join(User, User.id == ManagementRight.user_id).where(
        ManagementRight.right_key == "decide_leave", User.is_active.is_(True))))


def _may_answer(db: Session, l: EmployeeLeave) -> set[int]:
    """Everybody who can answer this leave. The founder who only looks (1.4) still answers what nobody else can."""
    who = _management(db) - {l.employee_id, l.checked_by, l.asked_by}
    if access.answered_by(db) == "both" or not who:
        who |= set(db.scalars(select(UserLevel.user_id).join(User, User.id == UserLevel.user_id).where(
            UserLevel.level == lv.FOUNDER, User.is_active.is_(True)))) - {l.checked_by, l.asked_by}
    return who


def _with_approvers(db: Session, l: EmployeeLeave) -> bool:
    return l.status == SENT or (l.status == WAITING and _direct(db, l.employee))


def why_not_answer(db: Session, actor: User, l: EmployeeLeave) -> str | None:
    if not _with_approvers(db, l):
        return None
    if actor.id == l.employee_id:
        return "Nobody answers the own leave"
    if actor.id in (l.checked_by, l.asked_by):
        return "You checked this leave yourself, so somebody else must answer it"
    if actor.id not in _may_answer(db, l):
        return "You chose that only management answers the requests, on the page People and access"
    return None


def _may_undo_answer(actor: User, l: EmployeeLeave) -> bool:
    """Who answered it; or the founder, for an answer of management."""
    return l.status in (APPROVED, REFUSED) and actor.id != l.employee_id and lv.may_decide_leave(actor) and (
        l.answered_by == actor.id or (lv.is_founder(actor) and l.answered_level != lv.FOUNDER))


def why_not_ask(u: User) -> str | None:
    return "The founder does not ask for leave here" if lv.is_founder(u) else None


# ---------- the classes ----------
def _offerings(db: Session, first: date, last: date) -> list[ClassOffering]:
    return list(db.scalars(select(ClassOffering).join(AcademicSession, AcademicSession.id == ClassOffering.academic_session_id).where(
        AcademicSession.status != "completed", AcademicSession.start_date <= last, AcademicSession.end_date >= first)).unique())


def _of_teacher(db: Session, u: User, first: date, last: date) -> Schedule:
    """The classes of this teacher, and those that the teacher takes for somebody else."""
    if u.role != "teacher":
        return Schedule(db, [])
    mine = set(db.scalars(select(TeacherAssignment.class_offering_id).where(TeacherAssignment.teacher_id == u.id))) | set(db.scalars(
        select(ClassChange.class_offering_id).where(ClassChange.teacher_id == u.id, schedule.is_open())))
    return Schedule(db, [o for o in _offerings(db, first, last) if o.id in mine])


def _touched(plan: Schedule, u: User, l: EmployeeLeave, half: time) -> list[Meeting]:
    """The classes that the employee can't teach because of this leave, also those that have a substitute by now."""
    return [m for m in plan.held(l.first_day, l.last_day) if ld.covers(l, m, half)
            and (u.id in m.teacher_ids or (m.substitute is not None and m.substitute.leave_id is not None and m.substitute.leave_id == l.id))]


def _begins(m: Meeting) -> datetime:
    return datetime.combine(m.day, m.start or time(0))


def _open_classes(db: Session, l: EmployeeLeave) -> tuple[Schedule, list[Meeting]]:
    """Classes that have not started, and nobody is there to teach them."""
    plan, half = _of_teacher(db, l.employee, l.first_day, l.last_day), ld.half_day(db)
    leaves = ld.live(db, l.first_day, l.last_day)
    return plan, [m for m in _touched(plan, l.employee, l, half) if l.employee_id in m.teacher_ids and not class_control._started(m)
                  and ld.away(leaves, m, half) is not None]


def _substituted(db: Session, l: EmployeeLeave) -> tuple[list[Meeting], list[Meeting]]:
    """The classes that a substitute has because of this leave: (over or begun, still to come)."""
    changes = list(db.scalars(select(ClassChange).where(ClassChange.leave_id == l.id, schedule.is_open())))
    offerings = {o.id: o for o in db.scalars(select(ClassOffering).where(ClassOffering.id.in_({c.class_offering_id for c in changes}))).unique()}
    plan = Schedule(db, offerings.values())
    found = [m for c in changes if (m := plan.meeting(offerings[c.class_offering_id], c.day)) is not None and m.substitute is not None
             and m.substitute.id == c.id]
    return [m for m in found if class_control._started(m)], [m for m in found if not class_control._started(m)]


def _give_back(background: BackgroundTasks, db: Session, actor: User, l: EmployeeLeave, reason: str, still: EmployeeLeave | None = None) -> int:
    """4.13: the first teacher teaches again; the class and the substitute are told. `still`: the leave with other days."""
    half = ld.half_day(db)
    meetings = [m for m in _substituted(db, l)[1] if m.offering.academic_session.status != "completed"
                and (still is None or not ld.covers(still, m, half))]
    if meetings:
        class_control.decide(background, db, actor, DecisionIn(
            classes=[ClassKey(offering_id=m.offering.id, for_day=m.for_day) for m in meetings], kind="usual", reason=reason, anyway=True),
            {m.substitute.id for m in meetings})
    return len(meetings)


# ---------- the way of a leave ----------
def _locked(db: Session, leave_id: int) -> EmployeeLeave:
    l = db.scalar(select(EmployeeLeave).where(EmployeeLeave.id == leave_id).with_for_update(of=EmployeeLeave).execution_options(populate_existing=True))
    if l is None:
        raise _error(status.HTTP_404_NOT_FOUND, "Leave not found")
    _lock_person(db, l.employee_id)
    return l


def _lock_person(db: Session, user_id: int) -> None:
    """One after the other, so that the same paid day can't be used twice."""
    db.scalar(select(User.id).where(User.id == user_id).with_for_update())


def _problem(db: Session, u: User, body: LeaveAskIn | LeaveDaysIn, but: int = 0) -> str | None:
    first, last, today = body.first_day, body.last_day, attendance.today()
    if why := why_not_ask(u):
        return why
    if last < first:
        return "The last day is before the first day"
    if body.part != "day" and first != last:
        return "Half a day is only possible for one day"
    if abs((first - today).days) > FAR or abs((last - today).days) > FAR:
        return "These days are more than a year away. Please check the dates"
    if u.employee and u.employee.last_day and last > u.employee.last_day:
        return f"The last day at the college is {class_control.short_day(u.employee.last_day)}"
    for other in ld.live(db, first, last, u.id):
        if other.id != but and not (other.first_day == other.last_day == first == last and {other.part, body.part} == {"first", "second"}):
            return f"There is a leave on these days already: {words(other)}"
    return None


def _checked_kind(db: Session, u: User, kind: str | None) -> str | None:
    kinds = ld.kinds(db, u)
    if not kinds:
        return None
    if kind not in kinds:
        raise _bad("Choose the kind of leave")
    return kind


def _nothing(db: Session, u: User, l: EmployeeLeave) -> bool:
    return not ld.dates(db, u, l.first_day, l.last_day) and not _touched(_of_teacher(db, u, l.first_day, l.last_day), u, l, ld.half_day(db))


def _new(db: Session, u: User, body: LeaveAskIn) -> EmployeeLeave:
    _lock_person(db, u.id)
    if why := _problem(db, u, body):
        raise _conflict(why) if why.startswith("There is a leave") else _bad(why)
    kind = _checked_kind(db, u, body.kind)
    l = EmployeeLeave(employee_id=u.id, employee=u, status=WAITING, asked_kind=kind, kind=kind, first_day=body.first_day, last_day=body.last_day,
                      part=body.part, reason=body.reason, sent_late=body.first_day < attendance.today(), created_at=utcnow())
    if _nothing(db, u, l):
        raise _bad("These are free days or holidays, so no leave is needed")
    return l


def _count(db: Session, l: EmployeeLeave, all_paid: bool = False) -> bool:
    """Writes down the days with their kind. Returns whether there were enough paid days."""
    u = l.employee
    l.days.clear()
    db.flush()
    if l.kind is None or employees.is_part_time(u):
        l.kind = None
        return True
    days = ld.dates(db, u, l.first_day, l.last_day)
    rows = ld.split(db, u, days, l.part, l.kind, but=l.id or 0)
    enough = l.kind == UNPAID or all(k != UNPAID for _, k, _ in rows)
    if all_paid and not enough:
        rows = ld.split(db, u, days, l.part, l.kind, True)
    l.days += [EmployeeLeaveDay(day=d, kind=k, amount=Decimal(str(n))) for d, k, n in rows]
    return enough


def _saved(db: Session, l: EmployeeLeave) -> EmployeeLeave:
    db.commit()
    db.refresh(l)
    return l


def ask(background: BackgroundTasks, db: Session, u: User, body: LeaveAskIn) -> EmployeeLeave:
    l = _new(db, u, body)
    db.add(l)
    if _direct(db, u):
        db.flush()
        l.status = SENT
        _count(db, l)
    _saved(db, l)
    if l.status == SENT:
        _tell_approvers(background, db, l)
    else:
        _push(background, db, _hr(db, u.id), "leave_check", l, f"Leave to check: {u.full_name}")
    _if_soon(background, db, l, new=True)
    return l


def write(background: BackgroundTasks, db: Session, actor: User, body: LeaveWriteIn) -> EmployeeLeave:
    """HR writes it for somebody, for example for a guard who calls in the morning."""
    u = employees.get(db, actor, body.employee_id)
    if u.id == actor.id:
        raise _error(status.HTTP_403_FORBIDDEN, "Ask for your own leave on the page My leave")
    if employees.state_of(u) == "left":
        raise _conflict(f"{u.full_name} has left the college")
    l = _new(db, u, body)
    l.asked_by = actor.id
    db.add(l)
    db.flush()
    _send(db, actor, l, body)
    _saved(db, l)
    _tell_approvers(background, db, l)
    _push(background, db, {u.id}, "my_leave", l, "HR wrote a leave for you")
    _if_soon(background, db, l, new=True)
    return l


def _send(db: Session, actor: User, l: EmployeeLeave, body: LeaveCheckIn) -> None:
    l.kind = _checked_kind(db, l.employee, body.kind)
    why = (body.extra_reason or "").strip() or None
    if why and l.kind == UNPAID:
        why = None
    l.extra_reason = None if _count(db, l, bool(why)) else why
    l.note, l.status, l.checked_by, l.checked_at = (body.note or "").strip() or None, SENT, actor.id, utcnow()


def check(background: BackgroundTasks, db: Session, actor: User, leave_id: int, body: LeaveCheckIn) -> EmployeeLeave:
    l = _locked(db, leave_id)
    if l.employee_id == actor.id:
        raise _error(status.HTTP_403_FORBIDDEN, "Nobody checks the own leave")
    if l.status != WAITING:
        raise _conflict("This leave was sent on or taken back already")
    if l.kind is None and not employees.is_part_time(l.employee) and body.kind is None:
        raise _bad("Choose the kind of leave")
    asked = l.asked_kind
    _send(db, actor, l, body)
    _saved(db, l)
    _tell_approvers(background, db, l)
    if l.kind != asked:
        _push(background, db, {l.employee_id}, "my_leave", l, f"HR changed your leave to {KIND_WORDS[l.kind]}")
    return l


def undo_check(background: BackgroundTasks, db: Session, actor: User, leave_id: int) -> EmployeeLeave:
    """HR takes back what was sent. What HR wrote for somebody goes away completely."""
    l = _locked(db, leave_id)
    if l.employee_id == actor.id:
        raise _error(status.HTTP_403_FORBIDDEN, "Nobody checks the own leave")
    if l.status != SENT or l.checked_by is None:
        raise _conflict("Only a leave that HR has sent, and that nobody has answered, can be taken back here")
    if l.asked_by is not None:
        return _end(background, db, actor, l, TAKEN_BACK, "The leave was taken back")
    l.days.clear()
    l.status, l.kind, l.extra_reason, l.checked_by, l.checked_at = WAITING, l.asked_kind, None, None, None
    return _saved(db, l)


def _end(background: BackgroundTasks, db: Session, actor: User, l: EmployeeLeave, new: str, reason: str) -> EmployeeLeave:
    """Refused or taken back. What a substitute has taught already is a day with deduction (4.14)."""
    taught, half_or_whole = {m.day for m in _substituted(db, l)[0]}, Decimal(str(ld.amount(l.part)))
    full_time = l.kind is not None and not employees.is_part_time(l.employee)
    l.days.clear()
    db.flush()
    if new == REFUSED and full_time:
        works = set(ld.dates(db, l.employee, l.first_day, l.last_day))
        l.days += [EmployeeLeaveDay(day=d, kind=UNPAID, amount=half_or_whole) for d in sorted(taught & works)]
    l.status = new
    told = l.admin_told_at is not None
    _saved(db, l)
    n = _give_back(background, db, actor, l, reason)
    if told:
        text = f"{words(l)}. {class_control.several(n)} {'goes' if n == 1 else 'go'} back to the teacher" if n else f"{words(l)}. No substitute is needed"
        _push(background, db, set(notify.admins(db)) - {actor.id, l.employee_id}, "leave_classes", l,
              f"No leave: {l.employee.full_name}", text)
    db.refresh(l)
    return l


def answer(background: BackgroundTasks, db: Session, actor: User, leave_id: int, body: LeaveAnswerIn) -> EmployeeLeave:
    l = _locked(db, leave_id)
    if not _with_approvers(db, l):
        raise _conflict("This leave does not wait for an answer any more")
    if why := why_not_answer(db, actor, l):
        raise _error(status.HTTP_403_FORBIDDEN, why)
    text = (body.answer or "").strip() or None
    if not body.approve and (text is None or len(text) < 3):
        raise _bad("Write the reason")
    if l.status == WAITING:  # nobody works in HR any more
        _count(db, l)
    l.answer, l.answered_by, l.answered_at = text, actor.id, utcnow()
    l.answered_level = lv.FOUNDER if lv.is_founder(actor) else lv.MANAGEMENT
    if body.approve:
        l.status = APPROVED
        _saved(db, l)
        _tell_admins(background, db, l)
    else:
        _end(background, db, actor, l, REFUSED, "The leave was not approved")
    done = "approved" if body.approve else "refused"
    _push(background, db, {l.employee_id}, "my_leave", l, f"Your leave was {done}", words(l) + (f": {text}" if text else ""))
    if l.checked_by:
        _push(None, db, {l.checked_by}, "leave_check", l, f"Leave {done}: {l.employee.full_name}")
    return l


def undo_answer(background: BackgroundTasks, db: Session, actor: User, leave_id: int) -> EmployeeLeave:
    """The leave waits for an answer again, and its paid days are counted again."""
    l = _locked(db, leave_id)
    if l.status not in (APPROVED, REFUSED):
        raise _conflict("This leave has no answer")
    if not _may_undo_answer(actor, l):
        raise _error(status.HTTP_403_FORBIDDEN, "Only the person who answered can take the answer back, or the founder")
    if l.status == REFUSED:
        if why := _problem(db, l.employee, LeaveDaysIn(first_day=l.first_day, last_day=l.last_day, part=l.part), l.id):
            raise _conflict(why)
        _count(db, l, bool(l.extra_reason))
        l.admin_told_at = None
    l.status, l.answer, l.answered_by, l.answered_at, l.answered_level = SENT, None, None, None, None
    _saved(db, l)
    _push(background, db, {l.employee_id}, "my_leave", l, "Your leave waits for an answer again")
    _if_soon(background, db, l)
    return l


def correct_days(background: BackgroundTasks, db: Session, actor: User, leave_id: int, body: LeaveDaysIn) -> EmployeeLeave:
    """After the first day: for example somebody came back earlier. The kind stays, and the days are counted again."""
    l = _locked(db, leave_id)
    if l.status != APPROVED:
        raise _conflict("Only an approved leave can be corrected")
    if not _may_undo_answer(actor, l):
        raise _error(status.HTTP_403_FORBIDDEN, "Only the person who approved it can correct it, or the founder")
    if (body.first_day, body.last_day, body.part) == (l.first_day, l.last_day, l.part):
        raise _bad("These are the days that the leave has already")
    if why := _problem(db, l.employee, body, l.id):
        raise _bad(why)
    new = EmployeeLeave(employee_id=l.employee_id, first_day=body.first_day, last_day=body.last_day, part=body.part)
    half = ld.half_day(db)
    if any(not ld.covers(new, m, half) for m in _substituted(db, l)[0]):
        raise _conflict("A substitute has taught on a day that you take away. This day stays in the leave")
    if _nothing(db, l.employee, new):
        raise _bad("These are free days or holidays, so no leave is needed")
    l.first_day, l.last_day, l.part = body.first_day, body.last_day, body.part
    _count(db, l, bool(l.extra_reason))
    _saved(db, l)
    _give_back(background, db, actor, l, "The days of the leave were corrected", l)
    _tell_admins(background, db, l)
    _push(background, db, {l.employee_id}, "my_leave", l, "The days of your leave were corrected")
    db.refresh(l)
    return l


def _may_take_back(l: EmployeeLeave) -> bool:
    return l.status in (WAITING, SENT) or (l.status == APPROVED and attendance.today() < l.first_day)


def take_back(background: BackgroundTasks, db: Session, u: User, leave_id: int) -> EmployeeLeave:
    l = _locked(db, leave_id)
    if l.employee_id != u.id:
        raise _error(status.HTTP_404_NOT_FOUND, "Leave not found")
    if l.status not in LIVE:
        raise _conflict("This leave is refused or taken back already")
    if not _may_take_back(l):
        raise _conflict("The leave has begun. The person who approved it can correct it")
    if _substituted(db, l)[0]:
        raise _conflict("A substitute has taught for you already, so this leave needs an answer")
    tell = {l.checked_by, l.answered_by} - {None} or (_may_answer(db, l) if l.status == SENT else set())
    _end(background, db, u, l, TAKEN_BACK, "The leave was taken back")
    _push(None, db, tell, "leave_check" if l.checked_by else "leave_approval", l, f"Leave taken back: {u.full_name}")
    return l


# ---------- telling ----------
def _push(background: BackgroundTasks | None, db: Session, people: Iterable[int], kind: str, l: EmployeeLeave, title: str, body: str | None = None) -> None:
    """The reason of the leave is never in a notification. Without `background`: only in the bell."""
    push = notify.Push(title=notify._short(title, 120), body=notify._short(body or words(l), 250),
                       data={"type": kind, "leave_id": str(l.id)}, group=f"{kind}-{l.id}")
    if background is None:
        notify.record(db, set(people), push)
    else:
        notify.queue(background, db, set(people), push)


def _tell_approvers(background: BackgroundTasks, db: Session, l: EmployeeLeave) -> None:
    _push(background, db, _may_answer(db, l), "leave_approval", l, f"Leave, please answer: {l.employee.full_name}")


def _tell_admins(background: BackgroundTasks, db: Session, l: EmployeeLeave) -> None:
    """4.8, 4.11: only when a class has nobody."""
    _, missing = _open_classes(db, l)
    if not missing:
        return
    l.admin_told_at = utcnow()
    db.commit()
    n = class_control.several(len(missing))
    title = f"{'On leave' if l.status == APPROVED else 'Leave not confirmed'}: {l.employee.full_name}"
    _push(background, db, set(notify.admins(db)) - {l.employee_id}, "leave_classes", l, title,
          f"{words(l)}. {n} {'needs' if len(missing) == 1 else 'need'} a substitute")


def _soon(db: Session, l: EmployeeLeave) -> bool:
    """Less than one day until the first class, or until the first day of somebody without classes."""
    starts = [_begins(m) for m in _open_classes(db, l)[1]]
    begin = min(starts) if starts else datetime.combine(max(l.first_day, attendance.today()), time(0))
    return begin - class_control.now() <= ONE_DAY


def _if_soon(background: BackgroundTasks, db: Session, l: EmployeeLeave, new: bool = False) -> None:
    """4.12: asked so late that the admin must know at once. Who answers was told a moment ago."""
    if l.status not in (WAITING, SENT) or not _soon(db, l):
        return
    if new:
        l.reminded_at = utcnow()
        db.commit()
    if l.admin_told_at is None:
        _tell_admins(background, db, l)


def daily(db: Session) -> int:
    """Every 15 minutes (scripts/send_reminders.py): leaves without an answer one day before (4.11, 6.11)."""
    n, tasks = 0, BackgroundTasks()
    for l in list(db.scalars(select(EmployeeLeave).where(
            EmployeeLeave.status.in_((WAITING, SENT)), EmployeeLeave.last_day >= attendance.today(),
            EmployeeLeave.first_day <= attendance.today() + timedelta(days=2),
            or_(EmployeeLeave.reminded_at.is_(None), EmployeeLeave.admin_told_at.is_(None)))).unique()):
        if not _soon(db, l):
            continue
        if l.reminded_at is None:
            l.reminded_at = utcnow()
            db.commit()
            waits = _with_approvers(db, l)
            _push(tasks, db, _may_answer(db, l) if waits else _hr(db, l.employee_id), "leave_approval" if waits else "leave_check", l,
                  f"Leave still waits: {l.employee.full_name}", f"{words(l)}. It begins in less than one day")
            n += 1
        if l.admin_told_at is None:
            _tell_admins(tasks, db, l)
    for task in tasks.tasks:
        task.func(*task.args, **task.kwargs)
    return n


# ---------- the pages ----------
class _Names(dict):
    def __init__(self, db: Session, leaves: list[EmployeeLeave]):
        ids = {i for l in leaves for i in (l.asked_by, l.checked_by, l.answered_by) if i}
        super().__init__(db.execute(select(User.id, User.full_name).where(User.id.in_(ids))).tuples().all() if ids else ())


def _out(db: Session, viewer: User, l: EmployeeLeave, names: dict, cls: type = LeaveOut, **more) -> LeaveOut:
    u = l.employee
    if l.days or l.status == REFUSED:
        rows = [(d.day, d.kind, float(d.amount)) for d in l.days]
    else:
        rows = []
    days = sum(n for _, _, n in rows) if rows else len(ld.dates(db, u, l.first_day, l.last_day)) * ld.amount(l.part)
    mine, hr = viewer.id == l.employee_id, lv.is_hr(viewer)
    decides = lv.may_decide_leave(viewer)
    why = why_not_answer(db, viewer, l) if decides else None
    return cls(
        id=l.id, employee=brief(u), employee_kind=employees.kind_of(u), position=employees.position_of(u), part_time=employees.is_part_time(u),
        status=l.status, asked_kind=l.asked_kind, kind=l.kind, first_day=l.first_day, last_day=l.last_day, part=l.part, days=days,
        split=ld.summed(rows), reason=l.reason, sent_late=l.sent_late, asked_at=l.created_at, asked_by=names.get(l.asked_by),
        extra_reason=l.extra_reason, note=None if mine and not decides else l.note, checked_by=names.get(l.checked_by), checked_at=l.checked_at,
        answer=l.answer, answered_by=names.get(l.answered_by), answered_at=l.answered_at,
        may_take_back=mine and _may_take_back(l), may_check=hr and not mine and l.status == WAITING,
        may_undo_check=hr and not mine and l.status == SENT and l.checked_by is not None,
        may_answer=decides and why is None and _with_approvers(db, l), why_not_answer=why, may_undo_answer=_may_undo_answer(viewer, l), **more)


def out(db: Session, viewer: User, leaves: list[EmployeeLeave]) -> list[LeaveOut]:
    names = _Names(db, leaves)
    return [_out(db, viewer, l, names) for l in leaves]


def full(db: Session, viewer: User, l: EmployeeLeave) -> LeaveFull:
    u, half = l.employee, ld.half_day(db)
    days = ld.dates(db, u, l.first_day, l.last_day)
    meetings = _touched(_of_teacher(db, u, l.first_day, l.last_day), u, l, half)
    return _out(
        db, viewer, l, _Names(db, [l]), LeaveFull, plans=_plans(db, u, days, l.part, l.id),
        balances=[] if employees.is_part_time(u) else [ld.balance(db, u, y, l.id) for y in ld.years_of(db, l.first_day, l.last_day)],
        classes=[LeaveClass(offering_id=m.offering.id, for_day=m.for_day, day=m.day, start=m.start, end=m.end, subject=m.offering.subject.name,
                            section=section_name(m.offering), substitute=m.substitute.teacher.full_name if m.substitute and m.substitute.teacher_id != u.id else None)
                 for m in meetings])


def _plans(db: Session, u: User, days: list[date], part: str, but: int = 0) -> list[LeavePlan]:
    plans = []
    for kind in ld.kinds(db, u):
        split = ld.summed(ld.split(db, u, days, part, kind, but=but))
        plans.append(LeavePlan(kind=kind, days=split, enough=kind == UNPAID or split.unpaid == 0))
    return plans


def preview(db: Session, u: User, body: LeaveDaysIn) -> LeavePreview:
    problem = _problem(db, u, body)
    if problem and body.last_day < body.first_day or abs((body.last_day - body.first_day).days) > FAR:
        return LeavePreview(days=0, dates=[], plans=[], classes=0, late=False, problem=problem)
    days = ld.dates(db, u, body.first_day, body.last_day)
    l = EmployeeLeave(employee_id=u.id, first_day=body.first_day, last_day=body.last_day, part=body.part)
    classes = len(_touched(_of_teacher(db, u, body.first_day, body.last_day), u, l, ld.half_day(db)))
    if not days and not classes and not problem:
        problem = "These are free days or holidays, so no leave is needed"
    return LeavePreview(days=len(days) * ld.amount(body.part), dates=days, plans=_plans(db, u, days, body.part), classes=classes,
                        late=body.first_day < attendance.today(), problem=problem)


def _of(db: Session, u: User) -> list[EmployeeLeave]:
    return list(db.scalars(select(EmployeeLeave).where(EmployeeLeave.employee_id == u.id).order_by(
        EmployeeLeave.first_day.desc(), EmployeeLeave.id.desc())).unique())


def _this_year(db: Session, u: User):
    return None if employees.is_part_time(u) or lv.is_founder(u) else ld.balance(db, u, ld.year_of(db, attendance.today()))


def mine(db: Session, u: User) -> MyLeaveOut:
    return MyLeaveOut(part_time=employees.is_part_time(u), kinds=ld.kinds(db, u), balance=_this_year(db, u), leaves=out(db, u, _of(db, u)),
                      why_not_ask=why_not_ask(u))


def of_employee(db: Session, viewer: User, u: User) -> EmployeeLeaveOut:
    if lv.only_teachers(viewer):
        raise _error(status.HTTP_403_FORBIDDEN, "You do not have access to this")
    return EmployeeLeaveOut(part_time=employees.is_part_time(u), balance=_this_year(db, u), leaves=out(db, viewer, _of(db, u)))


def board(db: Session, viewer: User) -> LeaveBoard:
    """The page Leave: what HR checks, who is away, and what waits for the founder or management."""
    today, base = attendance.today(), select(EmployeeLeave).order_by(EmployeeLeave.first_day, EmployeeLeave.id)
    waits = list(db.scalars(base.where(EmployeeLeave.status.in_((WAITING, SENT)))).unique())
    approved = list(db.scalars(base.where(EmployeeLeave.status == APPROVED, EmployeeLeave.last_day >= today)).unique())
    sent = [l for l in waits if _with_approvers(db, l)]
    return LeaveBoard(check=out(db, viewer, [l for l in waits if l not in sent]), sent=out(db, viewer, sent),
                      now=out(db, viewer, [l for l in approved if l.first_day <= today]),
                      coming=out(db, viewer, [l for l in approved if l.first_day > today]))


def _search(stmt: Select, search: str | None) -> Select:
    if not search:
        return stmt
    return stmt.join(User, User.id == EmployeeLeave.employee_id).where(
        or_(User.full_name.contains(search, autoescape=True), User.login_id.contains(search, autoescape=True)))


def answered(db: Session, viewer: User, search: str | None, limit: int, offset: int) -> tuple[list[LeaveOut], int]:
    """The last answer first."""
    stmt = _search(select(EmployeeLeave).where(EmployeeLeave.status.in_((APPROVED, REFUSED))), search)
    n = db.scalar(select(func.count()).select_from(stmt.with_only_columns(EmployeeLeave.id).subquery()))
    rows = list(db.scalars(stmt.order_by(EmployeeLeave.answered_at.desc(), EmployeeLeave.id.desc()).limit(limit).offset(offset)).unique())
    return out(db, viewer, rows), n


def to_answer(db: Session, viewer: User, search: str | None) -> list[LeaveOut]:
    """The list of the founder and management, the earliest day first. The own leave is not in it."""
    stmt = _search(select(EmployeeLeave).where(EmployeeLeave.status.in_((WAITING, SENT)), EmployeeLeave.employee_id != viewer.id), search)
    return out(db, viewer, [l for l in db.scalars(stmt.order_by(EmployeeLeave.first_day, EmployeeLeave.id)).unique() if _with_approvers(db, l)])


def get(db: Session, leave_id: int) -> EmployeeLeave:
    l = db.get(EmployeeLeave, leave_id)
    if l is None:
        raise _error(status.HTTP_404_NOT_FOUND, "Leave not found")
    return l


def for_approver(db: Session, leave_id: int) -> EmployeeLeave:
    """Only what reached the founder and management."""
    l = get(db, leave_id)
    if l.answered_by is None and not _with_approvers(db, l):
        raise _error(status.HTTP_404_NOT_FOUND, "Leave not found")
    return l


def classes_to_fill(db: Session) -> list[LeaveClassesOut]:
    """On the page Class control: teachers on leave whose classes have nobody yet. Without the reason of the leave.
    A leave that is not approved shows here from one day before (4.11)."""
    today = attendance.today()
    found = []
    for l in db.scalars(select(EmployeeLeave).where(EmployeeLeave.status.in_(LIVE), EmployeeLeave.last_day >= today).order_by(
            EmployeeLeave.first_day, EmployeeLeave.id)).unique():
        if l.employee.role != "teacher" or (l.status != APPROVED and l.admin_told_at is None and not _soon(db, l)):
            continue
        plan, missing = _open_classes(db, l)
        if missing:
            found.append(LeaveClassesOut(leave_id=l.id, teacher=brief(l.employee), first_day=l.first_day, last_day=l.last_day, part=l.part,
                                         confirmed=l.status == APPROVED, classes=[meeting_out(plan, m) for m in missing]))
    return found

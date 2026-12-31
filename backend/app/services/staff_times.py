"""Arrival times of employees: how one day counts, and who sees and corrects it (Stage 17). Only reads, except day_row().
The numbers are the rules of the college paper. Scanning is in door.py, correcting in time_corrections.py.

- Late is counted from the start of the work: the hours of this person, or those of the college. Some minutes are allowed.
- Nobody is late on a free day, on a holiday, or on a day of leave; and part-time people never are, because they are paid
  by class (7.7). After half a day of leave in the morning, the work begins in the middle of the day.
- The hours are written down with the day (day_row). So another setting later does not make an old day late.
- A person who works through the night (22:00 to 6:00) scans on two dates, but it is one work day.
- Nothing is missing before the first scan at the college.
- HR corrects the times, but not its own: that does the founder, or management with the tick "Leave" (7.10). They
  correct everybody while nobody works in HR.
"""
import calendar
from collections import defaultdict
from collections.abc import Iterable
from datetime import date, datetime, time, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core import levels as lv
from app.core.database import local_day
from app.models import (
    AcademicSession,
    AttendanceSheet,
    ClassChange,
    ClassOffering,
    Employee,
    EmployeeLeave,
    ManagementRight,
    SessionHoliday,
    StaffDay,
    StaffScan,
    TeacherAssignment,
    TimeRequest,
    User,
    UserLevel,
)
from app.schemas.staff_times import (
    EmployeeTimesOut,
    MonthOut,
    MyTimesOut,
    StaffDayOut,
    TimeRequestOut,
    TimesSum,
    TodayOut,
    TodayPerson,
)
from app.services import attendance, class_control, employees, schedule
from app.services import leave_days as ld
from app.services.calendar import parse_weekdays
from app.services.class_times import brief
from app.services.schedule import Meeting, Schedule
from app.services.settings import get_int

ONE_DAY = timedelta(days=1)
FAR = 366  # days back


def _forbidden(message: str) -> HTTPException:
    return HTTPException(status.HTTP_403_FORBIDDEN, message)


# ---------- the work hours ----------
def hours_of(db: Session, u: User) -> tuple[time, time]:
    e = u.employee
    return (e.work_start, e.work_end) if e is not None and e.work_start is not None else employees.college_hours(db)


def _turn(starts: time, ends: time) -> time | None:
    """Of a person who works through the night: before this time it is still the work day of yesterday."""
    if ends > starts:
        return None
    minutes = (ends.hour * 60 + ends.minute + starts.hour * 60 + starts.minute) // 2
    return time(minutes // 60, minutes % 60)


def work_day(db: Session, u: User, now: datetime) -> date:
    turn = _turn(*hours_of(db, u))
    return now.date() - ONE_DAY if turn is not None and now.time() < turn else now.date()


def moment(db: Session, u: User, day: date, t: time) -> datetime:
    """This time on this work day."""
    turn = _turn(*hours_of(db, u))
    return datetime.combine(day + ONE_DAY if turn is not None and t < turn else day, t)


# ---------- who ----------
def why_not_scan(u: User) -> str | None:
    return "The founder does not scan" if lv.is_founder(u) else None


def _active(db: Session, *where) -> set[int]:
    return set(db.scalars(select(UserLevel.user_id).join(User, User.id == UserLevel.user_id).where(User.is_active.is_(True), *where)))


class Rights:
    """Who corrects whose times. Asked once for a whole list."""

    def __init__(self, db: Session, actor: User | None = None):
        self.db, self.actor = db, actor
        self.hr = _active(db, UserLevel.level == lv.HR)

    def direct(self, u: User) -> bool:
        """The times of this person are for the founder and management: people in HR, or while nobody works there."""
        return lv.is_hr(u) or not self.hr - {u.id}

    def why_not(self, u: User) -> str | None:
        if self.actor.id == u.id:
            return "Nobody corrects the own times"
        if self.direct(u):
            return None if lv.may_decide_leave(self.actor) else "The founder or management corrects the times of people in HR"
        return None if lv.is_hr(self.actor) else "HR corrects the times of this person"

    def level(self, u: User) -> str:
        """As what the actor corrects the times of this person, for the change history."""
        return lv.FOUNDER if lv.is_founder(self.actor) else lv.MANAGEMENT if self.direct(u) else lv.HR

    def correctors(self, u: User) -> set[int]:
        """Who is told when something is wrong. The founder who only looks (1.4) is asked only when nobody else can."""
        from app.services import access

        if not self.direct(u):
            return self.hr - {u.id}
        who = set(self.db.scalars(select(ManagementRight.user_id).join(User, User.id == ManagementRight.user_id).where(
            ManagementRight.right_key == "decide_leave", User.is_active.is_(True)))) - {u.id}
        return who | _active(self.db, UserLevel.level == lv.FOUNDER) if access.answered_by(self.db) == "both" or not who else who


def people(db: Session, viewer: User | None = None) -> list[User]:
    """Everybody who should scan. Management with only the tick "Leave" gets only the people whose times they correct."""
    founders = select(UserLevel.user_id).where(UserLevel.level == lv.FOUNDER)
    stmt = select(User).outerjoin(Employee, Employee.user_id == User.id).where(
        User.role != "student", User.is_active.is_(True), User.id.not_in(founders),
        or_(Employee.last_day.is_(None), Employee.last_day >= attendance.today()),
        or_(Employee.first_day.is_(None), Employee.first_day <= attendance.today()))
    found = list(db.scalars(stmt.order_by(User.full_name, User.id).options(selectinload(User.employee), selectinload(User.teacher_profile))).unique())
    if viewer is None or not lv.only_theirs(viewer):
        return found
    rights = Rights(db, viewer)
    return [u for u in found if rights.direct(u)]


def get(db: Session, viewer: User, user_id: int) -> User:
    u = employees.get(db, viewer, user_id) if not lv.only_theirs(viewer) else db.get(User, user_id)
    if u is None or u.role == "student" or (lv.only_theirs(viewer) and not Rights(db, viewer).direct(u)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Employee not found")
    return u


# ---------- what is known about some people in some days ----------
def since(db: Session) -> date | None:
    """The first scan at the college. Before it nothing can be missing."""
    return db.scalar(select(func.min(StaffScan.day)))


class Book:
    def __init__(self, db: Session, users: Iterable[User], first: date, last: date):
        self.db, self.users = db, {u.id: u for u in users}
        self.first, self.last, self.since = first, last, since(db)
        self.now, self.today, self.half = class_control.now(), attendance.today(), ld.half_day(db)
        self.usual, self.allowed, self.weekdays = employees.college_hours(db), get_int(db, "late_minutes", 10), set(employees.college_weekdays(db))
        ids = list(self.users)
        between = lambda column: column.between(first, last)  # noqa: E731
        self.rows = {(r.user_id, r.day): r for r in db.scalars(select(StaffDay).where(StaffDay.user_id.in_(ids), between(StaffDay.day)))}
        self.scans: dict[tuple[int, date], list[StaffScan]] = defaultdict(list)
        for s in db.scalars(select(StaffScan).where(StaffScan.user_id.in_(ids), between(StaffScan.day)).order_by(StaffScan.at)):
            self.scans[s.user_id, s.day].append(s)
        self.requests = {(r.user_id, r.day): r for r in db.scalars(select(TimeRequest).where(
            TimeRequest.user_id.in_(ids), between(TimeRequest.day)).order_by(TimeRequest.id))}  # the last one stays
        self.leaves: dict[int, list[EmployeeLeave]] = defaultdict(list)
        for l in db.scalars(select(EmployeeLeave).where(EmployeeLeave.employee_id.in_(ids), EmployeeLeave.status == ld.APPROVED,
                                                        EmployeeLeave.first_day <= last, EmployeeLeave.last_day >= first)).unique():
            self.leaves[l.employee_id].append(l)
        self.holidays = dict(db.execute(select(SessionHoliday.holiday_date, SessionHoliday.name).where(between(SessionHoliday.holiday_date))).tuples().all())
        self.classes: dict[tuple[int, date], list[Meeting]] = defaultdict(list)
        if teachers := {u.id for u in self.users.values() if u.role == "teacher"}:
            self._load_classes(teachers)
        typed = {r.typed_by for r in self.rows.values() if r.typed_by}
        self.names = dict(db.execute(select(User.id, User.full_name).where(User.id.in_(typed))).tuples().all()) if typed else {}

    def _load_classes(self, teachers: set[int]) -> None:
        offerings = select(ClassOffering).join(AcademicSession, AcademicSession.id == ClassOffering.academic_session_id).where(
            AcademicSession.status != "planned", AcademicSession.start_date <= self.last, AcademicSession.end_date >= self.first,
            or_(ClassOffering.id.in_(select(TeacherAssignment.class_offering_id).where(TeacherAssignment.teacher_id.in_(teachers))),
                ClassOffering.id.in_(select(ClassChange.class_offering_id).where(ClassChange.teacher_id.in_(teachers), schedule.is_open()))))
        for m in Schedule(self.db, self.db.scalars(offerings).unique()).held(self.first, self.last):
            for t in m.teacher_ids & teachers:
                if not any(ld.covers(l, m, self.half) for l in self.leaves[t]):
                    self.classes[t, m.day].append(m)

    # ---------- one person on one day ----------
    def leave(self, u: User, day: date) -> str | None:
        """day / first / second. Two halves are a whole day."""
        parts = {l.part for l in self.leaves[u.id] if l.first_day <= day <= l.last_day}
        return None if not parts else "day" if "day" in parts or len(parts) == 2 else parts.pop()

    def _works_here(self, u: User, day: date) -> bool:
        e = u.employee
        first = (e.first_day if e else None) or (local_day(u.created_at) if u.created_at else day)
        return first <= day and (e is None or e.last_day is None or day <= e.last_day) and not lv.is_founder(u)

    def _weekday(self, u: User, day: date) -> bool:
        e = u.employee
        return day.isoweekday() in (set(parse_weekdays(e.weekdays)) if e is not None and e.weekdays else self.weekdays)

    def is_work_day(self, u: User, day: date) -> bool:
        """Without the holidays and the leave. A part-time teacher comes when there is a class."""
        if not self._works_here(u, day):
            return False
        return bool(self.classes[u.id, day]) if u.role == "teacher" and employees.is_part_time(u) else self._weekday(u, day)

    def hours(self, u: User, day: date) -> tuple[time | None, time | None, int]:
        """The hours to write down with the day. Without a start nobody can be late."""
        e = u.employee
        starts, ends = (e.work_start, e.work_end) if e is not None and e.work_start is not None else self.usual
        return (None if employees.is_part_time(u) or not self.is_work_day(u, day) else starts), ends, self.allowed

    def day(self, u: User, day: date, may_correct: bool = False, may_ask: bool = False) -> StaffDayOut:
        row, leave, holiday = self.rows.get((u.id, day)), self.leave(u, day), self.holidays.get(day)
        starts, ends, allowed = (row.work_start, row.work_end, row.allowed) if row else self.hours(u, day)
        classes = self.classes[u.id, day]
        if holiday or leave == "day":
            starts = None
        elif starts is not None and leave == "first":
            starts = max(starts, self.half)
        elif leave == "second" and starts is not None and starts < self.half < ends:
            ends = self.half
        arrived, due = row.arrived_at if row else None, None if starts is None else datetime.combine(day, starts)
        late = None if arrived is None or due is None else int((arrived.replace(second=0) - due).total_seconds() // 60)
        if arrived is not None:
            state = "here"
        elif row is not None and row.absent:
            state = "absent"
        elif leave == "day":
            state = "leave"
        elif holiday and not classes:
            state = "holiday"
        elif not self.is_work_day(u, day) and not classes:
            state = "free"
        elif day >= self.today or (day == self.today - ONE_DAY and work_day(self.db, u, self.now) == day):
            state = "open"
        else:
            state = "missing" if self.since is not None and day >= self.since else "free"
        scans, request = self.scans[u.id, day], self.requests.get((u.id, day))
        return StaffDayOut(
            day=day, state=state, arrived=arrived, left=row.left_at if row else None, starts=starts, ends=ends if starts else None,
            late=late if late is not None and late > allowed else None, leave=leave, holiday=holiday, classes=len(classes),
            typed_by=self.names.get(row.typed_by) if row else None, typed_at=row.typed_at if row else None, reason=row.reason if row else None,
            scans=[s.at for s in scans], other_phone=any(s.other_phone for s in scans), request=request_out(request) if request else None,
            may_ask=may_ask and state != "absent" and (request is None or request.status != "waiting"), may_correct=may_correct)


def request_out(r: TimeRequest) -> TimeRequestOut:
    return TimeRequestOut(id=r.id, day=r.day, arrived=r.arrived_at, left=r.left_at, reason=r.reason, status=r.status, asked_at=r.created_at, answer=r.answer)


def one_day(db: Session, u: User, day: date) -> StaffDayOut:
    return Book(db, [u], day, day).day(u, day)


def lock(db: Session, user_id: int) -> None:
    """The times of one person are changed one after the other. The commit before it makes the next reads fresh: MySQL
    otherwise shows the data as it was at the first read of this request, without the scan of a moment ago."""
    db.commit()
    db.scalar(select(User.id).where(User.id == user_id).with_for_update())


def day_row(db: Session, u: User, day: date) -> StaffDay:
    """The day to write into, with the hours of this day. After lock(); the caller saves."""
    row = db.get(StaffDay, (u.id, day), populate_existing=True)
    if row is None:
        starts, ends, allowed = Book(db, [u], day, day).hours(u, day)
        row = StaffDay(user_id=u.id, day=day, absent=False, work_start=starts, work_end=ends, allowed=allowed)
        db.add(row)
    return row


# ---------- one month ----------
def month_of(day: date) -> tuple[date, date]:
    return day.replace(day=1), day.replace(day=calendar.monthrange(day.year, day.month)[1])


def _month(db: Session, u: User, month: date | None, may_correct: bool = False, may_ask: bool = False) -> dict:
    today = attendance.today()
    first, last = month_of(month or today)
    book = Book(db, [u], first, min(last, today))
    days = [book.day(u, first + timedelta(days=i), may_correct, may_ask) for i in range((min(last, today) - first).days, -1, -1)]
    late = [d.late for d in days if d.late is not None]
    starts, ends = hours_of(db, u)
    return {"month": first, "days": days, "starts": starts, "ends": ends, "part_time": employees.is_part_time(u), "allowed": book.allowed,
            "since": book.since, "total": TimesSum(
                here=sum(d.state == "here" for d in days), late=len(late), late_minutes=sum(late), missing=sum(d.state == "missing" for d in days),
                absent=sum(d.state == "absent" for d in days), leave=sum(0 if d.leave is None else 1 if d.leave == "day" else 0.5 for d in days
                                                                        if d.state != "free" and d.holiday is None))}


def mine(db: Session, u: User, month: date | None) -> MyTimesOut:
    why = why_not_scan(u)
    return MyTimesOut(**_month(db, u, month, may_ask=why is None), today=None if why else one_day(db, u, work_day(db, u, class_control.now())), why_not_scan=why)


def of_employee(db: Session, viewer: User, u: User, month: date | None) -> EmployeeTimesOut:
    from app.services.door import phone_of

    why = Rights(db, viewer).why_not(u)
    return EmployeeTimesOut(**_month(db, u, month, may_correct=why is None), phone=phone_of(db, u.id), why_not_correct=why)


# ---------- the page Today ----------
def today(db: Session, viewer: User) -> TodayOut:
    day, users, rights = attendance.today(), people(db, viewer), Rights(db, viewer)
    book, now = Book(db, users, day - ONE_DAY, day), class_control.now()
    out = []
    for u in users:
        d = book.day(u, work_day(db, u, now))
        classes = [m.start for m in book.classes[u.id, d.day] if m.start]
        starts = min(classes) if d.starts is None and classes else d.starts
        if d.state == "here":
            state = "left" if d.left else "here"
        elif d.state == "leave":
            state = "leave"
        elif d.state in ("holiday", "free", "absent"):
            state = "free"
        else:
            due = datetime.combine(d.day, starts) if starts else None
            state = "late" if due is not None and now.replace(second=0) > due + timedelta(minutes=book.allowed) else "not_yet"
        e = u.employee
        out.append(TodayPerson(
            employee=brief(u), kind=employees.kind_of(u), position=employees.position_of(u), department_id=e.department_id if e else None,
            department=e.department.name if e and e.department else None, part_time=employees.is_part_time(u), state=state,
            arrived=d.arrived, left=d.left, starts=starts, late=d.late, leave=d.leave, other_phone=d.other_phone, may_correct=rights.why_not(u) is None))
    return TodayOut(day=day, now=now, people=out, since=book.since)

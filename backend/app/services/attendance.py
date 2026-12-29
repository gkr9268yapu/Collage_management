"""Attendance rules: who may mark which day, saving a day, history, summary and export.

Who may change a day (checked here, on the server, every time):
- Never a future date, only dates inside the class's academic session, and only class days
  (not a holiday, and a weekday the session has class on) - for the admin too, so nobody can
  go above 100 % of the session's class days.
- Teacher: only classes assigned to them (checked by the router via app.core.access),
  only while the session is `current`, and only today or the last `past_edit_days` days.
- Head of program with the tick to correct: the classes of the program, while the session is `current`,
  also after those days (1.26).
- What an admin or a head set stays: the teacher can't change it any more (1.27).
- Admin: any day of any session (still not the future).
Only students actively enrolled in the class can be marked. Every change is written to
attendance_audit (old status, new status, who, from where).
"""
import bisect
import csv
import io
from collections import defaultdict
from datetime import date

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.access import CORRECT, correction, corrector, may, rank, refuse_if_locked
from app.core.csv_safe import safe_cell
from app.core.database import local_day, utcnow
from app.core.levels import is_admin
from app.core.student_fields import STUDYING
from app.models import (
    AttendanceAudit,
    AttendanceRecord,
    AttendanceSheet,
    ClassOffering,
    Enrollment,
    User,
)
from app.schemas.attendance import (
    DayCounts,
    DayOut,
    DayStudent,
    HistoryDay,
    HolidayDay,
    MarkIn,
    MyDay,
    RuleOut,
    ScoreOut,
    SummaryOut,
    SummaryStudent,
)
from app.services import leave
from app.services.attendance_marks import MarksRule, load_rule, score
from app.services.calendar import not_a_class_day, parse_weekdays, session_class_dates
from app.services.settings import get_int


def today() -> date:
    """The college's date = the date on the server computer. (Tests replace this.)"""
    return date.today()


# ---------- who may edit ----------
def edit_problem(db: Session, user: User, offering: ClassOffering, day: date) -> tuple[int, str] | None:
    """None if `user` may change attendance of `day`, else (HTTP status, reason)."""
    session = offering.academic_session
    if day > today():
        return status.HTTP_422_UNPROCESSABLE_CONTENT, "You can't mark attendance for a future date"
    if not session.start_date <= day <= session.end_date:
        return (
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"{day} is outside this session ({session.start_date} to {session.end_date})",
        )
    reason = not_a_class_day(session, day)
    if reason:
        return status.HTTP_422_UNPROCESSABLE_CONTENT, reason
    if is_admin(user):
        return None
    if not may(db, user, offering, CORRECT):
        return status.HTTP_403_FORBIDDEN, "You can look at this class, but not change it"
    if session.status != "current":
        return status.HTTP_403_FORBIDDEN, f"This session is {session.status}; only the admin can change it"
    days = get_int(db, "past_edit_days", 7)
    if (today() - day).days > days and not rank(user, offering):
        return status.HTTP_403_FORBIDDEN, f"Teachers can change only the last {days} days; ask the admin"
    return None


# ---------- helpers ----------
def roster(db: Session, offering: ClassOffering) -> list[User]:
    """Students actively enrolled in the class, by student number. Also those whose login is off: they still study."""
    return list(db.scalars(
        select(User)
        .join(Enrollment, Enrollment.student_id == User.id)
        .where(
            Enrollment.class_offering_id == offering.id,
            Enrollment.status == "active",
        )
        .options(selectinload(User.student_profile))
        .order_by(User.login_id.is_(None), User.login_id, User.full_name)
    ))


def _student_no(user: User) -> str:
    return user.student_profile.student_no if user.student_profile else user.login_id


def study_status(user: User) -> str:
    return user.student_profile.study_status if user.student_profile else STUDYING


def _with_former(db: Session, current: list[User], student_ids: set[int]) -> list[tuple[User, bool]]:
    """The current roster, plus (at the end) students who have marks but left the class."""
    known = {u.id for u in current}
    former_ids = student_ids - known
    former = []
    if former_ids:
        former = list(db.scalars(
            select(User).where(User.id.in_(former_ids))
            .options(selectinload(User.student_profile)).order_by(User.login_id)
        ))
    return [(u, True) for u in current] + [(u, False) for u in former]


def _counts(statuses) -> DayCounts:
    statuses = list(statuses)
    return DayCounts(P=statuses.count("P"), LP=statuses.count("LP"), A=statuses.count("A"))


def _sheet(db: Session, offering: ClassOffering, day: date) -> AttendanceSheet | None:
    return db.scalar(select(AttendanceSheet).where(
        AttendanceSheet.class_offering_id == offering.id, AttendanceSheet.sheet_date == day
    ))


def get_or_create_sheet(db: Session, user: User, offering: ClassOffering, day: date) -> AttendanceSheet:
    sheet = _sheet(db, offering, day)
    if sheet is None:
        sheet = AttendanceSheet(class_offering_id=offering.id, sheet_date=day, taken_by=user.id)
        db.add(sheet)
        try:
            with db.begin_nested():  # someone else may create the same day at the same moment
                db.flush()
        except IntegrityError:
            sheet = _sheet(db, offering, day)
    return sheet


def _sheets(db: Session, offering: ClassOffering) -> list[AttendanceSheet]:
    return list(db.scalars(
        select(AttendanceSheet)
        .where(AttendanceSheet.class_offering_id == offering.id)
        .order_by(AttendanceSheet.sheet_date)
    ))


def rule_out(rule: MarksRule) -> RuleOut:
    return RuleOut(lp_weight=rule.lp_weight, max_marks=rule.max_marks, late_streak=rule.late_streak)


def score_out(statuses, rule: MarksRule, class_days: int | None = None, *, with_marks: bool = True) -> ScoreOut:
    out = ScoreOut.model_validate(score(statuses, rule, class_days), from_attributes=True)
    if not with_marks:
        out.marks = None
    return out


def session_ended(offering: ClassOffering) -> bool:
    """Attendance marks exist only once the admin has marked the session completed."""
    return offering.academic_session.status == "completed"


# ---------- one day ----------
def get_day(db: Session, user: User, offering: ClassOffering, day: date) -> DayOut:
    sheet = _sheet(db, offering, day)
    marks = {r.student_id: r.status for r in sheet.records} if sheet else {}
    corrected = {r.student_id: correction(db, user, offering, r.corrected_by) for r in sheet.records} if sheet else {}
    people = _with_former(db, roster(db, offering), set(marks))
    problem = edit_problem(db, user, offering, day)
    away = leave.on_leave(db, offering, day)
    return DayOut(
        offering_id=offering.id,
        date=day,
        today=today(),
        session_start=offering.academic_session.start_date,
        session_end=offering.academic_session.end_date,
        saved=sheet is not None,
        taken_by=sheet.taken_by_user.full_name if sheet else None,
        updated_at=max((r.updated_at for r in sheet.records), default=sheet.updated_at) if sheet else None,
        can_edit=problem is None,
        reason=problem[1] if problem else None,
        counts=_counts(marks.values()),
        students=[
            DayStudent(student_id=u.id, student_no=_student_no(u), full_name=u.full_name,
                       status=marks.get(u.id), enrolled=enrolled, study_status=study_status(u), correction=corrected.get(u.id),
                       on_leave=u.id in away)
            for u, enrolled in people
        ],
    )


def save_day(db: Session, user: User, offering: ClassOffering, day: date, marks: list[MarkIn]) -> DayOut:
    problem = edit_problem(db, user, offering, day)
    if problem:
        raise HTTPException(*problem)

    ids = [m.student_id for m in marks]
    if len(ids) != len(set(ids)):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "A student is listed twice")
    allowed = {u.id for u in roster(db, offering)}
    outsiders = [i for i in ids if i not in allowed]
    if outsiders:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Not enrolled in this class: student id {', '.join(map(str, outsiders))}",
        )

    sheet = get_or_create_sheet(db, user, offering, day)
    source = "admin" if is_admin(user) else "online"
    now = utcnow()
    existing = {r.student_id: r for r in sheet.records}
    corrected_by = corrector(db, user, offering)
    for mark in marks:
        record = existing.get(mark.student_id)
        if record is None:
            record = AttendanceRecord(sheet_id=sheet.id, student_id=mark.student_id, status=mark.status,
                                      marked_by=user.id, corrected_by=corrected_by, client_marked_at=now)
            db.add(record)
            db.flush()
            old = None
        elif record.status == mark.status:
            continue  # unchanged: no audit row
        else:
            if record.corrected_by:
                refuse_if_locked(db, user, offering, record.corrected_by,
                                 f"the attendance of {db.get(User, record.student_id).full_name}")
            old = record.status
            record.status = mark.status
            record.marked_by, record.corrected_by = user.id, corrected_by
            record.client_marked_at = now
            record.version += 1
        db.add(AttendanceAudit(record_id=record.id, old_status=old, new_status=mark.status,
                               changed_by=user.id, source=source))
    db.commit()
    db.expire_all()
    return get_day(db, user, offering, day)


# ---------- history and summary ----------
def history(db: Session, offering: ClassOffering, date_from: date | None, date_to: date | None) -> list[HistoryDay]:
    days = [
        HistoryDay(date=s.sheet_date, taken_by=s.taken_by_user.full_name,
                   counts=_counts(r.status for r in s.records))
        for s in _sheets(db, offering)
        if (date_from is None or s.sheet_date >= date_from) and (date_to is None or s.sheet_date <= date_to)
    ]
    return list(reversed(days))  # newest first


def _statuses_by_student(sheets: list[AttendanceSheet]) -> dict[int, list[str]]:
    by_student: dict[int, list[str]] = defaultdict(list)
    for sheet in sheets:  # sheets are in date order
        for record in sheet.records:
            by_student[record.student_id].append(record.status)
    return by_student


# ---------- out of how many class days ----------
def joined_dates(db: Session, offering: ClassOffering, sheets: list[AttendanceSheet]) -> dict[int, date]:
    """The day each student joined the class: when they were enrolled, or their first day on a
    sheet if that is earlier."""
    joined: dict[int, date] = {}
    for e in db.scalars(select(Enrollment).where(Enrollment.class_offering_id == offering.id)):
        joined[e.student_id] = local_day(e.created_at)
    for sheet in sheets:  # date order
        for r in sheet.records:
            if r.student_id not in joined or sheet.sheet_date < joined[r.student_id]:
                joined[r.student_id] = sheet.sheet_date
    return joined


class ClassDays:
    """The session's class days, and how many count for a student who joined on a date."""

    def __init__(self, offering: ClassOffering):
        self.dates = session_class_dates(offering.academic_session)

    def from_date(self, joined: date | None) -> int:
        if joined is None:
            return len(self.dates)
        return len(self.dates) - bisect.bisect_left(self.dates, joined)


def counted_from(offering: ClassOffering, joined: dict[int, date], student_id: int) -> date:
    """The first day that counts for a student: the day they joined, never before the session starts."""
    start = offering.academic_session.start_date
    return max(joined.get(student_id, start), start)


def class_days_by_student(db: Session, offering: ClassOffering, sheets: list[AttendanceSheet]) -> dict[int, int]:
    calendar, joined = ClassDays(offering), joined_dates(db, offering, sheets)
    return defaultdict(lambda: len(calendar.dates), {sid: calendar.from_date(d) for sid, d in joined.items()})


def summary(db: Session, offering: ClassOffering) -> SummaryOut:
    rule = load_rule(db, offering)
    sheets = _sheets(db, offering)
    by_student = _statuses_by_student(sheets)
    calendar, joined = ClassDays(offering), joined_dates(db, offering, sheets)
    people = _with_former(db, roster(db, offering), set(by_student))
    since = {u.id: counted_from(offering, joined, u.id) for u, _ in people}
    return SummaryOut(
        offering_id=offering.id,
        total_days=len(sheets),
        session_start=offering.academic_session.start_date,
        session_days=len(calendar.dates),
        rule=rule_out(rule),
        students=[
            SummaryStudent(student_id=u.id, student_no=_student_no(u), full_name=u.full_name, photo_id=u.photo_id,
                           enrolled=enrolled, study_status=study_status(u), joined_on=since[u.id],
                           **score_out(by_student.get(u.id, []), rule, calendar.from_date(since[u.id]),
                                       with_marks=session_ended(offering)).model_dump())
            for u, enrolled in people
        ],
    )


def export_csv(db: Session, offering: ClassOffering) -> str:
    """One row per student: each day's status, then the totals (and marks once the session ended)."""
    rule = load_rule(db, offering)
    sheets = _sheets(db, offering)
    by_student = _statuses_by_student(sheets)
    calendar, joined = ClassDays(offering), joined_dates(db, offering, sheets)
    people = _with_former(db, roster(db, offering), set(by_student))

    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(["student_no", "name", "joined_on", *[s.sheet_date.isoformat() for s in sheets],
                     "P", "LP", "A", "late_as_absent", "class_days", "percent",
                     *([f"marks_of_{rule.max_marks:g}"] if session_ended(offering) else [])])
    for user, _ in people:
        day_status = {}
        for sheet in sheets:
            for record in sheet.records:
                if record.student_id == user.id:
                    day_status[sheet.sheet_date] = record.status
        since = counted_from(offering, joined, user.id)
        s = score(by_student.get(user.id, []), rule, calendar.from_date(since))
        writer.writerow([safe_cell(_student_no(user)), safe_cell(user.full_name), since.isoformat(),
                         *[day_status.get(sheet.sheet_date, "") for sheet in sheets],
                         s.present, s.late, s.absent, s.late_as_absent, s.class_days, s.percent,
                         *([s.marks] if session_ended(offering) else [])])
    return "﻿" + out.getvalue()  # the BOM makes Excel read names in UTF-8


# ---------- a student's own attendance ----------
def my_days(db: Session, student: User, offering: ClassOffering) -> list[MyDay]:
    rows = db.execute(
        select(AttendanceSheet.sheet_date, AttendanceRecord.status)
        .join(AttendanceRecord, AttendanceRecord.sheet_id == AttendanceSheet.id)
        .where(AttendanceSheet.class_offering_id == offering.id, AttendanceRecord.student_id == student.id)
        .order_by(AttendanceSheet.sheet_date)
    ).all()
    away = leave.leave_days(db, student, offering)
    return [MyDay(date=d, status=s, on_leave=s == "A" and away(d)) for d, s in rows]


def day_by_day(offering: ClassOffering, days: list[MyDay], joined: date) -> dict:
    """The fields of DayByDay: the student's days and the session's calendar around them."""
    session = offering.academic_session
    return {
        "session_start": session.start_date, "session_end": session.end_date, "today": today(), "days": days,
        "class_weekdays": parse_weekdays(session.class_weekdays), "joined_on": joined,
        "holidays": [HolidayDay(date=h.holiday_date, name=h.name) for h in session.holidays],
    }


def my_score(db: Session, student: User, offering: ClassOffering, days: list[MyDay]) -> tuple[ScoreOut, date]:
    """A student's own %, out of the class days since they joined (no marks: see Grade)."""
    joined = None
    enrollment = db.scalar(select(Enrollment).where(Enrollment.class_offering_id == offering.id,
                                                    Enrollment.student_id == student.id))
    if enrollment is not None:
        joined = local_day(enrollment.created_at)
    if days and (joined is None or days[0].date < joined):
        joined = days[0].date
    calendar = ClassDays(offering)
    joined = max(joined or offering.academic_session.start_date, offering.academic_session.start_date)
    out = score_out([d.status for d in days], load_rule(db, offering), calendar.from_date(joined), with_marks=False)
    return out, joined

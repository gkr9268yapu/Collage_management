"""Counting leave (Stage 16): which days, how many are paid, and who is away. Used by employee_leave.py (asking and
answering) and by Class control. Stage 18 will calculate the salary with these days.

- Only the working days of the employee count, and no holidays of the college.
- The leave year begins on a day that the college chooses. Paid days of one year are not carried to the next one.
- Days that wait for an approval are kept free, so nobody can use the same paid day twice.
"""
import calendar
from collections.abc import Iterable
from datetime import date, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import EmployeeLeave, EmployeeLeaveDay, SessionHoliday, User
from app.schemas.leave import LeaveBalance, LeaveSum
from app.services import employees
from app.services.schedule import Meeting
from app.services.settings import get_float, get_int

WAITING, SENT, APPROVED, REFUSED, TAKEN_BACK = "waiting", "sent", "approved", "refused", "taken_back"
LIVE = (WAITING, SENT, APPROVED)
PAID, SICK, UNPAID = "paid", "sick", "unpaid"


# ---------- the leave year ----------
def _begins(db: Session, year: int) -> date:
    month = get_int(db, "leave_year_month", 1)
    return date(year, month, min(get_int(db, "leave_year_day", 1), calendar.monthrange(year, month)[1]))


def year_of(db: Session, day: date) -> tuple[date, date]:
    first = _begins(db, day.year)
    if day < first:
        first = _begins(db, day.year - 1)
    return first, _begins(db, first.year + 1) - timedelta(days=1)


def years_of(db: Session, first: date, last: date) -> list[tuple[date, date]]:
    out = [year_of(db, first)]
    while out[-1][1] < last:
        out.append(year_of(db, out[-1][1] + timedelta(days=1)))
    return out


# ---------- the days of one leave ----------
def dates(db: Session, u: User, first: date, last: date) -> list[date]:
    works = set(employees.weekdays_of(db, u))
    holidays = set(db.scalars(select(SessionHoliday.holiday_date).where(SessionHoliday.holiday_date.between(first, last))))
    days = (first + timedelta(days=i) for i in range((last - first).days + 1))
    return [d for d in days if d.isoweekday() in works and d not in holidays]


def amount(part: str) -> float:
    return 1.0 if part == "day" else 0.5


def total(db: Session, u: User, kind: str) -> float:
    return employees.paid_days(db, u) if kind == PAID else 0 if employees.is_part_time(u) else get_float(db, "sick_leave_days", 0)


def used(db: Session, user_id: int, kind: str, first: date, last: date, states: Iterable[str], but: int = 0) -> float:
    return float(db.scalar(select(func.coalesce(func.sum(EmployeeLeaveDay.amount), 0)).join(
        EmployeeLeave, EmployeeLeave.id == EmployeeLeaveDay.leave_id).where(
        EmployeeLeave.employee_id == user_id, EmployeeLeave.status.in_(tuple(states)), EmployeeLeave.id != but,
        EmployeeLeaveDay.kind == kind, EmployeeLeaveDay.day.between(first, last))))


def balance(db: Session, u: User, year: tuple[date, date], but: int = 0) -> LeaveBalance:
    out = {}
    for kind in (PAID, SICK):
        whole, done, waits = total(db, u, kind), used(db, u.id, kind, *year, (APPROVED,), but), used(db, u.id, kind, *year, (SENT,), but)
        out |= {kind: whole, f"{kind}_used": done, f"{kind}_waiting": waits, f"{kind}_left": max(whole - done - waits, 0)}
    return LeaveBalance(first=year[0], last=year[1], **out,
                        unpaid=used(db, u.id, UNPAID, *year, (APPROVED, REFUSED), but))  # refused after the class (4.14)


def kinds(db: Session, u: User) -> list[str]:
    if employees.is_part_time(u):
        return []
    return [PAID, SICK, UNPAID] if get_float(db, "sick_leave_days", 0) > 0 else [PAID, UNPAID]


def split(db: Session, u: User, days: list[date], part: str, kind: str, all_paid: bool = False, but: int = 0) -> list[tuple[date, str, float]]:
    """6.6: the first days are paid, and what is left over is deducted. all_paid: HR wrote why (6.3)."""
    if kind == UNPAID or all_paid:
        return [(d, kind, amount(part)) for d in days]
    left: dict[date, float] = {}
    out = []
    for d in days:
        year = year_of(db, d)
        if year[0] not in left:
            b = balance(db, u, year, but)
            left[year[0]] = b.paid_left if kind == PAID else b.sick_left
        paid = min(amount(part), int(left[year[0]] * 2) / 2)  # half days are the smallest step
        left[year[0]] -= paid
        out += [(d, k, n) for k, n in ((kind, paid), (UNPAID, amount(part) - paid)) if n > 0]
    return out


def summed(rows: Iterable[tuple[date, str, float]]) -> LeaveSum:
    out = {PAID: 0.0, SICK: 0.0, UNPAID: 0.0}
    for _, kind, n in rows:
        out[kind] += float(n)
    return LeaveSum(**out)


# ---------- who is away ----------
def live(db: Session, first: date, last: date, employee_id: int | None = None) -> list[EmployeeLeave]:
    """Leaves that are approved or still wait, on these days."""
    stmt = select(EmployeeLeave).where(EmployeeLeave.status.in_(LIVE), EmployeeLeave.first_day <= last, EmployeeLeave.last_day >= first)
    if employee_id is not None:
        stmt = stmt.where(EmployeeLeave.employee_id == employee_id)
    return list(db.scalars(stmt.order_by(EmployeeLeave.first_day, EmployeeLeave.id)).unique())


def covers(leave: EmployeeLeave, m: Meeting, half: time) -> bool:
    """Is the employee away during this class? A class without a time in the timetable: yes, to be safe."""
    if m.day is None or not leave.first_day <= m.day <= leave.last_day:
        return False
    if leave.part == "day" or m.start is None:
        return True
    return m.start < half if leave.part == "first" else m.end > half


def half_day(db: Session) -> time:
    return time(get_int(db, "half_day_hour", 13))


def away(leaves: list[EmployeeLeave], m: Meeting, half: time) -> EmployeeLeave | None:
    """The leave because of which this class has no teacher: everybody who teaches it is away."""
    found = {x.employee_id: x for x in sorted(leaves, key=lambda x: x.status == APPROVED) if x.employee_id in m.teacher_ids and covers(x, m, half)}
    if not m.teacher_ids or found.keys() != m.teacher_ids:
        return None
    return next((x for x in found.values() if x.status != APPROVED), next(iter(found.values())))

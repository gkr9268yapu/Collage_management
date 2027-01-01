"""The numbers of a salary (Stage 18). Only reads. The steps (sending, agreeing, paying) are in salary.py.

Full time, paid by the month:
- One day is the monthly salary divided by 30 (a setting). Leave with deduction, days of absence and late days take days
  away: 3 late days cost half a day (settings), and they start at 0 every month. Allowances are never reduced.
- Who starts or leaves during the month gets that part: 16 of 31 days. Who did not work on any working day gets nothing.
Part time (7.7, 6.15): a teacher is paid for each class, another person for each day with an arrival time.
- A class is paid when its attendance was taken, or when HR confirmed that it was taught (7.8). A substitute gets it
  instead of the teacher (8.1). Of two teachers the one who took the attendance gets it; when the admin took it, HR chooses.
- A full-time substitute gets nothing extra (8.2).

A month that was sent keeps its numbers. When something of it changes later, the same month is calculated again, with the
settings of then, and the difference comes into the next month (6.5, 1.17): corrections(). A salary never goes below 0;
what is left over goes to the next month too.
"""
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import (
    AcademicSession,
    AttendanceSheet,
    ClassOffering,
    ClassTaught,
    EmployeeLeave,
    EmployeeLeaveDay,
    SalaryLine,
    SalarySlip,
    SalaryTerm,
    User,
)
from app.services import attendance, employees
from app.services import leave_days as ld
from app.services.class_times import section_name
from app.services.schedule import Meeting, Schedule
from app.services.settings import get_float, get_int
from app.services.staff_times import Book, month_of

MONTH, CLASS, DAY = "month", "class", "day"
OPEN, ASKED, SENT, AGREED, PAID = "open", "asked", "sent", "agreed", "paid"
FIXED = (SENT, AGREED, PAID)  # the numbers do not change any more
BACK = 12  # months in which a later change still gives a correction
CENT = Decimal("0.01")
ZERO = Decimal(0)
ONE_DAY = timedelta(days=1)
MANY_KEEP = 62  # days behind one line


def cents(value) -> Decimal:
    return Decimal(value).quantize(CENT, ROUND_HALF_UP)


def money(value) -> str:
    """1,50,000.00 as it is written in Nepal"""
    text = f"{abs(Decimal(value)):.2f}"
    whole, rest = text.split(".")
    head, tail = whole[:-3], whole[-3:]
    while head:
        tail, head = f"{head[-2:]},{tail}", head[:-2]
    return f"{'-' if Decimal(value) < 0 else ''}{tail}.{rest}"


def number(value) -> str:
    return f"{float(value):g}"


def some(n: float, one: str, more: str | None = None) -> str:
    return f"{number(n)} {one if n == 1 else more or one + 's'}"


def first_of(day: date) -> date:
    return day.replace(day=1)


def month_name(month: date) -> str:
    return f"{month:%B %Y}"


def add_months(month: date, n: int) -> date:
    k = month.year * 12 + month.month - 1 + n
    return date(k // 12, k % 12 + 1, 1)


def pay_kind_of(u: User) -> str:
    return MONTH if not employees.is_part_time(u) else CLASS if u.role == "teacher" else DAY


def rules(db: Session) -> dict:
    """The settings, as they are written down with a salary that is sent."""
    return {"divisor": get_int(db, "salary_day_divisor", 30), "late_days": get_int(db, "salary_late_days", 3),
            "late_cost": get_float(db, "salary_late_cost", 0.5), "absent_cost": get_float(db, "salary_absent_cost", 1)}


@dataclass
class Result:
    """`lines` and `questions` are saved and shown as they are, so they are plain dicts."""

    pay_kind: str | None = None
    amount: Decimal | None = None
    lines: list[dict] = field(default_factory=list)
    questions: list[dict] = field(default_factory=list)
    classes: list[list] = field(default_factory=list)  # [offering, class day] that were paid
    choices: list[dict] = field(default_factory=list)  # classes with two teachers, whose attendance the admin took

    def add(self, key: str, kind: str, name: str, amount: Decimal, note: str | None = None, details: Iterable[tuple] = ()) -> None:
        self.lines.append({"key": key, "kind": kind, "name": name, "amount": str(cents(amount)), "note": note,
                           "details": [{"day": d.isoformat() if d else None, "text": t} for d, t in list(details)[:MANY_KEEP]]})

    def ask(self, kind: str, text: str, days: Iterable[date] = (), must: bool = False) -> None:
        """must = HR can't send this salary with this question."""
        self.questions.append({"kind": kind, "text": text, "days": [d.isoformat() for d in days], "must": must})


def own_total(lines: Iterable[dict]) -> Decimal:
    return sum((Decimal(x["amount"]) for x in lines if x["kind"] not in ("correction", "carry")), ZERO)


def tax_of(lines: Iterable[dict]) -> Decimal:
    return -sum((Decimal(x["amount"]) for x in lines if x["kind"] == "tax"), ZERO)


def works_in(db: Session, u: User, first: date, last: date) -> bool:
    from app.core.database import local_day

    e = u.employee
    begin = (e.first_day if e else None) or (local_day(u.created_at) if u.created_at else first)
    return begin <= last and not (e and e.last_day and e.last_day < first)


class Month:
    """One month of some people. `basis`: the settings and classes of a salary that was sent already."""

    def __init__(self, db: Session, users: Iterable[User], month: date, look_for_questions: bool = True, classes: bool = False):
        self.db, self.users = db, list(users)
        self.first, self.last = month_of(month)
        self.today, self.asks = attendance.today(), look_for_questions
        self.now = rules(db)
        ids = [u.id for u in self.users]
        self.book = Book(db, self.users, self.first, self.last)
        self.terms: dict[int, SalaryTerm] = {t.user_id: t for t in db.scalars(select(SalaryTerm).where(
            SalaryTerm.user_id.in_(ids), SalaryTerm.from_month <= self.first).order_by(SalaryTerm.from_month))}  # the last one stays
        self.fixed: dict[int, list[SalaryLine]] = defaultdict(list)
        for x in db.scalars(select(SalaryLine).where(SalaryLine.user_id.in_(ids), SalaryLine.first_month <= self.first, or_(
                SalaryLine.last_month.is_(None), SalaryLine.last_month >= self.first)).order_by(SalaryLine.line_kind, SalaryLine.id)):
            self.fixed[x.user_id].append(x)
        self.leave: dict[int, list[tuple[date, str, Decimal]]] = defaultdict(list)
        for who, day, kind, n in db.execute(select(EmployeeLeave.employee_id, EmployeeLeaveDay.day, EmployeeLeaveDay.kind, EmployeeLeaveDay.amount).join(
                EmployeeLeave, EmployeeLeave.id == EmployeeLeaveDay.leave_id).where(
                EmployeeLeave.employee_id.in_(ids), EmployeeLeave.status.in_((ld.APPROVED, ld.REFUSED)),  # refused after the class (4.14)
                EmployeeLeaveDay.day.between(self.first, self.last)).order_by(EmployeeLeaveDay.day)):
            self.leave[who].append((day, kind, n))
        self.waits: dict[int, list[EmployeeLeave]] = defaultdict(list)
        if look_for_questions:
            for l in db.scalars(select(EmployeeLeave).where(EmployeeLeave.employee_id.in_(ids), EmployeeLeave.status.in_((ld.WAITING, ld.SENT)),
                                                            EmployeeLeave.first_day <= self.last, EmployeeLeave.last_day >= self.first)).unique():
                self.waits[l.employee_id].append(l)
        self.taught: dict[int, list[Meeting]] = defaultdict(list)
        self.empty: dict[int, list[Meeting]] = defaultdict(list)
        self.choose: dict[int, list[dict]] = defaultdict(list)
        if classes or any(t.pay_kind == CLASS for t in self.terms.values()):
            self._load_classes()

    # ---------- who is paid for a class ----------
    def _load_classes(self) -> None:
        offerings = self.db.scalars(select(ClassOffering).join(AcademicSession, AcademicSession.id == ClassOffering.academic_session_id).where(
            AcademicSession.status != "planned", AcademicSession.start_date <= self.last, AcademicSession.end_date >= self.first)).unique()
        meetings = [m for m in Schedule(self.db, offerings).held(self.first, self.last) if m.day <= self.today]
        if not meetings:
            return
        ids = {m.offering.id for m in meetings}
        sheets = {(s.class_offering_id, s.for_day, s.sheet_date): s.taken_by_user for s in self.db.scalars(select(AttendanceSheet).where(
            AttendanceSheet.class_offering_id.in_(ids), AttendanceSheet.sheet_date.between(self.first, self.last)))}
        confirmed = {(t.class_offering_id, t.for_day): t.teacher_id for t in self.db.scalars(select(ClassTaught).where(ClassTaught.class_offering_id.in_(ids)))}
        paid = {(o, date.fromisoformat(d)): s.user_id for s in self.db.scalars(select(SalarySlip).where(
            SalarySlip.month == self.first, SalarySlip.status.in_(FIXED))) for o, d in s.basis.get("classes", ())}
        for m in meetings:
            taker, teachers = sheets.get((*m.key, m.day)), {t.id: t for t in m.offering.teachers}
            if taker is None and m.key not in confirmed:
                if m.day < self.today:
                    for t in m.teacher_ids:
                        self.empty[t].append(m)
                continue
            who = self._paid(m, taker, teachers, confirmed.get(m.key), paid.get(m.key))
            if who is not None:
                self.taught[who].append(m)
            if taker is not None and m.substitute is None and len(teachers) > 1 and taker.id not in teachers:
                choice = {"offering_id": m.offering.id, "for_day": m.for_day, "day": m.day, "text": self._words(m),
                          "teachers": [{"id": t.id, "full_name": t.full_name} for t in teachers.values()], "teacher_id": who}
                for t in teachers:
                    self.choose[t].append(choice)

    @staticmethod
    def _paid(m: Meeting, taker: User | None, teachers: dict[int, User], confirmed: int | None, before: int | None) -> int | None:
        if confirmed is not None:
            return confirmed
        if m.substitute is not None:
            return m.substitute.teacher_id
        if before is not None:  # it was paid to this person: another teacher of the class later changes nothing
            return before
        if taker.id in teachers:
            return taker.id
        if taker.role == "teacher" and not taker.levels:  # took it as the teacher of this class then
            return taker.id
        return next(iter(teachers)) if len(teachers) == 1 else None

    @staticmethod
    def _words(m: Meeting) -> str:
        return f"{m.offering.subject.name}, {section_name(m.offering)}"

    # ---------- one person ----------
    def calculate(self, u: User, basis: dict | None = None) -> Result:
        term, out = self.terms.get(u.id), Result()
        if term is None:
            if works_in(self.db, u, self.first, self.last):
                out.ask("no_amount", "No amount is written for this person", must=True)
        else:
            out.pay_kind, out.amount = term.pay_kind, term.amount
            {MONTH: self._month, CLASS: self._classes, DAY: self._days}[term.pay_kind](u, term, self.now | (basis or {}), out)
            if self.asks and term.pay_kind != pay_kind_of(u):
                out.ask("other_kind", {MONTH: "This person works full time now, but the amount is not for a month",
                                       CLASS: "This teacher works part time now, but the amount is not for a class",
                                       DAY: "This person works part time now, but the amount is not for a day"}[pay_kind_of(u)])
        for x in self.fixed[u.id]:
            out.add(f"line:{x.id}", x.line_kind, x.name, x.amount if x.line_kind == "add" else -x.amount,
                    "Only this month" if x.first_month == x.last_month else None)
        return out

    def _here(self, u: User) -> tuple[date, date] | None:
        """The days of this month on which the person worked at the college."""
        e = u.employee
        first, last = max(self.first, e.first_day if e and e.first_day else self.first), min(self.last, e.last_day if e and e.last_day else self.last)
        return (first, last) if first <= last else None

    def _month(self, u: User, term: SalaryTerm, basis: dict, out: Result) -> None:
        here, whole = self._here(u), (self.last - self.first).days + 1
        if here is None:
            return
        days = (here[1] - here[0]).days + 1
        base = cents(term.amount * days / whole)
        out.add("base", "base", "Monthly salary", base, None if days == whole else f"{days} of {whole} days")
        one = term.amount / Decimal(basis["divisor"] or 30)
        away: dict[date, Decimal] = defaultdict(lambda: ZERO)
        unpaid = []
        for day, kind, n in self.leave[u.id]:
            away[day] += n
            if kind == ld.UNPAID:
                unpaid.append((day, n))
        rows = sorted(d for (i, d), r in self.book.rows.items() if i == u.id)
        absent, late = [], []
        for d in rows:
            x = self.book.day(u, d)
            if x.state == "absent" and x.holiday is None and self.book._weekday(u, d) and away[d] < 1:
                absent.append((d, 1 - away[d], x.reason))
            elif x.late is not None:
                late.append((d, x.late))
        n_leave, n_absent = sum((n for _, n in unpaid), ZERO), sum((n for _, n, _ in absent), ZERO)
        cost = []
        if n_leave:
            cost.append(["leave", "Leave with deduction", n_leave, some(float(n_leave), "day"),
                         [(d, "Leave with deduction" + ("" if n == 1 else ", half a day")) for d, n in unpaid]])
        if n_absent and basis["absent_cost"]:
            cost.append(["absent", "Absent without leave", n_absent * Decimal(str(basis["absent_cost"])), some(float(n_absent), "day"),
                         [(d, r or "Not here") for d, _, r in absent]])
        steps = len(late) // basis["late_days"] if basis["late_days"] else 0
        if late and basis["late_days"] and basis["late_cost"]:
            n = steps * Decimal(str(basis["late_cost"]))
            cost.append(["late", "Late days", n, f"{some(len(late), 'late day')} = {some(float(n), 'day')} of salary",
                         [(d, f"{m} minutes late") for d, m in late]])
        working = sum(self.book._weekday(u, here[0] + timedelta(days=i)) and here[0] + timedelta(days=i) not in self.book.holidays for i in range(days))
        taken = [cents(one * n) for _, _, n, *_ in cost]
        # away on every working day: nothing is paid, although a month has more days than working days. And never more than all
        if cost and (sum(taken) > base or (working and n_leave + n_absent >= working)):
            most = max(range(len(taken)), key=lambda i: taken[i])
            taken[most] = max(base - (sum(taken) - taken[most]), ZERO)
        for (key, name, _, note, details), amount in zip(cost, taken, strict=True):
            out.add(key, key, name, -amount, note, details)
        if self.asks:
            self._scans(u, here, out)
            for l in self.waits[u.id]:
                out.ask("leave", "A leave still waits for an answer", [max(l.first_day, self.first), min(l.last_day, self.last)])

    def _scans(self, u: User, here: tuple[date, date], out: Result) -> None:
        missing, waiting = [], []
        for i in range((min(here[1], self.today) - here[0]).days + 1):
            d = here[0] + timedelta(days=i)
            x = self.book.day(u, d)
            if x.request is not None and x.request.status == "waiting":
                waiting.append(d)
            elif x.state == "missing":
                missing.append(d)
        if waiting:
            out.ask("time_request", f"{some(len(waiting), 'question')} about a forgotten scan", waiting)
        if missing:
            out.ask("scan", f"{some(len(missing), 'day')} without a scan", missing)

    def _days(self, u: User, term: SalaryTerm, basis: dict, out: Result) -> None:
        here = self._here(u)
        if here is None:
            return
        days = sorted(d for (i, d), r in self.book.rows.items() if i == u.id and r.arrived_at is not None and here[0] <= d <= here[1])
        out.add("base", "base", "Days worked", term.amount * len(days), f"{some(len(days), 'day')} × {money(term.amount)}",
                [(d, f"Arrived {self.book.rows[u.id, d].arrived_at:%H:%M}") for d in days])
        if self.asks:
            self._scans(u, here, out)

    def _classes(self, u: User, term: SalaryTerm, basis: dict, out: Result) -> None:
        rates = {r.subject_id: r.amount for r in term.rates}
        groups: dict[int | None, list[Meeting]] = {None: []}
        for m in self.taught[u.id]:
            groups.setdefault(m.offering.subject_id if m.offering.subject_id in rates else None, []).append(m)
            out.classes.append([m.offering.id, m.for_day.isoformat()])
        for subject_id, found in groups.items():
            amount = rates.get(subject_id, term.amount)
            out.add("base" if subject_id is None else f"base:{subject_id}", "base",
                    "Classes" if subject_id is None else f"Classes of {found[0].offering.subject.name}", amount * len(found),
                    f"{some(len(found), 'class', 'classes')} × {money(amount)}",
                    [(m.day, self._words(m) + (", for another teacher" if m.substitute is not None else "")) for m in found])
        if len(groups) > 1 and not groups[None]:
            out.lines = [x for x in out.lines if x["key"] != "base"]
        out.choices = self.choose[u.id]
        if not self.asks:
            return
        half = self.book.half
        empty = [m for m in self.empty[u.id] if not any(l.status == ld.APPROVED and ld.covers(l, m, half) for l in self.book.leaves[u.id])]
        if empty:
            out.ask("class", f"{some(len(empty), 'class', 'classes')} without attendance", sorted({m.day for m in empty}))
        if undecided := [c for c in out.choices if c["teacher_id"] is None]:
            out.ask("choose", f"{some(len(undecided), 'class', 'classes')} of two teachers, and the admin took the attendance", sorted({c["day"] for c in undecided}))


# ---------- months that were sent already ----------
def slips_before(db: Session, month: date, user_ids: Iterable[int] | None = None) -> dict[int, list[SalarySlip]]:
    """What was sent for other months, the oldest first. Also later months: what they corrected must not count twice."""
    stmt = select(SalarySlip).where(SalarySlip.status.in_(FIXED), SalarySlip.month != month).order_by(SalarySlip.month)
    if user_ids is not None:
        stmt = stmt.where(SalarySlip.user_id.in_(list(user_ids)))
    out: dict[int, list[SalarySlip]] = defaultdict(list)
    for s in db.scalars(stmt).unique():
        out[s.user_id].append(s)
    return out


def _difference(old: list[dict], new: list[dict]) -> list[tuple[None, str]]:
    before, after = ({x["key"]: x for x in lines if x["kind"] not in ("correction", "carry")} for lines in (old, new))
    out = []
    for key in dict.fromkeys([*before, *after]):
        a, b = (Decimal(x[key]["amount"]) if key in x else ZERO for x in (before, after))
        if a != b:
            out.append((None, f"{(after.get(key) or before[key])['name']}: {money(a)} before, {money(b)} now"))
    return out


def corrections(db: Session, month: date, slips: dict[int, list[SalarySlip]]) -> dict[int, Result]:
    """For each person the lines that come from earlier months."""
    out: dict[int, Result] = defaultdict(Result)
    by_month: dict[date, list[SalarySlip]] = defaultdict(list)
    for mine in slips.values():
        for s in mine:
            if add_months(month, -BACK) <= s.month < month:
                by_month[s.month].append(s)
    for m, found in sorted(by_month.items()):
        again = Month(db, [s.user for s in found], m, look_for_questions=False)
        for s in found:
            key = f"correction:{m.isoformat()}"
            done = sum((Decimal(x["amount"]) for o in slips[s.user_id] for x in o.lines if x["key"] == key), ZERO)
            new = again.calculate(s.user, {k: v for k, v in s.basis.items() if k != "classes"})
            if diff := cents(own_total(new.lines)) - s.own - done:
                out[s.user_id].add(key, "correction", f"Correction of {month_name(m)}", diff, None, _difference(s.lines, new.lines))
    for user_id, mine in slips.items():
        left = sum((s.carry for s in mine if s.month < month), ZERO) - sum((Decimal(x["amount"]) for s in mine for x in s.lines if x["kind"] == "carry"), ZERO)
        if left < 0:
            out[user_id].add("carry", "carry", "Left over from an earlier month", left)
    return out

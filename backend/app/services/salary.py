"""The steps of a salary (Stage 18). The numbers themselves are in salary_calc.py; the rules are those of the college paper.

1. HR writes the amount of a person, the lines of every month (an allowance, the tax) and the bank account. Nobody
   changes the own salary: for the only person in HR the founder writes it.
2. After the month HR sends the people who are ready (8.3). Open questions stay behind, or are sent as they are (8.5).
   From then on the numbers do not change.
3. The founder, or management with the tick "Salaries", agrees, or asks HR about one person (8.4, 8.6). Never to the own
   salary (8.8), never to what they sent, and nobody of HR (8.7): there are always two people.
4. HR writes that it was paid. Then the person sees it.

The way back: HR takes back what was sent and that it was paid, and who agreed takes that back until it is paid. A salary
that was really paid is corrected in the next month (1.17).
"""
from collections import defaultdict
from collections.abc import Iterable
from datetime import date, timedelta
from decimal import Decimal

from fastapi import BackgroundTasks, HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core import levels as lv
from app.core.database import utcnow
from app.models import (
    ClassOffering,
    ClassTaught,
    Employee,
    ManagementRight,
    SalaryAccount,
    SalaryLine,
    SalaryQuestion,
    SalaryRate,
    SalarySlip,
    SalaryTerm,
    Subject,
    User,
    UserLevel,
)
from app.schemas.salary import (
    AccountIn,
    AgreeIn,
    ChooseTeacherIn,
    EmployeeSalaryOut,
    FixedIn,
    FixedUpdate,
    MySalaryOut,
    PaidIn,
    SalaryAccountOut,
    SalaryApprovalMonth,
    SalaryAsked,
    SalaryFixedOut,
    SalaryMonthOut,
    SalaryPerson,
    SalaryQuestionOut,
    SalaryRateOut,
    SalarySubject,
    SalaryTermOut,
    SendIn,
    TermIn,
)
from app.services import access, attendance, employees, notify
from app.services import salary_calc as calc
from app.services.change_log import acting, note
from app.services.class_times import brief
from app.services.salary_calc import AGREED, ASKED, CLASS, FIXED, OPEN, PAID, SENT, ZERO, cents, first_of, money, month_name
from app.services.schedule import Schedule
from app.services.staff_times import month_of

BIG = Decimal("0.2")  # a fifth more or less than the month before is a special case
FAR = 12  # months back and ahead
WORDS = {"month": "a month", "class": "a class", "day": "a day"}


def _error(code: int, message: str) -> HTTPException:
    return HTTPException(code, message)


def _bad(message: str) -> HTTPException:
    return _error(status.HTTP_422_UNPROCESSABLE_CONTENT, message)


def _conflict(message: str) -> HTTPException:
    return _error(status.HTTP_409_CONFLICT, message)


def _forbidden(message: str) -> HTTPException:
    return _error(status.HTTP_403_FORBIDDEN, message)


def _people(n: int) -> str:
    return f"{n} {'person' if n == 1 else 'people'}"


# ---------- who ----------
def _with_level(db: Session, level: str) -> set[int]:
    return set(db.scalars(select(UserLevel.user_id).join(User, User.id == UserLevel.user_id).where(
        UserLevel.level == level, User.is_active.is_(True))))


def why_not_change(db: Session, actor: User, u: User) -> str | None:
    """Who writes the amounts, lines and bank account of this person, and answers their questions."""
    if actor.id == u.id:
        return "Nobody changes the own salary"
    if lv.is_hr(actor):
        return None
    if lv.is_founder(actor) and not _with_level(db, lv.HR) - {u.id}:
        return None
    return "HR writes the salary of this person"


def _may_change(db: Session, actor: User, u: User) -> None:
    if why := why_not_change(db, actor, u):
        raise _forbidden(why)
    acting(db, actor, lv.FOUNDER if lv.is_founder(actor) else lv.HR)


def _deciders(db: Session) -> tuple[set[int], set[int]]:
    """(management with the tick, founders). A founder who only looks (1.4) is asked only when nobody else can."""
    managers = set(db.scalars(select(ManagementRight.user_id).join(User, User.id == ManagementRight.user_id).where(
        ManagementRight.right_key == "decide_salaries", User.is_active.is_(True)))) - _with_level(db, lv.HR)
    return managers, _with_level(db, lv.FOUNDER)


class Agree:
    """Asked once for a whole list."""

    def __init__(self, db: Session, actor: User | None = None):
        self.actor, self.both = actor, access.answered_by(db) == "both"
        self.managers, self.founders = _deciders(db)

    def who(self, s: SalarySlip) -> set[int]:
        managers = self.managers - {s.user_id, s.sent_by}
        return managers | (self.founders - {s.user_id, s.sent_by}) if self.both or not managers else managers

    def why_not(self, s: SalarySlip) -> str | None:
        a = self.actor
        if a.id == s.user_id:
            return "Nobody agrees to the own salary"
        if a.id == s.sent_by:
            return "You sent this yourself, so somebody else must agree"
        if lv.is_hr(a) and not lv.is_founder(a):
            return "HR makes the list, so somebody else must agree"
        if a.id not in self.who(s):
            return "You chose that only management answers the requests, on the page People and access"
        return None

    def may_undo(self, s: SalarySlip) -> bool:
        a = self.actor
        return s.status == AGREED and a.id != s.user_id and lv.may_decide_salaries(a) and (
            s.agreed_by == a.id or (lv.is_founder(a) and s.agreed_level != lv.FOUNDER))


# ---------- telling ----------
def _push(background: BackgroundTasks, db: Session, people: Iterable[int], kind: str, title: str, body: str, **data) -> None:
    """Never an amount: a phone can lie on a table."""
    if people := set(people):
        notify.queue(background, db, people, notify.Push(
            title=notify._short(title, 120), body=notify._short(body, 250), data={"type": kind, **{k: str(v) for k, v in data.items()}}))


# ---------- one person as it is shown ----------
def _question_out(q: SalaryQuestion, names: dict[int, str]) -> SalaryQuestionOut:
    return SalaryQuestionOut(id=q.id, of_employee=q.of_employee, question=q.question, asked_by=names.get(q.asked_by, "–"), asked_at=q.asked_at,
                             answer=q.answer, answered_by=names.get(q.answered_by), answered_at=q.answered_at)


def _names(db: Session, slips: Iterable[SalarySlip]) -> dict[int, str]:
    ids = {i for s in slips for i in (s.sent_by, s.agreed_by, s.paid_by, *(x for q in s.questions for x in (q.asked_by, q.answered_by))) if i}
    return dict(db.execute(select(User.id, User.full_name).where(User.id.in_(ids))).tuples().all()) if ids else {}


def _person(u: User, month: date) -> dict:
    return {"employee": brief(u), "kind": employees.kind_of(u), "position": employees.position_of(u),
            "department": u.employee.department.name if u.employee and u.employee.department else None, "month": month}


def _fixed_out(s: SalarySlip, names: dict[int, str], viewer: User | None = None, agree: Agree | None = None, guarded: set[int] = frozenset()) -> SalaryPerson:
    """A salary that was sent. Without a viewer: the person, who sees only the numbers and the own questions."""
    hr = viewer is not None and lv.is_hr(viewer)
    why = agree.why_not(s) if agree and s.status == SENT else None
    return SalaryPerson(
        **_person(s.user, s.month), slip_id=s.id, state=s.status, pay_kind=s.pay_kind, lines=s.lines, tax=s.tax, total=s.total, carry=s.carry,
        open=[], choices=[], special=s.special if viewer else [], questions=[_question_out(q, names) for q in s.questions if viewer or q.of_employee],
        sent_by=names.get(s.sent_by) if viewer else None, sent_at=s.sent_at, agreed_by=names.get(s.agreed_by) if viewer else None,
        agreed_at=s.agreed_at, paid_on=s.paid_on,
        may_take_back=hr and s.status == SENT and s.id not in guarded, may_pay=hr and s.status == AGREED, may_undo_paid=hr and s.status == PAID,
        may_agree=agree is not None and s.status == SENT and why is None, why_not_agree=why, may_undo_agree=agree is not None and agree.may_undo(s))


# ---------- the numbers of people whose salary was not sent yet ----------
class Live:
    """One month of some people, with everything around it."""

    def __init__(self, db: Session, users: list[User], month: date):
        self.db, self.month = db, month
        self.calc = calc.Month(db, users, month)
        ids = [u.id for u in users]
        self.before = calc.slips_before(db, month, ids)
        self.more = calc.corrections(db, month, self.before)
        self.accounts = {a.user_id: a for a in db.scalars(select(SalaryAccount).where(SalaryAccount.user_id.in_(ids)))}

    def result(self, u: User) -> calc.Result:
        r = self.calc.calculate(u)
        r.lines += self.more[u.id].lines if u.id in self.more else []
        return r

    def account(self, u: User) -> dict | None:
        a = self.accounts.get(u.id)
        return None if a is None else {"bank": a.bank, "account_name": a.account_name, "account_number": a.account_number}

    def special(self, u: User, r: calc.Result, total: Decimal) -> list[str]:
        """8.4: what the person who agrees should look at first."""
        out, before = [], [s for s in self.before.get(u.id, ()) if s.month < self.month]
        last = before[-1] if before else None
        if last is None:
            out.append("First salary in the system")
        elif r.amount is not None and (r.pay_kind, r.amount) != (last.pay_kind, last.pay_amount):
            old = f"Rs {money(last.pay_amount)} for {WORDS[last.pay_kind]}" if last.pay_kind else "nothing"
            out.append(f"New amount: {old} before, now Rs {money(r.amount)} for {WORDS[r.pay_kind]}")
        if last is not None:
            if last.account != self.account(u) and self.account(u) is not None:
                out.append("The bank account is another one than before" if last.account else "The bank account is new")
            known = {(x["kind"], x["name"], x["amount"]) for x in last.lines if x["note"] is None}
            out += [f"New or changed every month: {x['name']}, Rs {money(x['amount'])}" for x in r.lines
                    if x["key"].startswith("line:") and x["note"] is None and (x["kind"], x["name"], x["amount"]) not in known]
        out += [f"Only this month: {x['name']}, Rs {money(x['amount'])}" for x in r.lines if x["key"].startswith("line:") and x["note"] is not None]
        out += [f"{x['name']}: Rs {money(x['amount'])}" for x in r.lines if x["kind"] in ("correction", "carry")]
        if last is not None and last.total > 0 and abs(total - last.total) > last.total * BIG:
            out.append(f"{abs(total - last.total) / last.total * 100:.0f}% {'more' if total > last.total else 'less'} than in {last.month:%B}: Rs {money(last.total)} before")
        return out + [f"Still open: {q['text'][0].lower()}{q['text'][1:]}" for q in r.questions if not q["must"]]


def totals(r: calc.Result) -> tuple[Decimal, Decimal, Decimal, Decimal]:
    """own, tax, total, carry"""
    everything = cents(sum((Decimal(x["amount"]) for x in r.lines), ZERO))
    return cents(calc.own_total(r.lines)), cents(calc.tax_of(r.lines)), max(everything, cents(0)), min(everything, cents(0))


def _ask_open(s: SalarySlip | None, r: calc.Result) -> None:
    if s is not None and any(not q.of_employee and q.answer is None for q in s.questions):
        r.ask("asked", "The founder or management has a question", must=True)


def _live_out(live: Live, u: User, s: SalarySlip | None, names: dict[int, str], viewer: User, over: bool) -> SalaryPerson:
    r = live.result(u)
    _ask_open(s, r)
    _, tax, total, carry = totals(r)
    return SalaryPerson(
        **_person(u, live.month), slip_id=s.id if s else None, pay_kind=r.pay_kind, lines=r.lines, tax=tax, total=total, carry=carry, open=r.questions,
        state=ASKED if any(q["kind"] == "asked" for q in r.questions) else OPEN if r.questions else "ready", choices=r.choices,
        special=live.special(u, r, total) if r.pay_kind else [], questions=[_question_out(q, names) for q in s.questions] if s else [],
        sent_by=None, sent_at=None, agreed_by=None, agreed_at=None, paid_on=None,
        may_send=lv.is_hr(viewer) and not any(q["must"] for q in r.questions) and (over or _has_left(u, live.month)))


def _has_left(u: User, month: date) -> bool:
    """Who left does not have to wait for the end of the month."""
    last = u.employee.last_day if u.employee else None
    return last is not None and last < attendance.today() and last <= month_of(month)[1]


def _over(month: date) -> bool:
    return attendance.today() > month_of(month)[1]


_WITH = (selectinload(User.employee), selectinload(User.teacher_profile), selectinload(User.level_rows))  # asked once for all people


def _candidates(db: Session, month: date) -> list[User]:
    """Who can get a salary for this month. The founder is not in the list."""
    first, last = month_of(month)
    founders = select(UserLevel.user_id).where(UserLevel.level == lv.FOUNDER)
    paid_before = select(SalarySlip.user_id).where(SalarySlip.status.in_(FIXED), SalarySlip.month < first, SalarySlip.month >= calc.add_months(first, -calc.BACK))
    has_line = select(SalaryLine.user_id).where(SalaryLine.first_month <= first, or_(SalaryLine.last_month.is_(None), SalaryLine.last_month >= first))
    return [u for u in db.scalars(select(User).outerjoin(Employee, Employee.user_id == User.id).where(
        User.role != "student", User.id.not_in(founders), or_(
            Employee.user_id.is_(None), Employee.last_day.is_(None), Employee.last_day >= first, User.id.in_(paid_before), User.id.in_(has_line)))
        .order_by(User.full_name, User.id).options(*_WITH)).unique()]


def _shown(live: Live, u: User, r: calc.Result | None, total: Decimal, carry: Decimal, open_slip: bool) -> bool:
    """Who is in the list: everybody who worked here in this month, and who still gets a correction."""
    term = live.calc.terms.get(u.id)
    if open_slip or total > 0:
        return True
    if not calc.works_in(live.db, u, live.calc.first, live.calc.last):
        return False
    if term is None:
        return u.is_active
    return term.amount > 0 or bool(r and r.lines and carry < 0) or any(x.amount > 0 for x in term.rates)


def _check_month(month: date) -> None:
    now = first_of(attendance.today())
    if month > now:
        raise _bad("This month is still to come")


def _slips(db: Session, *where) -> list[SalarySlip]:
    return list(db.scalars(select(SalarySlip).where(*where).order_by(SalarySlip.month.desc(), SalarySlip.id).options(
        *(selectinload(SalarySlip.user).options(x) for x in _WITH))).unique())


# ---------- the page Salary ----------
def month(db: Session, viewer: User, wanted: date | None) -> SalaryMonthOut:
    """Without a month: the last one that is over, because that is the work of HR now."""
    m = wanted or calc.add_months(first_of(attendance.today()), -1)
    _check_month(m)
    slips = {s.user_id: s for s in _slips(db, SalarySlip.month == m)}
    sent = [s for s in slips.values() if s.status in FIXED]
    users = [u for u in _candidates(db, m) if u.id not in {s.user_id for s in sent}]
    live, over, names = Live(db, users, m), _over(m), _names(db, slips.values())
    agree = Agree(db, viewer) if lv.may_decide_salaries(viewer) else None
    guarded = _guarded(db, sent)
    people = [_fixed_out(s, names, viewer, agree, guarded) for s in sent]
    for u in users:
        s = slips.get(u.id)
        p = _live_out(live, u, s, names, viewer, over)
        if _shown(live, u, live.more.get(u.id) or calc.Result(), Decimal(str(p.total)), Decimal(str(p.carry)), s is not None and s.status == ASKED):
            people.append(p)
    return SalaryMonthOut(month=m, over=over, people=sorted(people, key=lambda p: (p.employee.full_name.casefold(), p.employee.id)),
                          may_prepare=lv.is_hr(viewer), may_download=lv.may_see_private(viewer))


def _user(db: Session, user_id: int) -> User:
    u = db.get(User, user_id)
    if u is None or u.role == "student" or lv.is_founder(u):
        raise _error(status.HTTP_404_NOT_FOUND, "There is no salary for this person")
    return u


# ---------- amounts, lines and the bank account ----------
def _sent_until(db: Session, user_id: int) -> date | None:
    return db.scalar(select(func.max(SalarySlip.month)).where(SalarySlip.user_id == user_id, SalarySlip.status.in_(FIXED)))


def of_employee(db: Session, viewer: User, user_id: int) -> EmployeeSalaryOut:
    u = _user(db, user_id)
    private, until = lv.may_see_private(viewer), _sent_until(db, u.id)
    terms = list(db.scalars(select(SalaryTerm).where(SalaryTerm.user_id == u.id).order_by(SalaryTerm.from_month.desc())))
    fixed = db.scalars(select(SalaryLine).where(SalaryLine.user_id == u.id).order_by(
        SalaryLine.last_month.is_not(None), SalaryLine.last_month.desc(), SalaryLine.line_kind, SalaryLine.id))
    account, slips = db.get(SalaryAccount, u.id), _slips(db, SalarySlip.user_id == u.id, SalarySlip.status.in_(FIXED))
    names, agree = _names(db, slips), Agree(db, viewer) if lv.may_decide_salaries(viewer) else None
    guarded = _guarded(db, slips)
    subjects = {s.id: s for s in db.scalars(select(Subject).order_by(Subject.name, Subject.code))} if u.role == "teacher" else {}
    taught = {o.subject_id for o in employees._classes(db, u)} | {r.subject_id for t in terms for r in t.rates}
    return EmployeeSalaryOut(
        employee=brief(u), pay_kind=calc.pay_kind_of(u), sent_until=until,
        terms=[SalaryTermOut(id=t.id, from_month=t.from_month, pay_kind=t.pay_kind, amount=t.amount, may_delete=until is None or t.from_month > until,
                             rates=[SalaryRateOut(subject_id=r.subject_id, subject=subjects[r.subject_id].name, amount=r.amount) for r in t.rates]) for t in terms],
        fixed=[SalaryFixedOut(id=x.id, kind=x.line_kind, name=x.name, amount=x.amount, first_month=x.first_month, last_month=x.last_month,
                              may_delete=until is None or x.first_month > until) for x in fixed],
        account=SalaryAccountOut.model_validate(account) if private and account else None, shows_account=private,
        months=[_fixed_out(s, names, viewer, agree, guarded) for s in slips],
        # the subjects of the own classes first
        subjects=[SalarySubject(id=s.id, name=s.name, code=s.code) for s in sorted(subjects.values(), key=lambda s: s.id not in taught)],
        why_not_change=why_not_change(db, viewer, u))


def _check_near(m: date) -> None:
    now = first_of(attendance.today())
    if not calc.add_months(now, -FAR) <= m <= calc.add_months(now, FAR):
        raise _bad("This month is more than a year away. Please check it")


def _fresh(db: Session, u: User) -> None:
    """One change after the other for one person, with what is in the database now."""
    db.commit()
    db.scalar(select(User.id).where(User.id == u.id).with_for_update())


def write_term(db: Session, actor: User, user_id: int, body: TermIn) -> None:
    u = _user(db, user_id)
    _fresh(db, u)
    _may_change(db, actor, u)
    _check_near(body.from_month)
    kind = calc.pay_kind_of(u)
    if body.rates and kind != CLASS:
        raise _bad("Only a part-time teacher is paid for classes")
    ids = [r.subject_id for r in body.rates]
    if len(set(ids)) != len(ids):
        raise _bad("One subject is there twice")
    if len(set(db.scalars(select(Subject.id).where(Subject.id.in_(ids))))) != len(ids):
        raise _error(status.HTTP_404_NOT_FOUND, "Subject not found")
    t = db.scalar(select(SalaryTerm).where(SalaryTerm.user_id == u.id, SalaryTerm.from_month == body.from_month))
    if t is None:
        t = SalaryTerm(user_id=u.id, from_month=body.from_month)
        db.add(t)
    t.pay_kind, t.amount = kind, body.amount
    old = {r.subject_id: r for r in t.rates}
    for r in body.rates:
        if r.subject_id in old:
            old[r.subject_id].amount = r.amount
        else:
            t.rates.append(SalaryRate(subject_id=r.subject_id, amount=r.amount))
    for subject_id in old.keys() - set(ids):
        t.rates.remove(old[subject_id])
    db.commit()


def _in_sent(db: Session, user_id: int, m: date) -> None:
    until = _sent_until(db, user_id)
    if until is not None and m <= until:
        raise _conflict(f"This is in the salary of {month_name(until)}, which was sent already. Write a new one from a later month on")


def delete_term(db: Session, actor: User, user_id: int, term_id: int) -> None:
    u, t = _user(db, user_id), db.get(SalaryTerm, term_id)
    if t is None or t.user_id != u.id:
        raise _error(status.HTTP_404_NOT_FOUND, "Amount not found")
    _fresh(db, u)
    _may_change(db, actor, u)
    _in_sent(db, u.id, t.from_month)
    db.delete(t)
    db.commit()


def write_account(background: BackgroundTasks, db: Session, actor: User, user_id: int, body: AccountIn | None) -> None:
    """The person is told, so that nobody quietly sends the money somewhere else."""
    u = _user(db, user_id)
    _fresh(db, u)
    _may_change(db, actor, u)
    a = db.get(SalaryAccount, u.id)
    if body is None:
        if a is not None:
            db.delete(a)
    elif a is None:
        db.add(SalaryAccount(user_id=u.id, **body.model_dump()))
    else:
        a.bank, a.account_name, a.account_number = body.bank, body.account_name, body.account_number
    changed = bool(db.new or db.deleted) or (a is not None and db.is_modified(a))
    db.commit()
    if changed:
        _push(background, db, {u.id}, "my_salary", "Your bank account was changed",
              "Please look at it on the page My salary. Is it wrong? Tell HR")


def add_lines(db: Session, actor: User, body: FixedIn) -> int:
    ids = list(dict.fromkeys(body.user_ids))
    db.commit()
    list(db.scalars(select(User.id).where(User.id.in_(ids)).order_by(User.id).with_for_update()))
    for i in ids:
        u = _user(db, i)
        if why := why_not_change(db, actor, u):
            raise _forbidden(f"{u.full_name}: {why[0].lower()}{why[1:]}" if len(ids) > 1 and actor.id != i else why)
        _may_change(db, actor, u)
    _check_near(body.first_month)
    if body.last_month and body.last_month < body.first_month:
        raise _bad("The last month is before the first month")
    db.add_all(SalaryLine(user_id=i, line_kind=body.kind, name=body.name, amount=body.amount, first_month=body.first_month, last_month=body.last_month) for i in ids)
    db.commit()
    return len(ids)


def _line(db: Session, actor: User, line_id: int) -> SalaryLine:
    x = db.get(SalaryLine, line_id)
    if x is None:
        raise _error(status.HTTP_404_NOT_FOUND, "This line is not there any more")
    u = _user(db, x.user_id)
    _fresh(db, u)
    _may_change(db, actor, u)
    db.refresh(x)
    return x


def change_line(db: Session, actor: User, line_id: int, body: FixedUpdate) -> int:
    x, given = _line(db, actor, line_id), body.model_fields_set
    if ("name" in given and body.name is not None and body.name != x.name) or (body.amount is not None and body.amount != x.amount):
        _in_sent(db, x.user_id, x.first_month)
        x.name, x.amount = body.name or x.name, body.amount or x.amount
    if "last_month" in given:
        if body.last_month and body.last_month < x.first_month:
            raise _bad("The last month is before the first month")
        x.last_month = body.last_month
    db.commit()
    return x.user_id


def delete_line(db: Session, actor: User, line_id: int) -> None:
    x = _line(db, actor, line_id)
    _in_sent(db, x.user_id, x.first_month)
    db.delete(x)
    db.commit()


def choose_teacher(db: Session, actor: User, body: ChooseTeacherIn) -> None:
    """A class of two teachers, whose attendance the admin took: who taught it?"""
    o = db.get(ClassOffering, body.offering_id)
    if o is None:
        raise _error(status.HTTP_404_NOT_FOUND, "Class not found")
    teachers = {t.id: t for t in o.teachers}
    u = teachers.get(body.teacher_id)
    if u is None:
        raise _bad("This person does not teach this class")
    if actor.id in teachers:
        raise _forbidden("Nobody decides about the own classes")
    for t in teachers.values():
        _may_change(db, actor, t)
    m = Schedule(db, [o]).meeting(o, body.for_day)
    if m is None or m.day is None:
        raise _error(status.HTTP_404_NOT_FOUND, "There was no class then")
    open_ones = calc.Month(db, [u], first_of(m.day), classes=True).choose[u.id]
    if not any((c["offering_id"], c["for_day"]) == (o.id, body.for_day) for c in open_ones):
        raise _conflict("Nothing has to be chosen for this class")
    t = db.get(ClassTaught, (o.id, body.for_day))
    if t is None:
        t = ClassTaught(class_offering_id=o.id, for_day=body.for_day, reason="Chosen for the salary")
        db.add(t)
    t.teacher_id, t.confirmed_by, t.confirmed_at = u.id, actor.id, utcnow()
    db.commit()


# ---------- sending ----------
def _lock_people(db: Session, ids: Iterable[int]) -> None:
    db.commit()  # the next reads are fresh (services/staff_times.py: lock)
    list(db.scalars(select(User.id).where(User.id.in_(list(ids))).order_by(User.id).with_for_update()))


def _locked(db: Session, slip_ids: Iterable[int], states: Iterable[str], problem: str) -> list[SalarySlip]:
    ids = list(dict.fromkeys(slip_ids))
    found = _slips(db, SalarySlip.id.in_(ids))
    if len(found) != len(ids):
        raise _error(status.HTTP_404_NOT_FOUND, "Salary not found")
    _lock_people(db, {s.user_id for s in found})
    found = list(db.scalars(select(SalarySlip).where(SalarySlip.id.in_(ids)).order_by(SalarySlip.id).with_for_update(of=SalarySlip)
                            .execution_options(populate_existing=True)).unique())
    if wrong := [s for s in found if s.status not in states]:
        raise _conflict(f"{wrong[0].user.full_name}: {problem}")
    return found


def _same(total: Decimal, shown: Decimal) -> None:
    if cents(total) != cents(shown):
        raise _conflict("The numbers have changed in the meantime. Please look at them again")


def _months(slips: Iterable[SalarySlip]) -> str:
    return " and ".join(dict.fromkeys(month_name(s.month) for s in sorted(slips, key=lambda s: s.month)))


def _whom(slips: list[SalarySlip]) -> str:
    return f"{slips[0].user.full_name} ({slips[0].user.login_id})" if len(slips) == 1 else _people(len(slips))


def send(background: BackgroundTasks, db: Session, actor: User, body: SendIn) -> None:
    ids = list(dict.fromkeys(body.user_ids))
    _check_month(body.month)
    users = [_user(db, i) for i in ids]
    _lock_people(db, ids)
    slips = {s.user_id: s for s in db.scalars(select(SalarySlip).where(SalarySlip.month == body.month, SalarySlip.user_id.in_(ids))
                                              .execution_options(populate_existing=True)).unique()}
    if gone := [s for s in slips.values() if s.status in FIXED]:
        raise _conflict(f"{gone[0].user.full_name}: this salary was sent already")
    live, sent, now = Live(db, users, body.month), [], utcnow()
    for u in users:
        if not (_over(body.month) or _has_left(u, body.month)):
            raise _bad(f"{month_name(body.month)} is not over. The late days and classes are not complete yet")
        s, r = slips.get(u.id), live.result(u)
        _ask_open(s, r)
        if must := [q for q in r.questions if q["must"]]:
            raise _conflict(f"{u.full_name}: {must[0]['text']}")
        if r.questions and not body.anyway:
            raise _conflict(f"{u.full_name}: {r.questions[0]['text']}")
        if s is None:
            s = SalarySlip(user_id=u.id, user=u, month=body.month, questions=[])
            db.add(s)
        own, tax, total, carry = totals(r)
        s.status, s.pay_kind, s.pay_amount, s.lines, s.special = SENT, r.pay_kind, r.amount, r.lines, live.special(u, r, total)
        s.basis, s.account = live.calc.now | {"classes": r.classes}, live.account(u)
        s.own, s.tax, s.total, s.carry, s.sent_by, s.sent_at = own, tax, total, carry, actor.id, now
        sent.append(s)
    _same(sum((s.total for s in sent), ZERO), body.total)
    note(db, "salary", f"Sent the salary of {_whom(sent)} for {month_name(body.month)} to be agreed")
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _conflict("This salary was sent already") from None
    agree, tell = Agree(db), defaultdict(int)
    for s in sent:
        for i in agree.who(s):
            tell[i] += 1
    for i, n in tell.items():
        _push(background, db, {i}, "salary_approval", f"Salaries to agree: {month_name(body.month)}", f"{_people(n)}. The special cases come first", month=body.month)


def _guarded(db: Session, slips: list[SalarySlip]) -> set[int]:
    """Salaries whose change or rest is in a later month that was sent: that one is taken back first."""
    later = defaultdict(list)
    if slips:
        for s in db.scalars(select(SalarySlip).where(SalarySlip.user_id.in_({s.user_id for s in slips}), SalarySlip.status.in_(FIXED),
                                                     SalarySlip.month > min(s.month for s in slips))).unique():
            later[s.user_id].append(s)
    return {s.id for s in slips for o in later[s.user_id] if o.month > s.month for x in o.lines
            if x["key"] == f"correction:{s.month.isoformat()}" or (x["kind"] == "carry" and s.carry < 0)}


def _free(db: Session, slips: list[SalarySlip]) -> None:
    if bad := _guarded(db, slips):
        s = next(s for s in slips if s.id in bad)
        raise _conflict(f"{s.user.full_name}: a correction of {month_name(s.month)} is in a later salary that was sent. Take that one back first")


def _calculated_again(s: SalarySlip, new: str) -> None:
    s.status, s.sent_by, s.sent_at, s.agreed_by, s.agreed_level, s.agreed_at = new, None, None, None, None, None


def take_back(db: Session, actor: User, slip_ids: list[int]) -> None:
    """HR sent it by mistake, and nobody has agreed yet."""
    slips = _locked(db, slip_ids, (SENT,), "only a salary that waits for an answer can be taken back here")
    _free(db, slips)
    for s in slips:
        _calculated_again(s, OPEN)
    note(db, "salary", f"Took back the salary of {_whom(slips)} for {_months(slips)}")
    db.commit()


# ---------- agreeing ----------
def _may_agree(db: Session, actor: User, slips: list[SalarySlip]) -> None:
    agree = Agree(db, actor)
    for s in slips:
        if why := agree.why_not(s):
            raise _forbidden(f"{s.user.full_name}: {why}")


def _hr_of(db: Session, slips: Iterable[SalarySlip]) -> set[int]:
    return _with_level(db, lv.HR) or {s.sent_by for s in slips if s.sent_by}


def agree(background: BackgroundTasks, db: Session, actor: User, body: AgreeIn) -> None:
    slips = _locked(db, body.slip_ids, (SENT,), "this salary does not wait for an answer any more")
    _may_agree(db, actor, slips)
    _same(sum((s.total for s in slips), ZERO), body.total)
    now = utcnow()
    for s in slips:
        s.status, s.agreed_by, s.agreed_at = AGREED, actor.id, now
        s.agreed_level = lv.FOUNDER if lv.is_founder(actor) else lv.MANAGEMENT
    note(db, "salary", f"Agreed to the salary of {_whom(slips)} for {_months(slips)}")
    db.commit()
    _push(background, db, _hr_of(db, slips) - {actor.id}, "salary_hr", f"Salaries agreed: {_months(slips)}", f"{_people(len(slips))}. They can be paid now",
          month=slips[0].month)


def undo_agree(background: BackgroundTasks, db: Session, actor: User, slip_ids: list[int]) -> None:
    slips, may = _locked(db, slip_ids, (AGREED,), "this salary is not agreed, or it is paid already"), Agree(db, actor)
    for s in slips:
        if not may.may_undo(s):
            raise _forbidden("Only the person who agreed can take it back, or the founder")
        s.status, s.agreed_by, s.agreed_level, s.agreed_at = SENT, None, None, None
    note(db, "salary", f"Took back the yes to the salary of {_whom(slips)} for {_months(slips)}")
    db.commit()
    _push(background, db, _hr_of(db, slips) - {actor.id}, "salary_hr", f"Please do not pay yet: {_months(slips)}", f"{_people(len(slips))}. The salary waits for an answer again",
          month=slips[0].month)


def ask_hr(background: BackgroundTasks, db: Session, actor: User, slip_id: int, text: str) -> None:
    """8.4: one person is taken out of the list. HR answers and sends it again."""
    slips = _locked(db, [slip_id], (SENT,), "this salary does not wait for an answer any more")
    _may_agree(db, actor, slips)
    _free(db, slips)
    s, hr = slips[0], _hr_of(db, slips)
    _calculated_again(s, ASKED)
    db.add(SalaryQuestion(slip=s, of_employee=False, question=text, asked_by=actor.id, asked_at=utcnow()))
    note(db, "salary", f"Asked HR about the salary of {_whom(slips)} for {_months(slips)}")
    db.commit()
    _push(background, db, hr - {actor.id}, "salary_hr", f"Question about a salary: {s.user.full_name}", f"{month_name(s.month)}. Please answer, and send it again", month=s.month)


# ---------- questions ----------
def answer(background: BackgroundTasks, db: Session, actor: User, question_id: int, text: str) -> None:
    """HR answers the founder or management, or an employee. Writing it again corrects the answer."""
    q = db.scalar(select(SalaryQuestion).where(SalaryQuestion.id == question_id).with_for_update().execution_options(populate_existing=True))
    if q is None:
        raise _error(status.HTTP_404_NOT_FOUND, "This question was taken back")
    s = q.slip
    if q.of_employee:
        if why := why_not_change(db, actor, s.user):
            raise _forbidden("Somebody else answers your own question" if actor.id == s.user_id else why)
    elif not lv.is_hr(actor):
        raise _forbidden("HR answers this question")
    elif q.answer is not None and s.status not in (ASKED, OPEN):
        raise _conflict("The salary was sent again with this answer")
    q.answer, q.answered_by, q.answered_at = text, actor.id, utcnow()
    db.commit()
    if q.of_employee:
        _push(background, db, {s.user_id}, "my_salary", "Answer about your salary", f"{month_name(s.month)}. Look at it on the page My salary")


def ask(background: BackgroundTasks, db: Session, u: User, slip_id: int, text: str) -> None:
    s = _own(db, u, slip_id)
    _lock_people(db, [u.id])
    db.refresh(s, ["questions"])
    if any(q.of_employee and q.answer is None for q in s.questions):
        raise _conflict("Your last question about this month still waits for an answer")
    db.add(SalaryQuestion(slip=s, of_employee=True, question=text, asked_by=u.id, asked_at=utcnow()))
    db.commit()
    who = _with_level(db, lv.HR) - {u.id} or _with_level(db, lv.FOUNDER)
    _push(background, db, who, "salary_question", f"Question about the salary: {u.full_name}", month_name(s.month), month=s.month)


def take_back_question(db: Session, u: User, question_id: int) -> None:
    q = db.get(SalaryQuestion, question_id)
    if q is None or not q.of_employee or q.asked_by != u.id:
        raise _error(status.HTTP_404_NOT_FOUND, "Question not found")
    if q.answer is not None:
        raise _conflict("This question was answered already")
    db.delete(q)
    db.commit()


def asked(db: Session, viewer: User, answered: bool, limit: int, offset: int) -> tuple[list[SalaryAsked], int]:
    where = (SalaryQuestion.of_employee.is_(True), SalaryQuestion.answer.is_not(None) if answered else SalaryQuestion.answer.is_(None))
    total = db.scalar(select(func.count()).select_from(SalaryQuestion).where(*where))
    found = list(db.scalars(select(SalaryQuestion).where(*where).order_by(SalaryQuestion.id.desc() if answered else SalaryQuestion.id).limit(limit).offset(offset)))
    names = _names(db, {q.slip for q in found})
    return [SalaryAsked(employee=brief(q.slip.user), month=q.slip.month, question=_question_out(q, names),
                        may_answer=why_not_change(db, viewer, q.slip.user) is None) for q in found], total


# ---------- paid ----------
def pay(background: BackgroundTasks, db: Session, actor: User, body: PaidIn) -> None:
    slips = _locked(db, body.slip_ids, (AGREED,), "only a salary that is agreed can be paid")
    today = attendance.today()
    if body.paid_on > today:
        raise _bad("This day is still to come")
    if body.paid_on < min(s.month for s in slips) or (today - body.paid_on) > timedelta(days=366):
        raise _bad("This day is too long ago. Please check it")
    for s in slips:
        s.status, s.paid_on, s.paid_by, s.paid_at = PAID, body.paid_on, actor.id, utcnow()
    note(db, "salary", f"Wrote that the salary of {_whom(slips)} for {_months(slips)} was paid")
    db.commit()
    for m, people in _by_month(slips).items():
        _push(background, db, {s.user_id for s in people}, "my_salary", f"Your salary for {month_name(m)} was paid", "Look at it on the page My salary")


def _by_month(slips: Iterable[SalarySlip]) -> dict[date, list[SalarySlip]]:
    out: dict[date, list[SalarySlip]] = defaultdict(list)
    for s in slips:
        out[s.month].append(s)
    return dict(sorted(out.items(), reverse=True))


def undo_paid(background: BackgroundTasks, db: Session, actor: User, slip_ids: list[int], reason: str) -> None:
    """Only when it was written by mistake. Money that was really paid is corrected in the next month."""
    slips = _locked(db, slip_ids, (PAID,), "this salary is not marked as paid")
    for s in slips:
        s.status, s.paid_on, s.paid_by, s.paid_at = AGREED, None, None, None
    note(db, "salary", f"Took back that the salary of {_whom(slips)} for {_months(slips)} was paid: {reason}")
    db.commit()
    _push(background, db, _with_level(db, lv.FOUNDER) - {actor.id}, "salary_approval", "A salary is not paid after all", f"{_whom(slips)}, {_months(slips)}: {reason}",
          month=slips[0].month)
    for m, people in _by_month(slips).items():
        _push(background, db, {s.user_id for s in people}, "my_salary", f"Your salary for {month_name(m)} is not paid yet", "HR wrote it by mistake. You are told when it is paid")


# ---------- the page Approvals ----------
def approvals(db: Session, viewer: User, answered: bool) -> list[SalaryApprovalMonth]:
    """What waits for an answer; or what was agreed in the last year, to take it back or look at it again."""
    if answered:
        slips = _slips(db, SalarySlip.status.in_((AGREED, PAID)), SalarySlip.month >= calc.add_months(first_of(attendance.today()), -FAR))
    else:
        slips = _slips(db, SalarySlip.status == SENT)
    names, agree = _names(db, slips), Agree(db, viewer)
    return [SalaryApprovalMonth(month=m, people=[_fixed_out(s, names, viewer, agree) for s in sorted(
        people, key=lambda s: (not s.special, s.user.full_name.casefold(), s.id))]) for m, people in _by_month(slips).items()]


# ---------- the own salary ----------
def _own(db: Session, u: User, slip_id: int) -> SalarySlip:
    s = db.get(SalarySlip, slip_id)
    if s is None or s.user_id != u.id or s.status != PAID:
        raise _error(status.HTTP_404_NOT_FOUND, "Salary not found")
    return s


def mine(db: Session, u: User) -> MySalaryOut:
    account, slips = db.get(SalaryAccount, u.id), _slips(db, SalarySlip.user_id == u.id, SalarySlip.status == PAID)
    names = _names(db, slips)
    return MySalaryOut(account=SalaryAccountOut.model_validate(account) if account else None, months=[_fixed_out(s, names) for s in slips])


def own_slip(db: Session, u: User, slip_id: int) -> SalarySlip:
    return _own(db, u, slip_id)


def one_slip(db: Session, slip_id: int) -> SalarySlip:
    """For the office: from the moment it was sent."""
    s = db.get(SalarySlip, slip_id)
    if s is None or s.status not in FIXED:
        raise _error(status.HTTP_404_NOT_FOUND, "Salary not found")
    return s


def for_excel(db: Session, m: date) -> list[SalarySlip]:
    slips = sorted(_slips(db, SalarySlip.month == m, SalarySlip.status.in_((AGREED, PAID))), key=lambda s: (s.user.full_name.casefold(), s.id))
    if not slips:
        raise _conflict(f"No salary of {month_name(m)} is agreed yet")
    note(db, "salary", f"Downloaded the salaries of {_people(len(slips))} for {month_name(m)}")
    db.commit()
    return slips

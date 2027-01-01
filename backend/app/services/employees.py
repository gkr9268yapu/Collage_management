"""Everybody who works at the college: teachers and office people (Stage 16 part 1).

- HR adds and changes everybody. The admin sees only the teachers, without the national ID and the PAN, and adds them
  on the page Teachers as a backup (1.20). Only the founder or management gives access levels (services/access.py).
- Somebody without details counts as full time, and works on the class days of the college.
- Left the college: the last day and the reason. After that day the login closes. The classes stay as they are, and the
  admin is told that they need another teacher. HR can bring the person back, with the same ID.
"""
import re
from collections.abc import Iterable
from datetime import date, time, timedelta

from fastapi import BackgroundTasks, HTTPException, status
from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core import levels as lv
from app.core.employee_fields import DETAILS, GROUPS, LABELS, NEEDED, NEEDED_WORK, OTHER, OWN, PRIVATE, TEACHER
from app.core.security import generate_temporary_password, hash_password
from app.core.student_fields import IN_USERS
from app.models import AcademicSession, ClassOffering, Department, Employee, Program, TeacherAssignment, TeacherProfile, User
from app.schemas.academics import offering_out
from app.schemas.common import ProgramBrief
from app.schemas.employees import (
    DepartmentIn,
    DepartmentOut,
    EmployeeChoices,
    EmployeeFull,
    EmployeeIn,
    EmployeeOut,
    EmployeesOut,
    LeavingOut,
    LeftIn,
    MyEmployeeOut,
)
from app.schemas.people import ImportedUser, TemporaryPasswordOut
from app.schemas.students import DetailField, DetailGroup
from app.services import attendance, notify, people, student_details
from app.services.calendar import parse_weekdays, weekdays_text
from app.services.session_import import read_date, which_order
from app.services.settings import get_float, get_time
from app.services.table_import import norm, read_table

FIRST_NUMBER = 1001
PREFIX = {TEACHER: "T", OTHER: "E"}
_WORK = ("department_id", "part_time", "first_day", "paid_days")
_NOT_ALONE = {"part_time": "full or part time", "weekdays": "working days", "work_start": "work hours", "work_end": "work hours", "first_day": "first day", "paid_days": "paid leave days"}


def _error(code: int, message) -> HTTPException:
    return HTTPException(code, message)


def _bad(message: str) -> HTTPException:
    return _error(status.HTTP_422_UNPROCESSABLE_CONTENT, message)


# ---------- reading ----------
def kind_of(u: User) -> str:
    return TEACHER if u.role == "teacher" else OTHER


def position_of(u: User) -> str | None:
    return u.teacher_profile.designation if u.teacher_profile else u.job_title


def college_weekdays(db: Session) -> list[int]:
    """The class days of the running session, or of the last one."""
    text = db.scalar(select(AcademicSession.class_weekdays).order_by(
        (AcademicSession.status == "current").desc(), AcademicSession.start_date.desc()).limit(1))
    return parse_weekdays(text)


def weekdays_of(db: Session, u: User) -> list[int]:
    e = u.employee
    return parse_weekdays(e.weekdays) if e is not None and e.weekdays else college_weekdays(db)


def college_hours(db: Session) -> tuple[time, time]:
    return get_time(db, "work_start", time(10)), get_time(db, "work_end", time(17))


def is_part_time(u: User) -> bool:
    return u.employee is not None and bool(u.employee.part_time)


def paid_days(db: Session, u: User) -> float:
    """6.2: a year. A part-time employee has none, because a class that is not taught is not paid."""
    if is_part_time(u):
        return 0
    own = u.employee.paid_days if u.employee else None
    return float(own) if own is not None else get_float(db, "paid_leave_days", 12)


def state_of(u: User) -> str:
    last = u.employee.last_day if u.employee else None
    return "working" if last is None else "left" if last < attendance.today() else "leaving"


def _value(u: User, key: str):
    return getattr(u, key) if key in IN_USERS else getattr(u.employee, key, None)


def _missing(viewer: User, u: User) -> list[str]:
    hidden = () if lv.may_see_private(viewer) else PRIVATE
    work = {"position": position_of(u), "department": u.employee and u.employee.department_id,
            "part_time": None if u.employee is None else u.employee.part_time, "first_day": u.employee and u.employee.first_day}
    return [LABELS[k] for k in NEEDED if k not in hidden and _value(u, k) in (None, "")] + [
        label for k, label in NEEDED_WORK.items() if work[k] in (None, "")]


def out(viewer: User, u: User) -> EmployeeOut:
    e, t = u.employee, u.teacher_profile
    return EmployeeOut(
        id=u.id, login_id=u.login_id, full_name=u.full_name, photo_id=u.photo_id, kind=kind_of(u), position=position_of(u),
        department=e.department.name if e and e.department else None, program=t.program.code if t and t.program else None,
        part_time=e.part_time if e else None, phone=u.phone, email=u.email, state=state_of(u), last_day=e.last_day if e else None,
        is_active=u.is_active, waits_for_login=u.must_change_password, missing=_missing(viewer, u))


def groups(u: User | None, hidden: Iterable[str] = ()) -> list[DetailGroup]:
    return [DetailGroup(key=g.key, title=g.title, fields=[
        DetailField(key=f.key, label=f.label, column=LABELS[f.key], kind=f.kind, max=f.max, options=list(f.options),
                    value=None if u is None else student_details.text_of(_value(u, f.key)))
        for f in g.fields if f.key not in hidden]) for g in GROUPS]


def _classes(db: Session, u: User, *where) -> list[ClassOffering]:
    if u.role != "teacher":
        return []
    return list(db.scalars(select(ClassOffering).join(AcademicSession, AcademicSession.id == ClassOffering.academic_session_id).join(
        TeacherAssignment, TeacherAssignment.class_offering_id == ClassOffering.id).where(
        TeacherAssignment.teacher_id == u.id, AcademicSession.status != "completed", *where).order_by(
        AcademicSession.start_date, ClassOffering.id)).unique())


def why_not_leave(actor: User, u: User) -> str | None:
    if actor.id == u.id:
        return "Nobody marks themself as left"
    if u.levels & {lv.FOUNDER, lv.MANAGEMENT}:
        return "This person has more access than HR. The founder takes that access away first, on the page People and access"
    return None


def may_give_password(actor: User, u: User) -> bool:
    """HR helps new people who lost the first password. Whoever chose an own password, or has access, asks the admin,
    management or the founder as before: nobody can log in as somebody with more access."""
    return lv.is_hr(actor) and u.must_change_password and not u.levels and u.may_log_in


def full(db: Session, viewer: User, u: User) -> EmployeeFull:
    e, works, all_people = u.employee, lv.is_hr(viewer), not lv.only_teachers(viewer)
    usual = college_hours(db)
    return EmployeeFull(
        **out(viewer, u).model_dump(), details=groups(u, () if lv.may_see_private(viewer) else PRIVATE),
        department_id=e.department_id if e else None, program_id=u.teacher_profile.program_id if u.teacher_profile else None,
        weekdays=parse_weekdays(e.weekdays) if e and e.weekdays else None, usual_weekdays=college_weekdays(db),
        work_start=e.work_start if e else None, work_end=e.work_end if e else None, usual_start=usual[0], usual_end=usual[1],
        first_day=e.first_day if e else None, paid_days=e.paid_days if e and all_people else None,
        college_paid_days=get_float(db, "paid_leave_days", 12), left_reason=e.left_reason if e and all_people else None,
        classes=[offering_out(o) for o in _classes(db, u)],
        tabs=["overview", *(["timetable"] if u.role == "teacher" else []), *(["times", "leave"] if all_people and not lv.is_founder(u) else []),
              *(["salary"] if lv.may_see_salaries(viewer) and not lv.is_founder(u) else [])],
        may_change=works, why_not_leave=why_not_leave(viewer, u) if works else None, may_give_password=may_give_password(viewer, u))


# ---------- the list ----------
def _people(viewer: User) -> Select:
    stmt = select(User).outerjoin(Employee, Employee.user_id == User.id).outerjoin(TeacherProfile, TeacherProfile.user_id == User.id)
    return stmt.where(User.role == "teacher") if lv.only_teachers(viewer) else stmt.where(User.role != "student")


def _works():
    return or_(Employee.last_day.is_(None), Employee.last_day >= attendance.today())


def _something_missing(viewer: User):
    columns = [getattr(User if k in IN_USERS else Employee, k) for k in NEEDED if lv.may_see_private(viewer) or k not in PRIVATE]
    columns += [func.coalesce(TeacherProfile.designation, User.job_title), Employee.department_id, Employee.part_time, Employee.first_day]
    return or_(*(c.is_(None) for c in columns))


def find(db: Session, viewer: User, kind: str | None, search: str | None, department_id: int | None, part_time: bool | None,
         show: str, limit: int, offset: int) -> EmployeesOut:
    everybody = _people(viewer)
    of_kind = {TEACHER: User.role == "teacher", OTHER: User.role != "teacher"}
    stmt = everybody.where(of_kind[kind]) if kind else everybody
    if show != "all":
        stmt = stmt.where({"working": _works(), "left": Employee.last_day < attendance.today(),
                           "missing": and_(_works(), _something_missing(viewer))}[show])
    if search:
        stmt = stmt.where(or_(*(c.contains(search, autoescape=True) for c in (User.full_name, User.login_id, User.email, User.phone))))
    if department_id is not None:
        stmt = stmt.where(Employee.department_id == department_id)
    if part_time is not None:
        stmt = stmt.where(Employee.part_time.is_(True) if part_time else or_(Employee.part_time.is_(None), Employee.part_time.is_(False)))

    def count(s: Select) -> int:
        return db.scalar(select(func.count()).select_from(s.with_only_columns(User.id).order_by(None).subquery()))

    works = everybody.where(_works())
    rows = db.scalars(stmt.order_by(User.full_name, User.id).limit(limit).offset(offset).options(selectinload(User.employee)))
    return EmployeesOut(employees=[out(viewer, u) for u in rows], total=count(stmt), teachers=count(works.where(of_kind[TEACHER])),
                        others=count(works.where(of_kind[OTHER])),
                        missing=count((works.where(of_kind[kind]) if kind else works).where(_something_missing(viewer))))


def get(db: Session, viewer: User, user_id: int) -> User:
    u = db.get(User, user_id)
    if u is None or u.role == "student" or (u.role != "teacher" and lv.only_teachers(viewer)):
        raise _error(status.HTTP_404_NOT_FOUND, "Employee not found")
    return u


def get_teacher(db: Session, viewer: User, user_id: int) -> User:
    u = get(db, viewer, user_id)
    if u.role != "teacher":
        raise _error(status.HTTP_404_NOT_FOUND, "Only a teacher has a timetable")
    return u


# ---------- departments ----------
def departments(db: Session) -> list[DepartmentOut]:
    count = dict(db.execute(select(Employee.department_id, func.count()).where(_works()).group_by(Employee.department_id)).all())
    return [DepartmentOut(id=d.id, name=d.name, people=count.get(d.id, 0)) for d in db.scalars(
        select(Department).where(Department.is_active.is_(True)).order_by(Department.sort_order, Department.id))]


def save_departments(db: Session, wanted: list[DepartmentIn]) -> None:
    """The whole list in its order. A department that is taken off the list stays with the people who are in it."""
    names = [d.name.casefold() for d in wanted]
    if len(set(names)) != len(names):
        raise _bad("Two departments have the same name")
    rows = {d.id: d for d in db.scalars(select(Department))}
    if {d.id for d in wanted if d.id} - rows.keys():
        raise _error(status.HTTP_404_NOT_FOUND, "Department not found")
    keep, by_name = {d.id for d in wanted}, {d.name.casefold(): d for d in rows.values()}
    used = set(db.scalars(select(Employee.department_id).where(Employee.department_id.is_not(None)).distinct()))
    for row in rows.values():
        if row.id not in keep and row.name.casefold() not in names:
            if row.id in used:
                row.is_active = False
            else:
                db.delete(row)
    for i, d in enumerate(wanted):
        row = rows.get(d.id) or by_name.get(d.name.casefold())  # the same name again: the old one comes back
        if row is None:
            db.add(row := Department(name=d.name))
        row.name, row.is_active, row.sort_order = d.name, True, i
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _error(status.HTTP_409_CONFLICT, "Two departments have the same name") from None


def choices(db: Session) -> EmployeeChoices:
    starts, ends = college_hours(db)
    return EmployeeChoices(
        departments=departments(db), programs=[ProgramBrief.model_validate(p) for p in db.scalars(select(Program).order_by(Program.code))],
        usual_weekdays=college_weekdays(db), usual_start=starts, usual_end=ends, details=groups(None), college_paid_days=get_float(db, "paid_leave_days", 12))


# ---------- saving ----------
def _clean(raw: dict[str, str | None]) -> tuple[dict, list[str]]:
    values, wrong = {}, []
    for key, text in raw.items():
        text = (text or "").strip()
        if key not in DETAILS:
            wrong.append(f"{key} is not a detail of an employee")
            continue
        try:
            values[key] = student_details._value(DETAILS[key], text) if text else None
        except ValueError as e:
            wrong.append(f"{LABELS[key]} {e}")
    if (born := values.get("date_of_birth")) and born >= attendance.today():
        wrong.append("Date of birth must be before today")
    return values, wrong


def _checked(raw: dict[str, str | None]) -> dict:
    values, wrong = _clean(raw)
    if wrong:
        raise _bad("; ".join(wrong))
    return values


def _row(u: User) -> Employee:
    if u.employee is None:
        u.employee = Employee(user_id=u.id)
    return u.employee


def _put(u: User, values: dict) -> None:
    for key, value in values.items():
        if key in IN_USERS:
            setattr(u, key, value)
        elif value is not None or getattr(u.employee, key, None) is not None:  # an empty box makes no row
            setattr(_row(u), key, value)


def _put_work(db: Session, u: User, changes: dict) -> None:
    if (department := changes.get("department_id")) is not None:
        d = db.get(Department, department)
        if d is None or not (d.is_active or (u.employee and u.employee.department_id == d.id)):
            raise _bad("Department not found")
    if "program_id" in changes:
        if u.role != "teacher" and changes["program_id"] is not None:
            raise _bad("Only a teacher has a program")
        people.check_program(db, changes["program_id"])
        if u.teacher_profile:
            u.teacher_profile.program_id = changes["program_id"]
    if "position" in changes:
        if u.teacher_profile:
            u.teacher_profile.designation = changes["position"] or None
        else:
            u.job_title = changes["position"] or None
    if "weekdays" in changes:
        changes = {**changes, "weekdays": weekdays_text(changes["weekdays"]) if changes["weekdays"] else None}
    if "work_start" in changes or "work_end" in changes:
        starts, ends = changes.get("work_start"), changes.get("work_end")
        if (starts is None) != (ends is None):
            raise _bad("Write when the work begins and when it ends")
        if starts is not None and starts == ends:
            raise _bad("The work can’t begin and end at the same time")
        changes = {**changes, "work_start": starts, "work_end": ends}
    _put(u, {k: changes[k] for k in (*_WORK, "weekdays", "work_start", "work_end") if k in changes})


def _save(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _error(status.HTTP_409_CONFLICT, "This email is already used by another account") from None


def _email_free(db: Session, email: str | None, but: int = 0) -> None:
    if email and db.scalar(select(User.id).where(func.lower(User.email) == email.lower(), User.id != but)) is not None:
        raise _error(status.HTTP_409_CONFLICT, "This email is already used by another account")


def next_number(db: Session, prefix: str) -> int:
    """T-1001, T-1002, ... and E-1001, E-1002, ... Nobody has to think of one."""
    used = [int(m.group(1)) for x in db.scalars(select(User.login_id).where(User.login_id.like(f"{prefix}-%")))
            if (m := re.fullmatch(rf"(?i){prefix}-(\d{{1,9}})", x))]
    return max([FIRST_NUMBER - 1, *used]) + 1


def _new(db: Session, kind: str, login_id: str, name: str, temp: str, expires) -> User:
    u = User(role="teacher" if kind == TEACHER else "staff", login_id=login_id, full_name=name, password_hash=hash_password(temp),
             must_change_password=True, temp_password_expires_at=expires, is_active=True)
    if kind == TEACHER:
        u.teacher_profile = TeacherProfile(employee_no=login_id)
    return u


def create(db: Session, body: EmployeeIn) -> tuple[User, str]:
    details, temp = _checked(body.details), generate_temporary_password()
    _email_free(db, details.get("email"))
    work = body.model_dump(include={"position", "program_id", "weekdays", "work_start", "work_end", *_WORK})
    for _ in range(5):  # two people may add somebody at the same moment
        prefix = PREFIX[body.kind]
        u = _new(db, body.kind, f"{prefix}-{next_number(db, prefix)}", body.full_name, temp, people.temp_password_expiry(db))
        _put(u, details)
        _put_work(db, u, work)
        db.add(u)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            continue
        db.refresh(u)
        return u, temp
    raise _error(status.HTTP_409_CONFLICT, "The login could not be made. Please try again")


def update(db: Session, actor: User, u: User, changes: dict) -> User:
    details = _checked(changes.pop("details", None) or {})
    e = u.employee
    if actor.id == u.id:  # nobody decides about their own work and leave
        now = {"part_time": e and e.part_time, "weekdays": parse_weekdays(e.weekdays) if e and e.weekdays else None,
               "work_start": e and e.work_start, "work_end": e and e.work_end,
               "first_day": e and e.first_day, "paid_days": float(e.paid_days) if e and e.paid_days is not None else None}
        if own := [label for k, label in _NOT_ALONE.items() if k in changes and changes[k] != now[k]]:
            raise _error(status.HTTP_403_FORBIDDEN, f"You can’t change your own {own[0]}. Another person with the level HR does this")
    if "email" in details and details["email"] != u.email:
        if why := people.why_not_email(actor, u):
            raise _error(status.HTTP_403_FORBIDDEN, why)
        _email_free(db, details["email"], u.id)
    if "full_name" in changes:
        if changes["full_name"] is None:
            raise _bad("The name cannot be empty")
        u.full_name = changes.pop("full_name")
    _put(u, details)
    _put_work(db, u, changes)
    _save(db)
    db.refresh(u)
    return u


def give_password(db: Session, actor: User, u: User) -> TemporaryPasswordOut:
    if not may_give_password(actor, u):
        raise _error(status.HTTP_403_FORBIDDEN, "HR gives a new first password only to people who have not chosen their own yet and have no access level")
    from app.services.change_log import note

    temp = people.give_temp_password(db, u)
    note(db, "people", f"Gave {u.full_name} ({u.login_id}) a new first password")
    db.commit()
    return TemporaryPasswordOut(temporary_password=temp, temporary_password_expires_at=u.temp_password_expires_at)


# ---------- left the college, and back ----------
def _need_teacher(db: Session, u: User, last_day: date) -> list[ClassOffering]:
    return _classes(db, u, AcademicSession.end_date > last_day)


def leaving(db: Session, u: User, last_day: date) -> LeavingOut:
    return LeavingOut(closes_now=last_day < attendance.today(), classes=[offering_out(o) for o in _need_teacher(db, u, last_day)])


def _close(db: Session, u: User) -> None:
    u.is_active = False
    people.revoke_all_refresh_tokens(db, u.id)
    notify.forget_all_devices(db, u.id)


def _tell_admins(background: BackgroundTasks, db: Session, actor: User, u: User, title: str, body: str) -> None:
    notify.queue(background, db, set(notify.admins(db)) - {actor.id, u.id}, notify.Push(
        title=notify._short(title, 120), body=body, data={"type": "teacher_left", "employee_id": str(u.id)}))


def mark_left(background: BackgroundTasks, db: Session, actor: User, u: User, body: LeftIn) -> User:
    if why := why_not_leave(actor, u):
        raise _error(status.HTTP_403_FORBIDDEN, why)
    e, today = _row(u), attendance.today()
    if state_of(u) == "left":
        raise _error(status.HTTP_409_CONFLICT, f"{u.full_name} is marked as left already")
    if e.first_day and body.last_day < e.first_day:
        raise _bad("The last day can’t be before the first day at the college")
    if abs((body.last_day - today).days) > 366:
        raise _bad("The last day is more than a year away. Please check the date")
    e.last_day, e.left_reason = body.last_day, body.reason
    if body.last_day < today:
        _close(db, u)
    db.commit()
    if classes := _need_teacher(db, u, body.last_day):
        n = len(classes)
        _tell_admins(background, db, actor, u, f"{u.full_name} leaves the college",
                     f"The last day is {body.last_day.day} {body.last_day:%b %Y}. {n} class{' needs' if n == 1 else 'es need'} another teacher")
    db.refresh(u)
    return u


def bring_back(background: BackgroundTasks, db: Session, actor: User, u: User) -> User:
    """Also when the last day is still to come: the person stays."""
    if state_of(u) == "working":
        raise _error(status.HTTP_409_CONFLICT, f"{u.full_name} works at the college")
    told = bool(_need_teacher(db, u, u.employee.last_day))
    if state_of(u) == "left":
        u.is_active = True
    u.employee.last_day = u.employee.left_reason = None
    db.commit()
    if told:
        _tell_admins(background, db, actor, u, f"{u.full_name} is back", "The classes keep their teacher")
    db.refresh(u)
    return u


def close_logins(db: Session) -> int:
    """Every 5 minutes (scripts/send_reminders.py). The login is closed after the last day anyway (User.may_log_in);
    this also ends the notifications, and takes the person off the lists to choose from."""
    gone = list(db.scalars(select(User).join(Employee, Employee.user_id == User.id).where(
        Employee.last_day < attendance.today(), User.is_active.is_(True))))
    for u in gone:
        _close(db, u)
    db.commit()
    return len(gone)


# ---------- the own page ----------
def mine(db: Session, u: User) -> MyEmployeeOut:
    e, t = u.employee, u.teacher_profile
    starts, ends = (e.work_start, e.work_end) if e and e.work_start else college_hours(db)
    return MyEmployeeOut(
        details=groups(u), may_change=list(OWN), position=position_of(u), department=e.department.name if e and e.department else None,
        program=t.program.code if t and t.program else None, part_time=e.part_time if e else None, weekdays=weekdays_of(db, u), work_start=starts, work_end=ends,
        first_day=e.first_day if e else None, last_day=e.last_day if e else None)


def change_mine(db: Session, u: User, raw: dict[str, str | None]) -> None:
    if wrong := [LABELS.get(k, k) for k in raw if k not in OWN]:
        raise _error(status.HTTP_403_FORBIDDEN, f"HR changes this for you: {', '.join(wrong)}")
    _put(u, _checked(raw))
    _save(db)
    db.refresh(u)


# ---------- import ----------
_COLUMNS = ["employee_no", "kind", "full_name", "position", "department", "program_code", "work_time", "first_day", *DETAILS]
_DATES = ("first_day", "date_of_birth")
_KINDS = {"teacher": TEACHER, "lecturer": TEACHER, "other": OTHER, "office": OTHER, "staff": OTHER, "employee": OTHER}
_TIMES = {"": None, "fulltime": False, "full": False, "parttime": True, "part": True}


def import_people(db: Session, content: bytes, preview: bool) -> tuple[list[ImportedUser], dict[str, str]]:
    """All or nothing: with one problem nothing is saved, and every problem is listed."""
    table = read_table(db, content, ["full_name", "kind"], _COLUMNS)
    errors, found, numbers, emails = [], [], {}, {}
    programs = {p.code.casefold(): p.id for p in db.scalars(select(Program))}
    names = {d.name.casefold(): d.id for d in db.scalars(select(Department).where(Department.is_active.is_(True)))}
    logins = {x.casefold() for x in db.scalars(select(User.login_id)) if x}
    addresses = {x.casefold() for x in db.scalars(select(User.email).where(User.email.is_not(None)))}
    try:
        day_first = which_order([row.get(k, "") for _, row in table.rows for k in _DATES])
    except ValueError as e:
        raise _bad(f"Dates: {e}") from None
    for line, row in table.rows:
        wrong, data = [], {k: row.get(k) or "" for k in _COLUMNS}
        for k in _DATES:
            if data[k]:
                try:
                    data[k] = read_date(data[k], day_first).isoformat()
                except ValueError as e:
                    wrong.append(str(e))
                    data[k] = ""
        kind, time_ = _KINDS.get(norm(data["kind"])), norm(data["work_time"])
        if kind is None:
            wrong.append(f"kind must be teacher or other, not {data['kind']!r}")
        if time_ not in _TIMES:
            wrong.append(f"work_time must be full time or part time, not {data['work_time']!r}")
        if not data["full_name"] or len(data["full_name"]) > 150:
            wrong.append("full_name is missing or too long")
        if len(data["position"]) > 100:
            wrong.append("position is too long (at most 100 letters)")
        if data["department"] and data["department"].casefold() not in names:
            wrong.append(f"unknown department {data['department']!r}. Add it to the list of departments first")
        if data["program_code"] and data["program_code"].casefold() not in programs:
            wrong.append(f"unknown program_code {data['program_code']!r}")
        if (no := data["employee_no"]) and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/\-]{0,49}", no):
            wrong.append(f"employee_no {no!r} can have only letters, digits, dots and dashes")
        details, more = _clean({k: data[k] for k in DETAILS})
        wrong += more
        for text, seen, known, label in ((no, numbers, logins, "employee_no"), (details.get("email") or "", emails, addresses, "email")):
            if text.casefold() in known:
                wrong.append(f"{label} {text} already exists")
            elif text and text.casefold() in seen:
                wrong.append(f"{label} {text} repeated (line {seen[text.casefold()]})")
            if text:
                seen.setdefault(text.casefold(), line)
        errors += [{"line": line, "error": w} for w in wrong]
        if not wrong:
            found.append((kind, data, details, {
                "position": data["position"], "department_id": names.get(data["department"].casefold()), "part_time": _TIMES[time_],
                "first_day": date.fromisoformat(data["first_day"]) if data["first_day"] else None,
                **({"program_id": programs.get(data["program_code"].casefold())} if kind == TEACHER else {})}))
    if errors:
        raise _bad({"message": "Nothing was imported", "errors": errors})
    following = {k: next_number(db, p) for k, p in PREFIX.items()}
    created, expires = [], people.temp_password_expiry(db)
    for kind, data, details, work in found:
        login_id = data["employee_no"]
        while not login_id or (not data["employee_no"] and login_id.casefold() in numbers):
            login_id, following[kind] = f"{PREFIX[kind]}-{following[kind]}", following[kind] + 1
        temp = None if preview else generate_temporary_password()
        if not preview:
            u = _new(db, kind, login_id, data["full_name"], temp, expires)
            _put(u, details)
            _put_work(db, u, work)
            db.add(u)
        created.append((None if preview else u, login_id, data["full_name"], temp))
    if not preview:
        _save(db)
    return [ImportedUser(id=u.id if u else None, login_id=no, full_name=name, temporary_password=t,
                         temporary_password_expires_at=expires if u else None) for u, no, name, t in created], table.columns

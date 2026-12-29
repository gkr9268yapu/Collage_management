"""Enrollment (Stage 14, rules 2.3 to 2.5): the student ID and the login.

The accounts office confirms with a yes or no; without it the page warns, but the login can be made (who did it is saved).
The ID: the system suggests the next free number. An ID that exists is refused.

Way back: the tick is taken away, a wrong ID is corrected until the student logged in once, a login that was made too early
is closed again (the student keeps the ID and waits in the list).
"""
import re

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.core.student_fields import DROPPED_OUT, STUDYING
from app.models import AcademicSession, ClassOffering, Enrollment, Program, StudentLogin, StudentProfile, User
from app.models.base import NO_ID
from app.schemas.common import ProgramBrief
from app.schemas.new_students import LoginRow, StudentLoginsOut, MakeLogin
from app.schemas.people import ImportedUser
from app.services import people
from app.services import settings as settings_service
from app.services.applicants import conflict, error, wrong
from app.services.change_log import note
from app.services.new_students import now


# ---------- reading ----------
def _last_row():
    """The newest step of each student."""
    newest = select(StudentLogin.student_id, func.max(StudentLogin.id).label("id")).group_by(StudentLogin.student_id).subquery()
    return newest, aliased(StudentLogin)


def _stmt(done: bool):
    newest, row = _last_row()
    stmt = (select(User, row).join(StudentProfile, StudentProfile.user_id == User.id).outerjoin(newest, newest.c.student_id == User.id)
            .outerjoin(row, row.id == newest.c.id).where(User.role == "student"))
    if done:  # everybody with a login, also students who were imported
        return stmt.where(StudentProfile.no_login.is_(False), StudentProfile.study_status != DROPPED_OUT), row
    return stmt.where(StudentProfile.no_login.is_(True), StudentProfile.study_status == STUDYING), row


def waiting(db: Session, program_id: int | None = None) -> int:
    return db.scalar(select(func.count()).select_from(StudentProfile).where(
        StudentProfile.no_login.is_(True), StudentProfile.study_status == STUDYING,
        *([StudentProfile.program_id == program_id] if program_id is not None else [])))


def page(db: Session, done: bool, search: str | None, program_id: int | None, limit: int, offset: int) -> StudentLoginsOut:
    stmt, row = _stmt(done)
    where = [StudentProfile.program_id == program_id] if program_id is not None else []
    if text := (search or "").strip():
        where.append(or_(User.full_name.contains(text, autoescape=True), User.login_id.contains(text, autoescape=True)))
    order = (row.made_at.desc(), User.id.desc()) if done else (row.placed_at, User.id)
    found = db.execute(stmt.where(*where).order_by(*order).limit(limit).offset(offset)).all()
    ids = stmt.where(*where).with_only_columns(User.id).order_by(None).subquery()
    names = {i: n for i, n in db.execute(select(User.id, User.full_name).where(
        User.id.in_({x for _, r in found if r for x in (r.accounts_by, r.made_by) if x}))).tuples()}
    starts = _classes_start(db, [u.id for u, _ in found])
    every = stmt.with_only_columns(User.id).order_by(None).subquery()
    here, other = db.scalar(select(func.count()).select_from(every)), _stmt(not done)[0].with_only_columns(User.id).order_by(None).subquery()
    there = db.scalar(select(func.count()).select_from(other))
    return StudentLoginsOut(
        waiting=there if done else here, done=here if done else there, total=db.scalar(select(func.count()).select_from(ids)),
        programs=[ProgramBrief.model_validate(p) for p in db.scalars(select(Program).where(Program.is_active.is_(True)).order_by(Program.code))],
        next_no=next_number(db), password_days=settings_service.get_int(db, "temp_password_days", 7),
        students=[_row(u, r, names, starts) for u, r in found])


def _row(u: User, r: StudentLogin | None, names: dict[int, str], starts: dict) -> LoginRow:
    p: StudentProfile = u.student_profile
    return LoginRow(
        id=u.id, full_name=u.full_name, student_no=None if p.student_no == NO_ID else p.student_no, phone=u.phone, program=p.program.code,
        section=p.section.name if p.section else None, came_back=bool(r and r.came_back), placed_at=r.placed_at if r else None,
        accounts_by=names.get(r.accounts_by) if r else None, accounts_at=r.accounts_at if r else None, classes_start=starts.get(u.id),
        made_by=names.get(r.made_by) if r else None, made_at=r.made_at if r else None,
        password_until=u.temp_password_expires_at if u.must_change_password and not p.no_login else None, logged_in=_logged_in(u, r))


def _logged_in(u: User, r: StudentLogin | None) -> bool:
    """With the login they have now. Who came back logged in long ago, before the new login."""
    return u.last_login_at is not None and not (r is not None and r.came_back and r.made_at is not None and u.last_login_at < r.made_at)


def _classes_start(db: Session, ids: list[int]) -> dict:
    return dict(db.execute(select(Enrollment.student_id, func.min(AcademicSession.start_date))
                           .join(ClassOffering, ClassOffering.id == Enrollment.class_offering_id)
                           .join(AcademicSession, AcademicSession.id == ClassOffering.academic_session_id)
                           .where(Enrollment.student_id.in_(ids), Enrollment.status == "active", AcademicSession.status != "completed")
                           .group_by(Enrollment.student_id)).tuples().all()) if ids else {}


def next_number(db: Session) -> str | None:
    """One more than the highest number that looks like the newest ID: 115472 -> 115473, BIT-2026-09 -> BIT-2026-10."""
    newest = db.scalar(select(StudentProfile.student_no).where(StudentProfile.student_no.is_not(None)).order_by(StudentProfile.user_id.desc()).limit(1))
    m = re.fullmatch(r"(.*?)(\d{1,15})", newest or "")
    if m is None:
        return None
    prefix, length, best = m[1], len(m[2]), 0
    for x in db.scalars(select(User.login_id).where(User.login_id.startswith(prefix, autoescape=True))):  # any role: IDs are unique
        rest = x[len(prefix):]
        if rest.isdecimal() and len(rest) <= max(length, 15) and (len(rest) == length or not rest.startswith("0")):
            best = max(best, int(rest))
    return f"{prefix}{best + 1:0{length}d}"


# ---------- writing ----------
def _get(db: Session, student_id: int) -> tuple[User, StudentLogin]:
    """The student and the newest step. Somebody who was added by the admin or an import has no step yet."""
    u = db.get(User, student_id, with_for_update=True, populate_existing=True)
    if u is None or u.student_profile is None:
        raise error(404, "Student not found")
    r = db.scalar(select(StudentLogin).where(StudentLogin.student_id == student_id).order_by(StudentLogin.id.desc()).limit(1))
    if r is None or (r.placed_at is None and r.made_at is None):
        r = StudentLogin(student_id=student_id, came_back=False)
        db.add(r)
    return u, r


def _waits(u: User) -> None:
    p = u.student_profile
    if not p.no_login or p.study_status != STUDYING:
        raise conflict(f"{u.full_name} does not wait for a login any more. Open the page again")


def set_accounts(db: Session, actor: User, student_id: int, confirmed: bool) -> None:
    u, r = _get(db, student_id)
    _waits(u)
    if confirmed != (r.accounts_at is not None):
        r.accounts_by, r.accounts_at = (actor.id, now()) if confirmed else (None, None)
    db.commit()


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise conflict("One of these IDs exists already. Choose another one") from None


def _set_no(db: Session, u: User, number: str) -> None:
    other = db.scalar(select(User).where(User.login_id == number, User.id != u.id))
    if other is not None:
        raise conflict(f"The ID {number} belongs to {other.full_name} already")
    u.student_profile.student_no = u.login_id = number


def make(db: Session, actor: User, students: list[MakeLogin]) -> list[ImportedUser]:
    """All or nobody. The passwords are shown only now: nobody can read them later."""
    if len({s.id for s in students}) != len(students):
        raise wrong("The same student is in the list twice")
    typed = [s.student_no.lower() for s in students if s.student_no]
    if len(set(typed)) != len(typed):
        raise wrong("Two students have the same ID")
    out = []
    for s in students:
        u, r = _get(db, s.id)
        _waits(u)
        if u.login_id == NO_ID:
            if not s.student_no:
                raise wrong(f"Write the ID of {u.full_name}")
            _set_no(db, u, s.student_no)
        elif s.student_no and s.student_no != u.login_id:
            raise conflict(f"{u.full_name} keeps the ID {u.login_id}")
        password = people.give_temp_password(db, u)
        u.is_active, u.student_profile.no_login = True, False
        r.made_by, r.made_at = actor.id, now()
        db.flush()
        out.append(ImportedUser(id=u.id, login_id=u.login_id, full_name=u.full_name, temporary_password=password,
                                temporary_password_expires_at=u.temp_password_expires_at))
    _commit(db)
    return out


def correct_no(db: Session, student_id: int, number: str) -> None:
    u, _ = _get(db, student_id)
    if u.login_id == NO_ID:
        raise conflict(f"{u.full_name} has no ID yet. It is made together with the login")
    if u.last_login_at is not None:
        raise conflict(f"{u.full_name} has logged in with this ID already. Only the admin can change it now")
    _set_no(db, u, number)
    _commit(db)


def new_password(db: Session, student_id: int) -> ImportedUser:
    """The first password was lost or its days are over. Who has logged in goes to the admin."""
    u, r = _get(db, student_id)
    if not u.may_log_in:
        raise conflict(f"The login of {u.full_name} is not open")
    if _logged_in(u, r) or not u.must_change_password:
        raise conflict(f"{u.full_name} has logged in already. The admin gives a new password")
    password = people.give_temp_password(db, u)
    note(db, "applicants", f"Gave {u.full_name} ({u.login_id}) a new first password")
    db.expunge(r) if r in db.new else None
    db.commit()
    return ImportedUser(id=u.id, login_id=u.login_id, full_name=u.full_name, temporary_password=password,
                        temporary_password_expires_at=u.temp_password_expires_at)


def close(db: Session, student_id: int) -> None:
    """Made too early: the student waits in the list again and keeps the ID."""
    u, r = _get(db, student_id)
    p = u.student_profile
    if p.no_login or p.study_status != STUDYING:
        raise conflict(f"{u.full_name} has no open login")
    if _logged_in(u, r):
        raise conflict(f"{u.full_name} has logged in already. The admin can turn the login off")
    people.give_temp_password(db, u)  # nobody sees it: so the first password that was given does not work any more
    u.is_active, p.no_login = r.came_back, True
    r.made_by = r.made_at = None
    if r.placed_at is None:
        r.placed_at = now()
    db.commit()

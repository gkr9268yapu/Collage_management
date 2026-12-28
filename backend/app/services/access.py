"""People and access: logins for the people of the college, and what each of them may do (Stage 11a).

The rules of who may give what are in app/core/levels.py; here is what happens with them. The numbers are the
rules of the college paper."""
import re

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core import levels as lv
from app.core.security import generate_temporary_password, hash_password
from app.models import ManagementRight, Program, ProgramHead, Setting, User, UserLevel
from app.schemas.access import AccessIn, AccessOut, HeadOut, LevelOut, PersonAccess, PersonIn
from app.schemas.common import ProgramBrief
from app.services import people

ANSWERS = "requests_answered_by"
FIRST_NUMBER = 1001
SELF = "You can’t change your own access. Ask the founder"


def _error(code: int, message: str) -> HTTPException:
    return HTTPException(code, message)


# ---------- output ----------
def why_not_change(actor: User, target: User) -> str | None:
    if lv.is_founder(actor):
        return lv.why_not_handle(actor, target) if lv.is_founder(target) else None
    if actor.id == target.id:
        return SELF
    if target.levels & {lv.FOUNDER, lv.MANAGEMENT}:
        return "Only the founder changes the access of this person"
    return None


def _why_not_login(actor: User, target: User) -> str | None:
    if actor.id == target.id:
        return "This is your own login. Change your password under My profile"
    return lv.why_not_handle(actor, target)


def head_out(head: ProgramHead | None) -> HeadOut | None:
    return None if head is None else HeadOut(
        program=ProgramBrief.model_validate(head.program),
        may=[t for t in lv.HEAD_TICKS if getattr(head, f"may_{t}")])


def person_out(actor: User, u: User) -> PersonAccess:
    return PersonAccess(
        id=u.id, login_id=u.login_id, full_name=u.full_name, role=u.role,
        job_title=u.teacher_profile.designation if u.teacher_profile else u.job_title,
        is_active=u.is_active, must_change_password=u.must_change_password,
        levels=[x for x in lv.LEVELS if x in u.levels],
        rights=[r for r in lv.RIGHTS if any(x.right_key == r for x in u.right_rows)], head=head_out(u.head_row),
        email_step=lv.needs_code(u), why_not_change=why_not_change(actor, u), why_not_login=_why_not_login(actor, u))


def answered_by(db: Session) -> str:
    row = db.get(Setting, ANSWERS)
    return "management" if row is not None and row.setting_value == "management" else "both"


def overview(db: Session, actor: User) -> AccessOut:
    """Everybody who works at the college. (Students never have a level.)"""
    users = db.scalars(select(User).where(User.role != "student").order_by(User.full_name, User.id).options(
        selectinload(User.level_rows), selectinload(User.right_rows), selectinload(User.head_row)))
    return AccessOut(
        people=[person_out(actor, u) for u in users],
        levels=[LevelOut(key=k, name=n, why_not=lv.why_not_give(actor, k)) for k, n in lv.LEVELS.items()],
        programs=[ProgramBrief.model_validate(p) for p in db.scalars(select(Program).order_by(Program.code))],
        answered_by=answered_by(db), can_choose_answers=lv.is_founder(actor))


def find(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None or user.role == "student":
        raise _error(status.HTTP_404_NOT_FOUND, "Person not found")
    return user


# ---------- a new person (1.5, 1.6) ----------
def _next_login_id(db: Session) -> str:
    """E-1001, E-1002, ... Nobody has to think of one."""
    used = [int(m.group(1)) for x in db.scalars(select(User.login_id).where(User.login_id.like("E-%")))
            if (m := re.fullmatch(r"[Ee]-(\d{1,9})", x))]
    return f"E-{max([FIRST_NUMBER - 1, *used]) + 1}"


def add_person(db: Session, body: PersonIn) -> tuple[User, str]:
    temp = generate_temporary_password()
    for _ in range(5):  # two people may add somebody at the same moment
        user = User(role="staff", login_id=_next_login_id(db), full_name=body.full_name, job_title=body.job_title,
                    password_hash=hash_password(temp), must_change_password=True,
                    temp_password_expires_at=people.temp_password_expiry(db), is_active=True)
        db.add(user)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            continue
        db.refresh(user)
        return user, temp
    raise _error(status.HTTP_409_CONFLICT, "The login could not be made. Please try again")


def change_person(db: Session, actor: User, target: User, body: PersonIn) -> User:
    if target.role == "teacher":
        raise _error(status.HTTP_409_CONFLICT, "The admin changes a teacher’s name and position, on the page Teachers")
    if actor.id != target.id and (why := why_not_change(actor, target)):
        raise _error(status.HTTP_403_FORBIDDEN, why)
    target.full_name, target.job_title = body.full_name, body.job_title
    db.commit()
    return target


# ---------- giving and taking away access ----------
def _other_founder(db: Session, user: User) -> bool:
    """Is there another founder who can log in? The rows are locked, so two founders can't leave together."""
    ids = db.scalars(select(UserLevel.user_id).where(UserLevel.level == lv.FOUNDER).with_for_update()).all()
    return db.scalar(select(User.id).where(User.id.in_(ids), User.id != user.id, User.is_active.is_(True)).limit(1)
                     ) is not None


def checked_rights(wanted: set[str], levels: set[str]) -> set[str]:
    if lv.MANAGEMENT not in levels:
        return set()
    if "decide_salaries" in wanted:
        if lv.HR in levels:
            raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT,
                         "A person with the level HR can’t decide salaries, because HR makes the list")
        wanted = wanted | {"see_salaries"}
    if "decide_section" in wanted and lv.ADMIN in levels:
        raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT,
                     "A person with the level Admin can’t decide section changes and study breaks, because the admin asks for them")
    return wanted


def _save_head(db: Session, target: User, body: AccessIn) -> None:
    if lv.HEAD not in body.levels:
        target.head_row = None
        return
    if target.role != "teacher":
        raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT, "Only a teacher can be the head of a program")
    if body.head is None or db.get(Program, body.head.program_id) is None:
        raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT, "Choose the program of this head of program")
    ticks = set(body.head.may) | ({"see"} if body.head.may else set())  # nobody corrects what they can't see
    if target.head_row is None:
        target.head_row = ProgramHead(user_id=target.id)
    target.head_row.program_id = body.head.program_id
    for t in lv.HEAD_TICKS:
        setattr(target.head_row, f"may_{t}", t in ticks)


def _head_changes(target: User, body: AccessIn) -> bool:
    now, new = head_out(target.head_row), body.head if lv.HEAD in body.levels else None
    return (None if now is None else (now.program.id, set(now.may))) != (
        None if new is None else (new.program_id, set(new.may)))


def set_access(db: Session, actor: User, target: User, body: AccessIn) -> User:
    if why := why_not_change(actor, target):
        raise _error(status.HTTP_403_FORBIDDEN, why)
    had, wanted = set(target.levels), set(body.levels)
    for level in sorted(had ^ wanted):  # only what changes: a level that stays is not "given"
        if why := lv.why_not_give(actor, level):
            raise _error(status.HTTP_403_FORBIDDEN, why)
    if not lv.is_founder(actor) and _head_changes(target, body):
        raise _error(status.HTTP_403_FORBIDDEN, "Only the founder changes what a head of program may do")
    if lv.FOUNDER in had - wanted and not _other_founder(db, target):
        raise _error(status.HTTP_409_CONFLICT, "There must always be one founder. Give somebody else this level first")
    rights = checked_rights(set(body.rights), wanted)
    _save_head(db, target, body)

    target.level_rows[:] = [r for r in target.level_rows if r.level in wanted] + [
        UserLevel(user_id=target.id, level=x, given_by=actor.id) for x in sorted(wanted - had)]
    target.right_rows[:] = [r for r in target.right_rows if r.right_key in rights] + [
        ManagementRight(user_id=target.id, right_key=x)
        for x in sorted(rights - {r.right_key for r in target.right_rows})]
    if target.role != "teacher":  # the phone app is for students, teachers and admins
        target.role = "admin" if lv.ADMIN in wanted else "staff"
    db.commit()
    db.refresh(target)
    return target


def choose_answers(db: Session, value: str) -> str:
    """1.4: the founder can leave every request to management. (Requests come in Stage 12b.)"""
    row = db.get(Setting, ANSWERS)
    if row is None:
        db.add(Setting(setting_key=ANSWERS, setting_value=value))
    else:
        row.setting_value = value
    db.commit()
    return value

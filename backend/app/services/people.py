"""Creating, updating, importing and removing teachers and students."""
from collections.abc import Iterable
from datetime import datetime, timedelta

from fastapi import HTTPException, status
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.database import utcnow
from app.core.levels import HEAD_TICKS, LEVELS, RIGHTS, head_of, needs_code, rights_of, why_not_handle
from app.core.security import generate_temporary_password, hash_password
from app.core.student_fields import DETAILS, DROPPED_OUT, IN_USERS, STUDYING
from app.models import Program, Section, StudentLogin, StudentProfile, TeacherProfile, User
from app.models.base import NO_ID
from app.schemas.auth import HeadInfo, MeOut, StudentInfo, TeacherInfo
from app.schemas.common import ProgramBrief, SectionBrief
from app.schemas.people import (
    ImportedUser,
    StudentCreate,
    StudentFullOut,
    StudentOut,
    TeacherCreate,
    TeacherOut,
    TemporaryPasswordOut,
)
from app.services import settings as settings_service
from app.services import logins, student_details
from app.services.change_log import describe, note
from app.services.notify import forget_all_devices
from app.services.session_import import read_date, which_order
from app.services.table_import import read_table



def _http(code: int, detail) -> HTTPException:
    return HTTPException(code, detail)


# ---------- turning database rows into API answers ----------
def teacher_out(user: User) -> TeacherOut:
    p = user.teacher_profile
    return TeacherOut(
        id=user.id, login_id=user.login_id, employee_no=p.employee_no, full_name=user.full_name,
        email=user.email, phone=user.phone,
        program=ProgramBrief.model_validate(p.program) if p.program else None,
        designation=p.designation,
        is_active=user.is_active, must_change_password=user.must_change_password, photo_id=user.photo_id,
        email_step=needs_code(user),
    )


def student_out(user: User) -> StudentOut:
    p = user.student_profile
    return StudentOut(
        id=user.id, login_id=user.login_id, student_no=p.student_no, full_name=user.full_name,
        email=user.email, phone=user.phone, program=ProgramBrief.model_validate(p.program),
        section=SectionBrief.model_validate(p.section) if p.section else None,
        batch_year=p.batch_year, date_of_birth=p.date_of_birth, guardian_name=p.guardian_name,
        guardian_phone=p.guardian_phone, address=p.address, study_status=p.study_status,
        is_active=user.is_active, must_change_password=user.must_change_password, photo_id=user.photo_id, no_login=p.no_login,
    )


def student_full(user: User, db: Session | None = None) -> StudentFullOut:
    out = StudentFullOut(**student_out(user).model_dump(), details=student_details.groups(user))
    if db is not None and out.study_status == DROPPED_OUT:
        out.coming_back = db.scalar(select(StudentLogin.id).where(StudentLogin.student_id == user.id, StudentLogin.came_back.is_(True),
                                                                  StudentLogin.placed_at.is_(None)).limit(1)) is not None
    return out


def me_out(user: User) -> MeOut:
    me = MeOut.model_validate(user)
    me.levels = [x for x in LEVELS if x in user.levels]
    me.email_step = needs_code(user)
    me.rights = [r for r in RIGHTS if r in rights_of(user)]
    if (head := head_of(user)) is not None:
        me.head = HeadInfo(program=ProgramBrief.model_validate(head.program),
                           may=[t for t in HEAD_TICKS if getattr(head, f"may_{t}")])
    if user.student_profile is not None:
        me.student = StudentInfo.model_validate(user.student_profile)
    if user.teacher_profile is not None:
        me.teacher = TeacherInfo.model_validate(user.teacher_profile)
    return me


# ---------- checks ----------
def check_program(db: Session, program_id: int | None) -> None:
    if program_id is not None and db.get(Program, program_id) is None:
        raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, "Program not found")


def check_section_in_program(db: Session, section_id: int | None, program_id: int) -> None:
    if section_id is None:
        return
    section = db.get(Section, section_id)
    if section is None:
        raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, "Section not found")
    if section.program_id != program_id:
        raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, "Section belongs to a different program")


def _reject_nulls(changes: dict, required: Iterable[str]) -> None:
    for key in required:
        if key in changes and changes[key] is None:
            raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, f"{key} cannot be empty")


def revoke_all_refresh_tokens(db: Session, user_id: int) -> None:
    """Logged out everywhere, and every device is unknown again."""
    logins.log_out_everywhere(db, user_id)


def _commit_user(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _http(
            status.HTTP_409_CONFLICT, "A user with this number, login ID or e-mail already exists"
        ) from None


# ---------- temporary passwords ----------
def temp_password_expiry(db: Session) -> datetime:
    """When a temporary password given now stops working (setting temp_password_days, default 7)."""
    return utcnow() + timedelta(days=settings_service.get_int(db, "temp_password_days", 7))


def temp_password_expired(user: User) -> bool:
    """True if the user still has a temporary password and its time is over."""
    return (user.must_change_password and user.temp_password_expires_at is not None
            and utcnow() >= user.temp_password_expires_at)


def waiting_users(db: Session, actor: User, role: str, program_id: int | None, section_id: int | None) -> list[User]:
    """Active people who still have a temporary password."""
    profile = TeacherProfile if role == "teacher" else StudentProfile
    stmt = (select(User).join(profile, profile.user_id == User.id)
            .where(User.role == role, User.is_active.is_(True), User.must_change_password.is_(True))
            .order_by(User.login_id).options(selectinload(User.level_rows)))
    if program_id is not None:
        stmt = stmt.where(profile.program_id == program_id)
    if role == "student":
        stmt = stmt.where(StudentProfile.study_status != DROPPED_OUT)
        if section_id is not None:
            stmt = stmt.where(StudentProfile.section_id == section_id)
    return [u for u in db.scalars(stmt) if why_not_handle(actor, u) is None]


def give_temp_password(db: Session, user: User) -> str:
    """A new temporary password; the old one stops working and the user is logged out everywhere.
    The caller commits."""
    temp = generate_temporary_password()
    user.password_hash = hash_password(temp)
    user.must_change_password = True
    user.temp_password_expires_at = temp_password_expiry(db)
    user.failed_logins, user.locked_until = 0, None  # a reset also unlocks a locked login
    revoke_all_refresh_tokens(db, user.id)
    forget_all_devices(db, user.id)  # and stops notifications on their phones
    return temp


def _refuse_dropped_out(target: User) -> None:
    if target.has_left:
        raise _http(status.HTTP_409_CONFLICT, "This person has left the college, so the login is closed. HR brings the person back first")
    if target.student_profile is not None and target.student_profile.no_login:
        raise _http(status.HTTP_409_CONFLICT, "This student has no login yet. Enrollment makes it")
    if target.student_profile is not None and target.student_profile.study_status == DROPPED_OUT:
        raise _http(status.HTTP_409_CONFLICT, "This student dropped out, so the login is closed. Bring the student back first")


def reset_password(db: Session, actor: User, target: User) -> TemporaryPasswordOut:
    if why := why_not_handle(actor, target):
        raise _http(status.HTTP_403_FORBIDDEN, why)
    _refuse_dropped_out(target)
    temp = give_temp_password(db, target)
    note(db, "people", f"Gave {target.full_name} ({target.login_id}) a new first password")
    db.commit()
    return TemporaryPasswordOut(temporary_password=temp, temporary_password_expires_at=target.temp_password_expires_at)


def why_not_email(actor: User, target: User) -> str | None:
    """The codes go to the email address, so only who may give a new password may change it."""
    if not needs_code(target):
        return None
    return "Change your own email under My profile" if actor.id == target.id else why_not_handle(actor, target)


def clear_email_step(db: Session, actor: User, target: User) -> None:
    """Lost email and lost backup codes: the next login asks for an email address again."""
    if not needs_code(target):
        raise _http(status.HTTP_409_CONFLICT, "This person logs in without a code")
    if why := why_not_email(actor, target):
        raise _http(status.HTTP_403_FORBIDDEN, why)
    title = f"Cleared the email step of {target.full_name} ({target.login_id})"
    if target.email is None:
        note(db, "people", title)
    else:  # the old address is kept, so a revert brings it back (it must be confirmed again)
        describe(db, kind="people", title=title)
    logins.clear_email_step(db, target)
    db.commit()


def set_active(db: Session, actor: User, target: User, on: bool) -> None:
    """A login that is off can't log in; nothing is deleted, and it can be turned on again."""
    if target.id == actor.id and not on:
        raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, "You cannot deactivate your own account")
    if why := why_not_handle(actor, target):
        raise _http(status.HTTP_403_FORBIDDEN, why)
    _refuse_dropped_out(target)
    target.is_active = on
    if not on:
        revoke_all_refresh_tokens(db, target.id)
        forget_all_devices(db, target.id)
    db.commit()


def new_passwords(db: Session, actor: User, user_ids: list[int]) -> list[ImportedUser]:
    """New temporary passwords for people who have not chosen their own yet (the old ones can't be
    read back: only a scrambled form is stored). Whoever chose their own is never touched."""
    ids = set(user_ids)
    users = list(db.scalars(
        select(User).where(User.id.in_(ids), User.role.in_(("teacher", "student")), User.is_active.is_(True),
                           User.must_change_password.is_(True)).order_by(User.login_id).with_for_update()))
    users = [u for u in users if u.may_log_in]
    if why := next((w for u in users if (w := why_not_handle(actor, u))), None):
        raise _http(status.HTTP_403_FORBIDDEN, why)
    if len(users) != len(ids):
        raise _http(status.HTTP_409_CONFLICT,
                    "Someone in this list has chosen their own password meanwhile. Open the list again.")
    out = [ImportedUser(id=u.id, login_id=u.login_id, full_name=u.full_name,
                        temporary_password=give_temp_password(db, u),
                        temporary_password_expires_at=u.temp_password_expires_at) for u in users]
    for u in users:
        note(db, "people", f"Gave {u.full_name} ({u.login_id}) a new first password")
    db.commit()
    return out


# ---------- create ----------
def _new_user(role: str, login_id: str, data, temp_password: str, expires_at: datetime) -> User:
    return User(
        role=role, login_id=login_id, email=data.email, phone=data.phone,
        full_name=data.full_name, password_hash=hash_password(temp_password),
        must_change_password=True, temp_password_expires_at=expires_at, is_active=True,
    )


def create_teacher(db: Session, data: TeacherCreate) -> tuple[User, str]:
    check_program(db, data.program_id)
    temp = generate_temporary_password()
    user = _new_user("teacher", data.employee_no, data, temp, temp_password_expiry(db))
    user.teacher_profile = TeacherProfile(
        employee_no=data.employee_no, program_id=data.program_id, designation=data.designation
    )
    db.add(user)
    _commit_user(db)
    db.refresh(user)
    return user, temp


def _checked_details(raw: dict, known: StudentProfile | None = None) -> dict:
    values, wrong = student_details.clean(raw, known)
    if wrong:
        raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, "; ".join(wrong))
    return values


def _add_student_profile(user: User, data: StudentCreate) -> None:
    user.student_profile = StudentProfile(
        student_no=data.student_no, program_id=data.program_id, section_id=data.section_id,
        batch_year=data.batch_year, date_of_birth=data.date_of_birth,
        guardian_name=data.guardian_name, guardian_phone=data.guardian_phone, address=data.address,
    )
    name = user.full_name
    student_details.put(user, _checked_details(data.details))
    user.full_name = name  # the name was typed just now


def create_student(db: Session, data: StudentCreate) -> tuple[User, str]:
    check_program(db, data.program_id)
    check_section_in_program(db, data.section_id, data.program_id)
    temp = generate_temporary_password()
    user = _new_user("student", data.student_no, data, temp, temp_password_expiry(db))
    _add_student_profile(user, data)
    db.add(user)
    _commit_user(db)
    db.refresh(user)
    return user, temp


# ---------- update ----------
_USER_FIELDS = ("full_name", "email", "phone")


def update_teacher(db: Session, actor: User, user: User, changes: dict) -> User:
    if "email" in changes and changes["email"] != user.email and (why := why_not_email(actor, user)):
        raise _http(status.HTTP_403_FORBIDDEN, why)
    _reject_nulls(changes, ("employee_no", "full_name"))
    if "program_id" in changes:
        check_program(db, changes["program_id"])
    profile = user.teacher_profile
    for key, value in changes.items():
        if key in _USER_FIELDS:
            setattr(user, key, value)
        elif key == "employee_no":
            profile.employee_no = value
            user.login_id = value  # login ID always equals the employee number
        else:
            setattr(profile, key, value)
    _commit_user(db)
    db.refresh(user)
    return user


def update_student(db: Session, user: User, changes: dict) -> User:
    _reject_nulls(changes, ("student_no", "full_name", "program_id"))
    profile = user.student_profile
    if profile.student_no == NO_ID and "student_no" in changes:
        raise _http(status.HTTP_409_CONFLICT, "Enrollment makes the ID together with the login")
    program_id = changes.get("program_id", profile.program_id)
    check_program(db, program_id)
    section_id = changes.get("section_id", profile.section_id)
    if "program_id" in changes and "section_id" not in changes and program_id != profile.program_id:
        section_id = None  # old section belongs to the old program
        changes["section_id"] = None
    if profile.section_id is not None and section_id != profile.section_id and program_id == profile.program_id:  # 3.1
        raise _http(status.HTTP_409_CONFLICT, "The section can be changed only with a request that the founder or management "
                    "agrees to. Ask for it on the page Requests")
    check_section_in_program(db, section_id, program_id)
    details = _checked_details(changes.pop("details", None) or {}, profile)
    typed_name = changes["full_name"] if changes.get("full_name") not in (None, user.full_name) else None
    student_details.put(user, details)
    if typed_name is None:
        changes.pop("full_name", None)  # not changed by hand: it may follow the first and last name
    for key, value in changes.items():
        if key in _USER_FIELDS:
            setattr(user, key, value)
        elif key == "student_no":
            profile.student_no = value
            user.login_id = value  # login ID always equals the student number
        else:
            setattr(profile, key, value)
    _commit_user(db)
    db.refresh(user)
    return user


# ---------- delete ----------
def delete_or_deactivate_user(db: Session, user: User) -> str:
    """Delete the user. If they already have records (enrollments, attendance...), the database refuses. Then a
    teacher is deactivated instead, and for a student the admin decides: login off, or dropped out."""
    user_id, student = user.id, user.role == "student"
    if student and user.student_profile.no_login:
        raise _http(status.HTTP_409_CONFLICT, "This student waits for a login. Put the student back in the list on the page New students instead")
    advice = "Mark the student as dropped out instead" if student and user.student_profile.study_status == STUDYING else \
        "The record stays for good"
    if user.levels:  # deleting would also delete the access, and that can't come back
        raise _http(status.HTTP_409_CONFLICT,
                    "This person has an access level. The founder takes it away first, or turn the account off")
    try:
        with db.begin_nested():
            db.delete(user)
    except IntegrityError:
        if student:
            db.rollback()
            raise _http(status.HTTP_409_CONFLICT, f"This student already has records, so the account can't be deleted. {advice}") from None
        db.get(User, user_id).is_active = False
        revoke_all_refresh_tokens(db, user_id)
        db.commit()
        return "deactivated"
    db.commit()
    db.expunge_all()
    return "deleted"


# ---------- import (CSV, Excel, ODS or pasted rows: see services/table_import.py) ----------
TEACHER_COLUMNS = ["employee_no", "full_name", "email", "phone", "program_code", "designation"]
_MORE = [k for k in DETAILS if k not in IN_USERS]  # the details that are not an own column of the import already
_DATES = [k for k in _MORE if DETAILS[k].kind == "date"]
STUDENT_COLUMNS = [
    "student_no", "full_name", "email", "phone", "program_code", "section_name", "batch_year", *_MORE,
]


def _blank_to_none(row: dict, keys: Iterable[str]) -> dict:
    return {k: (row.get(k) or None) for k in keys}


def _validation_message(e: ValidationError) -> str:
    return "; ".join(f"{'.'.join(map(str, err['loc']))}: {err['msg']}" for err in e.errors())


def _check_duplicates(db, rows, number_key, role, profile_col, errors) -> None:
    """Numbers and e-mails must be unique in the file and not already in the database."""
    seen_numbers, seen_emails = {}, {}
    for line, row in rows:
        num, email = row.get(number_key), (row.get("email") or "").lower()
        if num:
            if num.lower() in seen_numbers:
                errors.append({"line": line, "error": f"{number_key} {num} repeated (line {seen_numbers[num.lower()]})"})
            seen_numbers.setdefault(num.lower(), line)
        if email:
            if email in seen_emails:
                errors.append({"line": line, "error": f"email {email} repeated (line {seen_emails[email]})"})
            seen_emails.setdefault(email, line)

    numbers = [r.get(number_key) for _, r in rows if r.get(number_key)]
    emails = [r.get("email") for _, r in rows if r.get("email")]
    existing_numbers = {
        n.lower() for n in db.scalars(select(profile_col).where(profile_col.in_(numbers)))
    } | {
        n.lower() for n in db.scalars(
            select(User.login_id).where(User.login_id.in_(numbers))  # any role: IDs are unique
        )
    }
    existing_emails = {e.lower() for e in db.scalars(select(User.email).where(User.email.in_(emails)))}
    for line, row in rows:
        if (row.get(number_key) or "").lower() in existing_numbers:
            errors.append({"line": line, "error": f"{number_key} {row[number_key]} already exists"})
        if (row.get("email") or "").lower() in existing_emails:
            errors.append({"line": line, "error": f"email {row['email']} already exists"})


def _details_of(data: dict, day_first: bool | None) -> tuple[dict[str, str], list[str]]:
    """Takes the details out of one row of a file: ({key: text}, [what is wrong])."""
    raw = {k: text for k in _MORE if (text := data.pop(k))}
    wrong = []
    for key in _DATES:
        if key in raw:
            try:
                raw[key] = read_date(raw[key], day_first).isoformat()
            except ValueError as e:
                wrong.append(f"{DETAILS[key].label}: {e}")
    return raw, wrong or student_details.clean(raw)[1]


def import_users(
    db: Session, content: bytes, role: str, preview: bool = False
) -> tuple[list[ImportedUser], dict[str, str]]:
    """All-or-nothing: if any row has a problem, nothing is saved and every problem is listed.
    preview=True checks everything and returns who would be created, but saves nothing.
    Returns (people, {our column: the file's column})."""
    columns = TEACHER_COLUMNS if role == "teacher" else STUDENT_COLUMNS
    required = ["employee_no" if role == "teacher" else "student_no", "full_name", "program_code"]
    table = read_table(db, content, required, columns)
    rows = table.rows
    errors: list[dict] = []

    programs = {p.code.upper(): p for p in db.scalars(select(Program))}
    sections_by_program: dict[int, list[Section]] = {}
    for s in db.scalars(select(Section)):
        sections_by_program.setdefault(s.program_id, []).append(s)

    try:  # 25/12/2006 shows how the other dates in the file are meant
        day_first = which_order([row.get(k, "") for _, row in rows for k in _DATES]) if role == "student" else None
    except ValueError as e:
        raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Dates: {e}") from None
    parsed = []
    for line, row in rows:
        data = _blank_to_none(row, columns)
        program = programs.get((data.pop("program_code") or "").upper())
        if program is None:
            errors.append({"line": line, "error": f"unknown program_code {row.get('program_code')!r}"})
            continue
        data["program_id"] = program.id
        if role == "student":
            details, wrong = _details_of(data, day_first)
            if wrong:
                errors += [{"line": line, "error": w} for w in wrong]
                continue
            data["details"] = details
            section_name = (data.pop("section_name") or "").upper()
            data["section_id"] = None
            if section_name:
                matches = [s for s in sections_by_program.get(program.id, []) if s.name.upper() == section_name]
                if len(matches) > 1 and data.get("batch_year"):
                    matches = [s for s in matches if str(s.batch_year) == data["batch_year"]]
                if len(matches) != 1:
                    problem = "not found" if not matches else "is ambiguous (add batch_year)"
                    errors.append({"line": line, "error": f"section {section_name} {problem} in {program.code}"})
                    continue
                data["section_id"] = matches[0].id
        try:
            model = (TeacherCreate if role == "teacher" else StudentCreate).model_validate(data)
        except ValidationError as e:
            errors.append({"line": line, "error": _validation_message(e)})
            continue
        parsed.append((line, model))

    number_key = "employee_no" if role == "teacher" else "student_no"
    profile_col = TeacherProfile.employee_no if role == "teacher" else StudentProfile.student_no
    _check_duplicates(db, rows, number_key, role, profile_col, errors)

    if errors:
        errors.sort(key=lambda e: e["line"])
        raise _http(status.HTTP_422_UNPROCESSABLE_CONTENT, {"message": "Nothing was imported", "errors": errors})

    if preview:
        return [ImportedUser(id=None, login_id=getattr(m, number_key), full_name=m.full_name, temporary_password=None,
                             temporary_password_expires_at=None)
                for _, m in parsed], table.columns

    created = []
    expires_at = temp_password_expiry(db)
    for _, model in parsed:
        temp = generate_temporary_password()
        number = getattr(model, number_key)
        user = _new_user(role, number, model, temp, expires_at)
        if role == "teacher":
            user.teacher_profile = TeacherProfile(
                employee_no=number, program_id=model.program_id, designation=model.designation
            )
        else:
            _add_student_profile(user, model)
        db.add(user)
        created.append((user, temp))
    _commit_user(db)
    return [
        ImportedUser(id=u.id, login_id=u.login_id, full_name=u.full_name, temporary_password=t,
                     temporary_password_expires_at=u.temp_password_expires_at)
        for u, t in created
    ], table.columns

"""Admin: teachers, students, and user accounts."""
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.core.deps import require_admin
from app.core.student_fields import DROPPED_OUT, STUDY_STATUS
from app.models import StudentProfile, TeacherProfile, User
from app.schemas.people import (
    ActiveIn,
    BringBackIn,
    CreatedStudentOut,
    CreatedTeacherOut,
    DeleteResult,
    ImportedUser,
    ImportResult,
    NewPasswordsIn,
    StatusCheck,
    StatusIn,
    StudentCreate,
    StudentFullOut,
    StudentOut,
    StudentUpdate,
    TeacherCreate,
    TeacherOut,
    TeacherUpdate,
    TemporaryPasswordOut,
    WaitingUser,
)
from app.schemas.students import DetailGroup
from app.services import people as svc
from app.services import new_students, requests, student_details, student_status
from app.services.table_import import MAX_IMPORT_BYTES

router = APIRouter()


def _get_user(db: Session, user_id: int, role: str | None = None) -> User:
    user = db.get(User, user_id)
    if user is None or (role is not None and user.role != role):
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{(role or 'user').capitalize()} not found")
    return user


# which accounts a list shows. The app sends include_inactive (everybody or only the active ones)
Accounts = Literal["active", "inactive", "all"]


def _search_stmt(role: str, profile, search, program_id, accounts: Accounts):
    stmt = select(User).join(profile, profile.user_id == User.id).where(User.role == role)
    if search:
        stmt = stmt.where(or_(
            User.full_name.contains(search, autoescape=True),
            User.login_id.contains(search, autoescape=True),
            User.email.contains(search, autoescape=True),
        ))
    if program_id is not None:
        stmt = stmt.where(profile.program_id == program_id)
    if accounts != "all":
        stmt = stmt.where(User.is_active.is_(accounts == "active"))
    return stmt.order_by(User.full_name, User.id)


def _page(db: Session, response: Response, stmt, limit: int, offset: int) -> list[User]:
    """One page; the X-Total-Count header says how many there are in all ("86 students")."""
    ids = stmt.with_only_columns(User.id).order_by(None).subquery()
    response.headers["X-Total-Count"] = str(db.scalar(select(func.count()).select_from(ids)))
    return list(db.scalars(stmt.limit(limit).offset(offset)))


# ---------- teachers ----------
@router.get("/teachers", response_model=list[TeacherOut], tags=["admin: teachers"])
def list_teachers(
    response: Response,
    search: str | None = Query(None, max_length=100),
    program_id: int | None = None,
    include_inactive: bool = False,
    accounts: Accounts = "active",
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    stmt = _search_stmt("teacher", TeacherProfile, search, program_id, "all" if include_inactive else accounts)
    stmt = stmt.options(selectinload(User.level_rows))  # (teacher_out looks at them)
    return [svc.teacher_out(u) for u in _page(db, response, stmt, limit, offset)]


@router.post("/teachers", response_model=CreatedTeacherOut, status_code=201, tags=["admin: teachers"])
def create_teacher(body: TeacherCreate, db: Session = Depends(get_db)):
    user, temp = svc.create_teacher(db, body)
    return CreatedTeacherOut(teacher=svc.teacher_out(user), temporary_password=temp,
                             temporary_password_expires_at=user.temp_password_expires_at)


@router.post("/teachers/import", response_model=ImportResult, status_code=201, tags=["admin: teachers"])
def import_teachers(file: UploadFile = File(...), preview: bool = Query(False), db: Session = Depends(get_db)):
    """Columns: employee_no, full_name, program_code (needed); email, phone, designation.
    CSV, Excel (.xlsx/.xls), .ods or pasted rows. preview=true checks only and saves nothing."""
    created, columns = svc.import_users(db, file.file.read(MAX_IMPORT_BYTES + 1), "teacher", preview)
    return ImportResult(created=created, preview=preview, columns=columns)


@router.get("/teachers/{user_id}", response_model=TeacherOut, tags=["admin: teachers"])
def get_teacher(user_id: int, db: Session = Depends(get_db)):
    return svc.teacher_out(_get_user(db, user_id, "teacher"))


@router.put("/teachers/{user_id}", response_model=TeacherOut, tags=["admin: teachers"])
def update_teacher(user_id: int, body: TeacherUpdate, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    user = _get_user(db, user_id, "teacher")
    return svc.teacher_out(svc.update_teacher(db, admin, user, body.model_dump(exclude_unset=True)))


@router.delete("/teachers/{user_id}", response_model=DeleteResult, tags=["admin: teachers"])
def delete_teacher(user_id: int, db: Session = Depends(get_db)):
    """Deletes the teacher, or deactivates them if they already have classes or records."""
    return DeleteResult(result=svc.delete_or_deactivate_user(db, _get_user(db, user_id, "teacher")))


# ---------- students ----------
# studying: also with the login off. login_off: whoever could log in if the login was on
Show = Literal["studying", "on_break", "dropped_out", "passed_out", "login_off", "all"]


@router.get("/students", response_model=list[StudentOut], tags=["admin: students"])
def list_students(
    response: Response,
    search: str | None = Query(None, max_length=100),
    program_id: int | None = None,
    section_id: int | None = None,
    show: Show = "studying",
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    stmt = _search_stmt("student", StudentProfile, search, program_id, "all")
    if show in STUDY_STATUS:
        stmt = stmt.where(StudentProfile.study_status == show)
    elif show == "login_off":
        stmt = stmt.where(User.is_active.is_(False), StudentProfile.no_login.is_(False), StudentProfile.study_status != DROPPED_OUT)
    if section_id is not None:
        stmt = stmt.where(StudentProfile.section_id == section_id)
    return [svc.student_out(u) for u in _page(db, response, stmt, limit, offset)]


@router.post("/students", response_model=CreatedStudentOut, status_code=201, tags=["admin: students"])
def create_student(body: StudentCreate, db: Session = Depends(get_db)):
    user, temp = svc.create_student(db, body)
    return CreatedStudentOut(student=svc.student_out(user), temporary_password=temp,
                             temporary_password_expires_at=user.temp_password_expires_at)


@router.post("/students/import", response_model=ImportResult, status_code=201, tags=["admin: students"])
def import_students(file: UploadFile = File(...), preview: bool = Query(False), db: Session = Depends(get_db)):
    """Columns: student_no, full_name, program_code (needed); email, phone, section_name, batch_year, and every
    detail in GET /admin/student-details (its key or its name).
    CSV, Excel (.xlsx/.xls), .ods or pasted rows. preview=true checks only and saves nothing."""
    created, columns = svc.import_users(db, file.file.read(MAX_IMPORT_BYTES + 1), "student", preview)
    return ImportResult(created=created, preview=preview, columns=columns)


@router.post("/students/status", response_model=list[StatusCheck], tags=["admin: students"])
def mark_students(body: StatusIn, preview: bool = Query(False), admin: User = Depends(require_admin),
                  db: Session = Depends(get_db)):
    """Dropped out (one student) or passed out (one or many). preview=true saves nothing and says which running
    classes they would leave."""
    return student_status.mark(db, admin, body, preview)


@router.post("/students/{user_id}/bring-back", response_model=StudentFullOut, tags=["admin: students"])
def bring_student_back(user_id: int, body: BringBackIn, background: BackgroundTasks, admin: User = Depends(require_admin),
                       db: Session = Depends(get_db)):
    """Studying again after a study break or passing out, with the same ID and record. Somebody who dropped out goes to
    the list New students (3.5): the section is chosen there, and Enrollment opens the login."""
    user = _get_user(db, user_id, "student")
    if user.student_profile.study_status == DROPPED_OUT:
        if body.section_id is not None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Choose the section on the page New students")
        new_students.come_back(db, user, body.reason)
        return svc.student_full(user, db)
    if body.section_id is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Choose the section")
    if asked := student_status.bring_back(db, admin, user, body.section_id, body.reason):
        requests.tell_student(background, db, asked)
    return svc.student_full(user)


@router.get("/student-details", response_model=list[DetailGroup], tags=["admin: students"])
def empty_student_details():
    """All details that can be filled in, without values: for the form of a new student."""
    return student_details.groups(None)


@router.get("/students/{user_id}", response_model=StudentFullOut, tags=["admin: students"])
def get_student(user_id: int, db: Session = Depends(get_db)):
    return svc.student_full(_get_user(db, user_id, "student"), db)


@router.put("/students/{user_id}", response_model=StudentFullOut, tags=["admin: students"])
def update_student(user_id: int, body: StudentUpdate, db: Session = Depends(get_db)):
    user = _get_user(db, user_id, "student")
    return svc.student_full(svc.update_student(db, user, body.model_dump(exclude_unset=True)))


@router.delete("/students/{user_id}", response_model=DeleteResult, tags=["admin: students"])
def delete_student(user_id: int, db: Session = Depends(get_db)):
    """Only a student without any record. Everybody else can be marked as dropped out (409 says so)."""
    return DeleteResult(result=svc.delete_or_deactivate_user(db, _get_user(db, user_id, "student")))


# ---------- any user ----------
@router.get("/users/temporary-passwords", response_model=list[WaitingUser], tags=["admin: users"])
def who_has_a_temporary_password(role: Literal["teacher", "student"], program_id: int | None = None,
                                 section_id: int | None = None,
                                 admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Who has not chosen their own password yet (the passwords themselves can't be read back)."""
    return [WaitingUser(id=u.id, login_id=u.login_id, full_name=u.full_name,
                        temporary_password_expires_at=u.temp_password_expires_at)
            for u in svc.waiting_users(db, admin, role, program_id, section_id)]


@router.post("/users/temporary-passwords", response_model=list[ImportedUser], tags=["admin: users"])
def make_new_temporary_passwords(body: NewPasswordsIn, admin: User = Depends(require_admin),
                                 db: Session = Depends(get_db)):
    """New temporary passwords for these people; their old ones stop working."""
    return svc.new_passwords(db, admin, body.user_ids)


@router.post("/users/{user_id}/reset-password", response_model=TemporaryPasswordOut, tags=["admin: users"])
def reset_password(user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Gives the user a new temporary password and logs them out everywhere."""
    return svc.reset_password(db, admin, _get_user(db, user_id))


@router.post("/users/{user_id}/clear-email-step", status_code=status.HTTP_204_NO_CONTENT, tags=["admin: users"])
def clear_email_step(user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """A teacher who is also an admin lost the email and the backup codes: the next login asks for an address again."""
    svc.clear_email_step(db, admin, _get_user(db, user_id))


@router.patch("/users/{user_id}/active", response_model=ActiveIn, tags=["admin: users"])
def set_active(
    user_id: int, body: ActiveIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)
):
    user = _get_user(db, user_id)
    svc.set_active(db, admin, user, body.is_active)
    return ActiveIn(is_active=user.is_active)

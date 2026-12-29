"""From accepted to the login (Stage 14). The admin chooses the section (services/new_students.py, website and app), then
Enrollment makes the ID and the login (services/student_logins.py, website). The founder only looks."""
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, File, Query, Response, UploadFile
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_admin, require_logins, require_new_students, work_enrollment
from app.models import User
from app.schemas.new_students import AccountsIn, StudentLoginsOut, MakeLoginsIn, NewStudentsOut, PlacedOut, PlaceIn, StudentNoIn
from app.schemas.people import ImportedUser, ImportResult
from app.schemas.students import DetailGroup
from app.services import new_students, notify, people, student_details, student_logins
from app.services.table_import import MAX_IMPORT_BYTES

router = APIRouter()


# ---------- the admin ----------
@router.get("/new-students", response_model=NewStudentsOut, tags=["new students"])
def list_new_students(response: Response, user: User = Depends(require_new_students), db: Session = Depends(get_db)):
    """Who waits for a section, and the sections with their seats. X-Total-Count: how many wait."""
    out = new_students.page(db)
    response.headers["X-Total-Count"] = str(len(out.students))
    return out


@router.post("/new-students/section", response_model=PlacedOut, tags=["new students"])
def choose_section(body: PlaceIn, background: BackgroundTasks, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """They join the classes of the section, and Enrollment gets a notification. 409 when the section is full; send
    `full_ok` when the admin wants it anyway."""
    out = new_students.place(db, admin, body)
    notify.on_placed(background, db, admin, out.students, out.section)
    return out


@router.post("/new-students/{user_id}/put-back", status_code=204, tags=["new students"])
def put_back(user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """The wrong section: the student waits in the list again. Not any more when attendance was taken."""
    new_students.put_back(db, user_id)


@router.delete("/new-students/{user_id}", status_code=204, tags=["new students"])
def not_back(user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """A student who dropped out does not come back after all."""
    new_students.not_back(db, user_id)


# ---------- Enrollment ----------
@router.get("/student-logins", response_model=StudentLoginsOut, tags=["enrollment"])
def list_logins(response: Response, show: Literal["waiting", "done"] = "waiting", search: str | None = Query(None, max_length=100),
                program_id: int | None = None, limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
                user: User = Depends(require_logins), db: Session = Depends(get_db)):
    out = student_logins.page(db, show == "done", search, program_id, limit, offset)
    response.headers["X-Total-Count"] = str(out.total)
    return out


@router.post("/student-logins", response_model=list[ImportedUser], tags=["enrollment"])
def make_logins(body: MakeLoginsIn, user: User = Depends(work_enrollment), db: Session = Depends(get_db)):
    """The IDs and first passwords. They are shown only in this answer."""
    return student_logins.make(db, user, body.students)


@router.get("/student-logins/details", response_model=list[DetailGroup], tags=["enrollment"])
def details_for_the_import(user: User = Depends(require_logins)):
    """The names of all details, for the empty file of the import."""
    return student_details.groups(None)


@router.post("/student-logins/import", response_model=ImportResult, status_code=201, tags=["enrollment"])
def import_old_students(file: UploadFile = File(...), preview: bool = Query(False), user: User = Depends(work_enrollment),
                        db: Session = Depends(get_db)):
    """Students from before the system, with their IDs. The same file as POST /admin/students/import."""
    created, columns = people.import_users(db, file.file.read(MAX_IMPORT_BYTES + 1), "student", preview)
    return ImportResult(created=created, preview=preview, columns=columns)


@router.put("/student-logins/{user_id}/accounts", status_code=204, tags=["enrollment"])
def accounts_office(user_id: int, body: AccountsIn, user: User = Depends(work_enrollment), db: Session = Depends(get_db)):
    """The accounts office confirmed: only yes or no (2.4)."""
    student_logins.set_accounts(db, user, user_id, body.confirmed)


@router.put("/student-logins/{user_id}/student-no", status_code=204, tags=["enrollment"])
def correct_student_no(user_id: int, body: StudentNoIn, user: User = Depends(work_enrollment), db: Session = Depends(get_db)):
    """A wrong ID, until the student has logged in with it."""
    student_logins.correct_no(db, user_id, body.student_no)


@router.post("/student-logins/{user_id}/password", response_model=ImportedUser, tags=["enrollment"])
def new_first_password(user_id: int, user: User = Depends(work_enrollment), db: Session = Depends(get_db)):
    """For a student who has never logged in."""
    return student_logins.new_password(db, user_id)


@router.post("/student-logins/{user_id}/close", status_code=204, tags=["enrollment"])
def close_login(user_id: int, user: User = Depends(work_enrollment), db: Session = Depends(get_db)):
    """Made too early: the student waits in the list again and keeps the ID."""
    student_logins.close(db, user_id)

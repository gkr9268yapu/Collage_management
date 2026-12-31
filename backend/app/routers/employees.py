"""Employees: everybody who works at the college (Stage 16). The rules: app.services.employees.

HR adds and changes, the founder and management with the tick "See employees" look, and the admin sees the teachers.
Everybody who works at the college reads the own details, and changes phone, address and emergency contact."""
from datetime import date
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, File, Query, UploadFile
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_departments, require_employee, require_employees, work_hr
from app.models import User
from app.schemas.employees import (
    DepartmentOut,
    DepartmentsIn,
    EmployeeChoices,
    EmployeeFull,
    EmployeeIn,
    EmployeeKind,
    EmployeesOut,
    EmployeeUpdate,
    LeavingOut,
    LeftIn,
    MyDetailsIn,
    MyEmployeeOut,
    NewEmployeeOut,
)
from app.schemas.people import ImportResult, TemporaryPasswordOut
from app.services import employees as svc
from app.services.table_import import MAX_IMPORT_BYTES

router = APIRouter(tags=["employees"])


# ---------- my own details ----------
@router.get("/me/employee", response_model=MyEmployeeOut)
def my_details(user: User = Depends(require_employee), db: Session = Depends(get_db)):
    """What the college knows about me. Not a part of /me, so the phone does not keep it."""
    return svc.mine(db, user)


@router.put("/me/employee", response_model=MyEmployeeOut)
def change_my_details(body: MyDetailsIn, user: User = Depends(require_employee), db: Session = Depends(get_db)):
    """Phone, address and emergency contact. HR changes the other details."""
    svc.change_mine(db, user, body.details)
    return svc.mine(db, user)


# ---------- the page Employees ----------
@router.get("/employees", response_model=EmployeesOut)
def employees(
    kind: EmployeeKind | None = None,
    search: str | None = Query(None, max_length=100),
    department_id: int | None = None,
    part_time: bool | None = None,
    show: Literal["working", "left", "missing", "all"] = "working",
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    viewer: User = Depends(require_employees),
    db: Session = Depends(get_db),
):
    """The admin gets only teachers, also with kind=other."""
    return svc.find(db, viewer, kind, (search or "").strip() or None, department_id, part_time, show, limit, offset)


@router.get("/employees/choices", response_model=EmployeeChoices)
def choices(viewer: User = Depends(require_employees), db: Session = Depends(get_db)):
    """What the form and the filters offer."""
    return svc.choices(db)


@router.put("/departments", response_model=list[DepartmentOut])
def set_departments(body: DepartmentsIn, actor: User = Depends(require_departments), db: Session = Depends(get_db)):
    """The whole list in its order. What is left out can't be chosen any more; people who are in it keep it."""
    svc.save_departments(db, body.departments)
    return svc.departments(db)


@router.get("/departments", response_model=list[DepartmentOut])
def get_departments(actor: User = Depends(require_departments), db: Session = Depends(get_db)):
    return svc.departments(db)


@router.post("/employees", response_model=NewEmployeeOut, status_code=201)
def add(body: EmployeeIn, actor: User = Depends(work_hr), db: Session = Depends(get_db)):
    """Makes a login ID (T-1001 or E-1001) and a first password, which is shown once. A new person has no access level."""
    user, temp = svc.create(db, body)
    return NewEmployeeOut(employee=svc.full(db, actor, user), temporary_password=temp,
                          temporary_password_expires_at=user.temp_password_expires_at)


@router.post("/employees/import", response_model=ImportResult, status_code=201)
def import_employees(file: UploadFile = File(...), preview: bool = Query(False), actor: User = Depends(work_hr), db: Session = Depends(get_db)):
    """Columns: full_name, kind (needed: teacher or other); employee_no, position, department, program_code, work_time,
    first_day and the details. CSV, Excel, .ods or pasted rows. preview=true checks only and saves nothing."""
    created, columns = svc.import_people(db, file.file.read(MAX_IMPORT_BYTES + 1), preview)
    return ImportResult(created=created, preview=preview, columns=columns)


@router.get("/employees/{user_id}", response_model=EmployeeFull)
def one(user_id: int, viewer: User = Depends(require_employees), db: Session = Depends(get_db)):
    return svc.full(db, viewer, svc.get(db, viewer, user_id))


@router.patch("/employees/{user_id}", response_model=EmployeeFull)
def change(user_id: int, body: EmployeeUpdate, actor: User = Depends(work_hr), db: Session = Depends(get_db)):
    """Only what is sent changes. An empty box deletes the detail."""
    user = svc.update(db, actor, svc.get(db, actor, user_id), body.model_dump(exclude_unset=True))
    return svc.full(db, actor, user)


@router.post("/employees/{user_id}/new-password", response_model=TemporaryPasswordOut)
def new_password(user_id: int, actor: User = Depends(work_hr), db: Session = Depends(get_db)):
    """For a new person who lost the first password, or did not use it in time."""
    return svc.give_password(db, actor, svc.get(db, actor, user_id))


@router.get("/employees/{user_id}/leaving", response_model=LeavingOut)
def leaving(user_id: int, last_day: date, actor: User = Depends(work_hr), db: Session = Depends(get_db)):
    """Before "Left the college": the classes that need another teacher then."""
    return svc.leaving(db, svc.get(db, actor, user_id), last_day)


@router.post("/employees/{user_id}/left", response_model=EmployeeFull)
def left(user_id: int, body: LeftIn, background: BackgroundTasks, actor: User = Depends(work_hr), db: Session = Depends(get_db)):
    """The last day and the reason. The login closes after that day."""
    return svc.full(db, actor, svc.mark_left(background, db, actor, svc.get(db, actor, user_id), body))


@router.post("/employees/{user_id}/back", response_model=EmployeeFull)
def back(user_id: int, background: BackgroundTasks, actor: User = Depends(work_hr), db: Session = Depends(get_db)):
    """The person works at the college again, or stays. The login ID is the same."""
    return svc.full(db, actor, svc.bring_back(background, db, actor, svc.get(db, actor, user_id)))

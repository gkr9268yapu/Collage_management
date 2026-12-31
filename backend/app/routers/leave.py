"""Leave of employees (Stage 16). The rules: app.services.employee_leave.

/me/leave: everybody who works at the college. /leave: HR checks and sends on, the founder looks.
/leave-approvals: the founder, and management with the tick "Leave"."""
from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_class_control, require_employee, require_employees, require_leave, require_leave_answers, work_hr
from app.models import User
from app.routers.timetable import DAY
from app.schemas.leave import (
    EmployeeLeaveOut,
    LeaveAnswerIn,
    LeaveAskIn,
    LeaveBoard,
    LeaveCheckIn,
    LeaveClassesOut,
    LeaveDaysIn,
    LeaveFull,
    LeaveOut,
    LeavePreview,
    LeaveWriteIn,
    MyLeaveOut,
)
from app.schemas.timetable import WeekOut
from app.services import class_times, employees
from app.services import employee_leave as svc

router = APIRouter(tags=["leave of employees"])
SEARCH = Query(None, max_length=100)
LIMIT, OFFSET = Query(50, ge=1, le=200), Query(0, ge=0)


# ---------- my own leave ----------
@router.get("/me/leave", response_model=MyLeaveOut)
def my_leave(user: User = Depends(require_employee), db: Session = Depends(get_db)):
    return svc.mine(db, user)


@router.post("/me/leave", response_model=MyLeaveOut, status_code=201)
def ask(body: LeaveAskIn, background: BackgroundTasks, user: User = Depends(require_employee), db: Session = Depends(get_db)):
    svc.ask(background, db, user, body)
    return svc.mine(db, user)


@router.post("/me/leave/preview", response_model=LeavePreview)
def preview_mine(body: LeaveDaysIn, user: User = Depends(require_employee), db: Session = Depends(get_db)):
    """Counts the days, before asking. Nothing is saved."""
    return svc.preview(db, user, body)


@router.post("/me/leave/{leave_id}/take-back", response_model=MyLeaveOut)
def take_back(leave_id: int, background: BackgroundTasks, user: User = Depends(require_employee), db: Session = Depends(get_db)):
    """An approved leave only until its first day."""
    svc.take_back(background, db, user, leave_id)
    return svc.mine(db, user)


# ---------- the page of one employee ----------
@router.get("/employees/{user_id}/leave", response_model=EmployeeLeaveOut)
def leave_of(user_id: int, viewer: User = Depends(require_employees), db: Session = Depends(get_db)):
    """Not for the admin."""
    return svc.of_employee(db, viewer, employees.get(db, viewer, user_id))


@router.post("/employees/{user_id}/leave/preview", response_model=LeavePreview)
def preview_for(user_id: int, body: LeaveDaysIn, actor: User = Depends(work_hr), db: Session = Depends(get_db)):
    return svc.preview(db, employees.get(db, actor, user_id), body)


@router.get("/employees/{user_id}/timetable", response_model=WeekOut)
def timetable_of(user_id: int, day: date | None = DAY, viewer: User = Depends(require_employees), db: Session = Depends(get_db)):
    """The own week of this teacher, also with the classes that they take for somebody else."""
    return class_times.my_week(db, employees.get_teacher(db, viewer, user_id), day)


# ---------- HR ----------
@router.get("/leave", response_model=LeaveBoard)
def board(viewer: User = Depends(require_leave), db: Session = Depends(get_db)):
    """What HR must check, who is on leave now or soon, and what waits for an answer."""
    return svc.board(db, viewer)


@router.get("/leave/answered", response_model=list[LeaveOut])
def answered(response: Response, search: str | None = SEARCH, limit: int = LIMIT, offset: int = OFFSET,
             viewer: User = Depends(require_leave), db: Session = Depends(get_db)):
    rows, total = svc.answered(db, viewer, (search or "").strip() or None, limit, offset)
    response.headers["X-Total-Count"] = str(total)
    return rows


@router.post("/leave", response_model=LeaveFull, status_code=201)
def write(body: LeaveWriteIn, background: BackgroundTasks, actor: User = Depends(work_hr), db: Session = Depends(get_db)):
    """HR writes a leave for somebody. It goes straight to the founder and management."""
    return svc.full(db, actor, svc.write(background, db, actor, body))


@router.get("/leave/{leave_id}", response_model=LeaveFull)
def one(leave_id: int, viewer: User = Depends(require_leave), db: Session = Depends(get_db)):
    return svc.full(db, viewer, svc.get(db, leave_id))


@router.post("/leave/{leave_id}/send", response_model=LeaveFull)
def send(leave_id: int, body: LeaveCheckIn, background: BackgroundTasks, actor: User = Depends(work_hr), db: Session = Depends(get_db)):
    """HR has checked it. extra_reason: all days are paid, although too few are left."""
    return svc.full(db, actor, svc.check(background, db, actor, leave_id, body))


@router.post("/leave/{leave_id}/undo", response_model=LeaveFull)
def undo_send(leave_id: int, background: BackgroundTasks, actor: User = Depends(work_hr), db: Session = Depends(get_db)):
    """Only while nobody has answered."""
    return svc.full(db, actor, svc.undo_check(background, db, actor, leave_id))


# ---------- the founder, and management with this right ----------
@router.get("/leave-approvals", response_model=list[LeaveOut])
def approvals(response: Response, answered: bool = False, search: str | None = SEARCH, limit: int = LIMIT, offset: int = OFFSET,
              user: User = Depends(require_leave_answers), db: Session = Depends(get_db)):
    text = (search or "").strip() or None
    if answered:
        rows, total = svc.answered(db, user, text, limit, offset)
    else:
        rows = svc.to_answer(db, user, text)
        rows, total = rows[offset:offset + limit], len(rows)
    response.headers["X-Total-Count"] = str(total)
    return rows


@router.get("/leave-approvals/{leave_id}", response_model=LeaveFull)
def one_approval(leave_id: int, user: User = Depends(require_leave_answers), db: Session = Depends(get_db)):
    return svc.full(db, user, svc.for_approver(db, leave_id))


@router.post("/leave-approvals/{leave_id}/decision", response_model=LeaveFull)
def decide(leave_id: int, body: LeaveAnswerIn, background: BackgroundTasks, user: User = Depends(require_leave_answers), db: Session = Depends(get_db)):
    return svc.full(db, user, svc.answer(background, db, user, leave_id, body))


@router.post("/leave-approvals/{leave_id}/undo", response_model=LeaveFull)
def undo_decision(leave_id: int, background: BackgroundTasks, user: User = Depends(require_leave_answers), db: Session = Depends(get_db)):
    """Who answered it, or the founder. The leave waits again."""
    return svc.full(db, user, svc.undo_answer(background, db, user, leave_id))


@router.post("/leave-approvals/{leave_id}/days", response_model=LeaveFull)
def correct(leave_id: int, body: LeaveDaysIn, background: BackgroundTasks, user: User = Depends(require_leave_answers), db: Session = Depends(get_db)):
    """The days of an approved leave were different, for example somebody came back earlier."""
    return svc.full(db, user, svc.correct_days(background, db, user, leave_id, body))


# ---------- the admin ----------
@router.get("/class-control/leaves", response_model=list[LeaveClassesOut])
def classes_to_fill(user: User = Depends(require_class_control), db: Session = Depends(get_db)):
    """Teachers on leave whose classes need a substitute. Never the reason of the leave."""
    return svc.classes_to_fill(db)

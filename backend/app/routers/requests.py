"""Requests of students (Stage 12b). The rules are in app.services.requests."""
from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_admin, require_role
from app.models import User
from app.schemas.home import TodayClassOut
from app.schemas.requests import AdminRequestOut, DecisionIn, MyRequestsOut
from app.services import home
from app.services import requests as svc

router = APIRouter(tags=["requests"])
student_only = require_role("student")


# ---------- the student ----------
@router.get("/me/requests", response_model=MyRequestsOut)
def my_requests(user: User = Depends(student_only), db: Session = Depends(get_db)):
    return svc.mine(db, user)


@router.get("/me/requests/classes", response_model=list[TodayClassOut])
def my_classes_on(day: date, user: User = Depends(student_only), db: Session = Depends(get_db)):
    """My classes on this day, to choose from when the leave is not for the whole day."""
    return home.classes_today(db, user, day)


@router.post("/me/requests/leave", response_model=MyRequestsOut, status_code=201)
def ask_leave(
    first_day: date = Form(),
    last_day: date = Form(),
    reason: str = Form(""),
    classes: str = Form("", description="only these classes of one day: class ids, comma separated. Empty = the whole day"),
    file: UploadFile | None = File(None, description="a photo or a PDF"),
    user: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    try:
        ids = [int(x) for x in classes.split(",") if x.strip()]
    except ValueError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "classes must be class ids") from None
    svc.tell_admins(db, svc.ask_leave(db, user, first_day, last_day, ids, reason, file))
    return svc.mine(db, user)


@router.post("/me/requests/{request_id}/take-back", response_model=MyRequestsOut)
def take_back(request_id: int, user: User = Depends(student_only), db: Session = Depends(get_db)):
    """Only while it waits."""
    svc.take_back(db, user, request_id)
    return svc.mine(db, user)


# ---------- the admin ----------
@router.get("/admin/requests", response_model=list[AdminRequestOut])
def requests_of_students(
    response: Response,
    answered: bool = False,
    search: str | None = Query(None, max_length=100),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """What waits (the earliest day first), or what was answered (the last answer first)."""
    rows, total = svc.find(db, answered, search and search.strip(), limit, offset)
    response.headers["X-Total-Count"] = str(total)
    return svc.for_admin(db, rows)


@router.get("/admin/requests/{request_id}", response_model=AdminRequestOut)
def one_request(request_id: int, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    """To open it from a notification, in whatever list it is by now."""
    return svc.for_admin(db, [svc.get(db, request_id)])[0]


@router.post("/admin/requests/{request_id}/decision", response_model=AdminRequestOut)
def decide(request_id: int, body: DecisionIn, background: BackgroundTasks, admin: User = Depends(require_admin),
           db: Session = Depends(get_db)):
    r = svc.decide(db, admin, request_id, body)
    svc.tell_student(background, db, r)
    return svc.for_admin(db, [r])[0]

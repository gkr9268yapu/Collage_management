"""Requests of students (Stage 12b). The rules are in app.services.requests and app.services.office_requests."""
from datetime import date
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_admin, require_approvals, require_role
from app.models import User
from app.schemas.home import TodayClassOut
from app.schemas.requests import (
    AdminRequestOut,
    ApprovalsBoardOut,
    AskForIn,
    ComeBackIn,
    DecisionIn,
    MyRequestsOut,
    SectionChangeIn,
    SectionMoves,
    SendOnIn,
    StudyBreakIn,
)
from app.services import home
from app.services import office_requests as office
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


@router.post("/me/requests/section-change", response_model=MyRequestsOut, status_code=201)
def ask_section_change(body: SectionChangeIn, user: User = Depends(student_only), db: Session = Depends(get_db)):
    """section_id = the section I would like; empty = the college chooses."""
    svc.tell_admins(db, office.ask_section(db, user, body.section_id, body.reason))
    return svc.mine(db, user)


@router.post("/me/requests/study-break", response_model=MyRequestsOut, status_code=201)
def ask_study_break(body: StudyBreakIn, user: User = Depends(student_only), db: Session = Depends(get_db)):
    svc.tell_admins(db, office.ask_break(db, user, body.first_day, body.back_on, body.reason))
    return svc.mine(db, user)


@router.post("/me/requests/come-back", response_model=MyRequestsOut, status_code=201)
def ask_to_come_back(body: ComeBackIn, user: User = Depends(student_only), db: Session = Depends(get_db)):
    """During a study break."""
    svc.tell_admins(db, office.ask_back(db, user, body.back_on, body.reason))
    return svc.mine(db, user)


@router.post("/me/requests/{request_id}/take-back", response_model=MyRequestsOut)
def take_back(request_id: int, user: User = Depends(student_only), db: Session = Depends(get_db)):
    """Only while it waits, or is with the office."""
    svc.take_back(db, user, request_id)
    return svc.mine(db, user)


# ---------- the admin ----------
@router.get("/admin/requests", response_model=list[AdminRequestOut])
def requests_of_students(
    response: Response,
    state: Literal["waiting", "with_office", "answered"] | None = None,
    answered: bool = Query(False, description="for older versions of the app: the same as state=answered"),
    search: str | None = Query(None, max_length=100),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """What waits for the admin, or for the founder and management (the earliest day first), or what was answered
    (the last answer first)."""
    rows, total = svc.find(db, state or ("answered" if answered else "waiting"), search and search.strip(), limit, offset)
    response.headers["X-Total-Count"] = str(total)
    return svc.for_admin(db, rows)


@router.post("/admin/requests", response_model=AdminRequestOut, status_code=201)
def ask_for_a_student(body: AskForIn, background: BackgroundTasks, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """A section change or a study break that the admin asks for. It goes straight to the founder and management."""
    r = office.ask_for(db, admin, body)
    office.tell_office(background, db, r)
    svc.tell_student(background, db, r)
    return svc.for_admin(db, [r])[0]


@router.get("/admin/students/{user_id}/section-moves", response_model=SectionMoves)
def section_moves(user_id: int, section_id: int, _: User = Depends(require_admin), db: Session = Depends(get_db)):
    """What a change to this section would do with the classes, the attendance and the marks. Nothing is saved."""
    return office.moves(db, user_id, section_id)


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


@router.post("/admin/requests/{request_id}/send-on", response_model=AdminRequestOut)
def send_on(request_id: int, body: SendOnIn, background: BackgroundTasks, admin: User = Depends(require_admin),
            db: Session = Depends(get_db)):
    """The admin has checked it. Now the founder or management must agree."""
    r = office.send_on(db, admin, request_id, body)
    office.tell_office(background, db, r)
    svc.tell_student(background, db, r)
    return svc.for_admin(db, [r])[0]


# ---------- the founder, and management with this right ----------
@router.get("/approvals", response_model=list[AdminRequestOut])
def approvals(
    response: Response,
    answered: bool = False,
    search: str | None = Query(None, max_length=100),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: User = Depends(require_approvals),
    db: Session = Depends(get_db),
):
    """Section changes and study breaks that an admin has checked."""
    rows, total = office.find(db, answered, search and search.strip(), limit, offset)
    response.headers["X-Total-Count"] = str(total)
    return svc.for_admin(db, rows, lambda r: office.why_not(db, user, r))


@router.get("/approvals/board", response_model=ApprovalsBoardOut)
def approvals_board(user: User = Depends(require_approvals), db: Session = Depends(get_db)):
    """The dashboard on Home: what waits for me, what is still with the admin, and the last answers."""
    return office.board(db, user)


@router.get("/approvals/{request_id}", response_model=AdminRequestOut)
def one_approval(request_id: int, user: User = Depends(require_approvals), db: Session = Depends(get_db)):
    return svc.for_admin(db, [office.get(db, request_id)], lambda r: office.why_not(db, user, r))[0]


@router.get("/approvals/{request_id}/section-moves", response_model=SectionMoves)
def moves_of_approval(request_id: int, _: User = Depends(require_approvals), db: Session = Depends(get_db)):
    return office.moves_of(db, office.get(db, request_id))


@router.post("/approvals/{request_id}/decision", response_model=AdminRequestOut)
def decide_approval(request_id: int, body: DecisionIn, background: BackgroundTasks, user: User = Depends(require_approvals),
                    db: Session = Depends(get_db)):
    r = office.decide(db, user, request_id, body)
    svc.tell_student(background, db, r)
    office.tell_checker(db, r)
    return svc.for_admin(db, [r], lambda x: office.why_not(db, user, x))[0]

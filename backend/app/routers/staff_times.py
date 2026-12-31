"""Arrival times by QR code (Stage 17). The rules: app/services/door.py, staff_times.py and time_corrections.py.

/door: the tablet at the door, without a login but with its own key. /me/...: the own scans and times.
/times and /employees/{id}/times: HR, the founder and management. /qr-screens: HR, and the founder looks."""
from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, Header, Request
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_employee, require_screens, require_times, work_hr
from app.core.levels import is_hr
from app.models import User
from app.schemas.staff_times import (
    AskTimeIn,
    ClassKeyIn,
    CorrectIn,
    DoorCodeOut,
    DoorKeyOut,
    DoorOpenIn,
    EmployeeTimesOut,
    MissingOut,
    MyTimesOut,
    NetworksIn,
    ScanIn,
    ScanOut,
    ScreenIn,
    ScreenLinkOut,
    ScreensOut,
    ScreenUpdate,
    TaughtIn,
    TimeAnswerIn,
    TodayOut,
)
from app.services import door
from app.services import staff_times as svc
from app.services import time_corrections as fix

router = APIRouter(tags=["arrival times"])


# ---------- the tablet at the door ----------
@router.post("/door/open", response_model=DoorKeyOut)
def open_door(body: DoorOpenIn, request: Request, db: Session = Depends(get_db)):
    """The link of HR, once. The answer is the key that only this tablet keeps."""
    return door.open_link(db, body.link, door.ip_of(request))


@router.get("/door/code", response_model=DoorCodeOut)
def door_code(request: Request, x_door_key: str | None = Header(None, max_length=200), db: Session = Depends(get_db)):
    """The code to show now. Asked every 2 seconds."""
    return door.code_for(db, x_door_key, door.ip_of(request))


# ---------- the own times ----------
@router.post("/me/scan", response_model=ScanOut)
def scan(body: ScanIn, request: Request, user: User = Depends(require_employee), db: Session = Depends(get_db)):
    """The first scan of a day is the arrival, the last one the leaving time. Only with the app."""
    return door.scan(db, user, body.code, door.ip_of(request))


@router.get("/me/times", response_model=MyTimesOut)
def my_times(month: date | None = None, user: User = Depends(require_employee), db: Session = Depends(get_db)):
    return svc.mine(db, user, month)


@router.post("/me/times/requests", response_model=MyTimesOut, status_code=201)
def ask(body: AskTimeIn, background: BackgroundTasks, user: User = Depends(require_employee), db: Session = Depends(get_db)):
    """"I forgot to scan": the time and a reason. Whoever corrects my times answers."""
    fix.ask(background, db, user, body)
    return svc.mine(db, user, body.day)


@router.post("/me/times/requests/{request_id}/take-back", status_code=204)
def take_back(request_id: int, user: User = Depends(require_employee), db: Session = Depends(get_db)):
    fix.take_back(db, user, request_id)


# ---------- HR, the founder and management ----------
@router.get("/times/today", response_model=TodayOut)
def today(viewer: User = Depends(require_times), db: Session = Depends(get_db)):
    return svc.today(db, viewer)


@router.get("/times/missing", response_model=MissingOut)
def missing(month: date | None = None, viewer: User = Depends(require_times), db: Session = Depends(get_db)):
    """Forgotten scans and classes without attendance, one month at a time."""
    return fix.missing(db, viewer, month)


@router.get("/employees/{user_id}/times", response_model=EmployeeTimesOut)
def times_of(user_id: int, month: date | None = None, viewer: User = Depends(require_times), db: Session = Depends(get_db)):
    return svc.of_employee(db, viewer, svc.get(db, viewer, user_id), month)


@router.put("/employees/{user_id}/times/{day}", status_code=204)
def correct(user_id: int, day: date, body: CorrectIn, background: BackgroundTasks, actor: User = Depends(require_times), db: Session = Depends(get_db)):
    """The times of a day, or absent=true. Not the own ones, and for people in HR only the founder or management."""
    fix.correct(background, db, actor, svc.get(db, actor, user_id), day, body)


@router.post("/employees/{user_id}/times/{day}/undo", status_code=204)
def undo(user_id: int, day: date, background: BackgroundTasks, actor: User = Depends(require_times), db: Session = Depends(get_db)):
    """Back to what was scanned."""
    fix.undo(background, db, actor, svc.get(db, actor, user_id), day)


@router.delete("/employees/{user_id}/phone", status_code=204)
def forget_phone(user_id: int, actor: User = Depends(require_times), db: Session = Depends(get_db)):
    """The person has a new phone: the next scan is remembered."""
    door.forget_phone(db, actor, svc.get(db, actor, user_id))


@router.post("/time-requests/{request_id}/answer", status_code=204)
def answer(request_id: int, body: TimeAnswerIn, background: BackgroundTasks, actor: User = Depends(require_times), db: Session = Depends(get_db)):
    fix.answer(background, db, actor, request_id, body)


@router.post("/time-requests/{request_id}/reopen", status_code=204)
def reopen(request_id: int, actor: User = Depends(require_times), db: Session = Depends(get_db)):
    """A question that was refused by mistake waits again."""
    fix.ask_again(db, actor, request_id)


@router.post("/classes-taught", status_code=204)
def confirm_taught(body: TaughtIn, background: BackgroundTasks, actor: User = Depends(require_times), db: Session = Depends(get_db)):
    """A class without attendance was taught. Only after the days in which the teacher can add it."""
    fix.confirm_taught(background, db, actor, body)


@router.post("/classes-taught/undo", status_code=204)
def undo_taught(body: ClassKeyIn, actor: User = Depends(require_times), db: Session = Depends(get_db)):
    fix.undo_taught(db, actor, body.offering_id, body.for_day)


# ---------- the page QR screen ----------
@router.get("/qr-screens", response_model=ScreensOut)
def screens(viewer: User = Depends(require_screens), db: Session = Depends(get_db)):
    return door.screens(db, is_hr(viewer))


@router.post("/qr-screens", response_model=ScreenLinkOut, status_code=201)
def add_screen(body: ScreenIn, actor: User = Depends(work_hr), db: Session = Depends(get_db)):
    """The link is shown once and works once, on the tablet at the door."""
    s, link = door.add_screen(db, body.name)
    return ScreenLinkOut(screen=door.screen_out(s), link=link)


@router.put("/qr-screens/networks", response_model=ScreensOut)
def set_networks(body: NetworksIn, actor: User = Depends(work_hr), db: Session = Depends(get_db)):
    """More networks from which people can scan. Usually empty: the network of the screen is enough."""
    door.save_networks(db, body.networks)
    return door.screens(db, True)


@router.patch("/qr-screens/{screen_id}", response_model=ScreensOut)
def change_screen(screen_id: int, body: ScreenUpdate, actor: User = Depends(work_hr), db: Session = Depends(get_db)):
    door.change_screen(db, door.get_screen(db, screen_id), body)
    return door.screens(db, True)


@router.post("/qr-screens/{screen_id}/link", response_model=ScreenLinkOut)
def new_link(screen_id: int, actor: User = Depends(work_hr), db: Session = Depends(get_db)):
    """For another tablet. The old one stops at once."""
    s = door.get_screen(db, screen_id)
    link = door.new_link(db, s)
    return ScreenLinkOut(screen=door.screen_out(s), link=link)

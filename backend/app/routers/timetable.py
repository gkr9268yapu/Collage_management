"""The timetable and Class control (Stage 15).

- /me/timetable: a teacher or a student, only the own week.
- /timetable: the admin and the founder every class; a head of program only the own program.
- /class-control: the admin decides, the founder looks.
"""
from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_admin, require_class_control, require_role, require_timetable
from app.models import User
from app.schemas.timetable import (
    ClassesIn,
    ControlDayOut,
    DecidedOut,
    DecisionIn,
    FreeDayOut,
    FreeDaysIn,
    FreeTeacherOut,
    PreviewOut,
    RecordOut,
    TakeBackIn,
    TimetableChoices,
    WeekOut,
)
from app.services import class_control, class_times

router = APIRouter(tags=["timetable"])
DAY = Query(None, description="Any day of the week; default: today")


@router.get("/me/timetable", response_model=WeekOut)
def my_timetable(day: date | None = DAY, user: User = Depends(require_role("teacher", "student")), db: Session = Depends(get_db)):
    """My classes of one week, Sunday to Saturday, with everything that was moved, cancelled or given to another teacher."""
    return class_times.my_week(db, user, day)


@router.get("/timetable/choices", response_model=TimetableChoices)
def timetable_choices(user: User = Depends(require_timetable), db: Session = Depends(get_db)):
    return class_times.choices(db, user)


@router.get("/timetable/week", response_model=WeekOut)
def timetable_week(
    day: date | None = DAY, section_id: int | None = None, teacher_id: int | None = None, room: str | None = Query(None, min_length=1, max_length=40),
    user: User = Depends(require_timetable), db: Session = Depends(get_db),
):
    """The week of one section, one teacher or one room."""
    return class_times.week(db, user, day, section_id, teacher_id, room)


# ---------- class control ----------
@router.get("/class-control", response_model=ControlDayOut)
def control_day(day: date | None = None, user: User = Depends(require_class_control), db: Session = Depends(get_db)):
    """Every class of one day: also those that went to another day, and those that came to it."""
    return class_control.on_day(db, day)


@router.get("/class-control/record", response_model=RecordOut)
def control_record(before: int | None = Query(None, description="The id of the last decision that is on the page"),
                   user: User = Depends(require_class_control), db: Session = Depends(get_db)):
    """What waits for a new day, and every decision: what, why, who and when."""
    return class_control.record(db, before)


@router.post("/class-control/free-days", response_model=list[FreeDayOut])
def free_days(body: FreeDaysIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """The days until the end of the session, with the number of clashes on each."""
    return class_control.free_days(db, body.classes, body.start)


@router.post("/class-control/free-teachers", response_model=list[FreeTeacherOut])
def free_teachers(body: ClassesIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return class_control.free_teachers(db, body.classes)


@router.post("/class-control/preview", response_model=PreviewOut)
def preview(body: DecisionIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """What the admin should know before, and the message that will be sent. Saves nothing."""
    return class_control.preview(db, body)


@router.post("/class-control", response_model=DecidedOut)
def decide(body: DecisionIn, background: BackgroundTasks, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Saves the decision and tells everybody. 409 with `warnings` when there is something to check; send `anyway`."""
    return class_control.decide(background, db, admin, body)


@router.post("/class-control/{action_id}/preview-back", response_model=PreviewOut)
def preview_back(action_id: int, body: TakeBackIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return class_control.preview_back(db, action_id, body)


@router.post("/class-control/{action_id}/take-back", response_model=DecidedOut)
def take_back(action_id: int, body: TakeBackIn, background: BackgroundTasks, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """The classes of a decision (or some of them) are as in the timetable again."""
    return class_control.take_back(background, db, admin, action_id, body)

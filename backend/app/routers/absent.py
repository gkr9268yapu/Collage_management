"""The page "Absent today": Reception and the admin (Stage 12b). The rules are in app.services.absent."""
from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_calls
from app.models import User
from app.schemas.absent import AbsentDay, CallIn
from app.services import absent as svc

router = APIRouter(prefix="/absent", tags=["absent students"])


@router.get("", response_model=AbsentDay)
def absent_on(day: date | None = None, user: User = Depends(require_calls), db: Session = Depends(get_db)):
    """Who was absent on this day without an approved leave, and what the calls gave. No day = today."""
    return svc.on_day(db, user, day)


@router.put("/{student_id}/call", response_model=AbsentDay)
def write_result(student_id: int, body: CallIn, user: User = Depends(require_calls), db: Session = Depends(get_db)):
    """The result of the call, or a correction of it."""
    svc.write(db, user, student_id, body)
    return svc.on_day(db, user, body.day)


@router.delete("/{student_id}/call", response_model=AbsentDay)
def take_away(student_id: int, day: date, user: User = Depends(require_calls), db: Session = Depends(get_db)):
    """The result was written for the wrong student: the student is on the list again."""
    svc.take_away(db, user, student_id, day)
    return svc.on_day(db, user, day)

"""Admin: the mark parts of each subject and the letter grade table."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Subject
from app.schemas.grades import ComponentsIn, PartsOut, ScaleIn, ScaleOut
from app.services import grades as svc

router = APIRouter(tags=["admin: grades"])


def _subject(db: Session, subject_id: int) -> Subject:
    subject = db.get(Subject, subject_id)
    if subject is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Subject not found")
    return subject


@router.get("/subjects/{subject_id}/grade-components", response_model=PartsOut)
def get_parts(subject_id: int, db: Session = Depends(get_db)):
    """The parts of the subject's total. Attendance (68) is always first."""
    return svc.parts_out(db, _subject(db, subject_id).id)


@router.put("/subjects/{subject_id}/grade-components", response_model=PartsOut)
def save_parts(subject_id: int, body: ComponentsIn, db: Session = Depends(get_db)):
    """Replace the subject's parts (without attendance). A part that already has marks can't be removed."""
    return svc.save_components(db, _subject(db, subject_id).id, body)


@router.put("/grade-scale", response_model=list[ScaleOut])
def save_scale(body: ScaleIn, db: Session = Depends(get_db)):
    """Replace the letter grade table (e.g. 90% A 4.00 ... 0% F 0.00)."""
    return svc.save_scale(db, body)

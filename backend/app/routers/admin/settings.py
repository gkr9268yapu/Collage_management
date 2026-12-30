"""Admin: global settings (LP weight, attendance marks, session length...)."""
from typing import Annotated

from fastapi import APIRouter, Body, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.applicants import DocumentKindOut, DocumentKindsIn
from app.schemas.settings import SettingOut
from app.schemas.timetable import ClassHourOut, ClassHoursIn
from app.services import applicants, class_times
from app.services import settings as svc

router = APIRouter(tags=["admin: settings"])


def _out(rows) -> list[SettingOut]:
    return [SettingOut(key=k, value=s.setting_value, description=s.description) for k, s in rows.items() if k in svc.RULES]


@router.get("/settings", response_model=list[SettingOut])
def get_settings(db: Session = Depends(get_db)):
    return _out(svc.all_settings(db))


@router.put("/settings", response_model=list[SettingOut])
def update_settings(
    changes: Annotated[
        dict[str, float | int | str],
        Body(examples=[{"lp_weight": 0.5, "past_edit_days": 7}]),
    ],
    db: Session = Depends(get_db),
):
    """Send only the settings you want to change. Nothing is saved if any value is invalid."""
    return _out(svc.update_settings(db, changes))


# ---------- the class hours of the college (Stage 15) ----------
@router.get("/class-hours", response_model=list[ClassHourOut])
def get_class_hours(db: Session = Depends(get_db)):
    return class_times.hours_out(db)


@router.put("/class-hours", response_model=list[ClassHourOut])
def set_class_hours(body: ClassHoursIn, db: Session = Depends(get_db)):
    """The whole list. Classes that use an hour follow when its time changes, and keep it when it is taken off."""
    class_times.save_hours(db, body.hours)
    return class_times.hours_out(db)


# ---------- the papers an application needs (Stage 14) ----------
@router.get("/document-kinds", response_model=list[DocumentKindOut])
def get_document_kinds(db: Session = Depends(get_db)):
    return applicants.kinds_out(db)


@router.put("/document-kinds", response_model=list[DocumentKindOut])
def set_document_kinds(body: DocumentKindsIn, db: Session = Depends(get_db)):
    """The whole list in its order. What is left out is not asked any more; files that are there stay."""
    applicants.save_kinds(db, body.kinds)
    return applicants.kinds_out(db)

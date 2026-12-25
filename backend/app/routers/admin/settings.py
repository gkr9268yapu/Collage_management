"""Admin: global settings (LP weight, attendance marks, session length...)."""
from typing import Annotated

from fastapi import APIRouter, Body, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.settings import SettingOut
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

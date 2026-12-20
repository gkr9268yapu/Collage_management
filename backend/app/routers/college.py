"""Public: which college this server belongs to (the app can check it is talking to the right one)."""
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import CollegeInfo

router = APIRouter(tags=["college"])


class CollegeOut(BaseModel):
    name: str | None
    short_name: str | None


@router.get("/college", response_model=CollegeOut)
def college(db: Session = Depends(get_db)):
    """No login needed. Empty (null) until scripts/setup_college.py has run."""
    info = db.get(CollegeInfo, 1)
    return CollegeOut(name=info.name if info else None, short_name=info.short_name if info else None)

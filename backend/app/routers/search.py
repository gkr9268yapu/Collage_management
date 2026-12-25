"""Search and My teachers (Stage 10c). What each role finds: app/services/search.py."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_role
from app.models import User
from app.schemas.search import MyTeacherOut, SearchOut
from app.services import search as svc

router = APIRouter(tags=["search"])


@router.get("/search", response_model=SearchOut)
def search(q: str = Query(..., max_length=100),
           everything: bool = Query(False, description="also what my other access levels open"), user: User = Depends(get_current_user),
           db: Session = Depends(get_db)):
    """Find what I may see: students their classes and work; teachers also their students; admin
    everyone, subjects and classes. Fewer than 2 letters: nothing."""
    return svc.search(db, user, q, everything)


@router.get("/me/teachers", response_model=list[MyTeacherOut])
def my_teachers(user: User = Depends(require_role("student")), db: Session = Depends(get_db)):
    """The teachers of my classes this session, with email (no phone numbers)."""
    return svc.my_teachers(db, user)

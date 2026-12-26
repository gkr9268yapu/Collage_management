"""Student details (Stage 6): teachers and admin tap a student to see their profile and classes.
The rules are in app.services.students."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_role
from app.models import User
from app.schemas.students import StudentDetail
from app.services import students as svc

router = APIRouter(tags=["students"])

staff = require_role("admin", "teacher")


@router.get("/students/{student_id}", response_model=StudentDetail)
def student_detail(
    student_id: int,
    academic_session: str = Query("current", description='"current" or an academic session id'),
    user: User = Depends(staff),
    db: Session = Depends(get_db),
):
    """Admin: any student. Teacher: only students of their classes, only those classes' data,
    and no private details (date of birth, contacts, addresses, ID numbers ...)."""
    return svc.detail(db, user, student_id, academic_session)

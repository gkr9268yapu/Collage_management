"""Academic sessions and class offerings, filtered by who is asking (Course tile)."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access import (
    VISIBLE_SESSION_STATUSES,
    get_offering_for_user,
    in_academic_session,
    visible_offerings_stmt,
)
from app.core.database import get_db
from app.core.deps import get_current_user
from app.models import AcademicSession, User
from app.schemas.academics import AcademicSessionOut, OfferingOut, offering_out, session_out

router = APIRouter(tags=["course"])


@router.get("/academic-sessions", response_model=list[AcademicSessionOut])
def list_academic_sessions(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Admin sees all. Teachers and students see current and completed only."""
    stmt = select(AcademicSession).order_by(AcademicSession.start_date.desc())
    if user.role != "admin":
        stmt = stmt.where(AcademicSession.status.in_(VISIBLE_SESSION_STATUSES))
    return [session_out(x) for x in db.scalars(stmt)]


@router.get("/offerings/mine", response_model=list[OfferingOut])
def my_offerings(
    academic_session: str = Query("current", description='"current" or an academic session id'),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Teacher: classes assigned to me. Student: classes I am enrolled in. Admin: all."""
    stmt = in_academic_session(visible_offerings_stmt(user), academic_session)
    offerings = db.scalars(stmt).unique().all()
    offerings = sorted(offerings, key=lambda o: (o.subject.name, o.section.name))
    return [offering_out(o) for o in offerings]


@router.get("/offerings/{offering_id}", response_model=OfferingOut)
def get_offering(offering_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return offering_out(get_offering_for_user(db, user, offering_id))

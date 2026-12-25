"""Academic sessions and class offerings, filtered by who is asking (Course tile)."""
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access import (
    SEE,
    TEACHERS,
    VISIBLE_SESSION_STATUSES,
    get_offering_for_user,
    in_academic_session,
    my_offerings_stmt,
    visible_offerings_stmt,
)
from app.core.database import get_db
from app.core.deps import get_current_user, require_role
from app.core.levels import head_of, is_admin
from app.models import AcademicSession, ClassOffering, User
from app.schemas.academics import AcademicSessionOut, OfferingOut, TeacherAssignIn, offering_out, session_out
from app.schemas.common import UserBrief
from app.services import class_teachers

router = APIRouter(tags=["course"])
staff = require_role("admin", "teacher")
EVERYTHING = Query(False, description="also what my other access levels open (the website asks for it)")


@router.get("/academic-sessions", response_model=list[AcademicSessionOut])
def list_academic_sessions(everything: bool = EVERYTHING, user: User = Depends(get_current_user),
                           db: Session = Depends(get_db)):
    """Admin sees all. Teachers and students see current and completed only."""
    stmt = select(AcademicSession).order_by(AcademicSession.start_date.desc())
    if user.role != "admin" and not (everything and (is_admin(user) or head_of(user))):
        stmt = stmt.where(AcademicSession.status.in_(VISIBLE_SESSION_STATUSES))
    return [session_out(x) for x in db.scalars(stmt)]


@router.get("/offerings/mine", response_model=list[OfferingOut])
def my_offerings(
    academic_session: str = Query("current", description='"current" or an academic session id'),
    everything: bool = EVERYTHING,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Teacher: classes assigned to me. Student: classes I am enrolled in. Admin: all."""
    mine = visible_offerings_stmt(user, SEE) if everything else my_offerings_stmt(user)
    stmt = in_academic_session(mine, academic_session)
    offerings = db.scalars(stmt).unique().all()
    offerings = sorted(offerings, key=lambda o: (o.subject.name, o.section.name))
    return [offering_out(o) for o in offerings]


@router.get("/offerings/{offering_id}", response_model=OfferingOut)
def get_offering(offering_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return offering_out(get_offering_for_user(db, user, offering_id, SEE))


# ---------- the teachers of a class: a head of program with this tick (1.22), or the admin ----------
def _class_to_staff(db: Session, user: User, offering_id: int) -> ClassOffering:
    offering = get_offering_for_user(db, user, offering_id, TEACHERS)
    if offering.academic_session.status == "completed" and not is_admin(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This session is completed; only the admin can change it")
    return offering


@router.get("/offerings/{offering_id}/teacher-choices", response_model=list[UserBrief])
def teacher_choices(offering_id: int, user: User = Depends(staff), db: Session = Depends(get_db)):
    """The teachers who can be added to this class (without photos)."""
    _class_to_staff(db, user, offering_id)
    return [UserBrief(id=t.id, login_id=t.login_id, full_name=t.full_name) for t in class_teachers.choices(db)]


@router.post("/offerings/{offering_id}/teachers", response_model=OfferingOut, status_code=201)
def add_teacher(offering_id: int, body: TeacherAssignIn, user: User = Depends(staff), db: Session = Depends(get_db)):
    return offering_out(class_teachers.add(db, _class_to_staff(db, user, offering_id), body.teacher_id))


@router.delete("/offerings/{offering_id}/teachers/{teacher_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_teacher(offering_id: int, teacher_id: int, user: User = Depends(staff), db: Session = Depends(get_db)):
    class_teachers.remove(db, _class_to_staff(db, user, offering_id).id, teacher_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

"""People and access: the founder, and management with the right to give access (Stage 11a).
The rules are in app.core.levels and app.services.access."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_access
from app.core.levels import is_founder, why_not_handle
from app.models import User
from app.schemas.access import AccessIn, AccessOut, AnswersIn, NewPersonOut, PersonAccess, PersonIn
from app.schemas.people import ActiveIn, TemporaryPasswordOut
from app.services import access as svc
from app.services import people

router = APIRouter(prefix="/access", tags=["people and access"])


@router.get("", response_model=AccessOut)
def overview(actor: User = Depends(require_access), db: Session = Depends(get_db)):
    """Everybody who works at the college with their access, and what I may give."""
    return svc.overview(db, actor)


@router.post("/people", response_model=NewPersonOut, status_code=201)
def add_person(body: PersonIn, actor: User = Depends(require_access), db: Session = Depends(get_db)):
    """Makes a login ID and a first password (shown once). The new person has no access yet."""
    user, temp = svc.add_person(db, body)
    return NewPersonOut(person=svc.person_out(actor, user), temporary_password=temp,
                        temporary_password_expires_at=user.temp_password_expires_at)


@router.put("/people/{user_id}", response_model=PersonAccess)
def change_person(user_id: int, body: PersonIn, actor: User = Depends(require_access), db: Session = Depends(get_db)):
    """The name and the position."""
    return svc.person_out(actor, svc.change_person(db, actor, svc.find(db, user_id), body))


@router.put("/people/{user_id}/levels", response_model=PersonAccess)
def set_access(user_id: int, body: AccessIn, actor: User = Depends(require_access), db: Session = Depends(get_db)):
    """The whole access of one person: levels, the ticks of management, the program of a head."""
    target = svc.set_access(db, actor, svc.find(db, user_id), body)
    return svc.person_out(actor, target)


@router.post("/people/{user_id}/reset-password", response_model=TemporaryPasswordOut)
def reset_password(user_id: int, actor: User = Depends(require_access), db: Session = Depends(get_db)):
    """A new first password; the person is logged out everywhere."""
    target = svc.find(db, user_id)
    if target.id == actor.id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Change your own password under My profile")
    return people.reset_password(db, actor, target)


@router.post("/people/{user_id}/clear-email-step", response_model=PersonAccess)
def clear_email_step(user_id: int, actor: User = Depends(require_access), db: Session = Depends(get_db)):
    """The person lost the email and the backup codes: the next login asks for an email address again."""
    target = svc.find(db, user_id)
    people.clear_email_step(db, actor, target)
    return svc.person_out(actor, target)


@router.patch("/people/{user_id}/active", response_model=PersonAccess)
def set_active(user_id: int, body: ActiveIn, actor: User = Depends(require_access), db: Session = Depends(get_db)):
    """Turns a login off (nothing is deleted) and on again."""
    target = svc.find(db, user_id)
    people.set_active(db, actor, target, body.is_active)
    return svc.person_out(actor, target)


@router.put("/answers", response_model=AnswersIn)
def choose_answers(body: AnswersIn, actor: User = Depends(require_access), db: Session = Depends(get_db)):
    """Who answers requests: the founder and management, or only management. Only the founder chooses."""
    if not is_founder(actor):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the founder chooses this")
    return AnswersIn(answered_by=svc.choose_answers(db, body.answered_by))

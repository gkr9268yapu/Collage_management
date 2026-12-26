"""THE permission rules. Every endpoint that works with a class offering uses these.

- Admin (the level):  every offering, including `planned` academic sessions.
- Teacher:            only offerings in `teacher_assignments` for them, in current/completed sessions.
- Student:            only offerings they are actively enrolled in, in current/completed sessions.
- Head of program:    a teacher; for the classes of their one program also what the founder ticked (1.22).

An endpoint opens a class with get_offering_for_user. For a head of program it stays closed unless the endpoint
names one of the ticks: SEE, CORRECT or TEACHERS. So a new endpoint is closed for them until we decide otherwise.
"""
from fastapi import HTTPException, status
from sqlalchemy import Select, false, or_, select
from sqlalchemy.orm import Session

from app.core.levels import ADMIN, FOUNDER, HEAD, head_of, is_admin, is_founder
from app.models import AcademicSession, ClassOffering, Enrollment, Subject, TeacherAssignment, User
from app.schemas.common import Correction

VISIBLE_SESSION_STATUSES = ("current", "completed")
OWN, SEE, CORRECT, TEACHERS = "own", "see", "correct", "teachers"


def _all_offerings() -> Select:
    return select(ClassOffering).join(AcademicSession, ClassOffering.academic_session_id == AcademicSession.id)


def _own_ids(user: User) -> Select | None:
    """The classes this teacher teaches, or this student is in. (Without looking at the session.)"""
    if user.role == "teacher":
        return select(TeacherAssignment.class_offering_id).where(TeacherAssignment.teacher_id == user.id)
    if user.role == "student":
        return select(Enrollment.class_offering_id).where(
            Enrollment.student_id == user.id, Enrollment.status == "active")
    return None


def visible_offerings_stmt(user: User, what: str = OWN) -> Select:
    """A query for exactly the offerings where this user may do `what`."""
    if is_admin(user):
        return _all_offerings()
    mine = _own_ids(user)
    if mine is None:
        return _all_offerings().where(false())
    allowed = AcademicSession.status.in_(VISIBLE_SESSION_STATUSES) & ClassOffering.id.in_(mine)
    head = head_of(user)
    if what != OWN and head is not None and getattr(head, f"may_{what}"):
        # planned sessions too: the teachers of the next session are chosen before it starts
        allowed = or_(allowed, ClassOffering.subject_id.in_(
            select(Subject.id).where(Subject.program_id == head.program_id)))
    return _all_offerings().where(allowed)


def my_offerings_stmt(user: User) -> Select:
    """For lists like "My courses": a teacher finds only the classes they teach there, even when another
    level opens more. For everybody else the same as visible_offerings_stmt."""
    if user.role != "teacher":
        return visible_offerings_stmt(user)
    return _all_offerings().where(AcademicSession.status.in_(VISIBLE_SESSION_STATUSES),
                                  ClassOffering.id.in_(_own_ids(user)))


def may(db: Session, user: User, offering: ClassOffering, what: str = OWN) -> bool:
    """May this user do `what` in this class? (To show or hide a button; the endpoints check it themselves.)"""
    return db.scalar(visible_offerings_stmt(user, what).where(ClassOffering.id == offering.id)
                     .with_only_columns(ClassOffering.id)) is not None


def get_offering_for_user(db: Session, user: User, offering_id: int, what: str = OWN) -> ClassOffering:
    """Returns the offering, or raises 404 (does not exist) / 403 (not yours)."""
    if db.get(ClassOffering, offering_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Class not found")
    offering = db.scalar(visible_offerings_stmt(user, what).where(ClassOffering.id == offering_id))
    if offering is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this class")
    return offering


# ---------- the teacher of the class and who stands above (1.18, 1.26, 1.27) ----------
RANKS = {HEAD: 1, ADMIN: 2, FOUNDER: 3}  # everybody else: 0


def rank(user: User, offering: ClassOffering) -> int:
    """How high this person stands above the teacher of this class. 0 = not above."""
    if is_founder(user):
        return RANKS[FOUNDER]
    if is_admin(user):
        return RANKS[ADMIN]
    head = head_of(user)
    return RANKS[HEAD] if head is not None and head.may_correct and head.program_id == offering.subject.program_id else 0


def works_as(db: Session, user: User, offering: ClassOffering) -> str:
    """As what this person works in this class. An admin or a head who teaches the class works as its teacher."""
    if db.scalar(select(TeacherAssignment.id).where(TeacherAssignment.class_offering_id == offering.id,
                                                    TeacherAssignment.teacher_id == user.id)):
        return "teacher"
    return next((level for level, r in RANKS.items() if r == rank(user, offering)), user.role)


def corrector(db: Session, user: User, offering: ClassOffering) -> int | None:
    """What to save in `corrected_by` when this person sets a mark or an attendance."""
    return user.id if works_as(db, user, offering) in RANKS else None


def locked_by(db: Session, user: User, offering: ClassOffering, corrected_by: int | None) -> User | None:
    """1.27: who set this value, if `user` stands lower and so can't change it. None = it is open."""
    who = db.get(User, corrected_by) if corrected_by else None
    # somebody who has lost the level still stands above the teacher
    return who if who is not None and who.id != user.id and rank(user, offering) < max(1, rank(who, offering)) else None


def correction(db: Session, user: User, offering: ClassOffering, corrected_by: int | None) -> Correction | None:
    """For the pages: who corrected this value, and may `user` change it?"""
    if corrected_by is None:
        return None
    return Correction(by=db.get(User, corrected_by).full_name,
                      locked=locked_by(db, user, offering, corrected_by) is not None)


def refuse_if_locked(db: Session, user: User, offering: ClassOffering, corrected_by: int | None, what: str) -> None:
    if who := locked_by(db, user, offering, corrected_by):
        raise HTTPException(status.HTTP_403_FORBIDDEN, f"{who.full_name} set {what}, so it stays. "
                            f"Ask {who.full_name} if it is wrong")


def in_academic_session(stmt: Select, academic_session: str) -> Select:
    """Narrow an offerings query to "current" or to one academic session id."""
    if academic_session == "current":
        return stmt.where(AcademicSession.status == "current")
    if academic_session.isdigit():
        return stmt.where(ClassOffering.academic_session_id == int(academic_session))
    raise HTTPException(
        status.HTTP_422_UNPROCESSABLE_CONTENT, 'academic_session must be "current" or a number'
    )

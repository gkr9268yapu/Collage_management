"""THE permission rules. Every endpoint that works with a class offering uses these.

- Admin:   every offering, including `planned` academic sessions.
- Teacher: only offerings in `teacher_assignments` for them, in current/completed sessions.
- Student: only offerings they are actively enrolled in, in current/completed sessions.
"""
from fastapi import HTTPException, status
from sqlalchemy import Select, false, select
from sqlalchemy.orm import Session

from app.models import AcademicSession, ClassOffering, Enrollment, TeacherAssignment, User

VISIBLE_SESSION_STATUSES = ("current", "completed")


def visible_offerings_stmt(user: User) -> Select:
    """A query for exactly the offerings this user may see."""
    stmt = select(ClassOffering).join(
        AcademicSession, ClassOffering.academic_session_id == AcademicSession.id
    )
    if user.role == "admin":
        return stmt

    stmt = stmt.where(AcademicSession.status.in_(VISIBLE_SESSION_STATUSES))
    if user.role == "teacher":
        mine = select(TeacherAssignment.class_offering_id).where(
            TeacherAssignment.teacher_id == user.id
        )
    elif user.role == "student":
        mine = select(Enrollment.class_offering_id).where(
            Enrollment.student_id == user.id, Enrollment.status == "active"
        )
    else:
        return stmt.where(false())
    return stmt.where(ClassOffering.id.in_(mine))


def get_offering_for_user(db: Session, user: User, offering_id: int) -> ClassOffering:
    """Returns the offering, or raises 404 (does not exist) / 403 (not yours)."""
    if db.get(ClassOffering, offering_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Class not found")
    offering = db.scalar(visible_offerings_stmt(user).where(ClassOffering.id == offering_id))
    if offering is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this class")
    return offering


def in_academic_session(stmt: Select, academic_session: str) -> Select:
    """Narrow an offerings query to "current" or to one academic session id."""
    if academic_session == "current":
        return stmt.where(AcademicSession.status == "current")
    if academic_session.isdigit():
        return stmt.where(ClassOffering.academic_session_id == int(academic_session))
    raise HTTPException(
        status.HTTP_422_UNPROCESSABLE_CONTENT, 'academic_session must be "current" or a number'
    )

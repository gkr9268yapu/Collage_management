"""The teachers of a class: the admin, or a head of program with this tick, for the classes of their program."""
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.errors import commit_or_409
from app.models import ClassOffering, TeacherAssignment, User


def add(db: Session, offering: ClassOffering, teacher_id: int) -> ClassOffering:
    teacher = db.get(User, teacher_id)
    if teacher is None or teacher.role != "teacher":
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Teacher not found")
    if not teacher.is_active:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Teacher account is deactivated")
    if teacher.has_left:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "This teacher has left the college")
    db.add(TeacherAssignment(class_offering_id=offering.id, teacher_id=teacher.id))
    commit_or_409(db, "Teacher is already assigned to this class")
    db.refresh(offering)
    return offering


def remove(db: Session, offering_id: int, teacher_id: int) -> None:
    row = db.scalar(select(TeacherAssignment).where(
        TeacherAssignment.class_offering_id == offering_id, TeacherAssignment.teacher_id == teacher_id))
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Teacher is not assigned to this class")
    db.delete(row)
    db.commit()


def choices(db: Session) -> list[User]:
    """Every teacher whose login works, and who has not left the college."""
    return [t for t in db.scalars(select(User).where(User.role == "teacher", User.is_active.is_(True)).order_by(User.full_name, User.id)
                                  .options(selectinload(User.employee))) if not t.has_left]

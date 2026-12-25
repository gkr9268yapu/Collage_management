"""Rules of an academic session, used when it is changed and when a change is reverted."""
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AcademicSession, AttendanceSheet, ClassOffering
from app.services.calendar import not_a_class_day


def holidays_in_range(days, start, end) -> None:
    outside = [d for d in days if not start <= d <= end]
    if outside:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            f"Holidays must be inside the session ({start} to {end}): " + ", ".join(map(str, outside)))


def attendance_still_fits(db: Session, session: AcademicSession) -> None:
    """Attendance already taken must stay on class days (else % could go above 100)."""
    dates = db.scalars(
        select(AttendanceSheet.sheet_date).distinct()
        .join(ClassOffering, ClassOffering.id == AttendanceSheet.class_offering_id)
        .where(ClassOffering.academic_session_id == session.id)
        .order_by(AttendanceSheet.sheet_date)
    ).all()
    problems = [d for d in dates if not session.start_date <= d <= session.end_date or not_a_class_day(session, d)]
    if problems:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Attendance was already taken on " + ", ".join(map(str, problems))
                            + ". Those days must stay class days inside the session.")


def unpublish_grades(db: Session, session: AcademicSession) -> None:
    """A session that opens again: the teachers check the new totals and publish them again."""
    for offering in db.scalars(select(ClassOffering).where(
            ClassOffering.academic_session_id == session.id, ClassOffering.grades_published_at.is_not(None))):
        offering.grades_published_at = offering.grades_published_by = None

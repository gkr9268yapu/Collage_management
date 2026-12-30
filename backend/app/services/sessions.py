"""Rules of an academic session, used when it is changed and when a change is reverted."""
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AcademicSession, AttendanceSheet, ClassChange, ClassOffering
from app.services import schedule
from app.services.calendar import not_a_class_day, parse_weekdays


def holidays_in_range(days, start, end) -> None:
    outside = [d for d in days if not start <= d <= end]
    if outside:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            f"Holidays must be inside the session ({start} to {end}): " + ", ".join(map(str, outside)))


def attendance_still_fits(db: Session, session: AcademicSession, new_holidays=()) -> None:
    """Attendance already taken must stay on class days (else % could go above 100), and what was decided in Class
    control must still fit. `new_holidays`: the days that were just added, no class may have been moved to them."""
    inside = lambda d: session.start_date <= d <= session.end_date  # noqa: E731
    rows = db.execute(
        select(AttendanceSheet.sheet_date, AttendanceSheet.for_day).distinct()
        .join(ClassOffering, ClassOffering.id == AttendanceSheet.class_offering_id)
        .where(ClassOffering.academic_session_id == session.id, schedule.counts())
        .order_by(AttendanceSheet.sheet_date)
    ).all()
    _refuse(db, [d for d, for_day in rows if not inside(d) or (d == for_day and not_a_class_day(session, d))],
            "Attendance was already taken on {}. Those days must stay class days inside the session.")
    weekdays = set(parse_weekdays(session.class_weekdays))
    moved = db.execute(select(ClassChange.day, ClassChange.to_day).distinct()
                       .join(ClassOffering, ClassOffering.id == ClassChange.class_offering_id)
                       .where(ClassOffering.academic_session_id == session.id, schedule.is_open())).all()
    _refuse(db, {day for day, to_day in moved if not inside(day) or day.isoweekday() not in weekdays or (to_day and not inside(to_day))},
            "Classes of {} were changed in Class control. Cancel those changes there first.")
    _refuse(db, {to_day for _, to_day in moved if to_day in new_holidays},
            "Classes were moved to {}. Give them another day in Class control first.")


def _refuse(db: Session, days, message: str) -> None:
    if days:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, message.format(", ".join(map(str, sorted(set(days))))))


def unpublish_grades(db: Session, session: AcademicSession) -> None:
    """A session that opens again: the teachers check the new totals and publish them again."""
    for offering in db.scalars(select(ClassOffering).where(
            ClassOffering.academic_session_id == session.id, ClassOffering.grades_published_at.is_not(None))):
        offering.grades_published_at = offering.grades_published_by = None

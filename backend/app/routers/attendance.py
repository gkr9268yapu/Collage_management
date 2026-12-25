"""Attendance endpoints.

Teacher / admin:  /offerings/{id}/attendance/...   (teacher: only classes assigned to them)
Student:          /me/attendance...                (only their own records)

Every route first finds the class through app.core.access.get_offering_for_user, which
returns 403 for a class that is not yours. The date rules are in app.services.attendance.
"""
from datetime import date

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.core.access import CORRECT, SEE, get_offering_for_user, in_academic_session, visible_offerings_stmt
from app.core.database import get_db
from app.core.deps import require_role
from app.models import User
from app.schemas.academics import offering_out
from app.schemas.attendance import (
    DayIn,
    DayOut,
    HistoryDay,
    HolidayDay,
    MyClassAttendance,
    MyClassDetail,
    SummaryOut,
)
from app.services import attendance as svc
from app.services.attendance_marks import load_rule
from app.services.calendar import parse_weekdays

router = APIRouter(tags=["attendance"])

staff = require_role("admin", "teacher")
student_only = require_role("student")


@router.get("/offerings/{offering_id}/attendance/day", response_model=DayOut)
def get_day(
    offering_id: int,
    day: date | None = Query(None, alias="date", description="Default: today"),
    user: User = Depends(staff),
    db: Session = Depends(get_db),
):
    """The class list for one day with each student's P / LP / A (null = not marked yet),
    and whether you may still change it (`can_edit`, `reason`)."""
    offering = get_offering_for_user(db, user, offering_id, SEE)
    return svc.get_day(db, user, offering, day or svc.today())


@router.put("/offerings/{offering_id}/attendance/day", response_model=DayOut)
def save_day(offering_id: int, body: DayIn, user: User = Depends(staff), db: Session = Depends(get_db)):
    """Save marks for one day. Teachers: today or the last `past_edit_days` days of a
    current session. Admin: any day of the session. Never a future date."""
    offering = get_offering_for_user(db, user, offering_id, CORRECT)
    return svc.save_day(db, user, offering, body.date, body.records)


@router.get("/offerings/{offering_id}/attendance", response_model=list[HistoryDay])
def history(
    offering_id: int,
    date_from: date | None = None,
    date_to: date | None = None,
    user: User = Depends(staff),
    db: Session = Depends(get_db),
):
    """Every saved day ("See all"), newest first, with P / LP / A counts."""
    offering = get_offering_for_user(db, user, offering_id, SEE)
    return svc.history(db, offering, date_from, date_to)


@router.get("/offerings/{offering_id}/attendance/summary", response_model=SummaryOut)
def summary(offering_id: int, user: User = Depends(staff), db: Session = Depends(get_db)):
    """Per student: days, P / LP / A, percent and attendance marks."""
    return svc.summary(db, get_offering_for_user(db, user, offering_id, SEE))


@router.get("/offerings/{offering_id}/attendance/export")
def export(offering_id: int, user: User = Depends(staff), db: Session = Depends(get_db)):
    """The whole attendance of the class as a CSV file (opens in Excel)."""
    offering = get_offering_for_user(db, user, offering_id, SEE)
    name = f"attendance_{offering.subject.code}_{offering.section.name}_{offering.academic_session.name}"
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in name)
    return Response(
        svc.export_csv(db, offering),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe}.csv"'},
    )


@router.get("/me/attendance", response_model=list[MyClassAttendance])
def my_attendance(
    academic_session: str = Query("current", description='"current" or an academic session id'),
    user: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    """My classes with my days and percentage (marks are shown in Grade once published)."""
    offerings = db.scalars(in_academic_session(visible_offerings_stmt(user), academic_session)).unique().all()
    offerings = sorted(offerings, key=lambda o: (o.subject.name, o.section.name))
    return [
        MyClassAttendance(offering=offering_out(o), score=svc.my_score(db, user, o, svc.my_days(db, user, o))[0])
        for o in offerings
    ]


@router.get("/me/attendance/{offering_id}", response_model=MyClassDetail)
def my_class_attendance(offering_id: int, user: User = Depends(student_only), db: Session = Depends(get_db)):
    """My day-by-day attendance in one class."""
    offering = get_offering_for_user(db, user, offering_id)
    days = svc.my_days(db, user, offering)
    score, joined = svc.my_score(db, user, offering, days)
    session = offering.academic_session
    return MyClassDetail(
        offering=offering_out(offering),
        score=score,
        rule=svc.rule_out(load_rule(db, offering)),
        session_start=session.start_date,
        session_end=session.end_date,
        today=svc.today(),
        days=days,
        class_weekdays=parse_weekdays(session.class_weekdays),
        holidays=[HolidayDay(date=h.holiday_date, name=h.name) for h in session.holidays],
        joined_on=joined,
    )

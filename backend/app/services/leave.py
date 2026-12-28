"""Which days of a student have an approved leave (rule 9.3). For the attendance; the requests are in services/requests.py."""
from collections import defaultdict
from collections.abc import Callable
from datetime import date

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import ClassOffering, StudentRequest, User, request_classes


def _approved(offering: ClassOffering):
    in_class = select(request_classes.c.request_id).where(request_classes.c.class_offering_id == offering.id)
    return select(StudentRequest).where(
        StudentRequest.kind == "leave", StudentRequest.status == "approved",
        or_(StudentRequest.whole_days.is_(True), StudentRequest.id.in_(in_class)))


def on_leave(db: Session, offering: ClassOffering, day: date) -> set[int]:
    """The students with an approved leave from this class on this day."""
    return set(db.scalars(_approved(offering).with_only_columns(StudentRequest.student_id).where(
        StudentRequest.first_day <= day, StudentRequest.last_day >= day)))


def asked_on(db: Session, day: date) -> dict[int, list[StudentRequest]]:
    """For each student the leave requests for this day that wait or were answered (for Reception, 9.5 and 9.8)."""
    out: dict[int, list[StudentRequest]] = defaultdict(list)
    for r in db.scalars(select(StudentRequest).where(
            StudentRequest.kind == "leave", StudentRequest.status.in_(("waiting", "approved", "refused")),
            StudentRequest.first_day <= day, StudentRequest.last_day >= day)).unique():
        out[r.student_id].append(r)
    return out


def leave_days(db: Session, student: User, offering: ClassOffering) -> Callable[[date], bool]:
    """Says for a day whether this student has an approved leave from this class."""
    spans = db.execute(_approved(offering).with_only_columns(StudentRequest.first_day, StudentRequest.last_day).where(
        StudentRequest.student_id == student.id)).all()
    return lambda day: any(first <= day <= last for first, last in spans)

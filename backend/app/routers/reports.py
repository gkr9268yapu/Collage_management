"""The page Reports: counts of students without names (Stage 13). Rules: app/services/reports.py. Only to look."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_reports
from app.models import User
from app.schemas.reports import AdmissionReport, ReportOut
from app.schemas.resources import MaterialReport, ResourceNumbers
from app.services import admission_report, reports, resource_people

router = APIRouter(prefix="/reports", tags=["Reports"])


@router.get("", response_model=ReportOut)
def numbers(session_id: int | None = None, program_id: int | None = None,
            _: User = Depends(require_reports), db: Session = Depends(get_db)):
    """Without a session: the running one."""
    return reports.report(db, session_id, program_id)


@router.get("/admission", response_model=AdmissionReport)
def admission(session_id: int | None = None, program_id: int | None = None,
              _: User = Depends(require_reports), db: Session = Depends(get_db)):
    """The tab Admission: who asked, applied, was accepted and got a login. Without a session: the one people apply for now."""
    return admission_report.report(db, session_id, program_id)


def material_reader(user: User = Depends(get_current_user)) -> User:
    """The admin and the founder. Not the other readers of Reports: here are names of teachers and students."""
    resource_people.require_material(user)
    return user


@router.get("/material", response_model=MaterialReport)
def material(session_id: int | None = None, _: User = Depends(material_reader), db: Session = Depends(get_db)):
    """The tab Study material: documents and links by teacher and by course. Without a session: the running one."""
    return resource_people.report(db, session_id)


@router.get("/material/{offering_id}", response_model=list[ResourceNumbers])
def material_of_class(offering_id: int, _: User = Depends(material_reader), db: Session = Depends(get_db)):
    return resource_people.material_of(db, offering_id)

"""The page Reports: counts of students without names (Stage 13). Rules: app/services/reports.py. Only to look."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_reports
from app.models import User
from app.schemas.reports import AdmissionReport, ReportOut
from app.services import admission_report, reports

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

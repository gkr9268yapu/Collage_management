"""Academic history: a student's own, or any student's for the admin. The rules are in app.services.history.
Level 2 has the same under /records (app/routers/records.py)."""
import re

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_admin, require_role
from app.models import CollegeInfo, User
from app.schemas.history import HistoryOut
from app.services import history as svc
from app.services import history_pdf
from app.services.attendance import today

router = APIRouter(tags=["academic history"])

student_only = require_role("student")


def pdf(db: Session, student: User) -> Response:
    info = db.get(CollegeInfo, 1)
    data = history_pdf.make(svc.history(db, student), info.name if info else "College", today())
    number = re.sub(r"[^A-Za-z0-9_-]+", "_", student.student_profile.student_no)
    return Response(data, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="academic_history_{number}.pdf"'})


@router.get("/me/history", response_model=HistoryOut)
def my_history(user: User = Depends(student_only), db: Session = Depends(get_db)):
    """All my sessions: courses, credits, letters and GPA (published grades only)."""
    return svc.history(db, svc.student_or_404(db, user.id))


@router.get("/me/history/pdf")
def my_history_pdf(user: User = Depends(student_only), db: Session = Depends(get_db)):
    return pdf(db, svc.student_or_404(db, user.id))


@router.get("/admin/students/{user_id}/history", response_model=HistoryOut)
def student_history(user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return svc.history(db, svc.student_or_404(db, user_id))


@router.get("/admin/students/{user_id}/history/pdf")
def student_history_pdf(user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return pdf(db, svc.student_or_404(db, user_id))

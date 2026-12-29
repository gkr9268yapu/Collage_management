"""Student records of Level 2 (Stage 13): only to look. There is no address here that changes anything.
Rules: app/services/records.py and app/services/students.py."""
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_records
from app.models import User
from app.routers.history import pdf
from app.schemas.common import StudyStatus
from app.schemas.history import HistoryOut
from app.schemas.records import RecordChoices, RecordRow
from app.schemas.students import StudentDetail
from app.services import history
from app.services import records as svc
from app.services import students

router = APIRouter(prefix="/records", tags=["Student records"], dependencies=[Depends(require_records)])
Text = Annotated[str | None, Query(max_length=100)]


@router.get("/choices", response_model=RecordChoices)
def filters(db: Session = Depends(get_db)):
    """The programs with their sections, the sessions and the provinces."""
    return svc.choices(db)


@router.get("/students", response_model=list[RecordRow])
def list_students(
    response: Response, search: Text = None, program_id: int | None = None,
    section_id: Annotated[int | None, Query(description="0 = no section yet")] = None,
    study_status: Annotated[StudyStatus | None, Query(alias="status")] = None,
    province: Annotated[str | None, Query(max_length=100, description='a province of Nepal, "abroad" or "none"')] = None,
    district: Annotated[str | None, Query(max_length=100, description='with a province; "none" = not filled in; with "abroad" a country')] = None,
    gender: Literal["Female", "Male", "Other", "none"] | None = None,
    event: Annotated[svc.Event | None, Query(description="what happened in session_id")] = None,
    session_id: int | None = None, no_class: bool = False,
    limit: int = Query(10, ge=1, le=100), offset: int = Query(0, ge=0), db: Session = Depends(get_db),
):
    """One page; the X-Total-Count header says how many there are in all."""
    stmt = svc.stmt(db, svc.Find(search=search, program_id=program_id, section_id=section_id, study_status=study_status, province=province,
                                 district=district, gender=gender, event=event, session_id=session_id, no_class=no_class))
    ids = stmt.with_only_columns(User.id).order_by(None).subquery()
    response.headers["X-Total-Count"] = str(db.scalar(select(func.count()).select_from(ids)))
    return svc.rows(db, list(db.scalars(stmt.limit(limit).offset(offset))))


@router.get("/students/{student_id}", response_model=StudentDetail)
def one_student(student_id: int, academic_session: str = Query("current", description='"current" or an academic session id'),
                user: User = Depends(require_records), db: Session = Depends(get_db)):
    """The record that the admin sees, without sessions that are only planned."""
    return students.detail(db, user, student_id, academic_session, full=True)


@router.get("/students/{student_id}/history", response_model=HistoryOut)
def one_history(student_id: int, db: Session = Depends(get_db)):
    return history.history(db, history.student_or_404(db, student_id))


@router.get("/students/{student_id}/history/pdf")
def one_history_pdf(student_id: int, db: Session = Depends(get_db)):
    return pdf(db, history.student_or_404(db, student_id))

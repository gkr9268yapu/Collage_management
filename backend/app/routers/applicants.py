"""The pages Inquiries and Applications (Stage 14), only on the website. The rules are in app.services.inquiries and
app.services.applications. To look: that department and the founder. To change something: only that department."""
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_applicants, require_applications, require_inquiries, work_admission, work_inquiry
from app.models import User
from app.schemas.applicants import (
    ApplicantChoices,
    ApplicantIn,
    ApplicationIn,
    ApplicationOut,
    ApplicationsOut,
    AskedIn,
    CallNoteIn,
    InquiriesOut,
    InquiryCreate,
    InquiryIn,
    InquiryOut,
    NotComingIn,
    NoteTextIn,
    ReasonIn,
    ResultRow,
    RightIn,
)
from app.services import admission_report, applicants, applications, inquiries

router = APIRouter(tags=["inquiry and admission"])
LIMIT, OFFSET = Query(50, ge=1, le=200), Query(0, ge=0)


@router.get("/applicants/choices", response_model=ApplicantChoices)
def get_choices(user: User = Depends(require_applicants), db: Session = Depends(get_db)):
    """Programs, sessions and places for the forms and filters."""
    return applicants.choices(db)


@router.get("/applicants/results", response_model=list[ResultRow])
def get_results(user: User = Depends(require_applicants), db: Session = Depends(get_db)):
    """The page Results: how many asked, applied, were accepted and enrolled. Only numbers."""
    return admission_report.results(db)


# ---------- inquiries ----------
@router.get("/inquiries", response_model=InquiriesOut)
def list_inquiries(response: Response, show: Literal["today", "later", "all"] = "today", search: str | None = Query(None, max_length=100),
                   session_id: int | None = None, program_id: int | None = None, limit: int = LIMIT, offset: int = OFFSET,
                   user: User = Depends(require_inquiries), db: Session = Depends(get_db)):
    out = inquiries.page(db, show, search, session_id, program_id, limit, offset)
    response.headers["X-Total-Count"] = str(out.total)
    return out


@router.post("/inquiries", response_model=InquiryOut, status_code=201)
def add_inquiry(body: InquiryCreate, user: User = Depends(work_inquiry), db: Session = Depends(get_db)):
    """409 when somebody has the same phone number; send `same_phone_ok` when it is another person."""
    return inquiries.one(db, inquiries.add(db, user, body))


@router.get("/inquiries/{applicant_id}", response_model=InquiryOut)
def get_inquiry(applicant_id: int, user: User = Depends(require_inquiries), db: Session = Depends(get_db)):
    return inquiries.one(db, applicant_id)


@router.put("/inquiries/{applicant_id}", response_model=InquiryOut)
def change_inquiry(applicant_id: int, body: InquiryIn, user: User = Depends(work_inquiry), db: Session = Depends(get_db)):
    inquiries.change(db, applicant_id, body)
    return inquiries.one(db, applicant_id)


@router.delete("/inquiries/{applicant_id}", status_code=204)
def delete_inquiry(applicant_id: int, user: User = Depends(work_inquiry), db: Session = Depends(get_db)):
    """Added by mistake. The founder can bring the person back in the change history."""
    inquiries.delete(db, applicant_id)


@router.post("/inquiries/{applicant_id}/notes", response_model=InquiryOut)
def add_note(applicant_id: int, body: CallNoteIn, user: User = Depends(work_inquiry), db: Session = Depends(get_db)):
    """What was said, and the day of the next call."""
    inquiries.add_note(db, user, applicant_id, body)
    return inquiries.one(db, applicant_id)


@router.put("/inquiries/{applicant_id}/notes/{note_id}", response_model=InquiryOut)
def correct_note(applicant_id: int, note_id: int, body: NoteTextIn, user: User = Depends(work_inquiry), db: Session = Depends(get_db)):
    inquiries.correct_note(db, applicant_id, note_id, body.text)
    return inquiries.one(db, applicant_id)


@router.delete("/inquiries/{applicant_id}/notes/{note_id}", response_model=InquiryOut)
def delete_note(applicant_id: int, note_id: int, user: User = Depends(work_inquiry), db: Session = Depends(get_db)):
    inquiries.delete_note(db, applicant_id, note_id)
    return inquiries.one(db, applicant_id)


@router.post("/inquiries/{applicant_id}/not-coming", response_model=InquiryOut)
def not_coming(applicant_id: int, body: NotComingIn, user: User = Depends(work_inquiry), db: Session = Depends(get_db)):
    inquiries.not_coming(db, applicant_id, body)
    return inquiries.one(db, applicant_id)


@router.post("/inquiries/{applicant_id}/open-again", response_model=InquiryOut)
def open_again(applicant_id: int, user: User = Depends(work_inquiry), db: Session = Depends(get_db)):
    inquiries.open_again(db, applicant_id)
    return inquiries.one(db, applicant_id)


@router.post("/inquiries/{applicant_id}/send", response_model=InquiryOut)
def send_to_admission(applicant_id: int, user: User = Depends(work_inquiry), db: Session = Depends(get_db)):
    inquiries.send(db, applicant_id)
    return inquiries.one(db, applicant_id)


@router.post("/inquiries/{applicant_id}/take-back", response_model=InquiryOut)
def take_back(applicant_id: int, user: User = Depends(work_inquiry), db: Session = Depends(get_db)):
    """Sent to admission by mistake. Not any more when admission has started."""
    inquiries.take_back(db, applicant_id)
    return inquiries.one(db, applicant_id)


# ---------- applications ----------
@router.get("/applications", response_model=ApplicationsOut)
def list_applications(response: Response, show: Literal["waiting", "accepted", "refused"] = "waiting",
                      search: str | None = Query(None, max_length=100), session_id: int | None = None, program_id: int | None = None,
                      limit: int = LIMIT, offset: int = OFFSET, user: User = Depends(require_applications), db: Session = Depends(get_db)):
    out = applications.page(db, show, search, session_id, program_id, limit, offset)
    response.headers["X-Total-Count"] = str(out.total)
    return out


@router.post("/applications", response_model=ApplicationOut, status_code=201)
def add_application(body: ApplicantIn, user: User = Depends(work_admission), db: Session = Depends(get_db)):
    """Somebody who came directly, without an inquiry."""
    return applications.one(db, applications.add(db, user, body))


@router.get("/applications/{applicant_id}", response_model=ApplicationOut)
def get_application(applicant_id: int, user: User = Depends(require_applications), db: Session = Depends(get_db)):
    return applications.one(db, applicant_id)


@router.put("/applications/{applicant_id}", response_model=ApplicationOut)
def change_application(applicant_id: int, body: ApplicationIn, user: User = Depends(work_admission), db: Session = Depends(get_db)):
    applications.change(db, applicant_id, body)
    return applications.one(db, applicant_id)


@router.delete("/applications/{applicant_id}", status_code=204)
def delete_application(applicant_id: int, user: User = Depends(work_admission), db: Session = Depends(get_db)):
    """Added directly by mistake, and nothing was done with it yet."""
    applications.delete(db, applicant_id)


@router.post("/applications/{applicant_id}/documents", response_model=ApplicationOut, status_code=201)
def add_document(applicant_id: int, kind_id: int = Form(), file: UploadFile = File(description="a PDF or a photo"),
                 user: User = Depends(work_admission), db: Session = Depends(get_db)):
    applications.add_file(db, user, applicant_id, kind_id, file)
    return applications.one(db, applicant_id)


@router.get("/applications/{applicant_id}/documents/{document_id}/file")
def open_document(applicant_id: int, document_id: int, user: User = Depends(require_applications), db: Session = Depends(get_db)):
    f, path = applications.file_of(db, applicant_id, document_id)
    return FileResponse(path, media_type=f.mime_type, filename=f.original_name)


@router.put("/applications/{applicant_id}/documents/{document_id}", response_model=ApplicationOut)
def tick_document(applicant_id: int, document_id: int, body: RightIn, user: User = Depends(work_admission), db: Session = Depends(get_db)):
    """"It is right", or take the tick away."""
    applications.tick(db, user, applicant_id, document_id, body.right)
    return applications.one(db, applicant_id)


@router.delete("/applications/{applicant_id}/documents/{document_id}", response_model=ApplicationOut)
def remove_document(applicant_id: int, document_id: int, user: User = Depends(work_admission), db: Session = Depends(get_db)):
    applications.remove_file(db, applicant_id, document_id)
    return applications.one(db, applicant_id)


@router.post("/applications/{applicant_id}/documents/{document_id}/put-back", response_model=ApplicationOut)
def put_document_back(applicant_id: int, document_id: int, user: User = Depends(work_admission), db: Session = Depends(get_db)):
    applications.put_back(db, applicant_id, document_id)
    return applications.one(db, applicant_id)


@router.post("/applications/{applicant_id}/papers-asked", response_model=ApplicationOut)
def papers_asked(applicant_id: int, body: AskedIn, user: User = Depends(work_admission), db: Session = Depends(get_db)):
    """Only a mark that somebody told the person which papers are missing. Nothing is sent."""
    applications.ask_papers(db, applicant_id, body.asked)
    return applications.one(db, applicant_id)


@router.post("/applications/{applicant_id}/accept", response_model=ApplicationOut)
def accept(applicant_id: int, user: User = Depends(work_admission), db: Session = Depends(get_db)):
    """Only when every document of the list is ticked."""
    applications.accept(db, user, applicant_id)
    return applications.one(db, applicant_id)


@router.post("/applications/{applicant_id}/refuse", response_model=ApplicationOut)
def refuse(applicant_id: int, body: ReasonIn, user: User = Depends(work_admission), db: Session = Depends(get_db)):
    applications.refuse(db, user, applicant_id, body.reason)
    return applications.one(db, applicant_id)


@router.post("/applications/{applicant_id}/undo", response_model=ApplicationOut)
def undo_answer(applicant_id: int, body: ReasonIn, user: User = Depends(work_admission), db: Session = Depends(get_db)):
    """Accepted or refused by mistake: the application waits again."""
    applications.undo(db, user, applicant_id, body.reason)
    return applications.one(db, applicant_id)

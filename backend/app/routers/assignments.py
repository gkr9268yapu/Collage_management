"""Assignment, DQ and submission endpoints. The rules are in app.services.assignments;
every route first finds the class through app.core.access (403 for a class that is not yours)."""
from fastapi import APIRouter, BackgroundTasks, Body, Depends, File, Form, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access import CORRECT, SEE, get_offering_for_user
from app.core.database import get_db
from app.core.deps import get_current_user, require_role
from app.models import Submission, User
from app.schemas.assignments import (
    AssignmentIn,
    AssignmentOut,
    AssignmentUpdate,
    GiveBackIn,
    GradeIn,
    ReplyIn,
    ReplyOut,
    RosterRow,
    RulesOut,
    SubmissionOut,
)
from app.services import assignments as svc
from app.services import notify, previews, resource_people

router = APIRouter(tags=["assignments"])

staff = require_role("admin", "teacher")
student_only = require_role("student")


@router.get("/assignment-rules", response_model=RulesOut)
def assignment_rules(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Expected per week (1 assignment, 2-3 DQ) and the late rule. Anyone logged in."""
    return svc.rules(db)


# ---------- assignments of a class ----------
@router.get("/offerings/{offering_id}/assignments", response_model=list[AssignmentOut])
def list_assignments(offering_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """By week. Teachers/admin see drafts too (with counts); students see published ones (with their result)."""
    return svc.list_for_class(db, user, get_offering_for_user(db, user, offering_id, SEE))


@router.post("/offerings/{offering_id}/assignments", response_model=AssignmentOut, status_code=201)
def create_assignment(offering_id: int, body: AssignmentIn, background: BackgroundTasks, user: User = Depends(staff),
                      db: Session = Depends(get_db)):
    offering = get_offering_for_user(db, user, offering_id)
    a = svc.create(db, user, offering, body)
    if a.published_at is not None:  # students get a push when they can first see it
        notify.on_published_work(background, db, a, offering)
    return svc.assignment_out(db, user, a, offering)


@router.get("/assignments/{assignment_id}", response_model=AssignmentOut)
def get_assignment(assignment_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    a, offering = svc.get_assignment(db, user, assignment_id, SEE)
    return svc.assignment_out(db, user, a, offering)


@router.put("/assignments/{assignment_id}", response_model=AssignmentOut)
def update_assignment(assignment_id: int, body: AssignmentUpdate, background: BackgroundTasks,
                      user: User = Depends(staff), db: Session = Depends(get_db)):
    """Change anything, including the due date and end date (teachers and admin)."""
    a, offering = svc.get_assignment(db, user, assignment_id)
    was_draft = a.published_at is None
    a = svc.update(db, user, a, offering, body)
    if was_draft and a.published_at is not None:
        notify.on_published_work(background, db, a, offering)
    return svc.assignment_out(db, user, a, offering)


@router.post("/assignments/{assignment_id}/publish", response_model=AssignmentOut)
def publish_assignment(assignment_id: int, background: BackgroundTasks, publish: bool = Body(True, embed=True),
                       user: User = Depends(staff), db: Session = Depends(get_db)):
    """publish=true: students can see it (and get a push). publish=false: back to draft (only before anyone answers)."""
    a, offering = svc.get_assignment(db, user, assignment_id)
    was_draft = a.published_at is None
    a = svc.set_published(db, user, a, offering, publish)
    if was_draft and a.published_at is not None:
        notify.on_published_work(background, db, a, offering)
    return svc.assignment_out(db, user, a, offering)


@router.delete("/assignments/{assignment_id}", status_code=204)
def delete_assignment(assignment_id: int, user: User = Depends(staff), db: Session = Depends(get_db)):
    a, offering = svc.get_assignment(db, user, assignment_id)
    svc.delete(db, user, a, offering)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- marking (teachers / admin) ----------
@router.get("/assignments/{assignment_id}/submissions", response_model=list[RosterRow])
def list_submissions(assignment_id: int, user: User = Depends(staff), db: Session = Depends(get_db)):
    """Every student of the class: not submitted / submitted / late / marked."""
    a, offering = svc.get_assignment(db, user, assignment_id, SEE)
    return svc.roster_rows(db, user, a, offering)


@router.get("/submissions/{submission_id}", response_model=SubmissionOut)
def get_submission(submission_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Teachers/admin of the class, or the student who wrote it."""
    sub, a, _ = svc.get_submission(db, user, submission_id, SEE)
    return svc.submission_out(db, user, sub, a)


def _marked_result(sub) -> tuple:
    return (sub.marks, sub.feedback) if sub is not None and sub.status == "graded" else (None, None)


@router.put("/submissions/{submission_id}/grade", response_model=SubmissionOut)
def grade_submission(submission_id: int, body: GradeIn, background: BackgroundTasks, user: User = Depends(staff),
                     db: Session = Depends(get_db)):
    """Give marks and feedback. The late penalty is subtracted automatically unless
    waive_penalty is true (with a reason). The student is told (bell + pop-up) when the mark or
    feedback is new or changed."""
    sub, a, offering = svc.get_submission(db, user, submission_id, CORRECT)
    before = _marked_result(sub)
    sub = svc.grade(db, user, sub, a, offering, body)
    if _marked_result(sub) != before:
        notify.on_marked(background, db, a, offering, sub.student_id)
    return svc.submission_out(db, user, sub, a)


@router.post("/submissions/{submission_id}/give-back", response_model=SubmissionOut)
def give_back(submission_id: int, body: GiveBackIn, background: BackgroundTasks, user: User = Depends(staff),
              db: Session = Depends(get_db)):
    """The student can hand in again, also after the end date. A mark is taken away. The student is told."""
    sub, a, offering = svc.get_submission(db, user, submission_id, CORRECT)
    sub = svc.give_back(db, user, sub, a, offering, body.note)
    notify.on_given_back(background, db, a, offering, sub.student_id)
    return svc.submission_out(db, user, sub, a)


@router.put("/assignments/{assignment_id}/students/{student_id}/grade", response_model=SubmissionOut)
def grade_student(assignment_id: int, student_id: int, body: GradeIn, background: BackgroundTasks,
                  user: User = Depends(staff), db: Session = Depends(get_db)):
    """Mark a student from the class list. If they handed in nothing in the app, this is a mark
    for work sent outside the app (e.g. WhatsApp): no late penalty. The student is told."""
    a, offering = svc.get_assignment(db, user, assignment_id, CORRECT)
    before = _marked_result(db.scalar(select(Submission).where(
        Submission.assignment_id == a.id, Submission.student_id == student_id)))
    sub = svc.grade_student(db, user, a, offering, student_id, body)
    if _marked_result(sub) != before:
        notify.on_marked(background, db, a, offering, sub.student_id)
    return svc.submission_out(db, user, sub, a)


@router.delete("/assignments/{assignment_id}/students/{student_id}/grade", status_code=204)
def clear_outside_mark(assignment_id: int, student_id: int, user: User = Depends(staff),
                       db: Session = Depends(get_db)):
    """Remove a mark typed for outside work."""
    a, offering = svc.get_assignment(db, user, assignment_id, CORRECT)
    svc.clear_outside_mark(db, user, a, offering, student_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- students hand in ----------
@router.post("/assignments/{assignment_id}/submission", response_model=SubmissionOut)
def hand_in(
    assignment_id: int,
    answer_text: str | None = Form(None),
    answer_format: str | None = Form(None, description="The answer with formatting (JSON); replaces answer_text"),
    keep_file_ids: str = Form("", description="When changing an answer: ids of files to keep, comma separated"),
    files: list[UploadFile] = File(default=[]),
    user: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    """Hand in (or change, until the due date) my answer: text and/or up to 5 files of 10 MB."""
    a, offering = svc.get_assignment(db, user, assignment_id)
    keep = [int(x) for x in keep_file_ids.split(",") if x.strip().isdigit()]
    before = svc._mine(db, a, user)
    ring = before is None or before.returned_at is not None
    sub = svc.hand_in(db, user, a, offering, answer_text, files, keep, answer_format)
    if ring:  # the teachers' bell (changing an answer later doesn't ring again)
        notify.on_submitted(db, a, offering, user, late=sub.status == "late")
    return svc.submission_out(db, user, sub, a)


@router.post("/assignments/{assignment_id}/submission/versions/{version_id}/restore", response_model=SubmissionOut)
def put_version_back(assignment_id: int, version_id: int, user: User = Depends(student_only), db: Session = Depends(get_db)):
    """Hand in an earlier version of my answer again, as long as I may change it."""
    a, offering = svc.get_assignment(db, user, assignment_id)
    before = svc._mine(db, a, user)
    ring = before is not None and before.returned_at is not None
    sub = svc.put_version_back(db, user, a, offering, version_id)
    if ring:
        notify.on_submitted(db, a, offering, user, late=sub.status == "late")
    return svc.submission_out(db, user, sub, a)


@router.post("/assignments/{assignment_id}/word-text")
def word_text(assignment_id: int, file: UploadFile = File(...), user: User = Depends(student_only),
              db: Session = Depends(get_db)) -> list[dict]:
    """"Open Word file" in the answer box: a .docx comes back as formatted text. Nothing is saved."""
    svc.get_assignment(db, user, assignment_id)
    return svc.read_word_file(file)


@router.get("/assignments/{assignment_id}/submission/mine", response_model=SubmissionOut | None)
def my_submission(assignment_id: int, user: User = Depends(student_only), db: Session = Depends(get_db)):
    """My answer with marks and feedback; null if I have not handed in yet."""
    a, _ = svc.get_assignment(db, user, assignment_id)
    sub = svc._mine(db, a, user)
    return svc.submission_out(db, user, sub, a) if sub else None


# ---------- DQ forum ----------
@router.get("/assignments/{assignment_id}/discussion", response_model=list[SubmissionOut])
def discussion(assignment_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Every answer with its replies. Students: only after posting their own answer."""
    a, _ = svc.get_assignment(db, user, assignment_id, SEE)
    return svc.forum(db, user, a)


@router.post("/submissions/{submission_id}/replies", response_model=ReplyOut, status_code=201)
def reply(submission_id: int, body: ReplyIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Reply to an answer in a DQ (classmates who have posted, teachers, admin)."""
    sub = svc.db_submission_for_reply(db, user, submission_id)
    a, offering = svc.get_assignment(db, user, sub.assignment_id)
    return svc.reply_out(svc.add_reply(db, user, sub, a, offering, body.body))


@router.delete("/replies/{reply_id}", status_code=204)
def delete_reply(reply_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Remove a reply: its author, or a teacher/admin of the class."""
    svc.delete_reply(db, user, reply_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/replies/{reply_id}/restore", response_model=ReplyOut)
def put_reply_back(reply_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Put a reply back that I removed."""
    return svc.reply_out(svc.put_reply_back(db, user, reply_id))


# ---------- files ----------
@router.get("/files/{file_id}")
def download_file(file_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    f, path = svc.readable_file(db, user, file_id)
    resource_people.file_was_opened(db, user, file_id)  # a document of a class: its teacher sees who opened it
    return FileResponse(path, media_type=f.mime_type, filename=f.original_name)


@router.get("/files/{file_id}/preview")
def preview_file(file_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """A small picture of the first page of a PDF; X-Pages says how many pages it has. 404 for other files."""
    data, pages = previews.first_page(*svc.readable_file(db, user, file_id))
    # a file never changes, so the browser may keep its picture for a day
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400", "X-Pages": str(pages)})

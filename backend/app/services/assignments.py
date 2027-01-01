"""Assignment and DQ rules (checked on the server, every time).

Who sees what
- Teacher: only classes assigned to them (app.core.access). Admin: every class.
- Student: only PUBLISHED assignments of classes they are enrolled in; only their own work.
  DQ (discussion): classmates' answers only after posting their own.

Dates and the late rule (this college)
- due_at: on time until then.  end_at: submitting closes (default due_at + late_days).
- Each started day after due_at cuts late_penalty_percent % (10) of the mark the teacher gives:
  95 / 100 two days late -> 95 - 20 % = 76. The teacher or admin can remove the penalty with a
  reason. Students can change their answer until the due date (if not marked yet); after the due
  date a first answer can still be handed in (late) until the end date.

Changing things
- Teacher: while the class's session is current. Admin: always.
- An assignment with submissions can't be deleted or turned back into a draft.
- Everything here is in the Change history (app/services/change_log.py), except handing in.

Getting handed-in work back (Stage 11c)
- What a student had handed in before is kept as an earlier version. Only the student sees it, and can put it
  back as long as the answer can be changed.
- The teacher can give work back, for example when the wrong file came. Then this one student can hand in again
  while the session runs, also after the end date. The late days count from the new hand-in. A mark is taken away.
  Until the student hands in again, the old work stays where it is.
- Who removed a reply in a DQ can put it back. (What teachers and the admin removed is in the Change history.)

Work sent outside the app (e.g. WhatsApp)
- The teacher/admin can type a mark for a student who handed in nothing in the app. It is saved as
  a submission with outside_app = true: no late penalty, and it is NOT a DQ post (it does not open
  classmates' answers for that student).
"""
import json
import math
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.access import OWN, SEE, correction, corrector, get_offering_for_user, refuse_if_locked
from app.core.config import get_settings
from app.core.database import utcnow
from app.core.levels import is_admin
from app.models import (
    ApplicantDocument,
    Assignment,
    AssignmentQuestion,
    ChangeRow,
    ClassOffering,
    DiscussionReply,
    StoredFile,
    Submission,
    SubmissionVersion,
    User,
)
from app.schemas.assignments import (
    AssignmentIn,
    AssignmentOut,
    AssignmentUpdate,
    Counts,
    FileOut,
    GradeIn,
    PersonOut,
    ReplyOut,
    Result,
    RosterRow,
    RulesOut,
    SubmissionOut,
    VersionOut,
)
from app.services import rich_text, word_file
from app.services.attendance import roster, study_status
from app.services.files import note_use
from app.services.settings import get_float, get_int

ALLOWED_EXTENSIONS = {".pdf", ".doc", ".docx", ".ppt", ".pptx", ".xls", ".xlsx", ".txt",
                      ".jpg", ".jpeg", ".png", ".heic", ".zip"}
MAX_FILES = 5

# The type we store and send back is decided here from the extension, never taken from the phone.
MIME_TYPES = {
    ".pdf": "application/pdf", ".doc": "application/msword", ".xls": "application/vnd.ms-excel",
    ".ppt": "application/vnd.ms-powerpoint",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".txt": "text/plain", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
    ".heic": "image/heic", ".zip": "application/zip",
}
_OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"  # old Word / Excel / PowerPoint
_ZIP = (b"PK\x03\x04", b"PK\x05\x06")  # zip, and the new Office files (they are zips)


def content_matches(ext: str, data: bytes) -> bool:
    """Does the file really look like its extension? (stops e.g. a program renamed to .pdf)"""
    if ext == ".pdf":
        return data.startswith(b"%PDF")
    if ext in (".doc", ".xls", ".ppt"):
        return data.startswith(_OLE)
    if ext in (".docx", ".xlsx", ".pptx", ".zip"):
        return data.startswith(_ZIP)
    if ext in (".jpg", ".jpeg"):
        return data.startswith(b"\xff\xd8\xff")
    if ext == ".png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if ext == ".heic":
        return data[4:8] == b"ftyp" and data[8:12] in (b"heic", b"heix", b"mif1", b"msf1", b"hevc", b"heim")
    if ext == ".txt":
        return b"\x00" not in data[:8192]  # text has no zero bytes
    return False


def now() -> datetime:
    """UTC now (tests replace this)."""
    return utcnow()


def to_utc(moment: datetime | None) -> datetime | None:
    if moment is None:
        return None
    if moment.tzinfo is not None:
        moment = moment.astimezone(UTC).replace(tzinfo=None)
    return moment.replace(microsecond=0)


def _error(code: int, message: str) -> HTTPException:
    return HTTPException(code, message)


# ---------- finding things the user may see ----------
def get_assignment(db: Session, user: User, assignment_id: int, what: str = OWN) -> tuple[Assignment, ClassOffering]:
    a = db.get(Assignment, assignment_id)
    if a is None:
        raise _error(status.HTTP_404_NOT_FOUND, "Assignment not found")
    offering = get_offering_for_user(db, user, a.class_offering_id, what)  # 403 if not your class
    if user.role == "student" and a.published_at is None:
        raise _error(status.HTTP_404_NOT_FOUND, "Assignment not found")  # drafts don't exist for students
    return a, offering


def get_submission(db: Session, user: User, submission_id: int,
                   what: str = OWN) -> tuple[Submission, Assignment, ClassOffering]:
    sub = db.get(Submission, submission_id)
    if sub is None:
        raise _error(status.HTTP_404_NOT_FOUND, "Submission not found")
    a, offering = get_assignment(db, user, sub.assignment_id, what)
    if user.role == "student" and sub.student_id != user.id:
        raise _error(status.HTTP_403_FORBIDDEN, "You can only open your own work")
    return sub, a, offering


def db_submission_for_reply(db: Session, user: User, submission_id: int) -> Submission:
    """A DQ answer to reply to. (Who may reply is checked in add_reply.)"""
    sub = db.get(Submission, submission_id)
    if sub is None:
        raise _error(status.HTTP_404_NOT_FOUND, "Answer not found")
    return sub


def require_staff_can_change(user: User, offering: ClassOffering) -> None:
    if user.role == "student":
        raise _error(status.HTTP_403_FORBIDDEN, "You do not have access to this")
    if not is_admin(user) and offering.academic_session.status != "current":
        raise _error(status.HTTP_403_FORBIDDEN,
                     f"This session is {offering.academic_session.status}; only the admin can change it")


# ---------- the late rule ----------
def late_days(a: Assignment, submitted_at: datetime | None) -> int:
    """0 = on time. Each started 24 hours after the due time is one late day."""
    if submitted_at is None or a.due_at is None or submitted_at <= a.due_at:
        return 0
    return math.ceil((submitted_at - a.due_at).total_seconds() / 86400)


def result_of(db: Session, a: Assignment, sub: Submission | None) -> Result:
    if sub is None:
        return Result(status="missing")
    days = 0 if sub.outside_app else late_days(a, sub.submitted_at)
    percent = 0.0 if sub.penalty_waived or sub.outside_app else min(100.0, days * get_float(db, "late_penalty_percent", 10))
    marks = float(sub.marks) if sub.marks is not None else None
    final = None if marks is None else round(max(0.0, marks * (1 - percent / 100)), 2)
    return Result(
        status=sub.status, submitted_at=sub.submitted_at, late_days=days, marks=marks,
        penalty_percent=percent, penalty_waived=sub.penalty_waived, waive_reason=sub.waive_reason,
        final_marks=final, feedback=sub.feedback, outside_app=sub.outside_app,
        returned=sub.returned_at is not None, return_note=sub.return_note,
    )


def is_open(a: Assignment, offering: ClassOffering) -> bool:
    """Can students hand in now?"""
    return (a.published_at is not None and offering.academic_session.status == "current"
            and (a.end_at is None or now() <= a.end_at))


def why_closed(a: Assignment, offering: ClassOffering, sub: Submission | None) -> tuple[int, str] | None:
    """Why this student can't hand in, or change the answer `sub`, now. None = they can."""
    moment = now()
    if offering.academic_session.status != "current":
        return status.HTTP_403_FORBIDDEN, "This session has finished"
    if sub is not None and sub.returned_at is not None:
        return None  # the teacher gave it back: open for this student, also after the end date
    if a.end_at is not None and moment > a.end_at:
        return status.HTTP_403_FORBIDDEN, "Submitting is closed (the end date has passed)"
    if sub is not None:
        if sub.marks is not None:
            return status.HTTP_409_CONFLICT, "Your work is already marked; it can't be changed"
        if a.due_at is not None and moment > a.due_at:
            return status.HTTP_409_CONFLICT, "You can change your answer only until the due date"
    return None


# ---------- output ----------
def person(u: User) -> PersonOut:
    return PersonOut(id=u.id, login_id=u.login_id, full_name=u.full_name, role=u.role, photo_id=u.photo_id)


def file_out(f: StoredFile) -> FileOut:
    return FileOut(id=f.id, name=f.original_name, mime_type=f.mime_type, size_bytes=f.size_bytes)


def reply_out(r: DiscussionReply) -> ReplyOut:
    return ReplyOut(id=r.id, submission_id=r.submission_id, author=person(r.author), body=r.body,
                    created_at=r.created_at, removed=r.deleted_at is not None)


def _submissions(db: Session, a: Assignment) -> list[Submission]:
    return list(db.scalars(select(Submission).where(Submission.assignment_id == a.id)))


def _mine(db: Session, a: Assignment, student: User) -> Submission | None:
    return db.scalar(select(Submission).where(Submission.assignment_id == a.id, Submission.student_id == student.id))


def _posted(db: Session, a: Assignment, student: User) -> bool:
    """Has the student handed in through the app (an outside-app mark is not a post)?"""
    sub = _mine(db, a, student)
    return sub is not None and not sub.outside_app


def assignment_out(db: Session, user: User, a: Assignment, offering: ClassOffering) -> AssignmentOut:
    out = AssignmentOut(
        id=a.id, offering_id=a.class_offering_id, kind=a.kind, week_no=a.week_no, title=a.title,
        description=a.description, max_marks=float(a.max_marks), due_at=a.due_at, end_at=a.end_at,
        published=a.published_at is not None, questions=[q.question_text for q in a.questions],
        now=now(), open=is_open(a, offering), penalty_per_day=get_float(db, "late_penalty_percent", 10),
    )
    if user.role == "student":
        sub = _mine(db, a, user)
        out.mine = result_of(db, a, sub)
        if out.mine.returned:
            out.open = why_closed(a, offering, sub) is None
    else:
        subs = _submissions(db, a)
        out.counts = Counts(
            students=len(roster(db, offering)),
            submitted=len(subs),
            late=sum(1 for s in subs if not s.outside_app and late_days(a, s.submitted_at) > 0),
            graded=sum(1 for s in subs if s.marks is not None),
        )
    return out


def submission_out(db: Session, user: User, sub: Submission, a: Assignment) -> SubmissionOut:
    out = SubmissionOut(
        id=sub.id, assignment_id=a.id, student=person(sub.student), answer_text=sub.answer_text,
        answer_format=json.loads(sub.answer_format) if sub.answer_format else None,
        files=[file_out(f) for f in sub.files], result=result_of(db, a, sub),
    )
    if user.id == sub.student_id:
        out.can_change = why_closed(a, db.get(ClassOffering, a.class_offering_id), sub) is None
        out.versions = [
            VersionOut(id=v.id, answer_text=v.answer_text, files=[file_out(f) for f in v.files],
                       answer_format=json.loads(v.answer_format) if v.answer_format else None, submitted_at=v.submitted_at)
            for v in db.scalars(select(SubmissionVersion).where(SubmissionVersion.submission_id == sub.id)
                                .order_by(SubmissionVersion.id.desc()))]
    if user.role != "student" and sub.corrected_by:
        out.result.correction = correction(db, user, db.get(ClassOffering, a.class_offering_id), sub.corrected_by)
    if a.kind == "discussion":
        # my own reply that I removed is still shown to me, so that I can put it back
        out.replies = [reply_out(r) for r in sub.replies if r.deleted_at is None or r.author_id == r.deleted_by == user.id]
        if user.role != "student":  # for marking the DQ: what this student wrote to classmates
            written = db.scalars(
                select(DiscussionReply)
                .join(Submission, Submission.id == DiscussionReply.submission_id)
                .where(Submission.assignment_id == a.id, DiscussionReply.author_id == sub.student_id,
                       DiscussionReply.deleted_at.is_(None))
                .order_by(DiscussionReply.id)
            )
            out.replies_written = [reply_out(r) for r in written]
    return out


def rules(db: Session) -> RulesOut:
    return RulesOut(
        assignments_per_week=get_int(db, "assignments_per_week", 1),
        dq_per_week_min=get_int(db, "dq_per_week_min", 2),
        dq_per_week_max=get_int(db, "dq_per_week_max", 3),
        late_penalty_percent=get_float(db, "late_penalty_percent", 10),
        late_days=get_int(db, "late_days", 3),
    )


# ---------- teachers / admin: create, change, publish, delete ----------
def list_for_class(db: Session, user: User, offering: ClassOffering) -> list[AssignmentOut]:
    stmt = select(Assignment).where(Assignment.class_offering_id == offering.id)
    if user.role == "student":
        stmt = stmt.where(Assignment.published_at.is_not(None))
    items = db.scalars(stmt.order_by(Assignment.week_no, Assignment.kind, Assignment.id)).all()
    return [assignment_out(db, user, a, offering) for a in items]


def _apply(db: Session, a: Assignment, body: AssignmentIn, offering: ClassOffering) -> None:
    weeks = offering.academic_session.weeks
    if body.week_no > weeks:
        raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT, f"This session has {weeks} weeks")
    due, end = to_utc(body.due_at), to_utc(body.end_at)
    if due and not end:
        end = due + timedelta(days=get_int(db, "late_days", 3))
    a.kind, a.week_no, a.title, a.description = body.kind, body.week_no, body.title, body.description
    a.max_marks, a.due_at, a.end_at = body.max_marks, due, end
    texts, there = [q.strip() for q in body.questions], list(a.questions)
    for q, words in zip(there, texts, strict=False):  # the rows stay, so the history shows only what is different
        q.question_text = words
    a.questions = there[:len(texts)] + [
        AssignmentQuestion(order_no=i + 1, question_text=texts[i]) for i in range(len(there), len(texts))]


def create(db: Session, user: User, offering: ClassOffering, body: AssignmentIn) -> Assignment:
    require_staff_can_change(user, offering)
    a = Assignment(class_offering_id=offering.id, created_by=user.id)
    _apply(db, a, body, offering)
    a.published_at = now() if body.publish else None
    db.add(a)
    db.commit()
    return a


def update(db: Session, user: User, a: Assignment, offering: ClassOffering, body: AssignmentUpdate) -> Assignment:
    require_staff_can_change(user, offering)
    subs = _submissions(db, a)
    given = [s.marks for s in subs if s.marks is not None]
    if given and body.max_marks < max(given):
        raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT,
                     f"Max marks can't be lower than a mark already given ({max(given):g})")
    if subs and body.kind != a.kind:
        raise _error(status.HTTP_409_CONFLICT, "Students have answered: it can't change between assignment and DQ")
    _apply(db, a, body, offering)
    if body.publish is not None:
        _set_published(a, body.publish, has_submissions=bool(subs))
    db.commit()
    return a


def _set_published(a: Assignment, publish: bool, *, has_submissions: bool) -> None:
    if publish and a.published_at is None:
        a.published_at = now()
    elif not publish and a.published_at is not None:
        if has_submissions:
            raise _error(status.HTTP_409_CONFLICT, "Students have answered: it can't go back to draft")
        a.published_at = None


def set_published(db: Session, user: User, a: Assignment, offering: ClassOffering, publish: bool) -> Assignment:
    require_staff_can_change(user, offering)
    _set_published(a, publish, has_submissions=bool(_submissions(db, a)))
    db.commit()
    return a


def delete(db: Session, user: User, a: Assignment, offering: ClassOffering) -> None:
    require_staff_can_change(user, offering)
    if _submissions(db, a):
        raise _error(status.HTTP_409_CONFLICT, "Students have answered: it can't be deleted")
    db.delete(a)
    db.commit()


# ---------- teachers / admin: submissions and marking ----------
def roster_rows(db: Session, user: User, a: Assignment, offering: ClassOffering) -> list[RosterRow]:
    subs = {s.student_id: s for s in _submissions(db, a)}
    current = roster(db, offering)
    known = {u.id for u in current}
    left = [s.student for sid, s in subs.items() if sid not in known]
    people = [(u, True) for u in current] + [(u, False) for u in sorted(left, key=lambda u: u.login_id)]
    rows = []
    for u, enrolled in people:
        sub = subs.get(u.id)
        result = result_of(db, a, sub)
        result.correction = correction(db, user, offering, sub.corrected_by if sub else None)
        rows.append(RosterRow(student=person(u), enrolled=enrolled, study_status=study_status(u), submission_id=sub.id if sub else None, result=result))
    return rows


def grade(db: Session, user: User, sub: Submission, a: Assignment, offering: ClassOffering, body: GradeIn) -> Submission:
    require_staff_can_change(user, offering)
    if body.marks > a.max_marks:
        raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Marks can't be more than {a.max_marks:g}")
    new = {"marks": body.marks, "feedback": (body.feedback or "").strip() or None, "penalty_waived": body.waive_penalty,
           "waive_reason": body.waive_reason.strip() if body.waive_penalty else None}
    if all(getattr(sub, name) == value for name, value in new.items()):
        return sub  # nothing changed
    refuse_if_locked(db, user, offering, sub.corrected_by, f"the mark of {sub.student.full_name}")
    for name, value in new.items():
        setattr(sub, name, value)
    sub.corrected_by = corrector(db, user, offering)
    sub.waived_by = user.id if body.waive_penalty else None
    sub.returned_at = sub.returned_by = sub.return_note = None  # marked: it does not wait for the student any more
    sub.status = "graded"
    sub.graded_by = user.id
    sub.graded_at = now()
    db.commit()
    return sub


def grade_student(db: Session, user: User, a: Assignment, offering: ClassOffering, student_id: int,
                  body: GradeIn) -> Submission:
    """Mark one student from the class list. If they handed in nothing in the app, the mark is
    for work sent outside the app (no late penalty)."""
    require_staff_can_change(user, offering)
    if student_id not in {u.id for u in roster(db, offering)}:
        raise _error(status.HTTP_404_NOT_FOUND, "This student is not in the class")
    sub = db.scalar(select(Submission).where(Submission.assignment_id == a.id, Submission.student_id == student_id))
    if sub is None:
        if a.published_at is None:
            raise _error(status.HTTP_409_CONFLICT, "Publish it first")
        sub = Submission(assignment_id=a.id, student_id=student_id, outside_app=True, submitted_at=now(),
                         status="graded")
        db.add(sub)
        db.flush()
        body = body.model_copy(update={"waive_penalty": False, "waive_reason": None})
    return grade(db, user, sub, a, offering, body)


def clear_outside_mark(db: Session, user: User, a: Assignment, offering: ClassOffering, student_id: int) -> None:
    """Remove a mark typed for outside work (the student shows blank again)."""
    require_staff_can_change(user, offering)
    sub = db.scalar(select(Submission).where(Submission.assignment_id == a.id, Submission.student_id == student_id))
    if sub is None or not sub.outside_app:
        raise _error(status.HTTP_404_NOT_FOUND, "There is no outside-app mark to remove")
    refuse_if_locked(db, user, offering, sub.corrected_by, f"the mark of {sub.student.full_name}")
    db.delete(sub)
    db.commit()


def give_back(db: Session, user: User, sub: Submission, a: Assignment, offering: ClassOffering, note: str | None) -> Submission:
    """The student can hand in again, also after the end date. A mark is taken away (Change history can bring it back)."""
    require_staff_can_change(user, offering)
    if offering.academic_session.status != "current":
        raise _error(status.HTTP_409_CONFLICT, "This session has finished, so the student can't hand in again")
    if sub.outside_app:
        raise _error(status.HTTP_409_CONFLICT, "This student handed in nothing here, so there is nothing to give back")
    if sub.returned_at is not None:
        raise _error(status.HTTP_409_CONFLICT, "This work was already given back")
    refuse_if_locked(db, user, offering, sub.corrected_by, f"the mark of {sub.student.full_name}")
    sub.marks = sub.feedback = sub.waive_reason = sub.waived_by = sub.graded_by = sub.graded_at = sub.corrected_by = None
    sub.penalty_waived = False
    sub.status = "late" if late_days(a, sub.submitted_at) > 0 else "submitted"
    sub.returned_at, sub.returned_by, sub.return_note = now(), user.id, (note or "").strip() or None
    db.commit()
    return sub


# ---------- students: hand in ----------
def _keep_version(db: Session, sub: Submission) -> None:
    """What is handed in now becomes an earlier version. (Changes up to now, like a mark, belong to that version.)"""
    db.add(SubmissionVersion(
        submission_id=sub.id, answer_text=sub.answer_text, answer_format=sub.answer_format, submitted_at=sub.submitted_at,
        files=list(sub.files), last_change_id=db.scalar(select(func.max(ChangeRow.change_id)).where(
            ChangeRow.table_name == "submissions", ChangeRow.row_key == str(sub.id)))))


def _put_answer(sub: Submission, a: Assignment, text: str | None, formatted: str | None, files: list[StoredFile]) -> None:
    sub.answer_text, sub.answer_format, sub.files = text, formatted, files
    sub.submitted_at = now()
    sub.status = "late" if late_days(a, sub.submitted_at) > 0 else "submitted"
    sub.returned_at = sub.returned_by = sub.return_note = None


def save_file(user: User, upload: UploadFile, limit: int | None = None) -> StoredFile:
    settings = get_settings()
    limit = limit or settings.max_upload_bytes
    name = Path(upload.filename or "file").name
    ext = Path(name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT,
                     f"{name}: this kind of file is not allowed (use PDF, Word, PowerPoint, Excel, text, photos or zip)")
    data = upload.file.read(limit + 1)
    if len(data) > limit:
        raise _error(status.HTTP_413_CONTENT_TOO_LARGE, f"{name} is bigger than {limit // (1024 * 1024)} MB")
    if not data:
        raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT, f"{name} is empty")
    if not content_matches(ext, data):
        raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT,
                     f"{name} does not look like a real {ext[1:].upper()} file. Save it again and retry.")
    stamp = now()
    relative = Path(f"{stamp:%Y}") / f"{stamp:%m}" / f"{uuid.uuid4().hex}{ext}"
    target = settings.upload_dir / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    mime = MIME_TYPES[ext]
    return StoredFile(uploaded_by=user.id, storage_path=relative.as_posix(), original_name=name[:255],
                      mime_type=mime[:100], size_bytes=len(data))


def read_word_file(upload: UploadFile) -> list[dict]:
    """The text of a .docx with its formatting, for the answer box. The file itself is not kept."""
    limit = get_settings().max_upload_bytes
    data = upload.file.read(limit + 1)
    if len(data) > limit:
        raise _error(status.HTTP_413_CONTENT_TOO_LARGE, "The Word file is bigger than 10 MB")
    if (upload.filename or "").lower().endswith(".doc"):
        raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT,
                     "This is an old .doc file. In Word choose Save As > Word Document (.docx)")
    try:
        text, formatted = rich_text.clean(json.dumps(word_file.read_docx(data)))
    except (word_file.NotWord, rich_text.BadFormat) as e:
        raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from None
    if not text:
        raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT, "There is no text in this Word file")
    return json.loads(formatted) if formatted else [{"insert": text + "\n"}]


def hand_in(db: Session, student: User, a: Assignment, offering: ClassOffering, answer_text: str | None,
            uploads: list[UploadFile], keep_file_ids: list[int], answer_format: str | None = None) -> Submission:
    sub = _mine(db, a, student)
    if why := why_closed(a, offering, sub):
        raise _error(*why)

    text, formatted = (answer_text or "").strip() or None, None
    if answer_format:
        try:
            words, formatted = rich_text.clean(answer_format)
        except rich_text.BadFormat as e:
            raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from None
        text = words or None  # always the words of the formatted answer, so the two can't differ
    kept = [f for f in (sub.files if sub else []) if f.id in set(keep_file_ids)]
    if len(kept) + len(uploads) > MAX_FILES:
        raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT, f"At most {MAX_FILES} files")
    if text is None and not kept and not uploads:
        raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT, "Write an answer or attach a file")
    if a.kind == "discussion" and text is None:
        raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT, "A DQ needs a written answer")
    if text and len(text) > 50000:
        raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT, "The answer is too long (50 000 characters at most)")

    new_files = [save_file(student, u) for u in uploads]
    before = list(sub.files) if sub else []
    if sub is None:
        sub = Submission(assignment_id=a.id, student_id=student.id)
        db.add(sub)
    elif new_files or len(kept) < len(before) or (text, formatted) != (sub.answer_text, sub.answer_format):
        _keep_version(db, sub)
    _put_answer(sub, a, text, formatted, kept + new_files)
    note_use(db, [f.id for f in before])
    db.commit()
    db.refresh(sub)
    return sub


def put_version_back(db: Session, student: User, a: Assignment, offering: ClassOffering, version_id: int) -> Submission:
    """The earlier version is handed in now, and what was handed in becomes an earlier version."""
    sub = _mine(db, a, student)
    version = db.get(SubmissionVersion, version_id)
    if sub is None or version is None or version.submission_id != sub.id:
        raise _error(status.HTTP_404_NOT_FOUND, "This version is not there any more")
    if why := why_closed(a, offering, sub):
        raise _error(*why)
    files = list(version.files)
    changed = [f.id for f in [*sub.files, *files]]
    _keep_version(db, sub)
    _put_answer(sub, a, version.answer_text, version.answer_format, files)
    db.delete(version)
    note_use(db, changed)
    db.commit()
    db.refresh(sub)
    return sub


# ---------- DQ forum ----------
def forum(db: Session, user: User, a: Assignment) -> list[SubmissionOut]:
    if a.kind != "discussion":
        raise _error(status.HTTP_404_NOT_FOUND, "This is not a DQ")
    if user.role == "student" and not _posted(db, a, user):
        raise _error(status.HTTP_403_FORBIDDEN, "Post your answer first to see your classmates' answers")
    posts = sorted((s for s in _submissions(db, a) if not s.outside_app), key=lambda s: s.submitted_at)
    out = []
    for s in posts:
        item = submission_out(db, user, s, a)
        if user.role == "student" and s.student_id != user.id:
            item.result = Result(status=s.status if s.status != "graded" else "submitted",
                                 submitted_at=s.submitted_at)  # classmates' marks stay private
        out.append(item)
    return out


def add_reply(db: Session, user: User, sub: Submission, a: Assignment, offering: ClassOffering, body: str) -> DiscussionReply:
    if a.kind != "discussion":
        raise _error(status.HTTP_404_NOT_FOUND, "This is not a DQ")
    if user.role == "student":
        if not _posted(db, a, user):
            raise _error(status.HTTP_403_FORBIDDEN, "Post your answer first")
        if not is_open(a, offering):
            raise _error(status.HTTP_403_FORBIDDEN, "This DQ is closed")
    else:
        require_staff_can_change(user, offering)
    reply = DiscussionReply(submission_id=sub.id, author_id=user.id, body=body.strip())
    db.add(reply)
    db.commit()
    db.refresh(reply)
    return reply


def delete_reply(db: Session, user: User, reply_id: int) -> None:
    reply = db.get(DiscussionReply, reply_id)
    if reply is None or reply.deleted_at is not None:
        raise _error(status.HTTP_404_NOT_FOUND, "Reply not found")
    sub = db.get(Submission, reply.submission_id)
    _, offering = get_assignment(db, user, sub.assignment_id)  # 403 if not your class
    if reply.author_id != user.id:
        if user.role == "student":
            raise _error(status.HTTP_403_FORBIDDEN, "You can only remove your own replies")
        require_staff_can_change(user, offering)
    reply.deleted_at, reply.deleted_by = now(), user.id
    db.commit()


def put_reply_back(db: Session, user: User, reply_id: int) -> DiscussionReply:
    """Only by the person who removed it."""
    reply = db.get(DiscussionReply, reply_id)
    if reply is None:
        raise _error(status.HTTP_404_NOT_FOUND, "Reply not found")
    a, offering = get_assignment(db, user, db.get(Submission, reply.submission_id).assignment_id)  # 403 if not your class
    if reply.deleted_at is None:
        return reply
    if reply.deleted_by != user.id:
        raise _error(status.HTTP_403_FORBIDDEN, "Only the person who removed this reply can put it back")
    if user.role != "student":
        require_staff_can_change(user, offering)
    elif not is_open(a, offering):
        raise _error(status.HTTP_403_FORBIDDEN, "This DQ is closed")
    reply.deleted_at = reply.deleted_by = None
    db.commit()
    return reply


# ---------- downloading a file ----------
def readable_file(db: Session, user: User, file_id: int) -> tuple[StoredFile, Path]:
    """The uploader, teachers/admin of the class, (DQ) classmates who have posted, and
    (announcements, resources) anyone in the class the file was sent or added to."""
    f = db.get(StoredFile, file_id)
    # the papers of an applicant have their own address (services/applications.py): not even the admin opens them here
    if f is None or db.scalar(select(ApplicantDocument.id).where(ApplicantDocument.file_id == file_id).limit(1)) is not None:
        raise _error(status.HTTP_404_NOT_FOUND, "File not found")
    allowed = is_admin(user) or f.uploaded_by == user.id
    if not allowed:
        subs = db.scalars(select(Submission).where(Submission.files.any(StoredFile.id == f.id))).all()
        for sub in subs:
            try:
                a, _ = get_assignment(db, user, sub.assignment_id, SEE)
            except HTTPException:
                continue
            if user.role == "teacher" or (a.kind == "discussion" and _posted(db, a, user)):
                allowed = True
                break
    if not allowed:
        from app.services.announcements import chat_file_readable  # (here to avoid a circular import)

        from app.services.notices import file_readable as notice_file_readable
        from app.services.resources import resource_file_readable

        allowed = (chat_file_readable(db, user, f.id) or resource_file_readable(db, user, f.id)
                   or notice_file_readable(db, user, f.id))
    if not allowed:
        raise _error(status.HTTP_403_FORBIDDEN, "You do not have access to this file")
    path = get_settings().upload_dir / f.storage_path
    if not path.is_file():
        raise _error(status.HTTP_404_NOT_FOUND, "The file is missing on the server")
    return f, path


"""The page Applications (Stage 14): papers and details of a person, then accept or refuse.

The papers are private. Only the Admission department and the founder open them, each on its own address here; the
address of all other files (/files/...) says "not found" for them, also to the admin.

Way back: a removed file can be put back, a tick can be taken away, and an answer is taken back with a reason.
"""
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.database import utcnow
from app.core.student_fields import DETAILS
from app.models import Applicant, ApplicantDocument, DocumentKind, StoredFile, User
from app.schemas.applicants import ApplicantFile, ApplicationIn, ApplicationOut, ApplicationRow, ApplicationsOut, PaperOut, ApplicantIn
from app.services import applicants as all_people
from app.services import attendance, change_log, student_details
from app.services.applicants import ACCEPTED, APPLIED, AT_ADMISSION, COLUMNS, REFUSED, conflict, error, notes_of, person_name, started, with_section, wrong
from app.services.assignments import save_file

HERE = Applicant.status.in_(AT_ADMISSION)
FILES = {".pdf", ".jpg", ".jpeg", ".png"}  # all of them open in the browser
MAX_FILES = 6  # of one paper


# ---------- reading ----------
def _there(a: Applicant) -> list[ApplicantDocument]:
    return [d for d in a.documents if d.removed_at is None and d.file is not None]


def _papers(db: Session, a: Applicant, needed: list[DocumentKind]) -> list[PaperOut]:
    by: dict[int, list[ApplicantDocument]] = {}
    for d in _there(a):
        by.setdefault(d.kind_id, []).append(d)
    extra = {d.kind_id: d.kind for d in _there(a) if d.kind_id not in {k.id for k in needed}}
    return [PaperOut(kind_id=k.id, name=k.name, needed=k.id not in extra, right=k.id in by and all(d.is_right for d in by[k.id]),
                     files=[_file(db, d) for d in by.get(k.id, ())]) for k in (*needed, *extra.values())]


def _file(db: Session, d: ApplicantDocument) -> ApplicantFile:
    return ApplicantFile(id=d.id, name=d.file.original_name, mime_type=d.file.mime_type, size_bytes=d.file.size_bytes, right=d.is_right,
                         checked_by=person_name(db, d.checked_by) if d.is_right else None, removed_at=d.removed_at)


def _row(a: Applicant, needed: list[DocumentKind]) -> ApplicationRow:
    marks: dict[int, list[bool]] = {}
    for d in _there(a):
        marks.setdefault(d.kind_id, []).append(d.is_right)
    return ApplicationRow(
        id=a.id, full_name=a.full_name, program=a.program.code, applied_at=a.applied_at, status=a.status,
        missing=sum(k.id not in marks for k in needed), unchecked=sum(k.id in marks and not all(marks[k.id]) for k in needed),
        papers_asked=a.papers_asked_at is not None)


def _detail(a: Applicant, key: str) -> str | None:
    return getattr(a, COLUMNS[key]) if key in COLUMNS else a.details.get(key)


def one(db: Session, applicant_id: int) -> ApplicationOut:
    a = db.scalar(select(Applicant).where(Applicant.id == applicant_id, HERE).execution_options(populate_existing=True))
    if a is None:
        raise error(404, "Person not found")
    needed = all_people.kinds(db)
    gone = [d for d in a.documents if d.removed_at is not None and d.file is not None]
    return ApplicationOut(
        **_row(a, needed).model_dump(), program_id=a.program_id, phone=a.phone, asked_on=a.asked_on,
        academic_session_id=a.academic_session_id, session=a.session.name if a.session else None, wish=a.wish, direct=a.direct,
        notes=notes_of(a), papers=_papers(db, a, needed), removed=[_file(db, d) for d in gone], removed_from={d.id: d.kind.name for d in gone},
        details=student_details.groups_of(lambda key: _detail(a, key)), answer=a.answer, answered_by=person_name(db, a.answered_by),
        answered_at=a.answered_at, can_delete=a.direct and a.status == APPLIED and not started(a), is_student=a.student_id is not None)


def page(db: Session, show: str, search: str | None, session_id: int | None, program_id: int | None, limit: int, offset: int) -> ApplicationsOut:
    narrow = all_people.chosen(session_id, program_id)
    steps = all_people.steps(db, narrow)
    state = {"waiting": APPLIED, "accepted": ACCEPTED, "refused": REFUSED}[show]
    where = [Applicant.status == state, *narrow, *all_people.found(search)]
    order = [Applicant.applied_at, Applicant.id] if show == "waiting" else [Applicant.answered_at.desc(), Applicant.id.desc()]
    needed = all_people.kinds(db)
    rows = db.scalars(select(Applicant).where(*where).options(selectinload(Applicant.documents)).order_by(*order).limit(limit).offset(offset))
    return ApplicationsOut(
        waiting=steps.waiting, accepted=steps.accepted, refused=steps.refused, steps=steps, applications=[_row(a, needed) for a in rows],
        total=db.scalar(select(func.count()).select_from(Applicant).where(*where)))


# ---------- the person ----------
def _get(db: Session, applicant_id: int, *states: str) -> Applicant:
    a = all_people.locked(db, applicant_id, HERE)
    if a.status not in states:
        raise conflict(f"{a.full_name} was {a.status} already. Take the answer back first" if a.status != APPLIED
                       else f"{a.full_name} has no answer yet")
    return a


def add(db: Session, actor: User, body: ApplicantIn) -> int:
    """Somebody who comes directly to admission, without an inquiry."""
    a = Applicant(status=APPLIED, direct=True, asked_on=attendance.today(), applied_at=utcnow(), details={}, created_by=actor.id)
    with db.no_autoflush:
        all_people.put_person(db, a, body)
    db.add(a)
    db.commit()
    return a.id


class _Known:
    """What is saved now, for the check that a province and a district fit together."""

    def __init__(self, a: Applicant):
        self.a = a

    def __getattr__(self, key: str):
        return _detail(self.a, key) if key in DETAILS else None


def change(db: Session, applicant_id: int, body: ApplicationIn) -> None:
    """The form of the details. The same rules as for a student, because later it becomes the record of the student."""
    a = _get(db, applicant_id, APPLIED, ACCEPTED)
    if a.student_id is not None:
        raise conflict(f"{a.full_name} is a student now. The admin changes the details in the record of the student")
    values, problems = student_details.clean(body.details, _Known(a))
    if problems:
        raise wrong("; ".join(problems))
    parts = [a.details.get(k) for k in ("first_name", "middle_name", "last_name")]
    with db.no_autoflush:
        all_people.check_choices(db, a, body.program_id, body.academic_session_id)
        if "phone" in values:
            if not values["phone"]:
                raise wrong("The phone number can’t be empty")
            all_people.set_phone(db, a, values["phone"], True)
    for key in COLUMNS.keys() - {"phone"} & values.keys():
        setattr(a, COLUMNS[key], values[key])
    details = {k: v for k, v in a.details.items() if k not in values}
    details |= {k: text for k, v in values.items() if k not in COLUMNS and (text := student_details.text_of(v)) is not None}
    if details != a.details:
        a.details = details
    a.wish = body.wish or None
    now = [details.get(k) for k in ("first_name", "middle_name", "last_name")]
    if body.full_name != a.full_name:
        a.full_name = body.full_name
    elif now != parts and now[0] and now[2]:  # the name follows its parts, unless it was typed just now
        a.full_name = " ".join(x for x in now if x)
    db.commit()


def delete(db: Session, applicant_id: int) -> None:
    a = _get(db, applicant_id, APPLIED)
    if not a.direct:
        raise conflict("This person came from Inquiry. Inquiry can take the application back, or you refuse it")
    if started(a):
        raise conflict("There is work in this application already. Refuse it instead")
    db.delete(a)
    db.commit()


# ---------- the papers ----------
def add_file(db: Session, actor: User, applicant_id: int, kind_id: int, upload: UploadFile) -> None:
    if Path(upload.filename or "").suffix.lower() not in FILES:
        raise wrong("Add a PDF or a photo (JPG or PNG)")
    a = _get(db, applicant_id, APPLIED)
    kind = db.get(DocumentKind, kind_id)
    if kind is None or not kind.is_active:
        raise conflict("This document is not in the list any more. Open the page again")
    if sum(d.kind_id == kind_id for d in _there(a)) >= MAX_FILES:
        raise conflict(f"One document can have at most {MAX_FILES} files. Remove one first")
    db.add(ApplicantDocument(applicant_id=a.id, kind_id=kind_id, file=save_file(actor, upload), is_right=False))
    db.commit()


def _document(db: Session, applicant_id: int, document_id: int, removed: bool) -> ApplicantDocument:
    _get(db, applicant_id, APPLIED)
    d = db.get(ApplicantDocument, document_id)
    if d is None or d.applicant_id != applicant_id or d.file is None or (d.removed_at is not None) != removed:
        raise error(404, "File not found")
    return d


def tick(db: Session, actor: User, applicant_id: int, document_id: int, right: bool) -> None:
    d = _document(db, applicant_id, document_id, removed=False)
    if d.is_right != right:
        d.is_right, d.checked_by, d.checked_at = right, actor.id, utcnow()
    db.commit()


def remove_file(db: Session, applicant_id: int, document_id: int) -> None:
    d = _document(db, applicant_id, document_id, removed=False)
    d.removed_at, d.is_right = utcnow(), False
    all_people.files.note_use(db, [d.file_id])
    db.commit()


def put_back(db: Session, applicant_id: int, document_id: int) -> None:
    d = _document(db, applicant_id, document_id, removed=True)
    d.removed_at = None
    all_people.files.note_use(db, [d.file_id])
    db.commit()


def file_of(db: Session, applicant_id: int, document_id: int) -> tuple[StoredFile, Path]:
    d = db.scalar(select(ApplicantDocument).join(Applicant, Applicant.id == ApplicantDocument.applicant_id).where(
        ApplicantDocument.id == document_id, Applicant.id == applicant_id, HERE))
    path = get_settings().upload_dir / d.file.storage_path if d is not None and d.file is not None else None
    if path is None or not path.is_file():
        raise error(404, "File not found")
    return d.file, path


# ---------- the answer ----------
def ask_papers(db: Session, applicant_id: int, asked: bool) -> None:
    """Only a mark: somebody of admission calls the person."""
    a = _get(db, applicant_id, APPLIED)
    a.papers_asked_at = utcnow() if asked else None
    db.commit()


def _answer(actor: User, a: Applicant, state: str, reason: str | None) -> None:
    a.status, a.answer, a.answered_by, a.answered_at = state, reason, actor.id, utcnow()


def accept(db: Session, actor: User, applicant_id: int) -> None:
    a = _get(db, applicant_id, APPLIED)
    if open_ := [p.name for p in _papers(db, a, all_people.kinds(db)) if p.needed and not p.right]:
        raise conflict(f"Not checked yet: {', '.join(open_)}")
    _answer(actor, a, ACCEPTED, None)
    db.commit()


def refuse(db: Session, actor: User, applicant_id: int, reason: str) -> None:
    a = _get(db, applicant_id, APPLIED)
    _answer(actor, a, REFUSED, reason)
    change_log.describe(db, reason=reason)
    all_people.file_visible(db, a)
    db.commit()


def undo(db: Session, actor: User, applicant_id: int, reason: str) -> None:
    a = _get(db, applicant_id, ACCEPTED, REFUSED)
    if a.student_id is not None:
        raise with_section(a)
    _answer(actor, a, APPLIED, reason)
    change_log.describe(db, reason=reason)
    all_people.file_visible(db, a)
    db.commit()

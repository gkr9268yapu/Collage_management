"""A person on the way to the college (Stage 14): what the pages Inquiries and Applications share.

One person is one row, from the first question to the answer:

  asked --> applied --> accepted      inquiries.py: asked, not coming, send to admission
    |           |                     applications.py: papers, details, accept, refuse
  not coming  refused                 part 2: section and login

Who may do what stands in core/deps.py: the Inquiry department, the Admission department, and the founder only to look.
"""
from collections.abc import Iterable


from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core import nepal
from app.models import AcademicSession, Applicant, ApplicantDocument, DocumentKind, Program, StudentProfile, User
from app.schemas.applicants import (
    ApplicantChoices,
    ApplicantIn,
    DocumentKindIn,
    DocumentKindOut,
    NoteOut,
    SessionChoice,
    StepsOut,
)
from app.schemas.common import ProgramBrief
from app.services import attendance, files, student_details

ASKED, NOT_COMING, APPLIED, ACCEPTED, REFUSED = "asked", "not_coming", "applied", "accepted", "refused"
AT_ADMISSION = (APPLIED, ACCEPTED, REFUSED)
# details of the student that are kept in the row itself, because both pages use them
COLUMNS = {"phone": "phone", "gender": "gender", "permanent_province": "province", "permanent_district": "district"}


def error(code: int, message: str) -> HTTPException:
    return HTTPException(code, message)


def conflict(message: str) -> HTTPException:
    return error(status.HTTP_409_CONFLICT, message)


def wrong(message: str) -> HTTPException:
    return error(status.HTTP_422_UNPROCESSABLE_CONTENT, message)


def locked(db: Session, applicant_id: int, *where) -> Applicant:
    """The person, for a change: two people of the office can't answer at the same moment."""
    a = db.scalar(select(Applicant).where(Applicant.id == applicant_id, *where)
                  .with_for_update(of=Applicant).execution_options(populate_existing=True))
    if a is None:
        raise error(status.HTTP_404_NOT_FOUND, "Person not found")
    return a


# ---------- the phone number ----------
def phone_key(phone: str) -> str:
    """"+977 984-1000111" and "9841000111" are the same number."""
    digits = "".join(ch for ch in phone if ch.isdigit())
    return digits.removeprefix("00").removeprefix("977") if len(digits) > 10 else digits


def set_phone(db: Session, a: Applicant, phone: str, same_ok: bool) -> None:
    key = phone_key(phone)
    if len(key) < 5:
        raise wrong("This is not a phone number")
    if not same_ok and key != a.phone_key:
        same = db.scalar(select(Applicant).where(Applicant.phone_key == key, Applicant.id != (a.id or 0)).order_by(Applicant.id).limit(1))
        if same is not None:
            raise conflict(f"{same.full_name} ({same.program.code}) has the same phone number")
    a.phone, a.phone_key = phone, key


# ---------- the person ----------
def check_choices(db: Session, a: Applicant, program_id: int, session_id: int | None) -> None:
    """What is saved already may stay, also when the program was turned off or the session is over by now."""
    if program_id != a.program_id:
        program = db.get(Program, program_id)
        if program is None or not program.is_active:
            raise wrong("Program not found")
        a.program = program
    if session_id != a.academic_session_id:
        session = db.get(AcademicSession, session_id) if session_id is not None else None
        if session_id is not None and (session is None or session.status == "completed"):
            raise wrong("Choose a session that is not over")
        a.session = session


def put_person(db: Session, a: Applicant, body: ApplicantIn) -> None:
    values, problems = student_details.clean({"gender": body.gender, "permanent_province": body.province, "permanent_district": body.district})
    if problems:
        raise wrong("; ".join(problems))
    a.full_name, a.wish = body.full_name, body.wish or None
    for key, value in values.items():
        setattr(a, COLUMNS[key], value)
    check_choices(db, a, body.program_id, body.academic_session_id)
    set_phone(db, a, body.phone, body.same_phone_ok)


def notes_of(a: Applicant) -> list[NoteOut]:
    return [NoteOut(id=n.id, text=n.body, by=n.writer.full_name, at=n.written_at) for n in a.notes]


def place_of(a: Applicant) -> str | None:
    return ", ".join(x for x in (a.district, a.province) if x) or None


def with_section(a: Applicant) -> HTTPException:
    return conflict(f"The admin chose a section for {a.full_name} already. The admin puts the student back in the list first")


def started(a: Applicant) -> bool:
    """Has admission done something with this application? Then it can't be taken back or deleted any more."""
    return bool(a.documents or a.details or a.papers_asked_at or a.answered_at)


# ---------- what the forms need ----------
def choices(db: Session) -> ApplicantChoices:
    used = select(Applicant.academic_session_id).where(Applicant.academic_session_id.is_not(None))
    sessions = list(db.scalars(select(AcademicSession).where(or_(AcademicSession.status != "completed", AcademicSession.id.in_(used)))
                               .order_by(AcademicSession.start_date.desc())))
    coming = [s for s in sessions if s.status == "planned" and s.start_date > attendance.today()]
    return ApplicantChoices(
        programs=[ProgramBrief.model_validate(p) for p in db.scalars(select(Program).where(Program.is_active.is_(True)).order_by(Program.code))],
        sessions=[SessionChoice(id=s.id, name=s.name, open=s.status != "completed") for s in sessions],
        next_session_id=coming[-1].id if coming else None,
        provinces={p: list(ds) for p, ds in nepal.PROVINCES.items()})


# ---------- lists and numbers ----------
def chosen(session_id: int | None, program_id: int | None) -> list:
    return [*([Applicant.academic_session_id == session_id] if session_id is not None else []),
            *([Applicant.program_id == program_id] if program_id is not None else [])]


def found(search: str | None) -> list:
    """By name or phone number."""
    text = (search or "").strip()
    if not text:
        return []
    key = phone_key(text)
    return [or_(Applicant.full_name.contains(text, autoescape=True), *([Applicant.phone_key.contains(key)] if len(key) > 2 else []))]


def steps(db: Session, where: Iterable) -> StepsOut:
    n = dict(db.execute(select(Applicant.status, func.count()).where(*where).group_by(Applicant.status)).tuples().all())
    direct = db.scalar(select(func.count()).select_from(Applicant).where(Applicant.direct.is_(True), *where))
    has = select(func.count()).select_from(Applicant).join(StudentProfile, StudentProfile.user_id == Applicant.student_id)
    no_login = db.scalar(has.where(StudentProfile.no_login.is_(True), *where))
    enrolled = db.scalar(has.where(StudentProfile.no_login.is_(False), *where))
    return StepsOut(asked=sum(n.values()), direct=direct, open=n.get(ASKED, 0), not_coming=n.get(NOT_COMING, 0),
                    applied=sum(n.get(s, 0) for s in AT_ADMISSION), waiting=n.get(APPLIED, 0), refused=n.get(REFUSED, 0),
                    accepted=n.get(ACCEPTED, 0), no_section=n.get(ACCEPTED, 0) - no_login - enrolled, no_login=no_login, enrolled=enrolled)


# ---------- the papers ----------
def kinds(db: Session) -> list[DocumentKind]:
    return list(db.scalars(select(DocumentKind).where(DocumentKind.is_active.is_(True)).order_by(DocumentKind.sort_order, DocumentKind.id)))


def kinds_out(db: Session) -> list[DocumentKindOut]:
    return [DocumentKindOut.model_validate(k) for k in kinds(db)]


def save_kinds(db: Session, wanted: list[DocumentKindIn]) -> None:
    """The whole list in its order. A paper that has files is only taken off the list, so no file is lost."""
    names = [k.name.casefold() for k in wanted]
    if len(set(names)) != len(names):
        raise wrong("The same document is in the list twice")
    old = {k.id: k for k in db.scalars(select(DocumentKind).with_for_update())}
    ids = [k.id for k in wanted if k.id is not None]
    if len(set(ids)) != len(ids) or any(i not in old for i in ids):
        raise conflict("Somebody changed this list meanwhile. Open the page again")
    off = {k.name.casefold(): k for k in old.values() if not k.is_active and k.id not in ids}
    keep = set()
    for i, want in enumerate(wanted, 1):
        kind = old[want.id] if want.id is not None else off.get(want.name.casefold())
        if kind is None:
            db.add(DocumentKind(name=want.name, sort_order=i, is_active=True))
            continue
        kind.name, kind.sort_order, kind.is_active = want.name, i, True
        keep.add(kind.id)
    used = set(db.scalars(select(ApplicantDocument.kind_id).distinct()))
    for kind in old.values():
        if kind.id in keep:
            continue
        if kind.id in used:
            kind.is_active = False
        else:
            db.delete(kind)
    db.commit()


def file_visible(db: Session, applicant: Applicant) -> None:
    """Say this after papers were removed or came back, or after the answer changed: refused = the files go later."""
    files.note_use(db, [d.file_id for d in applicant.documents])


# ---------- after a revert on the page Change history ----------
def still_right(db: Session, ids: set[int], papers: bool) -> str | None:
    """None, or why this revert would leave a person in a state that the pages never make."""
    db.flush()
    db.expire_all()
    for a in db.scalars(select(Applicant).where(Applicant.id.in_(ids)).options(selectinload(Applicant.documents))):
        if a.status in (ASKED, NOT_COMING) and a.documents:
            return f"Admission has worked with the application of {a.full_name} by now, so it can’t go back to Inquiry"
        if a.student_id is not None and a.status != ACCEPTED:
            return with_section(a).detail
        if a.status == ACCEPTED:
            there = [d for d in a.documents if d.removed_at is None and d.file_id is not None]
            if papers or not all(d.is_right for d in there):
                return f"{a.full_name} was accepted with these papers. Take that answer back first"
        file_visible(db, a)
    return None



def person_name(db: Session, user_id: int | None) -> str | None:
    user = db.get(User, user_id) if user_id is not None else None
    return user.full_name if user else None

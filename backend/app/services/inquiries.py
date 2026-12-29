"""The page Inquiries (Stage 14): who asked about the college, whom to call today, and who goes on to admission.

Every step has a way back: a note is corrected, "not coming" is opened again, "send to admission" is taken back until
admission has started, and a person added by mistake is deleted. The old text stays in the change history (1.14).
"""
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import utcnow
from app.models import Applicant, ApplicantNote, User
from app.schemas.applicants import (
    CallNoteIn,
    InquiriesOut,
    InquiryCreate,
    InquiryIn,
    InquiryOut,
    InquiryRow,
    NotComingIn,
)
from app.services import applicants as all_people
from app.services import attendance
from app.services.applicants import APPLIED, ASKED, NOT_COMING, conflict, error, notes_of, place_of, started, wrong

MINE = Applicant.direct.is_(False)  # who came to admission directly is not an inquiry


# ---------- reading ----------
def _row(a: Applicant) -> InquiryRow:
    return InquiryRow(id=a.id, full_name=a.full_name, phone=a.phone, program=a.program.code, place=place_of(a), status=a.status,
                      asked_on=a.asked_on, next_call=a.next_call)


def one(db: Session, applicant_id: int) -> InquiryOut:
    a = db.scalar(select(Applicant).where(Applicant.id == applicant_id, MINE).execution_options(populate_existing=True))
    if a is None:
        raise error(404, "Person not found")
    return InquiryOut(
        **_row(a).model_dump(), program_id=a.program_id, gender=a.gender, province=a.province, district=a.district,
        academic_session_id=a.academic_session_id, session=a.session.name if a.session else None, wish=a.wish, how=a.how,
        left_why=a.left_why, left_text=a.left_text, applied_at=a.applied_at, notes=notes_of(a),
        can_take_back=a.status == APPLIED and not started(a), can_delete=a.status in (ASKED, NOT_COMING))


def page(db: Session, show: str, search: str | None, session_id: int | None, program_id: int | None, limit: int, offset: int) -> InquiriesOut:
    """The three lists. "Later" also has the people without a day, at its end, so nobody is forgotten."""
    today, narrow = attendance.today(), all_people.chosen(session_id, program_id)
    due = Applicant.next_call <= today
    lists = {"today": [Applicant.status == ASKED, due],
             "later": [Applicant.status == ASKED, func.coalesce(Applicant.next_call > today, True)],
             "all": []}

    def count(*where) -> int:
        return db.scalar(select(func.count()).select_from(Applicant).where(MINE, *narrow, *where))

    where = [MINE, *narrow, *lists[show], *all_people.found(search)]
    order = [Applicant.id.desc()] if show == "all" else [Applicant.next_call.is_(None), Applicant.next_call, Applicant.id]
    rows = db.scalars(select(Applicant).where(*where).order_by(*order).limit(limit).offset(offset))
    return InquiriesOut(
        today=today, call_today=count(*lists["today"]), later=count(*lists["later"]), all=count(),
        steps=all_people.steps(db, narrow), inquiries=[_row(a) for a in rows],
        total=db.scalar(select(func.count()).select_from(Applicant).where(*where)))


# ---------- writing ----------
def _open(db: Session, applicant_id: int, *states: str) -> Applicant:
    """The person, if Inquiry may still change them."""
    a = all_people.locked(db, applicant_id, MINE)
    if a.status not in states:
        raise conflict({ASKED: f"{a.full_name} is open already", NOT_COMING: f"{a.full_name} is marked as not coming. Open the inquiry again first"}
                       .get(a.status, f"{a.full_name} is with admission now"))
    return a


def _check_day(day: date | None) -> date | None:
    if day is not None and day < attendance.today():
        raise wrong("The day of the next call is over already")
    return day


def add(db: Session, actor: User, body: InquiryCreate) -> int:
    a = Applicant(status=ASKED, direct=False, asked_on=attendance.today(), next_call=_check_day(body.next_call), how=body.how,
                  details={}, created_by=actor.id)
    with db.no_autoflush:
        all_people.put_person(db, a, body)
    db.add(a)
    db.flush()
    if body.note:
        _write(db, actor, a, body.note)
    db.commit()
    return a.id


def change(db: Session, applicant_id: int, body: InquiryIn) -> None:
    a = _open(db, applicant_id, ASKED, NOT_COMING)
    with db.no_autoflush:
        all_people.put_person(db, a, body)
    a.how = body.how
    db.commit()


def delete(db: Session, applicant_id: int) -> None:
    db.delete(_open(db, applicant_id, ASKED, NOT_COMING))
    db.commit()


def _write(db: Session, actor: User, a: Applicant, text: str) -> None:
    db.add(ApplicantNote(applicant_id=a.id, body=text, written_by=actor.id, written_at=utcnow()))


def add_note(db: Session, actor: User, applicant_id: int, body: CallNoteIn) -> None:
    a = _open(db, applicant_id, ASKED)
    if body.next_call != a.next_call:  # an old day that stays is no mistake
        a.next_call = _check_day(body.next_call)
    elif not body.text:
        raise wrong("Write a short note, or choose another day")
    if body.text:
        _write(db, actor, a, body.text)
    db.commit()


def _note(db: Session, applicant_id: int, note_id: int) -> ApplicantNote:
    all_people.locked(db, applicant_id, MINE)
    n = db.get(ApplicantNote, note_id)
    if n is None or n.applicant_id != applicant_id:
        raise error(404, "Note not found")
    return n


def correct_note(db: Session, applicant_id: int, note_id: int, text: str) -> None:
    """Also after the person went to admission: the note went along, so admission sees the right text."""
    _note(db, applicant_id, note_id).body = text
    db.commit()


def delete_note(db: Session, applicant_id: int, note_id: int) -> None:
    db.delete(_note(db, applicant_id, note_id))
    db.commit()


def not_coming(db: Session, applicant_id: int, body: NotComingIn) -> None:
    if body.why == "other" and not body.text:
        raise wrong("Write the reason in a few words")
    a = _open(db, applicant_id, ASKED)
    a.status, a.left_why, a.left_text, a.next_call = NOT_COMING, body.why, body.text or None, None
    db.commit()


def open_again(db: Session, applicant_id: int) -> None:
    a = _open(db, applicant_id, NOT_COMING)
    a.status, a.left_why, a.left_text, a.next_call = ASKED, None, None, attendance.today()
    db.commit()


def send(db: Session, applicant_id: int) -> None:
    a = _open(db, applicant_id, ASKED)
    a.status, a.applied_at, a.next_call = APPLIED, utcnow(), None
    db.commit()


def take_back(db: Session, applicant_id: int) -> None:
    a = _open(db, applicant_id, APPLIED)
    if started(a):
        raise conflict(f"Admission has started with {a.full_name}, so this can’t be taken back any more")
    a.status, a.applied_at, a.next_call = ASKED, None, attendance.today()
    db.commit()

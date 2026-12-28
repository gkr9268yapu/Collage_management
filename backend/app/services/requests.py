"""Requests of students (Stage 12b): the lists, the leave, and telling. Section change and study break need two people:
services/office_requests.py. The numbers are the rules of the college paper.

- The student asks (9.1), sees the answer, and can take the request back while it waits.
- The admin approves or refuses (9.2). A refusal needs a reason. The student gets a notification.
- An approved leave changes no attendance. The sheet shows it, the teacher still marks the student, and an absent
  day counts as absent in the 68 marks (9.3, services/leave.py).
- Asked after the class has started it is "sent late", and the admin decides (9.11). The system does not know at what
  time a class starts, so it is late when a day has passed, or when the attendance of the class was already taken.
- An answer is reverted on the page Change history, by the admin (1.13). Then the request waits again.
"""
from datetime import date, timedelta
from pathlib import Path

from fastapi import BackgroundTasks, HTTPException, UploadFile, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.database import utcnow
from app.core.student_fields import ON_BREAK, STUDYING
from app.models import ChangeRow, ClassOffering, Section, StudentProfile, StudentRequest, User
from app.schemas.common import SectionBrief
from app.schemas.requests import AdminRequestOut, DecisionIn, MyRequestsOut, RequestClass, RequestOut, RequestStudent
from app.services import attendance, home, notify, student_status
from app.services import section_change
from app.services.assignments import file_out, save_file
from app.services.settings import get_int

WAITING, WITH_OFFICE, APPROVED, REFUSED, TAKEN_BACK = "waiting", "with_office", "approved", "refused", "taken_back"
TWO_STEPS = ("section_change", "study_break")  # the admin checks, the founder or management answers (9.6)
OPEN = (WAITING, WITH_OFFICE, APPROVED)  # these take their days: no second leave for the same time
FILES = {".pdf", ".jpg", ".jpeg", ".png", ".heic"}
MAX_REASON, MAX_AHEAD = 1000, 365


def _error(code: int, message: str) -> HTTPException:
    return HTTPException(code, message)


def _bad(message: str) -> HTTPException:
    return _error(status.HTTP_422_UNPROCESSABLE_CONTENT, message)


def _day(d: date) -> str:
    return f"{d.day} {d:%b %Y}"


def days_text(first: date, last: date) -> str:
    return _day(first) if first == last else f"{_day(first)} to {_day(last)}"


# ---------- output ----------
def _fields(r: StudentRequest) -> dict:
    return {
        "id": r.id, "kind": r.kind, "status": r.status, "reason": r.reason, "first_day": r.first_day, "last_day": r.last_day,
        "whole_days": r.whole_days, "sent_at": r.created_at, "sent_late": r.sent_late, "answer": r.answer, "answered_at": r.answered_at,
        "file": file_out(r.file) if r.file else None,
        "classes": [RequestClass(offering_id=o.id, subject=o.subject.name, section=o.section.name)
                    for o in sorted(r.classes, key=lambda o: o.subject.name)],
        "from_section": section_text(r, r.from_section), "to_section": section_text(r, r.to_section), "takes_effect": r.takes_effect,
        "by_office": r.asked_by is not None, "advice": r.advice, "started": r.done_at is not None,
    }


def section_text(r: StudentRequest, s: Section | None) -> str | None:
    return section_change.name(s, r.student.student_profile.program.code) if s else None


def _earliest(db: Session) -> date:
    """As many days back as a teacher may still correct the attendance."""
    return attendance.today() - timedelta(days=get_int(db, "past_edit_days", 7))


def unfinished(r: StudentRequest) -> bool:
    """No second request of this kind until then. A study break is finished when it has begun."""
    return r.status in (WAITING, WITH_OFFICE) or (r.kind == "study_break" and r.status == APPROVED and r.done_at is None)


def mine(db: Session, student: User) -> MyRequestsOut:
    rows = db.scalars(select(StudentRequest).where(StudentRequest.student_id == student.id).order_by(StudentRequest.id.desc())).unique().all()
    taken = {r.kind for r in rows if r.kind != "leave" and unfinished(r)}
    p = student.student_profile
    may = {STUDYING: ["leave", *(["section_change"] if p.section_id else []), "study_break"], ON_BREAK: ["come_back"]}
    sections = db.scalars(select(Section).where(Section.program_id == p.program_id, Section.is_active.is_(True),
                                                Section.id != p.section_id).order_by(Section.name, Section.batch_year)) if p.section_id else []
    return MyRequestsOut(requests=[RequestOut(**_fields(r)) for r in rows], today=attendance.today(), earliest=_earliest(db),
                         may_ask=[k for k in may.get(p.study_status, []) if k not in taken], sections=[SectionBrief.model_validate(s) for s in sections],
                         max_break_days=get_int(db, "study_break_max_days", 0) or None)


def student_out(r: StudentRequest) -> RequestStudent:
    p = r.student.student_profile
    return RequestStudent(id=r.student.id, login_id=r.student.login_id, full_name=r.student.full_name, photo_id=r.student.photo_id,
                          program=p.program.code, section=p.section.name if p.section else None, study_status=p.study_status)


def for_admin(db: Session, rows: list[StudentRequest], why_not=None) -> list[AdminRequestOut]:
    """why_not: says for a request why the person who looks can't answer it."""
    def name_of(user_id: int | None) -> str | None:
        return db.get(User, user_id).full_name if user_id else None

    keys = {str(r.id): r.id for r in rows if r.answered_at or r.checked_at}
    last = {keys[key]: change_id for key, change_id in db.execute(
        select(ChangeRow.row_key, func.max(ChangeRow.change_id)).where(
            ChangeRow.table_name == StudentRequest.__tablename__, ChangeRow.row_key.in_(keys)).group_by(ChangeRow.row_key))}
    out = []
    for r in rows:
        out.append(AdminRequestOut(
            **_fields(r), answered_by=name_of(r.answered_by), change_id=last.get(r.id), asked_by=name_of(r.asked_by),
            checked_by=name_of(r.checked_by), checked_at=r.checked_at, to_section_id=r.to_section_id, marks_rule=r.marks_rule,
            breaks=student_status.breaks_of(db, r.student_id) if r.kind == "study_break" else None,
            why_not=why_not(r) if why_not else None,
            student=student_out(r)))
    return out


# ---------- the student ----------
def _overlap(db: Session, r: StudentRequest) -> StudentRequest | None:
    """Another open leave of this student for the same time. Two leaves for different classes of one day are fine."""
    ids = {o.id for o in r.classes}
    for other in db.scalars(select(StudentRequest).where(
            StudentRequest.student_id == r.student_id, StudentRequest.kind == "leave", StudentRequest.status.in_(OPEN),
            StudentRequest.first_day <= r.last_day, StudentRequest.last_day >= r.first_day,
            StudentRequest.id != (r.id or 0)).order_by(StudentRequest.first_day).with_for_update(of=StudentRequest)).unique():
        if r.whole_days or other.whole_days or ids & {o.id for o in other.classes}:
            return other
    return None


def _started(db: Session, student: User, first: date, class_ids: set[int]) -> bool:
    """9.11: the first day has passed, or it is today and one of these classes has its attendance already."""
    today = attendance.today()
    return first < today or (first == today and any(
        c.taken and (not class_ids or c.offering_id in class_ids) for c in home.classes_today(db, student, today)))


def ask_leave(db: Session, student: User, first: date, last: date, class_ids: list[int], reason: str,
              upload: UploadFile | None) -> StudentRequest:
    today, reason, wanted = attendance.today(), (reason or "").strip(), set(class_ids)
    if last < first:
        raise _bad("The last day can’t be before the first day")
    if first < (earliest := _earliest(db)):
        raise _bad(f"You can ask for leave only from {_day(earliest)} on. For an earlier day, go to the college office")
    if last > today + timedelta(days=MAX_AHEAD):
        raise _bad("The last day is more than a year away. Please check the date")
    if not reason:
        raise _bad("Write the reason")
    if len(reason) > MAX_REASON:
        raise _bad(f"The reason can be at most {MAX_REASON} characters")
    if upload is not None and Path(upload.filename or "").suffix.lower() not in FILES:
        raise _bad("Add a photo or a PDF")
    # one request of a student after the other, so that two taps can't save it twice
    db.scalar(select(StudentProfile.user_id).where(StudentProfile.user_id == student.id).with_for_update())
    if wanted:
        if first != last:
            raise _bad("Classes can be chosen only for a leave of one day")
        if wanted - {c.offering_id for c in home.classes_today(db, student, first)}:
            raise _bad(f"You don’t have all of these classes on {_day(first)}")
    r = StudentRequest(student_id=student.id, kind="leave", status=WAITING, reason=reason, first_day=first, last_day=last,
                       whole_days=not wanted, sent_late=_started(db, student, first, wanted), created_at=utcnow().replace(microsecond=0),
                       classes=list(db.scalars(select(ClassOffering).where(ClassOffering.id.in_(wanted))).unique()) if wanted else [])
    if other := _overlap(db, r):
        raise _error(status.HTTP_409_CONFLICT, f"You already have a leave request for {days_text(other.first_day, other.last_day)}"
                     + (". Take it back first" if other.status == WAITING else ", and it was approved"))
    if upload is not None:
        r.file = save_file(student, upload)
    db.add(r)
    db.commit()
    db.refresh(r)
    return r


def _locked(db: Session, request_id: int, *where) -> StudentRequest:
    r = db.scalar(select(StudentRequest).where(StudentRequest.id == request_id, *where)
                  .with_for_update(of=StudentRequest).execution_options(populate_existing=True))
    if r is None:
        raise _error(status.HTTP_404_NOT_FOUND, "Request not found")
    return r


def take_back(db: Session, student: User, request_id: int) -> None:
    r = _locked(db, request_id, StudentRequest.student_id == student.id)
    if r.asked_by:
        raise _error(status.HTTP_409_CONFLICT, "The college asked for this. Please go to the college office")
    if r.status not in (WAITING, WITH_OFFICE):
        raise _error(status.HTTP_409_CONFLICT, "You have taken this request back already" if r.status == TAKEN_BACK
                     else "The college has answered this request already, so it can’t be taken back")
    r.status = TAKEN_BACK
    db.commit()


# ---------- the admin ----------
def find(db: Session, state: str, search: str | None, limit: int, offset: int, *more) -> tuple[list[StudentRequest], int]:
    """Waiting, or with the office: the earliest day first, because it is needed first. Answered: the last answer first."""
    answered = state == "answered"
    where = [StudentRequest.status.in_((APPROVED, REFUSED)) if answered else StudentRequest.status == state, *more]
    if search:
        where.append(StudentRequest.student_id.in_(select(User.id).where(or_(
            User.full_name.contains(search, autoescape=True), User.login_id.contains(search, autoescape=True)))))
    order = (StudentRequest.answered_at.desc(), StudentRequest.id.desc()) if answered else (StudentRequest.first_day, StudentRequest.id)
    total = db.scalar(select(func.count()).select_from(StudentRequest).where(*where))
    return list(db.scalars(select(StudentRequest).where(*where).order_by(*order).limit(limit).offset(offset)).unique()), total


def get(db: Session, request_id: int) -> StudentRequest:
    r = db.get(StudentRequest, request_id)
    if r is None:
        raise _error(status.HTTP_404_NOT_FOUND, "Request not found")
    return r


def for_answer(db: Session, request_id: int, wanted: str) -> StudentRequest:
    """The request, locked, if it still waits for this step."""
    r = _locked(db, request_id)
    if r.status == TAKEN_BACK:
        raise _error(status.HTTP_409_CONFLICT, "The student has taken this request back")
    if r.status in (APPROVED, REFUSED):  # one answer is enough (1.7)
        who = db.get(User, r.answered_by)
        raise _error(status.HTTP_409_CONFLICT, f"{who.full_name if who else 'Somebody'} has {r.status} this request already")
    if r.status != wanted:
        raise _error(status.HTTP_409_CONFLICT, f"{db.get(User, r.checked_by).full_name} has sent this request on already"
                     if r.status == WITH_OFFICE else "This request waits for the admin again")
    return r


def answer(actor: User, r: StudentRequest, body: DecisionIn) -> None:
    """The caller saves."""
    if not body.approve and not body.answer:
        raise _bad("Write to the student why it is refused")
    r.status = APPROVED if body.approve else REFUSED
    r.answer, r.answered_by, r.answered_at = body.answer or None, actor.id, utcnow().replace(microsecond=0)


def decide(db: Session, actor: User, request_id: int, body: DecisionIn) -> StudentRequest:
    """The admin: leave, coming back, and refusing what never goes to the founder or management."""
    r = for_answer(db, request_id, WAITING)
    if body.approve and r.kind in TWO_STEPS:
        raise _error(status.HTTP_409_CONFLICT, "The founder or management must agree to this. Send it on")
    if body.approve and r.kind == "come_back":
        if body.section_id is None:
            raise _bad("Choose the section the student comes back to")
        student_status.bring_back(db, actor, r.student, body.section_id, r.reason[:500], body.answer or None)
    else:
        answer(actor, r, body)
        db.commit()
    db.refresh(r)
    return r


def still_right(db: Session, request_ids: list[int]) -> str | None:
    """After a revert: why a request can't have its old status any more. None = it can."""
    db.flush()
    for r in db.scalars(select(StudentRequest).where(StudentRequest.id.in_(request_ids))).unique():
        if r.kind == "leave" and r.status in OPEN and (other := _overlap(db, r)):
            return (f"{r.student.full_name} ({r.student.login_id}) has another leave request by now, for "
                    f"{days_text(other.first_day, other.last_day)}. Refuse that one first")
    return None


# ---------- telling ----------
_NAME = {"leave": "Leave", "section_change": "Section change", "study_break": "Study break", "come_back": "Coming back"}


def about(r: StudentRequest) -> str:
    if r.kind == "section_change":
        return " to ".join(x for x in (section_text(r, r.from_section), section_text(r, r.to_section)) if x)
    return f"on {_day(r.first_day)}" if r.kind == "come_back" else days_text(r.first_day, r.last_day)


def tell_admins(db: Session, r: StudentRequest) -> None:
    """In the bell only: the page Requests shows what waits. The reason stays on the page."""
    notify.record(db, notify.admins(db), notify.Push(
        title=notify._short(f"{_NAME[r.kind]} request: {r.student.full_name}", 120),
        body=about(r) + (" · sent late" if r.sent_late else ""),
        data={"type": "request", "request_id": str(r.id)}))


def tell_student(background: BackgroundTasks, db: Session, r: StudentRequest) -> None:
    if r.status == TAKEN_BACK:
        return
    name = _NAME[r.kind]
    title = {WAITING: f"Your {name.lower()} request waits again", WITH_OFFICE: f"{name}: the college office looks at it",
             APPROVED: f"{name} approved", REFUSED: f"{name} refused"}[r.status]
    more = {WAITING: " · the college looks at it again", WITH_OFFICE: " · open it to read what to do" if r.advice else ""}.get(
        r.status, " · open it to read the answer" if r.answer else "")
    notify.queue(background, db, [r.student_id], notify.Push(
        title=title, body=about(r) + more,
        data={"type": "my_request", "request_id": str(r.id)}, group=f"request-{r.id}"))

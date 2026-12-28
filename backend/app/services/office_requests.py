"""Section change, study break, and coming back (Stage 12b part 2). The numbers are the rules of the college paper.

Two people are always needed (1.8, 8.7, 9.6):
1. The student asks, or the admin asks for the student (3.1). Both with a reason.
2. The admin checks it, writes to the student what to do, and sends it on. Or refuses it (services/requests.py).
3. The founder, or management with the right "Section change and study break", agrees or refuses. One answer is enough
   (1.7). Never somebody who checked or asked it themselves. Nothing changes before that.

A section change works at once; what happens with the classes: services/section_change.py. A study break begins on its
first day (3.5): if that is later, `daily` starts it. Nobody comes back by themselves: the student asks, or the admins
are reminded 7 days before, and the admin brings the student back.

The way back is the page Change history (1.13): the level that agreed, or the founder.
"""
from datetime import date, timedelta

from fastapi import BackgroundTasks, HTTPException, status
from sqlalchemy import func, not_, or_, select, true
from sqlalchemy.orm import Session

from app.core import levels as lv
from app.core.database import local_day, utcnow
from app.core.student_fields import ON_BREAK, STUDY_WORDS, STUDYING
from app.models import (
    Assignment,
    AttendanceRecord,
    AttendanceSheet,
    ChangeLog,
    ChangeRow,
    ClassOffering,
    ComponentMark,
    Enrollment,
    ManagementRight,
    Section,
    StudentProfile,
    StudentRequest,
    StudentStatus,
    Submission,
    User,
    UserLevel,
)
from app.schemas.requests import ApprovalsBoardOut, AskForIn, ComingRequest, DecisionIn, SectionMoves, SendOnIn
from app.services import access, attendance, notify, requests, section_change, student_status
from app.services.change_log import Row, acting
from app.services.requests import APPROVED, TWO_STEPS, WAITING, WITH_OFFICE, _bad, _day, _error, unfinished
from app.services.settings import get_int

REMIND_BEFORE = 7  # days before the student wants to come back
_WHAT = {"section_change": "a section change", "study_break": "a study break", "come_back": "coming back"}


# ---------- asking ----------
def _section(db: Session, student: User, section_id: int) -> Section:
    s, p = db.get(Section, section_id), student.student_profile
    if s is None or s.program_id != p.program_id or not s.is_active:
        raise _bad("Choose a section of the student’s program")
    if s.id == p.section_id:
        raise _bad("The student is in this section already")
    return s


def _right_now(db: Session, student: User, kind: str) -> None:
    """Is this possible with the status and the section of the student as they are now?"""
    p, needed = student.student_profile, ON_BREAK if kind == "come_back" else STUDYING
    if p.study_status != needed:
        raise _error(status.HTTP_409_CONFLICT, f"{student.full_name} {STUDY_WORDS[p.study_status]}, so this is not possible now")
    if kind == "section_change" and p.section_id is None:
        raise _error(status.HTTP_409_CONFLICT, "There is no section yet. The admin gives the first one in the student’s details")


def _open(db: Session, student_id: int, kind: str, but: int = 0) -> StudentRequest | None:
    """Another request of this kind that is not finished."""
    return next((r for r in db.scalars(select(StudentRequest).where(
        StudentRequest.student_id == student_id, StudentRequest.kind == kind, StudentRequest.id != but)).unique() if unfinished(r)), None)


def _new(db: Session, student: User, kind: str, reason: str, first: date, last: date, to: Section | None = None) -> StudentRequest:
    # one request of a student after the other, so that two taps can't save it twice
    db.scalar(select(StudentProfile.user_id).where(StudentProfile.user_id == student.id).with_for_update())
    db.refresh(student.student_profile)
    _right_now(db, student, kind)
    if other := _open(db, student.id, kind):
        raise _error(status.HTTP_409_CONFLICT, f"There is a request for {_WHAT[kind]} already"
                     + (", and it was approved" if other.status == APPROVED else ". It must be answered or taken back first"))
    r = StudentRequest(student_id=student.id, kind=kind, status=WAITING, reason=reason, first_day=first, last_day=last,
                       from_section_id=student.student_profile.section_id if kind == "section_change" else None,
                       to_section_id=to.id if to else None, created_at=utcnow().replace(microsecond=0))
    db.add(r)
    return r


def _saved(db: Session, r: StudentRequest) -> StudentRequest:
    db.commit()
    db.refresh(r)
    return r


def ask_section(db: Session, student: User, section_id: int | None, reason: str) -> StudentRequest:
    today = attendance.today()
    to = _section(db, student, section_id) if section_id else None
    return _saved(db, _new(db, student, "section_change", reason, today, today, to))


def _break_days(db: Session, first: date, back_on: date, earliest: date) -> None:
    if first < earliest:
        raise _bad(f"The first day can’t be before {_day(earliest)}")
    if back_on <= first or back_on <= attendance.today():
        raise _bad("The day to come back must be after the first day, and after today")
    limit = get_int(db, "study_break_max_days", 0)
    if limit and (back_on - first).days > limit:
        raise _bad(f"A study break can be at most {limit} days")
    if first > attendance.today() + timedelta(days=requests.MAX_AHEAD):
        raise _bad("The first day is more than a year away. Please check the date")


def ask_break(db: Session, student: User, first: date, back_on: date, reason: str) -> StudentRequest:
    _break_days(db, first, back_on, attendance.today())
    return _saved(db, _new(db, student, "study_break", reason, first, back_on))


def ask_back(db: Session, student: User, back_on: date, reason: str) -> StudentRequest:
    if not attendance.today() <= back_on <= attendance.today() + timedelta(days=requests.MAX_AHEAD):
        raise _bad("Choose today or a later day, at most a year away")
    return _saved(db, _new(db, student, "come_back", reason, back_on, back_on))


# ---------- the admin ----------
def _student(db: Session, student_id: int) -> User:
    u = db.get(User, student_id)
    if u is None or u.student_profile is None:
        raise _error(status.HTTP_404_NOT_FOUND, "Student not found")
    return u


def _check(db: Session, actor: User, r: StudentRequest, body: SendOnIn) -> None:
    if r.kind == "section_change":
        if body.section_id is None or body.takes_effect is None:
            raise _bad("Choose the new section, and from when")
        if body.takes_effect == "now" and body.marks_rule is None:
            raise _bad("Choose what happens with the marks")
        r.to_section_id = _section(db, r.student or _student(db, r.student_id), body.section_id).id
        r.takes_effect, r.marks_rule = body.takes_effect, body.marks_rule if body.takes_effect == "now" else None
    r.status, r.advice = WITH_OFFICE, body.advice or None
    r.checked_by, r.checked_at = actor.id, utcnow().replace(microsecond=0)


def send_on(db: Session, actor: User, request_id: int, body: SendOnIn) -> StudentRequest:
    r = requests.for_answer(db, request_id, WAITING)
    if r.kind not in TWO_STEPS:
        raise _error(status.HTTP_409_CONFLICT, "You answer this request yourself. It does not go to the founder or management")
    _right_now(db, r.student, r.kind)
    _check(db, actor, r, body)
    return _saved(db, r)


def ask_for(db: Session, actor: User, body: AskForIn) -> StudentRequest:
    student, today = _student(db, body.student_id), attendance.today()
    first, last = today, today
    if body.kind == "study_break":
        if body.first_day is None or body.back_on is None:
            raise _bad("Choose the first day, and the day to come back")
        first, last = body.first_day, body.back_on
        _break_days(db, first, last, requests._earliest(db))
    r = _new(db, student, body.kind, body.reason, first, last)
    r.asked_by = actor.id
    _check(db, actor, r, body)
    return _saved(db, r)


def moves(db: Session, student_id: int, section_id: int) -> SectionMoves:
    student = _student(db, student_id)
    return section_change.show(db, student, _section(db, student, section_id))


# ---------- the founder and management ----------
def why_not(db: Session, actor: User, r: StudentRequest) -> str | None:
    """Why this person can't answer this request. None = they can."""
    if r.status != WITH_OFFICE:
        return None
    if lv.is_founder(actor) and access.answered_by(db) == "management":
        return "You chose that only management answers the requests, on the page People and access"  # 1.4
    if actor.id in (r.checked_by, r.asked_by):
        return "You checked this request yourself, so somebody else must answer it"  # 1.8, 8.7
    return None


def get(db: Session, request_id: int) -> StudentRequest:
    """The page Approvals shows only what the admin has sent on."""
    r = db.get(StudentRequest, request_id)
    if r is None or r.kind not in TWO_STEPS or r.checked_by is None:
        raise _error(status.HTTP_404_NOT_FOUND, "Request not found")
    return r


def find(db: Session, answered: bool, search: str | None, limit: int, offset: int):
    """Answered: also what the admin refused is not here, because it never came to this page."""
    return requests.find(db, "answered" if answered else WITH_OFFICE, search, limit, offset, StudentRequest.kind.in_(TWO_STEPS),
                         StudentRequest.checked_by.is_not(None))


BOARD = 5  # rows of each list on Home


def board(db: Session, actor: User) -> ApprovalsBoardOut:
    """Home of the founder and management: what waits for me, what has come and is still with the admin, and the last answers."""
    kinds = StudentRequest.kind.in_(TWO_STEPS)
    not_mine = or_(StudentRequest.checked_by == actor.id, func.coalesce(StudentRequest.asked_by, 0) == actor.id)  # as in why_not
    if lv.is_founder(actor) and access.answered_by(db) == "management":
        not_mine = true()
    checked = StudentRequest.checked_by.is_not(None)
    waiting, total = requests.find(db, WITH_OFFICE, None, BOARD, 0, kinds, checked, not_(not_mine))
    _, others = requests.find(db, WITH_OFFICE, None, 0, 0, kinds, checked, not_mine)
    coming, coming_total = requests.find(db, WAITING, None, BOARD, 0, kinds)
    answered, _ = find(db, True, None, BOARD, 0)
    return ApprovalsBoardOut(
        waiting=requests.for_admin(db, waiting), waiting_total=total, for_others=others, with_admin_total=coming_total,
        with_admin=[ComingRequest(id=r.id, kind=r.kind, student=requests.student_out(r), sent_at=r.created_at, first_day=r.first_day,
                                  last_day=r.last_day, from_section=requests.section_text(r, r.from_section),
                                  to_section=requests.section_text(r, r.to_section)) for r in coming],
        answered=requests.for_admin(db, answered))


def moves_of(db: Session, r: StudentRequest) -> SectionMoves:
    if r.kind != "section_change" or r.status != WITH_OFFICE:
        raise _error(status.HTTP_409_CONFLICT, "This request does not wait for an answer")
    return moves(db, r.student_id, r.to_section_id)


def decide(db: Session, actor: User, request_id: int, body: DecisionIn) -> StudentRequest:
    get(db, request_id)
    r = requests.for_answer(db, request_id, WITH_OFFICE)
    if why := why_not(db, actor, r):
        raise _error(status.HTTP_403_FORBIDDEN, why)
    if body.approve:
        p = db.scalar(select(StudentProfile).where(StudentProfile.user_id == r.student_id)
                      .with_for_update(of=StudentProfile).execution_options(populate_existing=True))
        _right_now(db, r.student, r.kind)
        if r.kind == "section_change":
            if p.section_id != r.from_section_id:
                raise _error(status.HTTP_409_CONFLICT, "The student has another section by now. Refuse this request")
            _section(db, r.student, r.to_section_id)
            section_change.apply(db, actor, r)
            r.done_at = utcnow().replace(microsecond=0)
        else:
            if r.last_day <= attendance.today():
                raise _error(status.HTTP_409_CONFLICT, "The day to come back has passed already. Refuse this request")
            if r.first_day <= attendance.today():
                _start(db, actor, r)
    requests.answer(actor, r, body)
    return _saved(db, r)


def _start(db: Session, actor: User, r: StudentRequest) -> None:
    student_status.start_break(db, actor, r.student, r.first_day, r.last_day, r.reason)
    r.done_at = utcnow().replace(microsecond=0)


# ---------- every 15 minutes (scripts/send_reminders.py) ----------
def daily(db: Session) -> int:
    """Study breaks that begin today, and breaks that end soon. Returns how many breaks began."""
    today, n = attendance.today(), 0
    for request_id in list(db.scalars(select(StudentRequest.id).join(StudentProfile, StudentProfile.user_id == StudentRequest.student_id).where(
            StudentRequest.kind == "study_break", StudentRequest.status == APPROVED, StudentRequest.done_at.is_(None),
            StudentRequest.first_day <= today, StudentRequest.last_day > today, StudentProfile.study_status == STUDYING))):
        r = requests._locked(db, request_id)
        if r.status != APPROVED or r.done_at is not None:
            db.rollback()
            continue
        who = db.get(User, r.answered_by)  # in the history it is the work of the person who agreed
        acting(db, who, lv.FOUNDER if lv.is_founder(who) else lv.MANAGEMENT)
        _start(db, who, r)
        db.commit()
        db.info.pop("who", None)
        n += 1
    _remind(db, today)
    return n


def _remind(db: Session, today: date) -> None:
    newest = select(func.max(StudentStatus.id)).group_by(StudentStatus.student_id)
    for s in list(db.scalars(select(StudentStatus).where(
            StudentStatus.id.in_(newest), StudentStatus.status == ON_BREAK, StudentStatus.reminded_at.is_(None),
            StudentStatus.back_on <= today + timedelta(days=REMIND_BEFORE)))):
        s.reminded_at = utcnow()
        db.commit()
        student = db.get(User, s.student_id)
        notify.record(db, notify.admins(db), notify.Push(
            title=notify._short(f"Study break ends soon: {student.full_name}", 120),
            body=f"wants to come back on {_day(s.back_on)}", data={"type": "break_ends", "student_id": str(student.id)}))


# ---------- telling ----------
def tell_office(background: BackgroundTasks, db: Session, r: StudentRequest) -> None:
    """Everybody who may answer it. The page Approvals shows the rest."""
    who = set(db.scalars(select(ManagementRight.user_id).join(User, User.id == ManagementRight.user_id).where(
        ManagementRight.right_key == "decide_section", User.is_active.is_(True))))
    if access.answered_by(db) == "both":
        who |= set(db.scalars(select(UserLevel.user_id).join(User, User.id == UserLevel.user_id).where(
            UserLevel.level == lv.FOUNDER, User.is_active.is_(True))))
    notify.queue(background, db, who - {r.checked_by}, notify.Push(
        title=notify._short(f"{requests._NAME[r.kind]}, please answer: {r.student.full_name}", 120), body=requests.about(r),
        data={"type": "approval", "request_id": str(r.id)}, group=f"approval-{r.id}"))


def tell_checker(db: Session, r: StudentRequest) -> None:
    """The admin who sent it on sees the answer in the bell."""
    notify.record(db, [r.checked_by], notify.Push(
        title=notify._short(f"{requests._NAME[r.kind]} {r.status}: {r.student.full_name}", 120), body=requests.about(r),
        data={"type": "request", "request_id": str(r.id)}))


# ---------- after a revert (services/changes.py) ----------
def _touched(db: Session, change: ChangeLog, model, ids) -> int:
    """How many of these records were written again after this change."""
    keys = {str(i) for i in ids}
    return db.scalar(select(func.count(func.distinct(ChangeRow.row_key))).where(
        ChangeRow.change_id > change.id, ChangeRow.table_name == model.__tablename__, ChangeRow.row_key.in_(keys))) if keys else 0


def _back_again(db: Session, r: StudentRequest, rows: list[Row], change: ChangeLog) -> str | None:
    """The section change was reverted: what the student did in the new section since then is in the way."""
    who = f"{r.student.full_name} ({r.student.login_id})"
    for x in rows:
        if x.table != "enrollments" or not (x.op == "added" or (x.op == "changed" and x.new.get("status") == "active")):
            continue
        class_id = x.new.get("class_offering_id") or db.get(Enrollment, int(x.key)).class_offering_id
        o = db.get(ClassOffering, class_id)
        name = student_status.class_name(o)
        if o.academic_session.status == "completed":
            return f"The session {o.academic_session.name} is completed by now, so the student stays in {name}"
        records = db.scalars(select(AttendanceRecord.id).join(AttendanceSheet, AttendanceSheet.id == AttendanceRecord.sheet_id).where(
            AttendanceSheet.class_offering_id == class_id, AttendanceRecord.student_id == r.student_id)).all()
        subs = db.scalars(select(Submission).join(Assignment, Assignment.id == Submission.assignment_id).where(
            Assignment.class_offering_id == class_id, Submission.student_id == r.student_id)).unique().all()
        typed = db.scalars(select(ComponentMark.id).where(
            ComponentMark.class_offering_id == class_id, ComponentMark.student_id == r.student_id)).all()
        if x.op == "added":  # the copies are gone again, so everything that is left is new
            days, work = len(records), len(subs) + len(typed)
        else:  # the student had been in this class before: only what was written after the change counts
            days = _touched(db, change, AttendanceRecord, records)
            new = {s.id for s in subs if s.submitted_at and s.submitted_at >= change.made_at}
            work = len(new) + _touched(db, change, Submission, {s.id for s in subs} - new) + _touched(db, change, ComponentMark, typed)
        if days or work:
            parts = [f"{n} {word}{'' if n == 1 else 's'}" for n, word in ((days, "day"), (work, "work or mark")) if n]
            return f"{who} has {' and '.join(parts)} in {name} since the change. Ask for a section change back instead"
    later = next((o for e, o in db.execute(select(Enrollment, ClassOffering).join(
        ClassOffering, ClassOffering.id == Enrollment.class_offering_id).where(
        Enrollment.student_id == r.student_id, Enrollment.status == "active", ClassOffering.section_id == r.to_section_id)).unique()
        if _touched(db, change, Enrollment, [e.id])), None)
    return f"{who} is in a class of the new section by now: {student_status.class_name(later)}. Take the student out of it first" if later else None


def still_right(db: Session, rows: list[Row], change: ChangeLog) -> str | None:
    """After a revert: is everything about these requests still possible? The text says what is in the way."""
    db.flush()
    for x in rows:
        r = db.get(StudentRequest, int(x.key)) if x.table == "student_requests" else None
        if r is None or r.kind == "leave":
            continue
        was_done = (x.new or {}).get("done_at") is not None
        if r.kind == "section_change" and was_done and r.done_at is None and (why := _back_again(db, r, rows, change)):
            return why
        if r.kind == "study_break" and was_done and r.done_at is None and r.status == APPROVED:
            # the break had begun by itself: it must not begin again tomorrow, so the request waits for an answer again
            r.status, r.answer, r.answered_by, r.answered_at = WITH_OFFICE, None, None, None
        if r.kind == "study_break" and r.status != APPROVED and r.done_at is not None:
            return "The study break has begun by now. Revert the change “Started the study break” first"
        if r.status in (WAITING, WITH_OFFICE):
            if other := _open(db, r.student_id, r.kind, r.id):
                return (f"{r.student.full_name} ({r.student.login_id}) has a newer request of the same kind, sent on "
                        f"{_day(local_day(other.created_at))}. Refuse that one first")
            try:
                if r.kind != "come_back":
                    _right_now(db, r.student, r.kind)
            except HTTPException as e:
                return e.detail
    return None

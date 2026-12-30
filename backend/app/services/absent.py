"""The page "Absent today" of Reception (Stage 12b part 3). The numbers are the rules of the college paper.

Who is on the list (9.4, 9.5, 9.8): a student who was marked A in a class, without an approved leave for it.
- to call: no leave request at all, or it was refused. One class without any request is enough.
- the leave still waits: Reception does not call yet. When it is refused, the student comes to the first list by itself.
- called: the result is written. The student is called once a day, also when all classes are missed (9.9).
Late (LP) is not absent. In a class that the student has left by now nobody is called for them.

The result is the reason, or "no answer". Reception corrects it on the day it was written, and the admin later too. An
old text is never lost: the page reads it from the change history (1.14). What an admin wrote, only an admin changes (1.11).
"""
from collections import defaultdict
from datetime import date

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import levels as lv
from app.core.database import local_day, utcnow
from app.core.student_fields import STUDY_WORDS, STUDYING
from app.models import (
    AbsenceCall,
    AcademicSession,
    AttendanceRecord,
    AttendanceSheet,
    ChangeLog,
    ChangeRow,
    ClassOffering,
    Enrollment,
    StudentProfile,
    User,
)
from app.schemas.absent import AbsentDay, AbsentStudent, CallIn, CallOut, MissedClass, PhoneOut
from app.services import attendance, leave, schedule
from app.services.change_log import typed

LEFT = ("moved", "dropped")  # not in this class any more; after a section change the new class has the same days


def _error(code: int, message: str) -> HTTPException:
    return HTTPException(code, message)


def _missed(db: Session, day: date, student_id: int | None = None) -> dict[int, list[MissedClass]]:
    """For each student the classes of this day with an A and without an approved leave."""
    stmt = (select(AttendanceRecord.student_id, ClassOffering)
            .join(AttendanceSheet, AttendanceSheet.id == AttendanceRecord.sheet_id)
            .join(ClassOffering, ClassOffering.id == AttendanceSheet.class_offering_id)
            .outerjoin(Enrollment, (Enrollment.class_offering_id == ClassOffering.id) & (Enrollment.student_id == AttendanceRecord.student_id))
            .where(AttendanceSheet.sheet_date == day, AttendanceRecord.status == "A", schedule.counts(),
                   Enrollment.status.is_not(None), Enrollment.status.not_in(LEFT)))
    if student_id is not None:
        stmt = stmt.where(AttendanceRecord.student_id == student_id)
    asked, out = leave.asked_on(db, day), defaultdict(list)
    for who, o in db.execute(stmt).unique():
        answers = {r.status for r in asked.get(who, ()) if r.whole_days or o.id in {c.id for c in r.classes}}
        if "approved" not in answers:
            out[who].append(MissedClass(subject=o.subject.name, section=o.section.name,
                                        leave="waiting" if "waiting" in answers else "refused" if "refused" in answers else "none"))
    for classes in out.values():
        classes.sort(key=lambda c: c.subject)
    return out


def _state(missed: list[MissedClass], call: AbsenceCall | None) -> str:
    if call is not None and call.result:
        return "called"
    return "leave_waits" if all(c.leave == "waiting" for c in missed) else "to_call"


def _phones(p: StudentProfile, u: User) -> list[PhoneOut]:
    found = [("Phone", u.phone), ("Mobile", p.mobile_phone), ("Work", p.work_phone)]
    for n, name, relation, phone in ((1, p.guardian_name, p.contact1_relationship, p.guardian_phone),
                                     (2, p.contact2_name, p.contact2_relationship, p.contact2_phone)):
        who = ", ".join(x for x in (name, relation) if x) or f"Emergency contact {n}"
        found += [(who, phone), (who, getattr(p, f"contact{n}_phone2"))]
    out: dict[str, PhoneOut] = {}  # the same number is often written twice
    for who, phone in found:
        if phone:
            out.setdefault("".join(ch for ch in phone if ch.isdigit()) or phone, PhoneOut(who=who, phone=phone))
    return list(out.values())


def why_not(actor: User, call: AbsenceCall | None, writer: User | None) -> str | None:
    """Why this person can't change this result. None = they can."""
    if call is None or call.result is None or lv.is_admin(actor):
        return None
    if lv.is_admin(writer) and lv.RECEPTION not in writer.levels:
        return f"{writer.full_name} wrote this as Admin, so it stays. Ask {writer.full_name} if it is wrong"
    if local_day(call.called_at) != local_day(utcnow()):
        return "This can be corrected only on the day it was written. Ask the admin if it is wrong"
    return None


def _earlier(db: Session, calls: list[AbsenceCall]) -> dict[int, list[tuple]]:
    """What was written before, from the change history: (result, reason, called_by, called_at), the newest first."""
    now = {str(c.id): {"result": c.result, "reason": c.reason, "called_by": c.called_by, "called_at": c.called_at} for c in calls}
    out: dict[int, list[tuple]] = defaultdict(list)
    if not now:
        return out
    for key, old in db.execute(select(ChangeRow.row_key, ChangeRow.old_values).join(ChangeLog, ChangeLog.id == ChangeRow.change_id).where(
            ChangeRow.table_name == AbsenceCall.__tablename__, ChangeRow.row_key.in_(now)).order_by(ChangeRow.id.desc())):
        if old is None:  # the first time it was written
            continue
        now[key] = now[key] | {c: typed(AbsenceCall, c, v) for c, v in old.items() if c in now[key]}
        if now[key]["result"]:
            out[int(key)].append(tuple(now[key].values()))
    return out


def on_day(db: Session, actor: User, day: date | None) -> AbsentDay:
    today = attendance.today()
    day = day or today
    if day > today:
        raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT, "This day has not come yet")
    missed = _missed(db, day)
    calls = {c.student_id: c for c in db.scalars(select(AbsenceCall).where(AbsenceCall.absent_on == day))}
    written = {c.student_id for c in calls.values() if c.result}
    earlier = _earlier(db, list(calls.values()))
    writers = {c.called_by for c in calls.values()} | {e[2] for es in earlier.values() for e in es}
    people = {u.id: u for u in db.scalars(select(User).where(User.id.in_(missed.keys() | written | writers))).unique()}

    def text(result: str, reason: str | None, called_by: int, called_at) -> CallOut:
        return CallOut(result=result, reason=reason, called_by=people[called_by].full_name, called_at=called_at)

    students = []
    for student_id in missed.keys() | written:
        u, call = people[student_id], calls.get(student_id)
        p = u.student_profile
        if student_id not in written and p.study_status != STUDYING:  # left the college, or on a study break since then
            continue
        students.append(AbsentStudent(
            id=u.id, login_id=u.login_id, full_name=u.full_name, program=p.program.code, section=p.section.name if p.section else None,
            phones=_phones(p, u), missed=missed.get(student_id, []), state=_state(missed.get(student_id, []), call),
            call=text(call.result, call.reason, call.called_by, call.called_at) if student_id in written else None,
            earlier=[text(*e) for e in earlier.get(call.id, ())] if call else [],
            why_not=why_not(actor, call, people.get(call.called_by)) if call else None))
    students.sort(key=lambda s: (s.program, s.section or "", s.full_name))
    taken, total = _classes(db, day)
    return AbsentDay(day=day, today=today, classes_taken=taken, classes_total=total, students=students)


def _classes(db: Session, day: date) -> tuple[int, int]:
    """How many classes have taken the attendance of this day, and how many take place on it."""
    offerings = db.scalars(select(ClassOffering).join(AcademicSession, AcademicSession.id == ClassOffering.academic_session_id).where(
        AcademicSession.status != "planned", AcademicSession.start_date <= day, AcademicSession.end_date >= day)).unique()
    meet = {m.key for m in schedule.Schedule(db, offerings).held(day, day)}
    taken = {tuple(r) for r in db.execute(select(AttendanceSheet.class_offering_id, AttendanceSheet.for_day).where(
        AttendanceSheet.sheet_date == day, schedule.counts()))}
    return len(taken), len(meet | taken)


# ---------- writing ----------
def _locked(db: Session, student_id: int, day: date) -> tuple[User, AbsenceCall | None]:
    # one result for a student after the other, so that two people at Reception can't write at the same moment
    if db.scalar(select(StudentProfile.user_id).where(StudentProfile.user_id == student_id).with_for_update(of=StudentProfile)) is None:
        raise _error(status.HTTP_404_NOT_FOUND, "Student not found")
    return db.get(User, student_id), db.scalar(select(AbsenceCall).where(
        AbsenceCall.student_id == student_id, AbsenceCall.absent_on == day).execution_options(populate_existing=True))


def write(db: Session, actor: User, student_id: int, body: CallIn) -> None:
    if body.result == "reason" and not body.reason:
        raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT, "Write the reason, or choose “No answer”")
    student, call = _locked(db, student_id, body.day)
    if call is not None and call.result:
        if not body.correct:  # 9.9: once a day
            raise _error(status.HTTP_409_CONFLICT, f"{db.get(User, call.called_by).full_name} has written a result for {student.full_name} already")
        if why := why_not(actor, call, db.get(User, call.called_by)):
            raise _error(status.HTTP_403_FORBIDDEN, why)
    else:
        missed = _missed(db, body.day, student_id).get(student_id)
        if not missed:
            raise _error(status.HTTP_409_CONFLICT, f"{student.full_name} is not absent without leave on this day")
        if (now := student.student_profile.study_status) != STUDYING:
            raise _error(status.HTTP_409_CONFLICT, f"{student.full_name} {STUDY_WORDS[now]}, so nobody calls")
        if _state(missed, None) == "leave_waits":
            raise _error(status.HTTP_409_CONFLICT, "A leave request still waits for the admin. Do not call yet")
    if call is None:
        call = AbsenceCall(student_id=student_id, absent_on=body.day)
        db.add(call)
    call.result, call.reason = body.result, body.reason if body.result == "reason" else None
    call.called_by, call.called_at = actor.id, utcnow()
    db.commit()


def take_away(db: Session, actor: User, student_id: int, day: date) -> None:
    _, call = _locked(db, student_id, day)
    if call is None or call.result is None:
        raise _error(status.HTTP_404_NOT_FOUND, "There is no result to remove")
    if why := why_not(actor, call, db.get(User, call.called_by)):
        raise _error(status.HTTP_403_FORBIDDEN, why)
    call.result, call.reason, call.called_by, call.called_at = None, None, actor.id, utcnow()
    db.commit()

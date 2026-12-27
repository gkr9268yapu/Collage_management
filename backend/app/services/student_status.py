"""Studying, dropped out, passed out (Stage 12a, rules 3.3 to 3.6). Only the admin changes it.

Dropped out  The student left. The login closes at once. They leave the classes that are still running: these stay in
             the academic history as "Dropped out", without a grade. Classes that have not started are just taken away.
Passed out   The student finished. The login stays, but only to read (app/core/deps.py). A class that was still
             running stays in the history as "Not finished".
Brought back Studying again, with a section. The admin adds the student to classes as usual.

"Turn login off" is something else: a short stop. That student still studies and stays on the attendance sheet.
A wrong change is reverted on the page Change history: then the login and the classes are exactly as before.
"""
from datetime import date

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.student_fields import DROPPED_OUT, PASSED_OUT, STUDY_STATUS, STUDYING
from app.models import AcademicSession, ClassOffering, Enrollment, StudentProfile, StudentStatus, User
from app.schemas.people import StatusCheck, StatusIn
from app.services import attendance, people
from app.services.notify import forget_all_devices

LEFT_AS = {DROPPED_OUT: "dropped", PASSED_OUT: "passed_out"}  # enrollments.status


def _bad(detail) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail)


def _day(d: date) -> str:
    return f"{d.day} {d:%b %Y}"


def rows_of(db: Session, student_id: int) -> list[StudentStatus]:
    """Every change of the status, the newest first."""
    return list(db.scalars(select(StudentStatus).where(StudentStatus.student_id == student_id)
                           .order_by(StudentStatus.id.desc())))


def running_classes(db: Session, student_ids: list[int]) -> dict[int, list[tuple[Enrollment, ClassOffering]]]:
    """The classes of these students in sessions that are not completed."""
    out: dict[int, list] = {}
    for e, o in db.execute(
            select(Enrollment, ClassOffering).join(ClassOffering, ClassOffering.id == Enrollment.class_offering_id)
            .join(AcademicSession, AcademicSession.id == ClassOffering.academic_session_id)
            .where(Enrollment.student_id.in_(student_ids), Enrollment.status == "active", AcademicSession.status != "completed")
            .order_by(AcademicSession.start_date, ClassOffering.id)).unique():
        out.setdefault(e.student_id, []).append((e, o))
    return out


def class_name(o: ClassOffering) -> str:
    return f"{o.subject.name}, {o.subject.program.code}-{o.section.name}, {o.academic_session.name}"


def _session_on(db: Session, day: date) -> int | None:
    return db.scalar(select(AcademicSession.id).where(
        AcademicSession.start_date <= day, AcademicSession.end_date >= day, AcademicSession.status != "planned")
        .order_by(AcademicSession.start_date.desc()).limit(1))


def _add(db: Session, actor: User, student: User, new: str, day: date, reason: str | None) -> None:
    student.student_profile.study_status = new
    db.add(StudentStatus(student_id=student.id, status=new, on_date=day, reason=reason,
                         academic_session_id=_session_on(db, day), made_by=actor.id))


def mark(db: Session, actor: User, body: StatusIn, preview: bool = False) -> list[StatusCheck]:
    """Dropped out (one student) or passed out (one or many). All or nobody. The answer names the classes they
    leave; with preview nothing is saved."""
    ids = list(dict.fromkeys(body.student_ids))
    if body.status == DROPPED_OUT and len(ids) > 1:
        raise _bad("Mark one student at a time as dropped out, each with their own last day and reason")
    if body.status == DROPPED_OUT and not body.reason and not preview:
        raise _bad("Write the reason why the student left")
    if body.on_date > attendance.today() and not preview:
        raise _bad("The date can't be in the future")
    students = {u.id: u for u in db.scalars(select(User).where(User.id.in_(ids), User.role == "student")
                                            .order_by(User.id).with_for_update())}
    last = dict(db.execute(select(StudentStatus.student_id, func.max(StudentStatus.on_date))
                           .where(StudentStatus.student_id.in_(ids)).group_by(StudentStatus.student_id)).all())
    wrong = []
    for i in ids:
        u = students.get(i)
        if u is None:
            wrong.append(f"{i}: not a student")
        elif (now := u.student_profile.study_status) != STUDYING:
            wrong.append(f"{u.full_name} ({u.login_id}) has already {STUDY_STATUS[now].lower()}")
        elif i in last and body.on_date < last[i] and not preview:
            wrong.append(f"{u.full_name} ({u.login_id}) came back on {_day(last[i])}. The date can't be before that")
    if wrong:
        raise _bad(wrong[0] if len(ids) == 1 else {"message": "Nobody was changed", "errors": wrong})

    running = running_classes(db, ids)
    out = [StatusCheck(id=u.id, login_id=u.login_id, full_name=u.full_name,
                       classes=[class_name(o) for _, o in running.get(u.id, ())])
           for u in sorted(students.values(), key=lambda u: u.login_id)]
    if preview:
        db.rollback()
        return out
    for u in students.values():
        for e, o in running.get(u.id, ()):
            if o.academic_session.status == "planned":
                db.delete(e)
            else:
                e.status = LEFT_AS[body.status]
        _add(db, actor, u, body.status, body.on_date, body.reason or None)
        if body.status == DROPPED_OUT:
            people.revoke_all_refresh_tokens(db, u.id)
            forget_all_devices(db, u.id)
    db.commit()
    return out


def bring_back(db: Session, actor: User, student: User, section_id: int, reason: str) -> None:
    """The same ID and the same record. The classes that were left stay left; new ones are added as usual."""
    db.refresh(student, with_for_update=True)
    profile = student.student_profile
    db.refresh(profile)
    if profile.study_status == STUDYING:
        raise HTTPException(status.HTTP_409_CONFLICT, "This student is studying already")
    people.check_section_in_program(db, section_id, profile.program_id)
    profile.section_id = section_id
    student.is_active = True
    _add(db, actor, student, STUDYING, attendance.today(), reason)
    db.commit()
    db.refresh(profile)


def still_fits(db: Session, student_ids: set[int], status_rows: dict[int, int]) -> None:
    """After a revert. status_rows: {number of a status change: its student}."""
    db.flush()
    for row_id, student_id in status_rows.items():
        if db.scalar(select(StudentStatus.id).where(StudentStatus.student_id == student_id,
                                                    StudentStatus.id > row_id).limit(1)) is not None:
            u = db.get(User, student_id)
            raise _bad(f"The status of {u.full_name} ({u.login_id}) was changed again later. Revert that change first")
    left = dict(db.execute(select(StudentProfile.user_id, StudentProfile.study_status).where(
        StudentProfile.user_id.in_(student_ids), StudentProfile.study_status != STUDYING)).all()) if student_ids else {}
    for student_id, classes in (running_classes(db, list(left)) if left else {}).items():
        u = db.get(User, student_id)
        raise _bad(f"{u.full_name} ({u.login_id}) {STUDY_STATUS[left[student_id]].lower()}, so this student can't be in "
                   f"a class that is still running: {class_name(classes[0][1])}")

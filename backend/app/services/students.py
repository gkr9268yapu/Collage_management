"""Student details (Stage 6).

Who may open a student (checked here, on the server):
- Admin: any student, every class, every session (planned ones too).
- Teacher: only a student who is (or was) in one of THEIR classes, and only the data of those
  classes - current and completed sessions, read-only. Anyone else -> 403.
  Teachers never get the private details (date of birth, contacts, addresses, ID numbers ...), and of a student
  who dropped out or passed out only that and the date, not the reason.
- Head of program with the tick "see": also the students of the classes of that program.
- Level 2, the founder and management with the tick "student records" (app/routers/records.py, `full`): any student and
  everything the admin sees, without planned sessions, only to look.
- Students: never (they see their own data in their tiles).
"""
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access import SEE, VISIBLE_SESSION_STATUSES, in_academic_session, visible_offerings_stmt
from app.core.levels import is_admin
from app.core.student_fields import STUDYING
from app.models import AcademicSession, Assignment, ClassOffering, Enrollment, StudentStatus, Submission, User
from app.schemas.academics import offering_out
from app.schemas.common import AcademicSessionBrief, ProgramBrief, SectionBrief
from app.schemas.students import (
    StudentAttendance,
    StudentClass,
    StudentDetail,
    StudentPrivate,
    StudentProfile,
    StudentStatusOut,
    StudentWork,
)
from app.services import assignments as assignment_svc
from app.services import attendance as attendance_svc
from app.services import grades as grade_svc
from app.services import student_details, student_status
from app.services.attendance_marks import load_rule


def _student(db: Session, student_id: int) -> User:
    student = db.get(User, student_id)
    if student is None or student.role != "student" or student.student_profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found")
    return student


def without_moved(classes: list[ClassOffering], how: dict[int, str]) -> list[ClassOffering]:
    """After a section change in the middle of a session the new class has everything, so the old one is not shown twice."""
    now = {(o.subject_id, o.academic_session_id) for o in classes if how[o.id] != "moved"}
    return [o for o in classes if how[o.id] != "moved" or (o.subject_id, o.academic_session_id) not in now]


def _classes_of(db: Session, user: User, student: User, full: bool) -> list[ClassOffering]:
    """Classes the student is (or was) in that `user` may see."""
    theirs = dict(db.execute(select(Enrollment.class_offering_id, Enrollment.status).where(Enrollment.student_id == student.id)).all())
    seen = select(ClassOffering).join(AcademicSession).where(AcademicSession.status.in_(VISIBLE_SESSION_STATUSES)) if full \
        else visible_offerings_stmt(user, SEE)
    return without_moved(list(db.scalars(seen.where(ClassOffering.id.in_(theirs))).unique()), theirs)


def _status(db: Session, s: StudentStatus) -> StudentStatusOut:
    session = db.get(AcademicSession, s.academic_session_id) if s.academic_session_id else None
    return StudentStatusOut(status=s.status, on_date=s.on_date, back_on=s.back_on, reason=s.reason, session=session.name if session else None,
                            made_by=db.get(User, s.made_by).full_name, made_at=s.created_at)


def profile(db: Session, user: User, student: User, full: bool = False) -> StudentProfile:
    p = student.student_profile
    changes = student_status.rows_of(db, student.id)
    private = None
    if full or is_admin(user):
        private = StudentPrivate(date_of_birth=p.date_of_birth, guardian_name=p.guardian_name,
                                 guardian_phone=p.guardian_phone, address=p.address,
                                 details=student_details.groups(student), statuses=[_status(db, s) for s in changes],
                                 breaks=student_status.breaks_of(db, student.id))
    return StudentProfile(
        id=student.id, login_id=student.login_id, student_no=p.student_no, full_name=student.full_name,
        email=student.email, phone=student.phone, program=ProgramBrief.model_validate(p.program),
        section=SectionBrief.model_validate(p.section) if p.section else None, batch_year=p.batch_year,
        study_status=p.study_status, status_on=changes[0].on_date if changes and p.study_status != STUDYING else None,
        is_active=student.is_active, no_login=p.no_login, private=private, photo_id=student.photo_id,
    )


def _class_detail(db: Session, offering: ClassOffering, student: User) -> StudentClass:
    enrollment = db.scalar(select(Enrollment).where(Enrollment.class_offering_id == offering.id,
                                                    Enrollment.student_id == student.id))
    days = attendance_svc.my_days(db, student, offering)
    score, joined = attendance_svc.my_score(db, student, offering, days)
    if attendance_svc.session_ended(offering):  # staff see the marks once the session is completed
        score = attendance_svc.score_out([d.status for d in days], load_rule(db, offering), score.class_days)

    items = list(db.scalars(
        select(Assignment).where(Assignment.class_offering_id == offering.id, Assignment.published_at.is_not(None))
        .order_by(Assignment.week_no, Assignment.kind, Assignment.id)
    ))
    subs = {s.assignment_id: s for s in db.scalars(
        select(Submission).where(Submission.student_id == student.id,
                                 Submission.assignment_id.in_([a.id for a in items] or [0])))}
    work = [
        StudentWork(assignment_id=a.id, kind=a.kind, week_no=a.week_no, title=a.title, max_marks=float(a.max_marks),
                    due_at=a.due_at, submission_id=subs[a.id].id if a.id in subs else None,
                    result=assignment_svc.result_of(db, a, subs.get(a.id)))
        for a in items
    ]
    grades = grade_svc.student_grades(db, offering, student)
    return StudentClass(
        offering=offering_out(offering), enrolled=enrollment is not None and enrollment.status == "active",
        attendance=StudentAttendance(score=score, **attendance_svc.day_by_day(db, offering, days, joined)),
        work=work, parts=grades.parts, so_far=grades.so_far, grade=grades.grade,
    )


def detail(db: Session, user: User, student_id: int, academic_session: str, *, full: bool = False) -> StudentDetail:
    """full = the caller has checked that this person may see every student record."""
    student = _student(db, student_id)
    every = _classes_of(db, user, student, full)
    if not (full or is_admin(user)) and not every:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This student is not in any of your classes")

    sessions = {o.academic_session_id: o.academic_session for o in every}
    ordered = sorted(sessions.values(), key=lambda s: s.start_date, reverse=True)
    shown_ids = {o.id for o in db.scalars(
        in_academic_session(select(ClassOffering).join(AcademicSession), academic_session)
        .where(ClassOffering.id.in_([o.id for o in every] or [0]))).unique()}
    shown = sorted((o for o in every if o.id in shown_ids), key=lambda o: (o.subject.name, o.section.name))
    session_id = shown[0].academic_session_id if shown else (
        int(academic_session) if academic_session.isdigit() else None)
    return StudentDetail(
        student=profile(db, user, student, full),
        sessions=[AcademicSessionBrief.model_validate(s) for s in ordered],
        academic_session_id=session_id,
        classes=[_class_detail(db, o, student) for o in shown],
    )

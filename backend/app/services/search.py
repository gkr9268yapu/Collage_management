"""Search (Stage 10c): each role finds only what it may already see elsewhere in the app.

| Role    | Finds                                                                               |
|---------|-------------------------------------------------------------------------------------|
| student | my classes (current and past), their published assignments and DQs                   |
| teacher | my classes, their assignments and DQs, the students enrolled in them (name/number)   |
| admin   | students, teachers (name, login ID, number, email), subjects, classes                |
| office  | the students, for who may see the student records (Level 2, founder, a tick)         |

Classes always come from access.visible_offerings_stmt, so the permission rules are the same as the
rest of the app (teachers and students: no planned sessions, only their own classes; a head of program
also finds the classes of that program, but only with everything=true: the website asks for it, the app
shows a teacher their own classes).
"""
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.access import SEE, my_offerings_stmt, visible_offerings_stmt
from app.core.levels import is_admin, may_see_records
from app.core.student_fields import STUDY_STATUS, STUDYING
from app.models import (
    AcademicSession,
    Assignment,
    ClassOffering,
    Enrollment,
    Section,
    StudentProfile,
    Subject,
    TeacherProfile,
    User,
)
from app.schemas.search import MyTeacherOut, SearchHit, SearchOut

LIMIT = 8  # of each kind
MIN_LENGTH = 2


def _like(q: str) -> str:
    """"%q%" with the LIKE wildcards in the query taken literally (the collation ignores case and accents)."""
    return "%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _class_title(o: ClassOffering) -> str:
    return f"{o.subject.code} · {o.section.name}" if o.section else o.subject.code


def _offerings(user: User, everything: bool):
    return visible_offerings_stmt(user, SEE) if everything else my_offerings_stmt(user)


def _classes(db: Session, user: User, pattern: str, everything: bool) -> list[SearchHit]:
    stmt = (_offerings(user, everything)
            .join(Subject, Subject.id == ClassOffering.subject_id)
            .outerjoin(Section, Section.id == ClassOffering.section_id)
            .where(or_(Subject.code.like(pattern), Subject.name.like(pattern), Section.name.like(pattern)))
            .order_by(AcademicSession.start_date.desc(), Subject.code, ClassOffering.id).limit(LIMIT))
    return [SearchHit(kind="class", id=o.id, title=_class_title(o),
                      subtitle=f"{o.subject.name} · {o.academic_session.name}")
            for o in db.scalars(stmt).unique()]


def _work(db: Session, user: User, pattern: str, everything: bool) -> list[SearchHit]:
    offerings = _offerings(user, everything).with_only_columns(ClassOffering.id)
    stmt = (select(Assignment, ClassOffering)
            .join(ClassOffering, ClassOffering.id == Assignment.class_offering_id)
            .where(Assignment.class_offering_id.in_(offerings), Assignment.title.like(pattern)))
    if user.role == "student":
        stmt = stmt.where(Assignment.published_at.is_not(None))  # drafts are the teacher's
    stmt = stmt.order_by(Assignment.due_at.desc(), Assignment.id.desc()).limit(LIMIT)
    hits = []
    for a, o in db.execute(stmt).all():
        dq = a.kind == "discussion"
        hits.append(SearchHit(kind="dq" if dq else "assignment", id=a.id, title=a.title,
                              subtitle=f"{'DQ' if dq else 'Assignment'} · {_class_title(o)}"
                              + ("" if a.published_at else " · draft"),
                              offering_id=o.id))
    return hits


def _person_hit(u: User, number: str | None, extra: str | None) -> SearchHit:
    study = u.student_profile.study_status if u.student_profile else STUDYING
    state = STUDY_STATUS[study].lower() if study != STUDYING else None if u.is_active else "inactive" if not u.student_profile else "no login yet" if u.student_profile.no_login else "login off"
    parts = [p for p in (number or u.login_id, extra, state) if p]
    return SearchHit(kind=u.role, id=u.id, title=u.full_name, subtitle=" · ".join(parts))


def _my_students(db: Session, teacher: User, pattern: str, everything: bool) -> list[SearchHit]:
    offerings = _offerings(teacher, everything).with_only_columns(ClassOffering.id)
    enrolled = select(Enrollment.student_id).where(
        Enrollment.class_offering_id.in_(offerings), Enrollment.status == "active")
    stmt = (select(User, StudentProfile).join(StudentProfile, StudentProfile.user_id == User.id)
            .where(User.id.in_(enrolled),
                   or_(User.full_name.like(pattern), User.login_id.like(pattern),
                       StudentProfile.student_no.like(pattern)))
            .order_by(User.full_name).limit(LIMIT))
    return [_person_hit(u, p.student_no, None) for u, p in db.execute(stmt).all()]


def _people(db: Session, pattern: str, roles: tuple[str, ...] = ("student", "teacher")) -> list[SearchHit]:
    hits = []
    for role, profile, number in (("student", StudentProfile, StudentProfile.student_no),
                                  ("teacher", TeacherProfile, TeacherProfile.employee_no)):
        if role not in roles:
            continue
        stmt = (select(User, profile).outerjoin(profile, profile.user_id == User.id)
                .where(User.role == role, or_(User.full_name.like(pattern), User.login_id.like(pattern),
                                              User.email.like(pattern), number.like(pattern)))
                .order_by(User.is_active.desc(), User.full_name).limit(LIMIT))
        for u, p in db.execute(stmt).all():
            if role == "student":
                hits.append(_person_hit(u, p.student_no if p else None, p.program.code if p else None))
            else:
                hits.append(_person_hit(u, p.employee_no if p else None, p.designation if p else None))
    return hits


def _subjects(db: Session, pattern: str) -> list[SearchHit]:
    stmt = (select(Subject).where(or_(Subject.code.like(pattern), Subject.name.like(pattern)))
            .order_by(Subject.code).limit(LIMIT))
    return [SearchHit(kind="subject", id=s.id, title=f"{s.code} · {s.name}", subtitle=s.program.code,
                      program_id=s.program_id) for s in db.scalars(stmt)]


def search(db: Session, user: User, q: str, everything: bool = False) -> SearchOut:
    q = " ".join(q.split())
    if len(q) < MIN_LENGTH:
        return SearchOut(query=q, hits=[])
    pattern = _like(q)
    if user.role == "admin" or (everything and is_admin(user)):
        hits = _people(db, pattern) + _subjects(db, pattern) + _classes(db, user, pattern, True)
    elif user.role == "staff":  # the office has no classes
        hits = _people(db, pattern, ("student",)) if may_see_records(user) else []
    else:
        hits = _classes(db, user, pattern, everything) + _work(db, user, pattern, everything)
        if user.role == "teacher":
            hits += _my_students(db, user, pattern, everything)
    return SearchOut(query=q, hits=hits)


def my_teachers(db: Session, student: User) -> list[MyTeacherOut]:
    """The teachers of my classes this session (name, designation, email; never the phone)."""
    stmt = visible_offerings_stmt(student).where(AcademicSession.status == "current")
    out = []
    for o in db.scalars(stmt).unique():
        for t in o.teachers:
            if not t.is_active:
                continue
            out.append(MyTeacherOut(
                teacher_id=t.id, full_name=t.full_name, photo_id=t.photo_id,
                designation=t.teacher_profile.designation if t.teacher_profile else None, email=t.email,
                offering_id=o.id, subject_code=o.subject.code, subject_name=o.subject.name,
                section_name=o.section.name if o.section else None))
    return sorted(out, key=lambda m: (m.subject_code, m.full_name))

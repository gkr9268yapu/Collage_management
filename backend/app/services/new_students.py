"""The page New students (Stage 14, rules 2.1, 2.2 and 3.5): the admin chooses the section.

Two kinds of people wait here: accepted by admission, and students who come back after dropping out (same ID, same record).
With the section the person is a student at once: in the classes, on the attendance sheet, but without a login. An accepted
person has no ID yet either (rule 2.5). Then Enrollment makes the login (student_logins.py).

Way back: "Put back in the list", until attendance or anything else was written for the student.
"""
from collections import defaultdict
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import utcnow
from app.core.student_fields import DROPPED_OUT, IN_USERS, STUDYING
from app.models import (
    AcademicSession,
    Applicant,
    AttendanceRecord,
    ClassOffering,
    Enrollment,
    Program,
    Section,
    StudentLogin,
    StudentProfile,
    StudentStatus,
    User,
)
from app.models.base import NO_ID
from app.schemas.new_students import (
    NewStudent,
    NewStudentsOut,
    PlacedOut,
    PlacedStudent,
    PlaceIn,
    SectionChoice,
    WaitingProgram,
)
from app.services import student_details, student_status
from app.services.applicants import ACCEPTED, COLUMNS, conflict, error, wrong
from app.services.section_change import name as section_name

NO_PASSWORD = "!"  # no password fits to this, and without an ID nobody can log in anyway


def now() -> datetime:
    return utcnow().replace(microsecond=0)


# ---------- who waits ----------
def accepted_stmt():
    return select(Applicant).where(Applicant.status == ACCEPTED, Applicant.student_id.is_(None))


def back_stmt():
    """Came back after dropping out and has no section yet."""
    return (select(StudentLogin, User).join(User, User.id == StudentLogin.student_id).join(StudentProfile, StudentProfile.user_id == User.id)
            .where(StudentLogin.came_back.is_(True), StudentLogin.placed_at.is_(None), StudentProfile.study_status == DROPPED_OUT))


def waiting(db: Session, program_id: int | None = None) -> int:
    a, b = accepted_stmt(), back_stmt()
    if program_id is not None:
        a, b = a.where(Applicant.program_id == program_id), b.where(StudentProfile.program_id == program_id)
    return sum(db.scalar(s.with_only_columns(func.count(), maintain_column_froms=True)) for s in (a, b))


def _running(db: Session) -> dict[int, list[ClassOffering]]:
    """section -> its classes that are not over"""
    out = defaultdict(list)
    for o in db.scalars(select(ClassOffering).join(AcademicSession, AcademicSession.id == ClassOffering.academic_session_id)
                        .where(AcademicSession.status != "completed").order_by(AcademicSession.start_date, ClassOffering.id)).unique():
        out[o.section_id].append(o)
    return out


def _lines(offerings: list[ClassOffering]) -> list[str]:
    """One line for each session: "Jan-Feb 2027: Database, Statistics"."""
    by_session = defaultdict(list)
    for o in offerings:
        by_session[o.academic_session.name].append(o.subject.name)
    return [f"{session}: {', '.join(names)}" for session, names in by_session.items()]


def _taken(db: Session) -> dict[int, int]:
    return dict(db.execute(select(StudentProfile.section_id, func.count()).where(
        StudentProfile.study_status == STUDYING, StudentProfile.section_id.is_not(None)).group_by(StudentProfile.section_id)).tuples().all())


def page(db: Session) -> NewStudentsOut:
    students = [NewStudent(
        applicant_id=a.id, student_id=None, student_no=None, full_name=a.full_name, phone=a.phone, program_id=a.program_id, program=a.program.code,
        session=a.session.name if a.session else None, wish=a.wish, reason=None, old_section=None, since=a.answered_at)
        for a in db.scalars(accepted_stmt())]
    for row, u in db.execute(back_stmt()).all():
        p = u.student_profile
        students.append(NewStudent(
            applicant_id=None, student_id=u.id, student_no=p.student_no, full_name=u.full_name, phone=u.phone, program_id=p.program_id,
            program=p.program.code, session=None, wish=None, reason=row.reason,
            old_section=section_name(p.section, p.program.code) if p.section else None, since=row.created_at))
    students.sort(key=lambda s: (s.since, s.full_name))
    count, taken, classes = defaultdict(int), _taken(db), _running(db)
    for s in students:
        count[s.program_id] += 1
    programs = [p for p in db.scalars(select(Program).order_by(Program.code)) if p.is_active or count[p.id]]
    return NewStudentsOut(
        programs=[WaitingProgram(id=p.id, code=p.code, name=p.name, waiting=count[p.id]) for p in programs],
        sections=[SectionChoice(id=s.id, program_id=s.program_id, name=f"{s.name} ({s.batch_year})" if s.batch_year else s.name,
                                students=taken.get(s.id, 0), seats=s.seats, classes=_lines(classes[s.id]))
                  for s in db.scalars(select(Section).where(Section.is_active.is_(True)).order_by(Section.name, Section.batch_year)).unique()],
        students=students, placed=_placed(db))


def _placed(db: Session) -> list[PlacedStudent]:
    rows = db.execute(select(StudentLogin, User).join(User, User.id == StudentLogin.student_id).join(StudentProfile, StudentProfile.user_id == User.id)
                      .where(StudentLogin.placed_at.is_not(None), StudentLogin.made_at.is_(None), StudentProfile.no_login.is_(True),
                             StudentProfile.study_status == STUDYING).order_by(StudentLogin.placed_at.desc(), StudentLogin.id.desc())).all()
    marked = _with_attendance(db, rows)
    return [PlacedStudent(student_id=u.id, full_name=u.full_name, program=u.student_profile.program.code,
                          section=u.student_profile.section.name if u.student_profile.section else "", placed_at=r.placed_at, came_back=r.came_back,
                          stays=_stays(u, u.id in marked)) for r, u in rows]


def _with_attendance(db: Session, rows) -> set[int]:
    """Whose attendance was taken since the section was chosen."""
    since = {u.id: r.placed_at for r, u in rows}
    return {s for s, at in db.execute(select(AttendanceRecord.student_id, func.max(AttendanceRecord.created_at)).where(
        AttendanceRecord.student_id.in_(since)).group_by(AttendanceRecord.student_id)).tuples() if at >= since[s]} if since else set()


def _stays(u: User, marked: bool) -> str | None:
    if marked:
        return "Attendance was taken already. Ask for a section change instead"
    return None


# ---------- choosing the section ----------
def place(db: Session, actor: User, body: PlaceIn) -> PlacedOut:
    """All or nobody."""
    applicants, back = list(dict.fromkeys(body.applicant_ids)), list(dict.fromkeys(body.student_ids))
    if not applicants and not back:
        raise wrong("Tick at least one student")
    section = db.scalar(select(Section).where(Section.id == body.section_id).with_for_update(of=Section))
    if section is None or not section.is_active:
        raise wrong("Section not found")
    n = len(applicants) + len(back)
    taken = _taken(db).get(section.id, 0)
    if section.seats is not None and taken + n > section.seats and not body.full_ok:
        raise conflict(f"Section {section.name} has {section.seats} seats and {taken} student{'' if taken == 1 else 's'}. "
                       f"With {'this one' if n == 1 else f'these {n}'} it has {taken + n}")
    at, names, joined, classes = now(), [], set(), _running(db)[section.id]
    try:
        for i in applicants:
            u, start = _make_student(db, actor, i, section, at)
            names.append(u.full_name)
            joined |= _join(db, u, classes, start)
        for i in back:
            u = _place_again(db, actor, i, section, at)
            names.append(u.full_name)
            joined |= _join(db, u, classes, None)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise conflict("Somebody else chose a section for one of them at the same moment. Open the page again") from None
    return PlacedOut(section=f"{section.program.code}-{section.name}", students=names, classes=_lines([o for o in classes if o.id in joined]))


def _make_student(db: Session, actor: User, applicant_id: int, section: Section, at: datetime) -> tuple[User, AcademicSession | None]:
    a = db.scalar(select(Applicant).where(Applicant.id == applicant_id).with_for_update(of=Applicant).execution_options(populate_existing=True))
    if a is None or a.status != ACCEPTED or a.student_id is not None:
        raise conflict(f"{a.full_name if a else 'One of them'} does not wait for a section any more. Open the page again")
    if a.program_id != section.program_id:
        raise wrong(f"{a.full_name} wants to study {a.program.code}. Choose a section of that program")
    values, problems = student_details.clean({**a.details, **{key: getattr(a, column) for key, column in COLUMNS.items()}})
    if problems:
        raise wrong(f"{a.full_name}: {'; '.join(problems)}. Admission can correct it")
    if values.get("email") and db.scalar(select(User.id).where(User.email == values["email"])) is not None:
        raise conflict(f"{a.full_name}: the email {values['email']} belongs to another account. Admission can correct it")
    u = User(role="student", login_id=NO_ID, full_name=a.full_name, password_hash=NO_PASSWORD, must_change_password=True, is_active=False)
    u.student_profile = StudentProfile(student_no=NO_ID, program_id=a.program_id, section_id=section.id, batch_year=section.batch_year, no_login=True)
    for key, value in values.items():  # (the name stays as admission wrote it)
        setattr(u if key in IN_USERS else u.student_profile, key, value)
    db.add(u)
    db.flush()
    a.student_id = u.id
    db.add(StudentLogin(student_id=u.id, came_back=False, placed_by=actor.id, placed_at=at))
    return u, a.session


def _place_again(db: Session, actor: User, student_id: int, section: Section, at: datetime) -> User:
    u = db.get(User, student_id, with_for_update=True)
    row = db.scalar(back_stmt().with_only_columns(StudentLogin).where(StudentLogin.student_id == student_id)
                    .order_by(StudentLogin.id.desc()).limit(1)) if u is not None else None
    if row is None:
        raise conflict(f"{u.full_name if u else 'One of them'} does not wait for a section any more. Open the page again")
    p = u.student_profile
    if p.program_id != section.program_id:
        raise wrong(f"{u.full_name} studies {p.program.code}. Choose a section of that program")
    row.old_section_id, row.placed_by, row.placed_at = p.section_id, actor.id, at
    p.section_id, p.no_login = section.id, True  # (no_login alone keeps the login closed)
    student_status.study_again(db, actor, u, row.reason)
    return u


def _join(db: Session, u: User, classes: list[ClassOffering], start: AcademicSession | None) -> set[int]:
    """All classes of the section that are not over. Somebody who applied for a later session starts with that one."""
    db.flush()
    there = {e.class_offering_id: e for e in db.scalars(select(Enrollment).where(Enrollment.student_id == u.id))}
    before = {}
    for o in classes:
        if start is not None and o.academic_session.start_date < start.start_date:
            continue
        if (e := there.get(o.id)) is None:
            db.add(Enrollment(class_offering_id=o.id, student_id=u.id))
            before[str(o.id)] = None
        else:
            before[str(o.id)], e.status = e.status, "active"
    row = db.scalar(select(StudentLogin).where(StudentLogin.student_id == u.id).order_by(StudentLogin.id.desc()).limit(1))
    row.joined_classes = before
    return {int(i) for i in before}


# ---------- the ways back ----------
def put_back(db: Session, student_id: int) -> None:
    """The section was wrong: the person waits in the list again."""
    u = db.get(User, student_id, with_for_update=True)
    row = db.scalar(select(StudentLogin).where(StudentLogin.student_id == student_id).order_by(StudentLogin.id.desc()).limit(1))
    if u is None or row is None or row.placed_at is None:
        raise error(404, "Student not found")
    p = u.student_profile
    if row.made_at is not None or not p.no_login:
        raise conflict(f"{u.full_name} has a login by now. Ask for a section change instead")
    if p.study_status != STUDYING:
        raise conflict(f"The status of {u.full_name} was changed by now")
    if why := _stays(u, bool(_with_attendance(db, [(row, u)]))):
        raise conflict(f"{u.full_name}: {why}")
    try:
        _take_back(db, u, row)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise conflict(f"Something was written for {u.full_name} by now, so this is not possible any more. Ask for a section change instead") from None


def _take_back(db: Session, u: User, row: StudentLogin) -> None:
    mine = list(db.scalars(select(Enrollment).where(Enrollment.student_id == u.id)))
    if row.came_back:
        before = row.joined_classes or {}
        for e in mine:
            if (key := str(e.class_offering_id)) not in before:
                continue
            if before[key] is None:
                db.delete(e)
            else:
                e.status = before[key]
        last = db.scalar(select(StudentStatus).where(StudentStatus.student_id == u.id).order_by(StudentStatus.id.desc()).limit(1))
        db.delete(last)
        p = u.student_profile
        p.study_status, p.section_id, p.no_login = DROPPED_OUT, row.old_section_id, False
        row.placed_by = row.placed_at = row.old_section_id = row.accounts_by = row.accounts_at = row.joined_classes = None
        return
    a = db.scalar(select(Applicant).where(Applicant.student_id == u.id).with_for_update(of=Applicant))
    a.student_id = None
    for e in mine:
        db.delete(e)
    db.delete(row)
    db.flush()
    db.delete(u)


# ---------- coming back after dropping out (3.5) ----------
def come_back(db: Session, student: User, reason: str) -> None:
    """The student goes to the list New students. Nothing else changes until the admin chooses the section there."""
    db.refresh(student, with_for_update=True)
    if db.execute(back_stmt().where(StudentLogin.student_id == student.id)).first() is not None:
        raise conflict(f"{student.full_name} waits in the list New students already")
    db.add(StudentLogin(student_id=student.id, came_back=True, reason=reason))
    db.commit()


def not_back(db: Session, student_id: int) -> None:
    row = db.execute(back_stmt().where(StudentLogin.student_id == student_id)).first()
    if row is None:
        raise error(404, "This student does not wait in the list")
    db.delete(row[0])
    db.commit()

"""Putting students into class offerings and teachers onto them."""
from fastapi import HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.student_fields import STUDY_WORDS, STUDYING
from app.models import ClassOffering, Enrollment, Section, StudentProfile, StudentRequest, Subject, User


def check_offering_parts(db: Session, subject_id: int, section_id: int) -> None:
    """A class offering's subject and section must belong to the same program."""
    subject = db.get(Subject, subject_id)
    section = db.get(Section, section_id)
    if subject is None or section is None:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Subject or section not found")
    if subject.program_id != section.program_id:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Subject and section belong to different programs",
        )


def _enroll(db: Session, offering: ClassOffering, student_ids: list[int], save: bool = True) -> tuple[int, int]:
    """Enroll the given students. Returns (newly enrolled, already enrolled).
    A previously dropped enrollment is made active again. save=False only counts (a preview)."""
    existing = {
        e.student_id: e
        for e in db.scalars(
            select(Enrollment).where(
                Enrollment.class_offering_id == offering.id,
                Enrollment.student_id.in_(student_ids),
            )
        )
    }
    enrolled = already = 0
    for sid in dict.fromkeys(student_ids):  # keeps order, removes repeats
        e = existing.get(sid)
        if e is None:
            db.add(Enrollment(class_offering_id=offering.id, student_id=sid))
            enrolled += 1
        elif e.status != "active":
            e.status = "active"
            enrolled += 1
        else:
            already += 1
    if save:
        db.commit()
    else:
        db.rollback()
    return enrolled, already


def section_students(db: Session, section_id: int, session_id: int) -> list[int]:
    """Who studies in this section in this session. After a section change "from the next session on" the student
    already has the new section, but finishes the running session in the old one (3.1)."""
    stay: dict[int, int] = {}  # student -> the section of this session
    for c in db.execute(select(StudentRequest.student_id, StudentRequest.takes_effect, StudentRequest.last_session_id,
                               StudentRequest.from_section_id)
                        .where(StudentRequest.kind == "section_change", StudentRequest.status == "approved")
                        .order_by(StudentRequest.answered_at, StudentRequest.id)):
        if c.takes_effect == "now":
            stay.pop(c.student_id, None)
        elif c.last_session_id == session_id:
            stay.setdefault(c.student_id, c.from_section_id)
    here = [i for i, s in stay.items() if s == section_id]
    gone = [i for i, s in stay.items() if s != section_id]
    return list(db.scalars(
        select(User.id).join(StudentProfile, StudentProfile.user_id == User.id).where(
            User.role == "student", StudentProfile.study_status == STUDYING, User.id.not_in(gone),
            or_(StudentProfile.section_id == section_id, User.id.in_(here)))))


def enroll_whole_section(db: Session, offering: ClassOffering) -> tuple[int, int]:
    ids = section_students(db, offering.section_id, offering.academic_session_id)
    return _enroll(db, offering, ids) if ids else (0, 0)


def enroll_students(db: Session, offering: ClassOffering, student_ids: list[int], save: bool = True) -> tuple[int, int]:
    """Students must exist, be studying, and belong to the offering's program."""
    program_id = offering.subject.program_id
    found = {
        u.id: u
        for u in db.scalars(select(User).where(User.id.in_(student_ids), User.role == "student"))
    }
    problems = []
    for sid in dict.fromkeys(student_ids):
        u = found.get(sid)
        if u is None:
            problems.append(f"{sid}: not a student")
        elif (now := u.student_profile.study_status) != STUDYING:
            problems.append(f"{u.full_name} ({u.login_id}) {STUDY_WORDS[now]}")
        elif u.student_profile.program_id != program_id:
            problems.append(f"{sid}: belongs to a different program")
    if problems:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            {"message": "Nobody was enrolled", "errors": problems},
        )
    return _enroll(db, offering, student_ids, save)


def student_ids_from_numbers(db: Session, numbers: list[str]) -> list[int]:
    """Look up student ids from student numbers (used by CSV enrollment)."""
    rows = dict(
        db.execute(
            select(StudentProfile.student_no, StudentProfile.user_id).where(
                StudentProfile.student_no.in_(numbers)
            )
        ).all()
    )
    lower = {k.lower(): v for k, v in rows.items()}
    missing = [n for n in numbers if n.lower() not in lower]
    if missing:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            {"message": "Nobody was enrolled", "errors": [f"{n}: unknown student_no" for n in missing]},
        )
    return [lower[n.lower()] for n in numbers]

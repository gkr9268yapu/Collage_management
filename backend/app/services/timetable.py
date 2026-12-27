"""Timetable CSV: set up a whole session (or a whole year) in one upload.

Each row means: "in SESSION, SECTION studies SUBJECT, taught by TEACHER".
For every row the server
  1. creates the class (subject + section + session) if it doesn't exist yet,
  2. assigns the teacher (if employee_no is given),
  3. enrolls every active student of the section.

All-or-nothing, like the other imports: if any row is wrong nothing changes and
every problem is listed with its line number. Uploading the same file again
changes nothing (no duplicates). Students the admin removed (dropped) from a
class by hand stay removed.
"""
from collections import defaultdict
from dataclasses import dataclass

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.student_fields import STUDYING
from app.models import (
    AcademicSession,
    ClassOffering,
    Enrollment,
    Program,
    Section,
    StudentProfile,
    Subject,
    TeacherAssignment,
    TeacherProfile,
    User,
)
from app.services.table_import import read_table

REQUIRED = ["session", "subject_code", "section_name"]
OPTIONAL = ["employee_no", "program_code", "batch_year"]
# optional: employee_no, program_code (only if two programs share a subject code),
#           batch_year (only if a program has two sections with the same name)


@dataclass
class TimetableResult:
    rows: int
    classes_created: int
    teachers_assigned: int
    students_enrolled: int
    columns: dict[str, str]


def _pick_pairs(subjects: list[Subject], sections: list[Section]) -> list[tuple[Subject, Section]]:
    """Subject and section must be in the same program."""
    return [(su, se) for su in subjects for se in sections if su.program_id == se.program_id]


def import_timetable(db: Session, content: bytes, preview: bool = False) -> TimetableResult:
    """preview=True: check everything and count what would change, then undo it (nothing is saved)."""
    table = read_table(db, content, REQUIRED, OPTIONAL)
    rows = table.rows
    errors: list[dict] = []

    sessions = {s.name.lower(): s for s in db.scalars(select(AcademicSession))}
    programs = {p.code.upper(): p for p in db.scalars(select(Program))}
    subjects_by_code: dict[str, list[Subject]] = defaultdict(list)
    for s in db.scalars(select(Subject)):
        subjects_by_code[s.code.upper()].append(s)
    sections_by_name: dict[str, list[Section]] = defaultdict(list)
    for s in db.scalars(select(Section)):
        sections_by_name[s.name.upper()].append(s)
    teachers = {
        no.lower(): user
        for user, no in db.execute(
            select(User, TeacherProfile.employee_no).join(TeacherProfile, TeacherProfile.user_id == User.id)
        ).all()
    }

    # planned work: (session_id, subject_id, section_id) -> set of teacher ids
    plan: dict[tuple[int, int, int], set[int]] = {}
    for line, row in rows:
        def fail(msg: str) -> None:
            errors.append({"line": line, "error": msg})

        session = sessions.get(row.get("session", "").lower())
        if session is None:
            fail(f"unknown session {row.get('session')!r} (create it first)")
            continue
        if session.status == "completed":
            fail(f"session {session.name} is completed")
            continue

        code, sec_name = row["subject_code"].upper(), row["section_name"].upper()
        subjects, sections = subjects_by_code.get(code, []), sections_by_name.get(sec_name, [])
        if program_code := (row.get("program_code") or "").upper():
            program = programs.get(program_code)
            if program is None:
                fail(f"unknown program_code {program_code}")
                continue
            subjects = [s for s in subjects if s.program_id == program.id]
            sections = [s for s in sections if s.program_id == program.id]
        if batch := row.get("batch_year"):
            sections = [s for s in sections if str(s.batch_year) == batch]
        if not subjects:
            fail(f"unknown subject_code {code}")
            continue
        if not sections:
            fail(f"unknown section {sec_name}")
            continue
        pairs = _pick_pairs(subjects, sections)
        if not pairs:
            fail(f"subject {code} and section {sec_name} belong to different programs")
            continue
        if len(pairs) > 1:
            fail(f"{code} / {sec_name} exists in more than one program or batch: add program_code or batch_year")
            continue
        subject, section = pairs[0]
        if not (subject.is_active and section.is_active):
            fail(f"subject {code} or section {sec_name} is deactivated")
            continue

        teacher_ids = plan.setdefault((session.id, subject.id, section.id), set())
        if emp := row.get("employee_no"):
            teacher = teachers.get(emp.lower())
            if teacher is None:
                fail(f"unknown employee_no {emp}")
                continue
            if not teacher.is_active:
                fail(f"teacher {emp} is deactivated")
                continue
            teacher_ids.add(teacher.id)

    if errors:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, {"message": "Nothing was changed", "errors": errors}
        )

    # ---- everything is valid: apply it in one transaction ----
    classes_created = teachers_assigned = students_enrolled = 0
    students_of_section: dict[int, list[int]] = {}
    for (session_id, subject_id, section_id), teacher_ids in plan.items():
        offering = db.scalar(select(ClassOffering).where(
            ClassOffering.academic_session_id == session_id,
            ClassOffering.subject_id == subject_id,
            ClassOffering.section_id == section_id,
        ))
        if offering is None:
            offering = ClassOffering(academic_session_id=session_id, subject_id=subject_id, section_id=section_id)
            db.add(offering)
            db.flush()
            classes_created += 1

        assigned = set(db.scalars(select(TeacherAssignment.teacher_id).where(
            TeacherAssignment.class_offering_id == offering.id)))
        for tid in teacher_ids - assigned:
            db.add(TeacherAssignment(class_offering_id=offering.id, teacher_id=tid))
            teachers_assigned += 1

        if section_id not in students_of_section:
            students_of_section[section_id] = list(db.scalars(
                select(User.id).join(StudentProfile, StudentProfile.user_id == User.id).where(
                    User.role == "student", StudentProfile.study_status == STUDYING, StudentProfile.section_id == section_id)
            ))
        already = set(db.scalars(select(Enrollment.student_id).where(
            Enrollment.class_offering_id == offering.id)))  # includes dropped: leave those alone
        for sid in students_of_section[section_id]:
            if sid not in already:
                db.add(Enrollment(class_offering_id=offering.id, student_id=sid))
                students_enrolled += 1

    if preview:
        db.rollback()
    else:
        db.commit()
    return TimetableResult(len(rows), classes_created, teachers_assigned, students_enrolled, table.columns)

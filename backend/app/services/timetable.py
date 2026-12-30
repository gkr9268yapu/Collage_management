"""Timetable CSV: set up a whole session (or a whole year) in one upload.

Each row means: "in SESSION, SECTION studies SUBJECT, taught by TEACHER".
For every row the server
  1. creates the class (subject + section + session) if it doesn't exist yet,
  2. assigns the teacher (if employee_no is given),
  3. enrolls every active student of the section.

All-or-nothing, like the other imports: if any row is wrong nothing changes and
every problem is listed with its line number. Uploading the same file again
changes nothing (no duplicates).

Optional: when and where the class meets. `hour` is a class hour of the college ("Day 1"), or `start_time` and
`end_time` are written freely; `room`; `on_days` only when the time is for some weekdays ("Fri"). A file without these
columns leaves the times as they are. Clashes only warn. Students the admin removed (dropped) from a
class by hand stay removed.
"""
import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import time

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AcademicSession,
    ClassOffering,
    Enrollment,
    Program,
    Section,
    Subject,
    TeacherAssignment,
    TeacherProfile,
    User,
)
from app.schemas.timetable import TimeIn
from app.services import class_times
from app.services.calendar import parse_weekdays
from app.services.enrollments import section_students
from app.services.schedule import Schedule
from app.services.session_import import _weekdays
from app.services.table_import import read_table

REQUIRED = ["session", "subject_code", "section_name"]
TIMES = ["hour", "start_time", "end_time", "room", "on_days"]
OPTIONAL = ["employee_no", "program_code", "batch_year", *TIMES]
_TIME = re.compile(r"(\d{1,2})(?:[:.](\d{2}))?(?::\d{2})?\s*([ap])?\.?m?\.?$", re.IGNORECASE)
_HOUR = re.compile(r"(.*?)[\s,:-]*(\d{1,2})\s*(?:st|nd|rd|th)?\s*(?:class|period|hour)?$", re.IGNORECASE)
# optional: employee_no, program_code (only if two programs share a subject code),
#           batch_year (only if a program has two sections with the same name)


@dataclass
class TimetableResult:
    rows: int
    classes_created: int
    teachers_assigned: int
    students_enrolled: int
    columns: dict[str, str]
    times_set: int = 0
    warnings: list[str] = field(default_factory=list)


def read_time(text: str) -> time:
    """"10:30", "10.30", "2:15 PM", "14:15:00" (Excel)."""
    found = _TIME.search(text.strip())
    if found:
        hour, minute, half = int(found[1]), int(found[2] or 0), (found[3] or "").lower()
        if half and 1 <= hour <= 12:
            hour = hour % 12 + (12 if half == "p" else 0)
        if (found[2] or half) and hour < 24 and minute < 60:
            return time(hour, minute)
    raise ValueError(f"{text!r} is not a time; write it like 10:30 or 2:15 PM")


def _time_of(row: dict[str, str], hours: dict[str, dict[int, int]]) -> TimeIn | None:
    """The time and room of one row, or None when it has none. ValueError: what is wrong with it."""
    hour, start, end, room = (row.get(k, "") for k in ("hour", "start_time", "end_time", "room"))
    if not (hour or start or end):
        return None  # a room or days alone say nothing: older files can have such columns
    if len(room) > 40:
        raise ValueError("room: at most 40 characters")
    if hour:
        if start or end:
            raise ValueError("write either the hour, or start_time and end_time")
        found = _HOUR.match(hour.strip())
        shift = " ".join(found[1].split()).casefold() if found else ""
        numbers = hours.get(shift) if shift else next(iter(hours.values())) if len(hours) == 1 else None
        if not found or not numbers or int(found[2]) not in numbers:
            known = ", ".join(f"{s.capitalize()} {n}" for s, ns in hours.items() for n in ns) or "none yet, write them in Settings first"
            raise ValueError(f"unknown class hour {hour!r}; known: {known}")
        return TimeIn(hour_id=numbers[int(found[2])], room=room or None)
    if not (start and end):
        raise ValueError("a time needs the hour, or start_time and end_time")
    first, last = read_time(start), read_time(end)
    if last <= first:
        raise ValueError("end_time must be after start_time")
    return TimeIn(start=first, end=last, room=room or None)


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

    hours: dict[str, dict[int, int]] = defaultdict(dict)
    for h in class_times.hours_out(db):
        hours[h.shift.casefold()][h.number] = h.id
    times: dict[tuple[int, int, int], dict[int, TimeIn]] = defaultdict(dict)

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
        try:
            when = _time_of(row, hours)
            days = [0] if when is None or not row.get("on_days") else _weekdays(row["on_days"])
        except ValueError as e:
            fail(str(e))
            continue
        if when is not None:
            weekdays = parse_weekdays(session.class_weekdays)
            if any(d and d not in weekdays for d in days):
                fail(f"on_days: {session.name} has no class on all of these days")
            elif days == weekdays:
                days = [0]
            for d in days:
                if times[session.id, subject.id, section.id].setdefault(d, when) != when:
                    fail(f"{code} / {sec_name} has two different times for the same day")
                    break

    if errors:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, {"message": "Nothing was changed", "errors": errors}
        )

    # ---- everything is valid: apply it in one transaction ----
    classes_created = teachers_assigned = students_enrolled = times_set = 0
    timed: list[ClassOffering] = []
    students_of_section: dict[tuple[int, int], list[int]] = {}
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

        if (session_id, subject_id, section_id) in times:
            times_set += class_times.put_times(db, offering, times[session_id, subject_id, section_id])
            timed.append(offering)

        if (section_id, session_id) not in students_of_section:
            students_of_section[(section_id, session_id)] = section_students(db, section_id, session_id)
        already = set(db.scalars(select(Enrollment.student_id).where(
            Enrollment.class_offering_id == offering.id)))  # includes dropped: leave those alone
        for sid in students_of_section[(section_id, session_id)]:
            if sid not in already:
                db.add(Enrollment(class_offering_id=offering.id, student_id=sid))
                students_enrolled += 1

    warnings = _rooms_without_time(rows) + _clashes(db, timed)
    if preview:
        db.rollback()
    else:
        db.commit()
    return TimetableResult(len(rows), classes_created, teachers_assigned, students_enrolled, table.columns, times_set, warnings)


def _rooms_without_time(rows) -> list[str]:
    lines = [str(line) for line, row in rows if row.get("room") and not any(row.get(k) for k in ("hour", "start_time", "end_time"))]
    return [f"The room is not saved without a time (line {', '.join(lines[:10])}{' and more' if len(lines) > 10 else ''})"] if lines else []


def _clashes(db: Session, offerings: list[ClassOffering]) -> list[str]:
    if not offerings:
        return []
    db.flush()
    for o in offerings:
        db.refresh(o)  # with its new teachers
    together = {o.id: o for o in class_times._together(db, [o.academic_session for o in offerings])}
    plan, seen, out = Schedule(db, together.values()), set(), []
    for o in offerings:
        seen.add(o.id)  # each pair once
        others = [x for x in together.values() if x.id not in seen]
        out += [f"{class_times.section_name(o)}, {o.subject.name}: {text}" for text in class_times.weekly_clashes(plan, o, others)]
    return out[:50]

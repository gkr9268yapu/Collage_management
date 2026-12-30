"""What a section change does with the classes, the attendance and the marks (Stage 12b part 2, rules 3.1 and 3.2).

From the next session on  The student finishes the running session in the old section. Only classes that have not
                          started yet change to the new section.
Now                       Also the running classes. A class of the same subject in the new section takes the student
                          over: the attendance goes along, and the marks if the admin wants that ("match by week").
A subject that the new section does not have stays in the old class.

The old class keeps what was written there; the student is listed as somebody who left (enrollments.status 'moved').
The new class gets copies. So nothing is lost, and a revert only takes the copies away again.

Match by week: week 3, assignment 1 goes to week 3, assignment 1 of the other class, as a percentage, because the full
marks can differ. The late cut is already in it. Work without a mark, or without a partner, does not go along.
`plan` finds all this out and saves nothing: the pages show it before anybody agrees (1.16), and `apply` does the same.
"""
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AcademicSession,
    AttendanceAudit,
    AttendanceRecord,
    AttendanceSheet,
    ClassOffering,
    ComponentMark,
    Enrollment,
    Section,
    StudentRequest,
    Submission,
    User,
)
from app.schemas.requests import MovedMark, SectionMove, SectionMoves
from app.services import assignments, attendance, grades, schedule, student_status
from app.services.schedule import Schedule


@dataclass
class Mark:
    what: str
    old: float
    old_max: float
    new: float
    new_max: float
    copy: Submission | ComponentMark


@dataclass
class Move:
    enrollment: Enrollment
    old: ClassOffering
    new: ClassOffering | None  # None: the new section does not have this subject
    days: list[tuple[date, AttendanceSheet, AttendanceRecord]] = field(default_factory=list)
    marks: list[Mark] = field(default_factory=list)
    left: list[str] = field(default_factory=list)  # work that can't go along, and why
    to_type: list[str] = field(default_factory=list)  # work of the new class that is closed already and has no mark after it

    @property
    def planned(self) -> bool:
        return self.old.academic_session.status == "planned"


def _numbered(items) -> dict[tuple[str, int, int], object]:
    """(kind, week, the how-manieth in that week) -> assignment"""
    count, out = defaultdict(int), {}
    for a in items:
        count[(a.kind, a.week_no)] += 1
        out[(a.kind, a.week_no, count[(a.kind, a.week_no)])] = a
    return out


def _find_marks(db: Session, move: Move, student: User) -> None:
    old, new = grades._published(db, move.old), grades._published(db, move.new)
    names, partner = grades._labels(old) | grades._labels(new), _numbered(new)
    by = {(s.assignment_id): s for s in db.scalars(select(Submission).where(
        Submission.student_id == student.id, Submission.assignment_id.in_([a.id for a in [*old, *new]] or [0])))}
    filled = {a.id for a in new if a.id in by}
    for key, a in _numbered(old).items():
        sub, there = by.get(a.id), partner.get(key)
        if sub is None:
            continue
        got = assignments.result_of(db, a, sub).final_marks
        if got is None:
            move.left.append(f"{names[a.id]}: handed in, but not marked yet")
        elif there is None:
            move.left.append(f"{names[a.id]}: the new class has no such work in week {a.week_no}")
        elif there.id not in filled:
            full, new_full = float(a.max_marks), float(there.max_marks)
            marks = round(got / full * new_full, 2) if full else 0
            filled.add(there.id)
            move.marks.append(Mark(names[there.id], got, full, marks, new_full, Submission(
                assignment_id=there.id, student_id=student.id, outside_app=True, submitted_at=sub.submitted_at, status="graded",
                marks=marks, feedback=sub.feedback, graded_by=sub.graded_by, graded_at=sub.graded_at, corrected_by=sub.corrected_by)))
    move.to_type += [names[a.id] for a in new if a.id not in filled and grades._closed(a, move.new)]

    typed = {(m.class_offering_id, m.component_id): m for m in db.scalars(select(ComponentMark).where(
        ComponentMark.student_id == student.id, ComponentMark.class_offering_id.in_((move.old.id, move.new.id))))}
    parts = [p for p in grades.components(db, move.new.subject_id, move.new) if p.type in grades.TYPED]
    for p in grades.components(db, move.old.subject_id, move.old):
        m = typed.get((move.old.id, p.id))
        there = next((x for x in parts if x.id == p.id or (x.class_offering_id and p.class_offering_id
                                                           and x.name.lower() == p.name.lower())), None)
        if m is None:
            continue
        if there is None:
            move.left.append(f"{p.name}: the new class has no such part")
        elif (move.new.id, there.id) not in typed:
            marks = round(float(m.marks) / float(p.max_marks) * float(there.max_marks), 2) if p.max_marks else 0
            move.marks.append(Mark(there.name, float(m.marks), float(p.max_marks), marks, float(there.max_marks), ComponentMark(
                component_id=there.id, class_offering_id=move.new.id, student_id=student.id, marks=marks,
                entered_by=m.entered_by, corrected_by=m.corrected_by)))


def _find_days(db: Session, move: Move, student: User) -> None:
    """All days, but not today when the new class has not taken it yet: its teacher marks the student there."""
    today, plan = attendance.today(), Schedule(db, [move.new])
    today_there = set(db.scalars(select(AttendanceSheet.for_day).where(
        AttendanceSheet.class_offering_id == move.new.id, AttendanceSheet.sheet_date == today)))
    for sheet, record in db.execute(
            select(AttendanceSheet, AttendanceRecord).join(AttendanceRecord, AttendanceRecord.sheet_id == AttendanceSheet.id)
            .where(AttendanceSheet.class_offering_id == move.old.id, AttendanceRecord.student_id == student.id, schedule.counts())
            .order_by(*schedule.IN_ORDER)).unique():
        # the same class of the timetable in the new section: it can take place on another day there, or not at all
        there = plan.meeting(move.new, sheet.for_day)
        if there is None or there.day is None or there.day > today or (there.day == today and sheet.for_day not in today_there):
            continue
        move.days.append((there.day, sheet, record))


def _old_sections(db: Session, student: User) -> set[int]:
    """The section now, and the one of a running session if the student changed "from the next session on" before."""
    return {student.student_profile.section_id, *db.scalars(
        select(StudentRequest.from_section_id).join(AcademicSession, AcademicSession.id == StudentRequest.last_session_id).where(
            StudentRequest.student_id == student.id, StudentRequest.kind == "section_change", StudentRequest.status == "approved",
            AcademicSession.status == "current"))}


def plan(db: Session, student: User, to: Section) -> list[Move]:
    out, old = [], _old_sections(db, student)
    for e, o in student_status.running_classes(db, [student.id]).get(student.id, []):
        if o.section_id not in old or o.section_id == to.id:
            continue  # a class in another section, for example a subject that is repeated: it stays
        move = Move(e, o, db.scalar(select(ClassOffering).where(
            ClassOffering.subject_id == o.subject_id, ClassOffering.section_id == to.id,
            ClassOffering.academic_session_id == o.academic_session_id)))
        if move.new is not None and not move.planned:
            _find_days(db, move, student)
            _find_marks(db, move, student)
        out.append(move)
    return out


def name(s: Section, code: str) -> str:
    return f"{code}-{s.name}" + (f" ({s.batch_year})" if s.batch_year else "")


def show(db: Session, student: User, to: Section) -> SectionMoves:
    moves, code = plan(db, student, to), student.student_profile.program.code
    has = {(o.subject_id, o.academic_session_id) for _, o in student_status.running_classes(db, [student.id]).get(student.id, [])}
    more = db.scalars(select(ClassOffering).join(AcademicSession, AcademicSession.id == ClassOffering.academic_session_id).where(
        ClassOffering.section_id == to.id, AcademicSession.status != "completed").order_by(AcademicSession.start_date, ClassOffering.id))
    return SectionMoves(
        to_section=name(to, code),
        classes=[SectionMove(
            subject=m.old.subject.name, session=m.old.academic_session.name, planned=m.planned,
            from_section=name(m.old.section, code), moves=m.new is not None, attendance_days=len(m.days),
            marks=[MovedMark(what=x.what, old=x.old, old_max=x.old_max, new=x.new, new_max=x.new_max) for x in m.marks],
            left=m.left, to_type=m.to_type) for m in moves],
        also=[f"{o.subject.name}, {o.academic_session.name}" for o in more.unique()
              if (o.subject_id, o.academic_session_id) not in has])


def _join(db: Session, move: Move) -> None:
    """Joined on the same day as before, so the class days that count stay the same."""
    e = db.scalar(select(Enrollment).where(Enrollment.class_offering_id == move.new.id,
                                           Enrollment.student_id == move.enrollment.student_id))
    if e is None:
        db.add(Enrollment(class_offering_id=move.new.id, student_id=move.enrollment.student_id, created_at=move.enrollment.created_at))
    else:
        e.status = "active"


def _copy_days(db: Session, actor: User, move: Move) -> None:
    sheets = {(s.for_day, s.sheet_date): s for s in db.scalars(select(AttendanceSheet).where(AttendanceSheet.class_offering_id == move.new.id))}
    for day, old_sheet, r in move.days:
        sheet = sheets.get((old_sheet.for_day, day))
        if sheet is None:  # the new class has not taken this day: only this student is on it
            sheet = AttendanceSheet(class_offering_id=move.new.id, sheet_date=day, for_day=old_sheet.for_day, taken_by=old_sheet.taken_by)
            db.add(sheet)
            db.flush()
        there = next((x for x in sheet.records if x.student_id == r.student_id), None)
        before = there.status if there else None
        if there is None:
            there = AttendanceRecord(sheet_id=sheet.id, student_id=r.student_id, status=r.status, marked_by=r.marked_by,
                                     corrected_by=r.corrected_by, client_marked_at=r.client_marked_at)
            db.add(there)
        elif before == r.status:
            continue
        else:  # the student was in this section before, and came back: the newer value counts
            there.status, there.marked_by, there.corrected_by = r.status, r.marked_by, r.corrected_by
            there.version += 1
        db.flush()
        db.add(AttendanceAudit(record_id=there.id, old_status=before, new_status=r.status, changed_by=actor.id, source="admin"))


def apply(db: Session, actor: User, r: StudentRequest) -> None:
    """The caller saves, so it is one line of the change history, and one revert takes everything back."""
    now = r.takes_effect == "now"
    for m in plan(db, r.student, r.to_section):
        if m.new is None or not (now or m.planned):
            continue
        _join(db, m)
        if m.planned:
            db.delete(m.enrollment)
            continue
        m.enrollment.status = "moved"
        _copy_days(db, actor, m)
        if r.marks_rule == "by_week":
            db.add_all(x.copy for x in m.marks)
    r.student.student_profile.section_id = r.to_section_id
    if not now:
        r.last_session_id = db.scalar(select(AcademicSession.id).where(AcademicSession.status == "current")
                                      .order_by(AcademicSession.start_date.desc()).limit(1))

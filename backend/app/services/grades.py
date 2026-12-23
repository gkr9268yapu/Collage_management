"""How a subject's total is made (this college's rules, checked on the server).

Parts of the total
- Attendance: always a part; 100 % = attendance_max_marks (68) using the attendance rule.
- The admin adds the subject's other parts (grade_components):
    discussion -> filled from the DQ marks       assignment -> filled from the assignment marks
    exam/other -> typed in by the teacher or admin (e.g. "Class activity")
- Filled parts: earned / possible x the part's max.  64 of 80 possible, part max 20 -> 16.
  An assignment / DQ counts once it is MARKED, or once its closing date has passed (or the
  session finished) -> blank work then counts 0. Open, unmarked work is left out until then.
  The marks used are after the late penalty. A mark typed for work sent outside the app has
  no late penalty.
- A part with nothing in it yet shows blank and counts 0.

Total, percent, letter
- total = all parts added;  percent = total / (68 + the parts' max) x 100
- letter = the highest letter whose min_percent <= the exact percent (89.6 % = B, no rounding up).

When marks are shown (asked by the college)
- During the session: no attendance mark and no total for anyone (1 day present would show 68/68).
- After the admin marks the session completed: teachers/admin see the attendance mark and the total,
  and the teacher or admin can PUBLISH the class's grades (and unpublish to fix a mistake).
- Students see each DQ / assignment mark as soon as it is given. The attendance mark, typed marks
  (class activity) and the total only once the session is completed AND the grades are published.
"""
from collections import defaultdict
from dataclasses import dataclass

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.csv_safe import safe_cell
from app.core.database import local_day
from app.models import (
    Assignment,
    AttendanceRecord,
    AttendanceSheet,
    ClassOffering,
    ComponentMark,
    Enrollment,
    GradeComponent,
    GradeScale,
    Submission,
    User,
)
from app.schemas.academics import offering_out
from app.schemas.grades import (
    ComponentOut,
    Grade,
    Gradebook,
    GradebookRow,
    ItemMark,
    MarksIn,
    PartMark,
    PartsOut,
    ScaleIn,
    ScaleOut,
    StudentBrief,
    StudentGrades,
)
from app.services import assignments as assignment_rules
from app.services.attendance import (
    ClassDays,
    _sheets,
    _statuses_by_student,
    class_days_by_student,
    roster,
    score_out,
    session_ended,
)
from app.services.attendance_marks import load_rule

TYPED = ("exam", "other")


# ---------- mark parts (admin) ----------
def components(db: Session, subject_id: int) -> list[GradeComponent]:
    return list(db.scalars(
        select(GradeComponent).where(GradeComponent.subject_id == subject_id)
        .order_by(GradeComponent.sort_order, GradeComponent.id)
    ))


def parts_out(db: Session, subject_id: int, offering: ClassOffering | None = None) -> PartsOut:
    """With `offering`: the attendance part uses that class's attendance max (e.g. 50 instead of 68)."""
    rule = load_rule(db, offering)
    parts = [ComponentOut(id=None, name="Attendance", type="attendance", max_marks=rule.max_marks, typed=False)]
    parts += [ComponentOut(id=c.id, name=c.name, type=c.type, max_marks=float(c.max_marks), typed=c.type in TYPED)
              for c in components(db, subject_id)]
    return PartsOut(subject_id=subject_id, parts=parts, total_max=round(sum(p.max_marks for p in parts), 2))


def save_components(db: Session, subject_id: int, body) -> PartsOut:
    existing = {c.id: c for c in components(db, subject_id)}
    wanted_ids = {c.id for c in body.components if c.id is not None}
    unknown = wanted_ids - set(existing)
    if unknown:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "A part does not belong to this subject")

    for gone_id in set(existing) - wanted_ids:
        if db.scalar(select(ComponentMark.id).where(ComponentMark.component_id == gone_id).limit(1)):
            raise HTTPException(status.HTTP_409_CONFLICT,
                                f'"{existing[gone_id].name}" already has marks; it can\'t be removed')
        db.delete(existing[gone_id])
    db.flush()

    for order, item in enumerate(body.components):
        c = existing.get(item.id) if item.id is not None else None
        if c is None:
            c = GradeComponent(subject_id=subject_id)
            db.add(c)
        elif item.type != c.type and db.scalar(select(ComponentMark.id).where(ComponentMark.component_id == c.id).limit(1)):
            raise HTTPException(status.HTTP_409_CONFLICT, f'"{c.name}" already has marks; its kind can\'t change')
        else:
            highest = db.scalar(select(ComponentMark.marks).where(ComponentMark.component_id == c.id)
                                .order_by(ComponentMark.marks.desc()).limit(1))
            if highest is not None and item.max_marks < highest:
                raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                                    f'"{c.name}": max can\'t be lower than a mark already given ({highest:g})')
        c.name, c.type, c.max_marks, c.sort_order = item.name.strip(), item.type, item.max_marks, order
    db.commit()
    return parts_out(db, subject_id)


# ---------- letter table ----------
def scale(db: Session) -> list[GradeScale]:
    return list(db.scalars(select(GradeScale).order_by(GradeScale.min_percent.desc())))


def scale_out(db: Session) -> list[ScaleOut]:
    return [ScaleOut(letter=s.letter, min_percent=float(s.min_percent), points=float(s.points),
                     description=s.description) for s in scale(db)]


def save_scale(db: Session, body: ScaleIn) -> list[ScaleOut]:
    for row in scale(db):
        db.delete(row)
    db.flush()
    for r in body.rows:
        db.add(GradeScale(letter=r.letter.strip().upper(), min_percent=r.min_percent, points=r.points,
                          description=(r.description or "").strip() or None))
    db.commit()
    return scale_out(db)


def letter_for(percent: float, table: list[GradeScale]) -> GradeScale | None:
    for row in table:  # highest first
        if percent >= float(row.min_percent):
            return row
    return None


# ---------- one class's numbers, loaded once ----------
@dataclass
class ClassData:
    offering: ClassOffering
    parts: list[GradeComponent]
    items: list[Assignment]  # published, by week
    labels: dict[int, str]
    subs: dict[tuple[int, int], Submission]  # (assignment, student)
    typed: dict[tuple[int, int], float]  # (component, student) -> marks
    statuses: dict[int, list[str]]  # student -> attendance days
    class_days: dict[int, int]  # student -> class days counted (from joining)
    table: list[GradeScale]


def _labels(items: list[Assignment]) -> dict[int, str]:
    """W1 DQ1, W1 DQ2 ...; assignments "Week 3" (or "Week 3 (2)" if a week has two)."""
    labels: dict[int, str] = {}
    counter: dict[tuple[str, int], int] = defaultdict(int)
    per_week = defaultdict(int)
    for a in items:
        if a.kind == "assignment":
            per_week[a.week_no] += 1
    for a in items:
        counter[(a.kind, a.week_no)] += 1
        n = counter[(a.kind, a.week_no)]
        if a.kind == "discussion":
            labels[a.id] = f"W{a.week_no} DQ{n}"
        else:
            labels[a.id] = f"Week {a.week_no}" + (f" ({n})" if per_week[a.week_no] > 1 else "")
    return labels


def load(db: Session, offering: ClassOffering) -> ClassData:
    items = list(db.scalars(
        select(Assignment).where(Assignment.class_offering_id == offering.id, Assignment.published_at.is_not(None))
        .order_by(Assignment.week_no, Assignment.id)
    ))
    subs = {}
    if items:
        for s in db.scalars(select(Submission).where(Submission.assignment_id.in_([a.id for a in items]))):
            subs[(s.assignment_id, s.student_id)] = s
    typed = {(m.component_id, m.student_id): float(m.marks)
             for m in db.scalars(select(ComponentMark).where(ComponentMark.class_offering_id == offering.id))}
    sheets = _sheets(db, offering)
    return ClassData(
        offering=offering, parts=components(db, offering.subject_id), items=items, labels=_labels(items),
        subs=subs, typed=typed, statuses=_statuses_by_student(sheets), class_days=class_days_by_student(db, offering, sheets),
        table=scale(db),
    )


def load_for_student(db: Session, offering: ClassOffering, student_id: int, table: list[GradeScale]) -> ClassData:
    """Like load(), but reads only this student's rows: for pages that need many classes of one student."""
    items = list(db.scalars(
        select(Assignment).where(Assignment.class_offering_id == offering.id, Assignment.published_at.is_not(None))
        .order_by(Assignment.week_no, Assignment.id)
    ))
    subs = {(s.assignment_id, s.student_id): s for s in db.scalars(select(Submission).where(
        Submission.assignment_id.in_([a.id for a in items] or [0]), Submission.student_id == student_id))}
    typed = {(m.component_id, m.student_id): float(m.marks) for m in db.scalars(select(ComponentMark).where(
        ComponentMark.class_offering_id == offering.id, ComponentMark.student_id == student_id))}
    days = db.execute(
        select(AttendanceSheet.sheet_date, AttendanceRecord.status)
        .join(AttendanceRecord, AttendanceRecord.sheet_id == AttendanceSheet.id)
        .where(AttendanceSheet.class_offering_id == offering.id, AttendanceRecord.student_id == student_id)
        .order_by(AttendanceSheet.sheet_date)
    ).all()
    enrolled = db.scalar(select(Enrollment.created_at).where(
        Enrollment.class_offering_id == offering.id, Enrollment.student_id == student_id))
    joined = min([d for d in (local_day(enrolled) if enrolled else None, days[0][0] if days else None) if d], default=None)
    return ClassData(
        offering=offering, parts=components(db, offering.subject_id), items=items, labels=_labels(items), subs=subs,
        typed=typed, statuses={student_id: [s for _, s in days]},
        class_days={student_id: ClassDays(offering).from_date(joined)}, table=table,
    )


def _closed(a: Assignment, offering: ClassOffering) -> bool:
    if offering.academic_session.status == "completed":
        return True
    return a.end_at is not None and assignment_rules.now() > a.end_at


def item_mark(db: Session, data: ClassData, a: Assignment, student_id: int) -> ItemMark:
    sub = data.subs.get((a.id, student_id))
    result = assignment_rules.result_of(db, a, sub)
    marked = result.final_marks is not None
    return ItemMark(
        assignment_id=a.id, kind=a.kind, label=data.labels[a.id], week_no=a.week_no, title=a.title,
        max_marks=float(a.max_marks), marks=result.final_marks, status=result.status,
        outside_app=bool(sub and sub.outside_app), counted=marked or _closed(a, data.offering),
    )


def _filled(part: GradeComponent, marks: list[ItemMark]) -> PartMark:
    counted = [m for m in marks if m.counted]
    out = PartMark(component_id=part.id, name=part.name, type=part.type, max_marks=float(part.max_marks), earned=None)
    if counted:
        got = sum(m.marks or 0 for m in counted)
        possible = sum(m.max_marks for m in counted)
        out.earned = round(got / possible * float(part.max_marks), 2)
        out.note = f"{got:g} of {possible:g} marks so far"
    return out


def student_parts(db: Session, data: ClassData, student_id: int):
    """(DQ marks, assignment marks, parts, attendance score, grade) for one student.
    Before the session ended there is no attendance mark and no total (grade is None)."""
    marks = [item_mark(db, data, a, student_id) for a in data.items]
    dqs = [m for m in marks if m.kind == "discussion"]
    works = [m for m in marks if m.kind == "assignment"]
    rule = load_rule(db, data.offering)
    ended = session_ended(data.offering)
    attendance = score_out(data.statuses.get(student_id, []), rule, data.class_days[student_id], with_marks=ended)
    parts = [PartMark(component_id=None, name="Attendance", type="attendance", max_marks=rule.max_marks,
                      earned=attendance.marks,
                      note=f"{attendance.percent:g}% of {attendance.class_days} class days"
                      + ("" if ended else " · marks are added when the session ends"))]
    for p in data.parts:
        if p.type == "discussion":
            parts.append(_filled(p, dqs))
        elif p.type == "assignment":
            parts.append(_filled(p, works))
        else:
            parts.append(PartMark(component_id=p.id, name=p.name, type=p.type, max_marks=float(p.max_marks),
                                  earned=data.typed.get((p.id, student_id))))
    if not ended:
        return dqs, works, parts, attendance, None
    total = round(sum(p.earned or 0 for p in parts), 2)
    max_total = round(sum(p.max_marks for p in parts), 2)
    exact = total / max_total * 100 if max_total else 0
    row = letter_for(exact, data.table)
    grade = Grade(total=total, max_total=max_total, percent=round(exact, 2),
                  letter=row.letter if row else None, points=float(row.points) if row else None,
                  description=row.description if row else None)
    return dqs, works, parts, attendance, grade


def _student_brief(u: User) -> StudentBrief:
    profile = u.student_profile
    return StudentBrief(id=u.id, student_no=profile.student_no if profile else u.login_id, full_name=u.full_name)


def is_published(offering: ClassOffering) -> bool:
    return offering.grades_published_at is not None


def student_grades(db: Session, offering: ClassOffering, student: User, *, for_student: bool = False) -> StudentGrades:
    """for_student=True: hide what the student may not see yet (see the top of this file)."""
    data = load(db, offering)
    dqs, works, parts, attendance, grade = student_parts(db, data, student.id)
    ended, published = session_ended(offering), is_published(offering)
    if for_student and not (ended and published):
        parts = [p.model_copy(update={"earned": None, "note": None}) for p in parts]
        attendance = attendance.model_copy(update={"marks": None})
        grade = None
    return StudentGrades(offering=offering_out(offering), student=_student_brief(student), dqs=dqs,
                         assignments=works, parts=parts, attendance=attendance, grade=grade,
                         session_ended=ended, published=published)


def set_published(db: Session, user: User, offering: ClassOffering, publish: bool) -> None:
    """Teacher of the class or admin, only after the session is completed."""
    if user.role not in ("admin", "teacher"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
    if not session_ended(offering):
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Grades can be published only after the admin marks the session completed")
    if publish:
        offering.grades_published_at, offering.grades_published_by = assignment_rules.now(), user.id
    else:
        offering.grades_published_at, offering.grades_published_by = None, None
    db.commit()


def can_edit(user: User, offering: ClassOffering) -> bool:
    return user.role == "admin" or (user.role == "teacher" and offering.academic_session.status == "current")


def gradebook(db: Session, user: User, offering: ClassOffering) -> Gradebook:
    data = load(db, offering)
    header = parts_out(db, offering.subject_id, offering).parts
    rows = []
    for u in roster(db, offering):
        _, _, parts, _, grade = student_parts(db, data, u.id)
        rows.append(GradebookRow(student=_student_brief(u), parts=[p.earned for p in parts], grade=grade))
    return Gradebook(offering=offering_out(offering), parts=header, students=rows, can_edit=can_edit(user, offering),
                     session_ended=session_ended(offering), published=is_published(offering),
                     published_at=offering.grades_published_at, can_publish=session_ended(offering))


def student_in_class(db: Session, offering: ClassOffering, student_id: int) -> User:
    for u in roster(db, offering):
        if u.id == student_id:
            return u
    raise HTTPException(status.HTTP_404_NOT_FOUND, "This student is not in the class")


def save_marks(db: Session, user: User, offering: ClassOffering, body: MarksIn) -> Gradebook:
    if not can_edit(user, offering):
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            f"This session is {offering.academic_session.status}; only the admin can change marks")
    part = db.get(GradeComponent, body.component_id)
    if part is None or part.subject_id != offering.subject_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This part is not in the subject")
    if part.type not in TYPED:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            f'"{part.name}" is filled from assignment/DQ marks; mark the work instead')
    in_class = {u.id for u in roster(db, offering)}
    problems = []
    for entry in body.marks:
        if entry.student_id not in in_class:
            problems.append(f"student {entry.student_id} is not in the class")
        elif entry.marks is not None and entry.marks > part.max_marks:
            problems.append(f"student {entry.student_id}: more than {part.max_marks:g}")
    if problems:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            {"message": f'Marks for "{part.name}" were not saved', "details": problems})

    saved = {m.student_id: m for m in db.scalars(select(ComponentMark).where(
        ComponentMark.component_id == part.id, ComponentMark.class_offering_id == offering.id))}
    for entry in body.marks:
        row = saved.get(entry.student_id)
        if entry.marks is None:
            if row is not None:
                db.delete(row)
        elif row is None:
            db.add(ComponentMark(component_id=part.id, class_offering_id=offering.id, student_id=entry.student_id,
                                 marks=entry.marks, entered_by=user.id))
        else:
            row.marks, row.entered_by = entry.marks, user.id
    db.commit()
    return gradebook(db, user, offering)


def export_csv(db: Session, user: User, offering: ClassOffering) -> str:
    import csv
    import io

    book = gradebook(db, user, offering)
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    ended = book.session_ended
    total_max = sum(p.max_marks for p in book.parts)
    writer.writerow(["student_no", "name", *[safe_cell(f"{p.name} ({p.max_marks:g})") for p in book.parts],
                     *([f"total ({total_max:g})", "percent", "letter", "grade_points"] if ended else [])])
    for r in book.students:
        g = r.grade
        writer.writerow([safe_cell(r.student.student_no), safe_cell(r.student.full_name),
                         *["" if v is None else f"{v:g}" for v in r.parts],
                         *([f"{g.total:g}", f"{g.percent:g}", g.letter or "",
                            "" if g.points is None else f"{g.points:.2f}"] if ended and g else [])])
    return "﻿" + out.getvalue()  # BOM so Excel reads names correctly


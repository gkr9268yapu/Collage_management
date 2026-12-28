"""Academic history: every session of one student with courses, credits, letter and GPA.

Who: a student only their own; the admin any student. Teachers not (they may only see their own subjects).

Rules
- Only PUBLISHED grades of completed sessions show a letter and count (the same rule as the Grade page).
- GPA = the points of the graded courses, weighted by their credits. A course without credits (not set by
  the admin) can't be weighted: it shows its letter, but is left out of the GPA.
- Credits are earned with a passing grade (points above 0). Passing the same course twice earns them once;
  every try counts in the GPA.
- The letter of a GPA is the highest letter whose points it reaches: 3.80 = B when A is 4.00.
- A class that was still running when the student left shows "dropped out", "not finished" after passing out, or
  "study break": no letter, no credits, and not in the GPA. Planned sessions are not in the history.
- After a section change in the middle of a session only the class of the new section counts.
"""
from dataclasses import dataclass
from itertools import groupby

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access import VISIBLE_SESSION_STATUSES
from app.core.student_fields import STUDYING
from app.models import AcademicSession, ClassOffering, Enrollment, GradeScale, StudentStatus, User
from app.schemas.grades import StudentBrief
from app.schemas.history import HistoryCourse, HistoryOut, HistoryProgram, HistorySession
from app.services import grades


@dataclass
class Average:
    points: float = 0
    credits: float = 0

    def add(self, course: HistoryCourse) -> None:
        if course.points is not None and course.credits:
            self.points += course.points * course.credits
            self.credits += course.credits

    @property
    def gpa(self) -> float | None:
        # the tiny amount: 3.825 is stored as 3.82499..., and must still round to 3.83
        return round(self.points / self.credits + 1e-9, 2) if self.credits else None


def letter_of(gpa: float | None, table: list[GradeScale]) -> str | None:
    if gpa is None:
        return None
    for row in sorted(table, key=lambda r: r.points, reverse=True):
        if gpa >= float(row.points):
            return row.letter
    return None


def student_or_404(db: Session, student_id: int) -> User:
    student = db.get(User, student_id)
    if student is None or student.role != "student" or student.student_profile is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Student not found")
    return student


LEFT = {"dropped": "dropped_out", "passed_out": "not_finished", "on_break": "study_break"}  # enrollments.status -> the word for the page


def _course(db: Session, offering: ClassOffering, enrolled: str, student: User, table: list[GradeScale]) -> HistoryCourse:
    subject = offering.subject
    course = HistoryCourse(
        code=subject.code, name=subject.name, credits=float(subject.credits) if subject.credits is not None else None,
        earned=0, letter=None, points=None,
        status=LEFT[enrolled] if enrolled in LEFT else "waiting" if offering.academic_session.status == "completed" else "enrolled",
    )
    if course.status == "waiting" and grades.is_published(offering):
        data = grades.load_for_student(db, offering, student.id, table)
        grade = grades.student_parts(db, data, student.id)[-1]
        course.status, course.letter, course.points = "completed", grade.letter, grade.points
    return course


def history(db: Session, student: User) -> HistoryOut:
    classes = db.execute(
        select(ClassOffering, Enrollment.status)
        .join(AcademicSession, ClassOffering.academic_session_id == AcademicSession.id)
        .join(Enrollment, Enrollment.class_offering_id == ClassOffering.id)
        .where(Enrollment.student_id == student.id, Enrollment.status != "moved", AcademicSession.status.in_(VISIBLE_SESSION_STATUSES))
        .order_by(AcademicSession.start_date, AcademicSession.id)
    ).unique().all()
    how = {o.id: enrolled for o, enrolled in classes}
    table = grades.scale(db)
    sessions, everything = [], Average()
    passed: set[int] = set()  # subjects whose credits are earned
    for _, group in groupby([o for o, _ in classes], key=lambda o: o.academic_session_id):
        group = sorted(group, key=lambda o: o.subject.code)
        average, courses = Average(), []
        for o in group:
            course = _course(db, o, how[o.id], student, table)
            if course.points and course.credits and o.subject_id not in passed:
                passed.add(o.subject_id)
                course.earned = course.credits
            average.add(course)
            everything.add(course)
            courses.append(course)
        session = group[0].academic_session
        sessions.append(HistorySession(
            name=session.name, start_date=session.start_date, end_date=session.end_date,
            running=session.status != "completed", courses=courses, credits=sum(c.earned for c in courses),
            gpa=average.gpa, letter=letter_of(average.gpa, table), gpa_in_all=everything.gpa))

    program, study = student.student_profile.program, student.student_profile.study_status
    last = db.scalar(select(StudentStatus).where(StudentStatus.student_id == student.id)
                     .order_by(StudentStatus.id.desc()).limit(1)) if study != STUDYING else None
    return HistoryOut(
        student=StudentBrief(id=student.id, student_no=student.student_profile.student_no, full_name=student.full_name),
        program=HistoryProgram(code=program.code, name=program.name, active=study == STUDYING, status=study,
                               status_on=last.on_date if last else None,
                               total_credits=float(program.total_credits) if program.total_credits else None,
                               started=sessions[0].start_date if sessions else None),
        gpa=everything.gpa, letter=letter_of(everything.gpa, table), credits=sum(s.credits for s in sessions),
        credits_missing=any(c.points is not None and not c.credits for s in sessions for c in s.courses),
        sessions=sessions,
    )

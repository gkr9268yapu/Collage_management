"""The numbers about applicants (Stage 14 part 3): the page Results, and the tab Admission of Reports. Never a name.

A person counts in the session they want to start in. Everybody who asked or applied counts as "asked", so each step is a
part of the one before: asked >= applied >= accepted >= enrolled. Enrolled = the login is made. Students who were imported
or added by the admin never asked, so they are not in these numbers.
"""
from collections import Counter, defaultdict

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import nepal
from app.models import AcademicSession, Applicant, Program, StudentProfile
from app.schemas.applicants import ResultRow
from app.schemas.reports import (
    AdmissionReport,
    AskedGenders,
    PlaceCount,
    ProgramName,
    ProgramSteps,
    Province,
    SessionName,
    SessionSteps,
    WaitingNow,
    WhyNot,
)
from app.services import attendance, new_students, student_logins
from app.services.applicants import ACCEPTED, APPLIED, ASKED, AT_ADMISSION, NOT_COMING
from app.services.reports import BARS, EMPTY

_GENDER = {"Female": "women", "Male": "men", "Other": "other"}


def _rows(db: Session, program_id: int | None = None) -> list:
    """One row for each person, without the name. `login`: None = not a student yet."""
    a = Applicant
    stmt = (select(a.program_id, a.academic_session_id.label("session_id"), a.status, a.gender, a.province, a.district, a.left_why,
                   StudentProfile.no_login).outerjoin(StudentProfile, StudentProfile.user_id == a.student_id))
    return list(db.execute(stmt if program_id is None else stmt.where(a.program_id == program_id)))


def _steps(rows) -> dict[str, int]:
    rows = list(rows)
    return {"asked": len(rows), "applied": sum(r.status in AT_ADMISSION for r in rows), "accepted": sum(r.status == ACCEPTED for r in rows),
            "enrolled": sum(r.no_login is not None and not r.no_login for r in rows)}


def results(db: Session) -> list[ResultRow]:
    """Every session and program with at least one person, the newest session first."""
    sessions = {s.id: s for s in db.scalars(select(AcademicSession))}
    programs = dict(db.execute(select(Program.id, Program.code)).tuples().all())
    by = defaultdict(list)
    for r in _rows(db):
        by[r.session_id, r.program_id].append(r)

    def order(key: tuple[int | None, int]) -> tuple:
        s = sessions.get(key[0])
        return (s is None, -s.start_date.toordinal() if s else 0, -(key[0] or 0), programs[key[1]])

    return [ResultRow(session=sessions[k[0]].name if k[0] else None, program=programs[k[1]], **_steps(by[k])) for k in sorted(by, key=order)]


def _provinces(rows: list) -> list[Province]:
    found: dict[str | None, Counter] = {p: Counter() for p in nepal.PROVINCES}
    for r in rows:
        found.setdefault(r.province or None, Counter())[r.district or EMPTY] += 1
    out = [Province(kind="nepal" if name else "unknown", name=name or EMPTY, count=places.total(), places=[
        PlaceCount(name=n, count=c) for n, c in sorted(places.items(), key=lambda x: (x[0] == EMPTY, -x[1], x[0]))])
        for name, places in found.items()]
    return sorted(out, key=lambda p: (p.kind == "unknown", -p.count, p.name))


def _first_choice(sessions: list[AcademicSession], rows: list) -> int | None:
    """The session that people apply for now: the next one. If nobody chose it yet, the newest one that somebody chose."""
    used, today = {r.session_id for r in rows}, attendance.today()
    coming = next((s.id for s in sessions if s.status == "planned" and s.start_date > today), None)
    if coming in used:
        return coming
    return next((s.id for s in reversed(sessions) if s.id in used), coming or next((s.id for s in reversed(sessions)), None))


def report(db: Session, session_id: int | None, program_id: int | None) -> AdmissionReport:
    sessions = list(db.scalars(select(AcademicSession).order_by(AcademicSession.start_date, AcademicSession.id)))
    programs = list(db.scalars(select(Program).order_by(Program.code)))
    if session_id is not None and session_id not in {s.id for s in sessions}:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session not found")
    if program_id is not None and program_id not in {p.id for p in programs}:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Program not found")
    rows = _rows(db, program_id)
    if session_id is None:
        session_id = _first_choice(sessions, rows)
    by = defaultdict(list)
    for r in rows:
        by[r.session_id].append(r)
    mine = by[session_id] if session_id is not None else []
    at = next((i for i, s in enumerate(sessions) if s.id == session_id), -1) + 1
    genders = Counter(_GENDER.get(r.gender, "unknown") for r in mine)
    why = Counter(r.left_why for r in mine if r.status == NOT_COMING)
    used = {r.program_id for r in mine}
    today = attendance.today()
    calls = select(func.count()).select_from(Applicant).where(
        Applicant.status == ASKED, Applicant.next_call <= today, *([Applicant.program_id == program_id] if program_id is not None else []))
    return AdmissionReport(
        sessions=[SessionName(id=s.id, name=s.name, running=s.status == "current") for s in reversed(sessions)],
        programs=[ProgramName(id=x.id, code=x.code, name=x.name) for x in programs], session_id=session_id, program_id=program_id,
        by_session=[SessionSteps(id=s.id, name=s.name, **_steps(by[s.id])) for s in sessions[max(0, at - BARS):at]],
        by_program=[ProgramSteps(id=x.id, code=x.code, name=x.name, **_steps(r for r in mine if r.program_id == x.id))
                    for x in programs if x.id in used or (x.is_active and program_id in (None, x.id))],
        genders=AskedGenders(women=genders["women"], men=genders["men"], other=genders["other"], unknown=genders["unknown"]),
        provinces=_provinces(mine),
        not_coming=[WhyNot(why=k, count=n) for k, n in sorted(why.items(), key=lambda x: (x[0] == "other", -x[1], x[0]))],
        waiting=WaitingNow(calls=db.scalar(calls), applications=sum(r.status == APPLIED for r in rows),
                           sections=new_students.waiting(db, program_id), logins=student_logins.waiting(db, program_id)),
        no_session=len(by[None]))

"""The numbers of the page Reports (Stage 13): how many students study, came and left. Never a name.

- Studying now: the status of today. A study break is a number of its own.
- Added: in the first session in which the student is in a class. So it stays right when old students are imported later.
- Dropped out, passed out: in the session of the day that the admin wrote. A day between two sessions belongs to the one
  before. Who comes back still counts there; a mistake that was reverted is gone, because its row is gone.
- Studying in a session: who had a class until then and was studying on its last day (the day before the next session
  starts, so the numbers always fit to added, dropped out and passed out). For the newest session: today.
- Program and section are the ones the student has today.
- Where from: the permanent address of who studies now.
The list of names behind a number uses the same functions (app/services/records.py).
"""
from bisect import bisect_right
from collections import Counter, defaultdict
from datetime import timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import nepal
from app.core.student_fields import DROPPED_OUT, ON_BREAK, PASSED_OUT, STUDYING
from app.models import AcademicSession, ClassOffering, Enrollment, Program, Section, StudentProfile, StudentStatus
from app.schemas.reports import (
    PlaceCount,
    ProgramCounts,
    ProgramName,
    Province,
    ReportOut,
    SectionCounts,
    SessionCounts,
    SessionName,
    Studying,
)

BARS = 5  # sessions in one chart
EMPTY = "Not filled in"
_GENDER = {"Female": "women", "Male": "men", "Other": "other"}


def sessions_of(db: Session) -> list[AcademicSession]:
    """Oldest first, without planned ones; with the same first day the older row first, as everywhere."""
    return list(db.scalars(select(AcademicSession).where(AcademicSession.status != "planned")
                           .order_by(AcademicSession.start_date, AcademicSession.id)))


def first_sessions(db: Session) -> dict[int, int]:
    """student -> the first session with a class. A planned session does not count until it starts."""
    order = func.row_number().over(partition_by=Enrollment.student_id, order_by=(AcademicSession.start_date, AcademicSession.id))
    rows = (select(Enrollment.student_id, AcademicSession.id.label("session"), order.label("no"))
            .join(ClassOffering, ClassOffering.id == Enrollment.class_offering_id)
            .join(AcademicSession, AcademicSession.id == ClassOffering.academic_session_id)
            .where(AcademicSession.status != "planned").subquery())
    return dict(db.execute(select(rows.c.student_id, rows.c.session).where(rows.c.no == 1)).all())


def _left(db: Session, sessions: list[AcademicSession]) -> set[tuple[int, str, int]]:
    """(student, dropped out / passed out, session). Twice in one session is once."""
    starts = [s.start_date for s in sessions]
    out = set()
    for student, what, day in db.execute(select(StudentStatus.student_id, StudentStatus.status, StudentStatus.on_date).where(
            StudentStatus.status.in_((DROPPED_OUT, PASSED_OUT)))):
        if at := bisect_right(starts, day):
            out.add((student, what, sessions[at - 1].id))
    return out


def who(db: Session, what: str, session_id: int | None) -> set[int]:
    """The students who were added, dropped out or passed out in this session."""
    sessions = sessions_of(db)
    if session_id not in {s.id for s in sessions}:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session not found")
    if what == "added":
        return {u for u, s in first_sessions(db).items() if s == session_id}
    return {u for u, w, s in _left(db, sessions) if (w, s) == (what, session_id)}


def _studying_at_end(db: Session, sessions: list[AcademicSession], shown: list[AcademicSession], rows: dict, first: dict[int, int]) -> dict[int, int]:
    """session -> how many studied on its last day."""
    place = {s.id: i for i, s in enumerate(sessions)}
    history = defaultdict(list)
    for student, what, day in db.execute(select(StudentStatus.student_id, StudentStatus.status, StudentStatus.on_date).order_by(StudentStatus.id)):
        history[student].append((what, day))
    out = {}
    for s in shown:
        i = place[s.id]
        last = sessions[i + 1].start_date - timedelta(days=1) if i + 1 < len(sessions) else None
        n = 0
        for u, r in rows.items():
            if u not in first or place[first[u]] > i:
                continue
            # the last change until that day; without one the student was studying
            was = r.study_status if last is None else next((w for w, day in reversed(history[u]) if day <= last), STUDYING)
            n += was == STUDYING
        out[s.id] = n
    return out


def place_of(r) -> tuple[str, str, str]:
    """(kind, province, district or country) of a permanent address."""
    if not nepal.is_nepal(r.permanent_country):
        return "abroad", "Another country", r.permanent_country.strip().title()
    if r.permanent_province:
        return "nepal", r.permanent_province, r.permanent_district or EMPTY
    return "unknown", EMPTY, EMPTY


def _provinces(rows) -> list[Province]:
    found: dict[tuple[str, str], Counter] = defaultdict(Counter, {("nepal", p): Counter() for p in nepal.PROVINCES})
    for r in rows:
        kind, name, place = place_of(r)
        found[kind, name][place] += 1
    out = [Province(kind=kind, name=name, count=places.total(), places=[
        PlaceCount(name=n, count=c) for n, c in sorted(places.items(), key=lambda x: (x[0] == EMPTY, -x[1], x[0]))])
        for (kind, name), places in found.items()]
    return sorted(out, key=lambda p: (("nepal", "abroad", "unknown").index(p.kind), -p.count, p.name))


def report(db: Session, session_id: int | None, program_id: int | None) -> ReportOut:
    sessions = sessions_of(db)
    programs = list(db.scalars(select(Program).order_by(Program.code)))
    if session_id is not None and session_id not in {s.id for s in sessions}:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Session not found")
    if program_id is not None and program_id not in {p.id for p in programs}:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Program not found")
    if session_id is None and sessions:
        session_id = next((s.id for s in reversed(sessions) if s.status == "current"), sessions[-1].id)

    p = StudentProfile
    stmt = select(p.user_id, p.program_id, p.section_id, p.study_status, p.gender, p.permanent_country, p.permanent_province, p.permanent_district)
    rows = {r.user_id: r for r in db.execute(stmt if program_id is None else stmt.where(p.program_id == program_id))}
    now = [r for r in rows.values() if r.study_status == STUDYING]
    first = first_sessions(db)
    # what happened: (student, what, session)
    events = {(u, "added", s) for u, s in first.items() if u in rows} | {e for e in _left(db, sessions) if e[0] in rows}
    totals = Counter((what, s) for _, what, s in events)

    genders = Counter(_GENDER.get(r.gender, "unknown") for r in now)
    at = next((i for i, s in enumerate(sessions) if s.id == session_id), -1) + 1
    shown = sessions[max(0, at - BARS):at]
    ends = _studying_at_end(db, sessions, shown, rows, first)
    return ReportOut(
        sessions=[SessionName(id=s.id, name=s.name, running=s.status == "current") for s in reversed(sessions)],
        programs=[ProgramName(id=x.id, code=x.code, name=x.name) for x in programs], session_id=session_id, program_id=program_id,
        studying=Studying(total=len(now), women=genders["women"], men=genders["men"], other=genders["other"], unknown=genders["unknown"],
                          on_break=sum(r.study_status == ON_BREAK for r in rows.values()), no_class=sum(r.user_id not in first for r in now)),
        by_session=[SessionCounts(id=s.id, name=s.name, studying=ends[s.id], added=totals["added", s.id], dropped_out=totals[DROPPED_OUT, s.id],
                                  passed_out=totals[PASSED_OUT, s.id]) for s in shown],
        provinces=_provinces(now),
        by_program=_by_program(db, [x for x in programs if program_id in (None, x.id)], rows, now, {(u, w) for u, w, s in events if s == session_id}))


def _by_program(db: Session, programs: list[Program], rows: dict, now: list, events: set[tuple[int, str]]) -> list[ProgramCounts]:
    counts: dict[tuple[int, int | None], Counter] = defaultdict(Counter)
    for r in now:
        counts[r.program_id, r.section_id]["studying"] += 1
    for user, what in events:
        counts[rows[user].program_id, rows[user].section_id][what] += 1
    sections: dict[int, list[tuple[int | None, str | None]]] = defaultdict(list)
    for s in db.scalars(select(Section).order_by(Section.name, Section.batch_year)).unique():
        if s.is_active or (s.program_id, s.id) in counts:
            sections[s.program_id].append((s.id, f"{s.name} ({s.batch_year})" if s.batch_year else s.name))
    out = []
    for x in programs:
        mine = sections[x.id] + ([(None, None)] if (x.id, None) in counts else [])
        if x.is_active or mine:
            out.append(ProgramCounts(id=x.id, code=x.code, name=x.name, sections=[SectionCounts(
                id=key, name=name, studying=(c := counts[x.id, key])["studying"], added=c["added"], dropped_out=c[DROPPED_OUT], passed_out=c[PASSED_OUT])
                for key, name in mine]))
    return out

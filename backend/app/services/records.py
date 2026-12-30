"""Student records, only to look (Stage 13, Level 2): the list with its filters.

Who: Level 2, the founder, management with the tick "student records", and the admin (app/core/levels.py). One student is
app.services.students.detail(full=True): the record the admin sees, without planned sessions.
The filters count exactly like the page Reports, because they use the same functions. So a click on a number there opens a
list with that many names.
"""
from collections import defaultdict
from dataclasses import dataclass
from typing import Literal

from fastapi import HTTPException, status
from sqlalchemy import Select, or_, select
from sqlalchemy.orm import Session

from app.core import nepal
from app.models import AcademicSession, AttendanceRecord, AttendanceSheet, ClassOffering, Enrollment, Program, Section, StudentProfile, User
from app.schemas.common import ProgramBrief, SectionBrief
from app.schemas.records import RecordChoices, RecordProgram, RecordRow
from app.schemas.reports import SessionName
from app.services import reports, schedule
from app.services.attendance_marks import load_rule, score
from app.services.students import without_moved

ABROAD, NONE = "abroad", "none"  # instead of the name of a province; NONE also for a district or a gender
Event = Literal["added", "dropped_out", "passed_out"]


@dataclass
class Find:
    search: str | None = None
    program_id: int | None = None
    section_id: int | None = None  # 0 = no section yet
    study_status: str | None = None
    province: str | None = None
    district: str | None = None  # with ABROAD: the country
    gender: str | None = None
    event: Event | None = None
    session_id: int | None = None
    no_class: bool = False


def _places(db: Session, province: str, district: str | None) -> list[int]:
    if province not in (ABROAD, NONE, *nepal.PROVINCES):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Province not found")
    kind = {ABROAD: "abroad", NONE: "unknown"}.get(province, "nepal")
    p = StudentProfile
    out = []
    for r in db.execute(select(p.user_id, p.permanent_country, p.permanent_province, p.permanent_district)):
        its_kind, name, place = reports.place_of(r)
        if its_kind == kind and (kind != "nepal" or name == province) \
                and district in (None, NONE if place == reports.EMPTY else place):
            out.append(r.user_id)
    return out


def stmt(db: Session, f: Find) -> Select:
    p = StudentProfile
    q = select(User).join(p, p.user_id == User.id).where(User.role == "student")
    if f.search:
        q = q.where(or_(User.full_name.contains(f.search, autoescape=True), p.student_no.contains(f.search, autoescape=True),
                        User.login_id.contains(f.search, autoescape=True)))
    if f.program_id is not None:
        q = q.where(p.program_id == f.program_id)
    if f.section_id is not None:
        q = q.where(p.section_id == f.section_id if f.section_id else p.section_id.is_(None))
    if f.study_status is not None:
        q = q.where(p.study_status == f.study_status)
    if f.gender is not None:
        q = q.where(or_(p.gender.is_(None), p.gender == "") if f.gender == NONE else p.gender == f.gender)
    if f.province is not None:
        q = q.where(User.id.in_(_places(db, f.province, f.district)))
    if f.event is not None:
        q = q.where(User.id.in_(reports.who(db, f.event, f.session_id)))
    if f.no_class:
        q = q.where(User.id.not_in(reports.first_sessions(db)))
    return q.order_by(User.full_name, User.id)


def _attendance(db: Session, students: list[User]) -> dict[int, float]:
    """student -> percent of the days taken so far in the running session, all subjects together."""
    ids = [s.id for s in students]
    theirs = defaultdict(dict)  # student -> class -> how enrolled
    classes: dict[int, ClassOffering] = {}
    for student, how, o in db.execute(select(Enrollment.student_id, Enrollment.status, ClassOffering)
                                      .join(ClassOffering, ClassOffering.id == Enrollment.class_offering_id)
                                      .join(AcademicSession, AcademicSession.id == ClassOffering.academic_session_id)
                                      .where(Enrollment.student_id.in_(ids), AcademicSession.status == "current")).unique():
        classes[o.id] = o
        theirs[student][o.id] = how
    marks = defaultdict(list)
    for student, offering, mark in db.execute(
            select(AttendanceRecord.student_id, AttendanceSheet.class_offering_id, AttendanceRecord.status)
            .join(AttendanceSheet, AttendanceSheet.id == AttendanceRecord.sheet_id)
            .where(AttendanceRecord.student_id.in_(ids), AttendanceSheet.class_offering_id.in_(classes), schedule.counts())
            .order_by(*schedule.IN_ORDER)):
        marks[student, offering].append(mark)
    rule, out = load_rule(db), {}
    for student, mine in theirs.items():
        got = [score(marks[student, o.id], rule) for o in without_moved([classes[c] for c in mine], mine)]
        if days := sum(s.days for s in got):
            out[student] = sum(s.points for s in got) / days * 100
    return out


def rows(db: Session, students: list[User]) -> list[RecordRow]:
    now = _attendance(db, students) if students else {}
    out = []
    for u in students:
        p = u.student_profile
        kind, name, place = reports.place_of(p)
        out.append(RecordRow(
            id=u.id, student_no=p.student_no, full_name=u.full_name, photo_id=u.photo_id, program=ProgramBrief.model_validate(p.program),
            section=SectionBrief.model_validate(p.section) if p.section else None, batch_year=p.batch_year, study_status=p.study_status,
            place={"nepal": name, "abroad": place}.get(kind), attendance=now.get(u.id)))
    return out


def choices(db: Session) -> RecordChoices:
    sections = defaultdict(list)
    for s in db.scalars(select(Section).order_by(Section.name, Section.batch_year)).unique():
        sections[s.program_id].append(SectionBrief.model_validate(s))
    return RecordChoices(
        programs=[RecordProgram(id=x.id, code=x.code, name=x.name, sections=sections[x.id]) for x in db.scalars(select(Program).order_by(Program.code))],
        sessions=[SessionName(id=s.id, name=s.name, running=s.status == "current") for s in reversed(reports.sessions_of(db))],
        provinces=sorted(nepal.PROVINCES))



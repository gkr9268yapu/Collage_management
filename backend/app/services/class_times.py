"""The timetable: the hours of the college, when and where each class meets, and the week as a page (Stage 15).

- The college writes its hours once. A class takes an hour of the list or a time typed freely, and one room.
- One time for the whole session; a single weekday can have another one (4.1).
- A clash of teacher, section or room only warns. The admin decides (4.4).
"""
import re
from collections import defaultdict
from datetime import date, time, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.levels import timetable_program
from app.models import AcademicSession, AttendanceSheet, ClassChange, ClassHour, ClassOffering, ClassTime, Program, Section, Subject, TeacherAssignment, User
from app.schemas.common import SectionBrief, SubjectBrief, UserBrief
from app.schemas.timetable import (
    ClassHourIn,
    ClassHourOut,
    ClassTimesIn,
    ClassTimesOut,
    ClassWithoutTime,
    DayTimeOut,
    MeetingOut,
    TimetableSection,
    TimeIn,
    TimeOut,
    TimetableChoices,
    WeekDay,
    WeekOut,
)
from app.services import attendance, home
from app.services.calendar import DAY_NAMES, parse_weekdays
from app.services.schedule import Meeting, Schedule, room_key, times_overlap


def wrong(message: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, message)


def conflict(message) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, message)


def ask_first(warnings: list[str], anyway: bool) -> None:
    """Warn, then allow: the page shows the list, and sends `anyway` when the person decided."""
    if warnings and not anyway:
        raise conflict({"message": "Please check", "warnings": warnings})


def hm(t: time) -> str:
    return f"{t:%H:%M}"


def section_name(o: ClassOffering) -> str:
    return f"{o.subject.program.code}-{o.section.name}"


# ---------- the fixed list of hours ----------
def hours_out(db: Session, every: bool = False) -> list[ClassHourOut]:
    used = dict(db.execute(select(ClassTime.hour_id, func.count(func.distinct(ClassTime.class_offering_id)))
                           .where(ClassTime.hour_id.is_not(None)).group_by(ClassTime.hour_id)).all())
    rows = db.scalars(select(ClassHour).order_by(ClassHour.start_time, ClassHour.end_time, ClassHour.id)).all()
    shifts: dict[str, list[ClassHour]] = defaultdict(list)
    for h in rows:
        if h.is_active or every:
            shifts[h.shift].append(h)
    return [ClassHourOut(id=h.id, shift=h.shift, number=n, start=h.start_time, end=h.end_time, used=used.get(h.id, 0))
            for hours in shifts.values() for n, h in enumerate(hours, 1)]


def save_hours(db: Session, wanted: list[ClassHourIn]) -> None:
    """The whole list. An hour that classes use is only taken off the list, so no class loses its time."""
    spelling: dict[str, str] = {}
    seen = set()
    for h in wanted:
        h.shift = spelling.setdefault(room_key(h.shift), " ".join(h.shift.split()))
        if (h.shift, h.start, h.end) in seen:
            raise wrong(f"{h.shift}, {hm(h.start)} to {hm(h.end)} is in the list twice")
        seen.add((h.shift, h.start, h.end))
    old = {h.id: h for h in db.scalars(select(ClassHour).with_for_update())}
    ids = [h.id for h in wanted if h.id is not None]
    if len(set(ids)) != len(ids) or any(i not in old or not old[i].is_active for i in ids):
        raise conflict("Somebody changed this list meanwhile. Open the page again")
    off = {(h.shift, h.start_time, h.end_time): h for h in old.values() if not h.is_active}
    keep = set(ids)
    for h in wanted:
        row = old[h.id] if h.id is not None else off.get((h.shift, h.start, h.end))
        if row is None:
            db.add(ClassHour(shift=h.shift, start_time=h.start, end_time=h.end, is_active=True))
            continue
        row.shift, row.start_time, row.end_time, row.is_active = h.shift, h.start, h.end, True
        keep.add(row.id)
    used = set(db.scalars(select(ClassTime.hour_id).where(ClassTime.hour_id.is_not(None)).distinct()))
    for h in old.values():
        if h.id in keep:
            continue
        if h.id in used:
            h.is_active = False
        else:
            db.delete(h)
    db.commit()


# ---------- rooms ----------
def rooms(db: Session, program_id: int | None = None) -> list[str]:
    """Every room that was written before, each in one spelling."""
    out: dict[str, str] = {}
    for model in (ClassTime, ClassChange):
        stmt = select(model.room).where(model.room.is_not(None)).distinct()
        if program_id is not None:
            stmt = (stmt.join(ClassOffering, ClassOffering.id == model.class_offering_id)
                    .join(Subject, Subject.id == ClassOffering.subject_id).where(Subject.program_id == program_id))
        for r in db.scalars(stmt.order_by(model.room)):
            out.setdefault(room_key(r), r)
    return sorted(out.values(), key=lambda r: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", f"a{r.casefold()}")])


def same_spelling(db: Session, room: str | None) -> str | None:
    """"room 204" becomes "Room 204" when it was written like that before."""
    return next((r for r in rooms(db) if room_key(r) == room_key(room)), room) if room else None


# ---------- when a class meets ----------
def times_out(db: Session, o: ClassOffering) -> ClassTimesOut:
    rows = {t.weekday: t for t in db.scalars(select(ClassTime).where(ClassTime.class_offering_id == o.id))}

    def out(t: ClassTime) -> dict:
        return {"hour_id": t.hour_id, "start": t.starts, "end": t.ends, "room": t.room}

    return ClassTimesOut(offering_id=o.id, class_weekdays=parse_weekdays(o.academic_session.class_weekdays),
                         usual=TimeOut(**out(rows[0])) if 0 in rows else None,
                         days=[DayTimeOut(weekday=w, **out(rows[w])) for w in sorted(rows) if w])


def _together(db: Session, sessions: list[AcademicSession]) -> list[ClassOffering]:
    """The classes that run at the same time as these sessions: only they can clash."""
    first, last = min(s.start_date for s in sessions), max(s.end_date for s in sessions)
    return list(db.scalars(select(ClassOffering).join(AcademicSession, AcademicSession.id == ClassOffering.academic_session_id).where(
        AcademicSession.status != "completed", AcademicSession.start_date <= last, AcademicSession.end_date >= first)
        .order_by(ClassOffering.id)).unique())


def weekly_clashes(plan: Schedule, o: ClassOffering, others: list[ClassOffering] | None = None) -> list[str]:
    """What else happens at the usual time of this class: for its teacher, its section, or its room."""
    mine, s = plan.times.get(o.id, {}), o.academic_session
    days = parse_weekdays(s.class_weekdays)
    found: dict[str, list[int]] = defaultdict(list)
    for other in others if others is not None else plan.offerings.values():
        t = other.academic_session
        if other.id == o.id or t.start_date > s.end_date or t.end_date < s.start_date:
            continue
        theirs, their_days = plan.times.get(other.id, {}), parse_weekdays(t.class_weekdays)
        for w in days:
            a, b = mine.get(w) or mine.get(0), theirs.get(w) or theirs.get(0)
            if w not in their_days or a is None or b is None or not times_overlap(a.starts, a.ends, b.starts, b.ends):
                continue
            when = f"{hm(b.starts)} to {hm(b.ends)}"
            for text in same_people(o, {x.id for x in o.teachers}, a.room, other, {x.id for x in other.teachers}, b.room):
                found[f"{text}, {when}"].append(w)
    return [f"{text} ({'every class day' if on == days else ', '.join(DAY_NAMES[w] for w in on)})" for text, on in found.items()]


def same_people(o: ClassOffering, teachers: set[int], room: str | None, other: ClassOffering, their_teachers: set[int],
                their_room: str | None, names: dict[int, str] | None = None) -> list[str]:
    """Two classes at one time: which teacher, section or room would have to be in both."""
    names = names or {t.id: t.full_name for x in (o, other) for t in x.teachers}
    out = [f"{names[t]} teaches {other.subject.name}, {section_name(other)} at the same time" for t in sorted(teachers & their_teachers)]
    if o.section_id == other.section_id:
        out.append(f"{section_name(o)} has {other.subject.name} at the same time")
    if room and room_key(room) == room_key(their_room):
        out.append(f"{room_words(room)} is used by {other.subject.name}, {section_name(other)} at the same time")
    return out


def room_words(room: str) -> str:
    """"204" -> "Room 204"; "Lab 2" stays."""
    return f"Room {room}" if room[:1].isdigit() else room


def _hour(db: Session, t: TimeIn, used: set[int]) -> ClassHour | None:
    if t.hour_id is None:
        return None
    hour = db.get(ClassHour, t.hour_id)
    if hour is None or not (hour.is_active or hour.id in used):
        raise wrong("This class hour is not in the list any more. Choose another one")
    return hour


def put_times(db: Session, o: ClassOffering, wanted: dict[int, TimeIn]) -> bool:
    """Writes the times of a class, without saving for good. True = something is different."""
    old = {t.weekday: t for t in db.scalars(select(ClassTime).where(ClassTime.class_offering_id == o.id))}
    used, changed = {t.hour_id for t in old.values()}, False
    for w, t in wanted.items():
        hour = _hour(db, t, used)
        values = (hour.id if hour else None, None if hour else t.start, None if hour else t.end, same_spelling(db, t.room))
        row = old.get(w)
        if row is None:
            row = ClassTime(class_offering_id=o.id, weekday=w)
            db.add(row)
        elif (row.hour_id, row.start_time, row.end_time, row.room) == values:
            continue
        row.hour_id, row.start_time, row.end_time, row.room = values
        row.hour, changed = hour, True
    for w, row in old.items():
        if w not in wanted:
            db.delete(row)
            changed = True
    db.flush()
    return changed


def save_times(db: Session, o: ClassOffering, body: ClassTimesIn) -> ClassTimesOut:
    session = o.academic_session
    if session.status == "completed":
        raise conflict(f"{session.name} is completed, so its timetable stays as it is")
    weekdays = parse_weekdays(session.class_weekdays)
    if other := [DAY_NAMES[d.weekday] for d in body.days if d.weekday not in weekdays]:
        raise wrong(f"{session.name} has no class on {', '.join(other)}")
    wanted: dict[int, TimeIn] = {d.weekday: d for d in body.days}
    if body.usual is not None:
        wanted[0] = body.usual
    put_times(db, o, wanted)
    warnings = weekly_clashes(Schedule(db, {x.id: x for x in [*_together(db, [session]), o]}.values()), o)
    if warnings and not body.anyway:
        db.rollback()
        ask_first(warnings, False)
    db.commit()
    return times_out(db, o)


# ---------- the week ----------
def meeting_out(plan: Schedule, m: Meeting, saved: bool = False) -> MeetingOut:
    o, usual = m.offering, plan.usual(m.offering, m.for_day)
    return MeetingOut(
        offering_id=o.id, for_day=m.for_day, day=m.day, start=m.start, end=m.end, room=m.room, state=m.state, holiday=m.holiday,
        reason=m.change.action.reason if m.change else None, subject=SubjectBrief.model_validate(o.subject), program=o.subject.program.code,
        section=SectionBrief.model_validate(o.section), session_id=o.academic_session_id, session_status=o.academic_session.status,
        teachers=[brief(t) for t in o.teachers], substitute=brief(m.substitute.teacher) if m.substitute else None,
        substitute_change_id=m.substitute.id if m.substitute else None, change_id=m.change.id if m.change else None, saved=saved,
        usual_start=usual.starts if usual else None, usual_end=usual.ends if usual else None, usual_room=usual.room if usual else None)


def brief(u: User) -> UserBrief:
    return UserBrief(id=u.id, login_id=u.login_id, full_name=u.full_name, photo_id=u.photo_id)


def saved_keys(db: Session, meetings: list[Meeting]) -> set[tuple[int, date]]:
    """The classes whose attendance is taken, on the day when they take place."""
    days = {(m.offering.id, m.for_day, m.day) for m in meetings if m.day is not None}
    if not days:
        return set()
    rows = db.execute(select(AttendanceSheet.class_offering_id, AttendanceSheet.for_day, AttendanceSheet.sheet_date).where(
        AttendanceSheet.class_offering_id.in_({d[0] for d in days}), AttendanceSheet.sheet_date.in_({d[2] for d in days})))
    return {(o, f) for o, f, d in rows if (o, f, d) in days}


def week_of(day: date) -> tuple[date, date]:
    first = day - timedelta(days=day.isoweekday() % 7)
    return first, first + timedelta(days=6)


def _week(db: Session, offerings: list[ClassOffering], day: date, show=lambda m: True) -> WeekOut:
    first, last = week_of(day)
    running = [o for o in offerings if o.academic_session.start_date <= last and o.academic_session.end_date >= first]
    plan = Schedule(db, running)
    meetings = [m for m in plan.between(first, last) if show(m)]
    saved = saved_keys(db, meetings)
    special = {m.key for m in meetings if m.change is not None or m.substitute is not None}
    without = {m.offering.id: m.offering for m in meetings if m.start is None}
    # a holiday is written over the day when every session of these classes has it
    holidays: dict[date, set[str | None]] = defaultdict(set)
    sessions = {o.academic_session_id: o for o in running}
    for d in (first + timedelta(days=i) for i in range(7)):
        for o in sessions.values():
            if o.academic_session.start_date <= d <= o.academic_session.end_date:
                holidays[d].add(plan.holiday(o, d))
    return WeekOut(
        first=first, last=last, today=attendance.today(),
        days=[WeekDay(date=d, holiday=next(iter(h)) if len(h := holidays[d]) == 1 else None)
              for d in (first + timedelta(days=i) for i in range(7))],
        classes=[meeting_out(plan, m, m.key in saved) for m in meetings if m.start is not None or m.key in special],
        no_time=[ClassWithoutTime(offering_id=o.id, subject=SubjectBrief.model_validate(o.subject), program=o.subject.program.code,
                                  section=SectionBrief.model_validate(o.section), teachers=[brief(t) for t in o.teachers])
                 for o in sorted(without.values(), key=lambda o: (o.subject.name, o.section.name))])


def my_week(db: Session, user: User, day: date | None) -> WeekOut:
    """The own week of a teacher (also the classes they take for somebody else) or a student."""
    from app.core.access import my_offerings_stmt

    offerings = {o.id: o for o in db.scalars(my_offerings_stmt(user)).unique()}
    mine = set(offerings)
    if user.role == "teacher":
        offerings |= {o.id: o for o in home.taken_for_others(db, user)}
    return _week(db, list(offerings.values()), day or attendance.today(),
                 lambda m: m.offering.id in mine or (m.substitute is not None and m.substitute.teacher_id == user.id))


def _allowed(user: User):
    """The classes that this person sees in the timetable: all, or those of the own program."""
    stmt = select(ClassOffering).join(Subject, Subject.id == ClassOffering.subject_id)
    program = timetable_program(user)
    return stmt if program is None else stmt.where(Subject.program_id == program)


def week(db: Session, user: User, day: date | None, section_id: int | None, teacher_id: int | None, room: str | None) -> WeekOut:
    if sum(x is not None for x in (section_id, teacher_id, room)) != 1:
        raise wrong("Choose one section, one teacher or one room")
    first, last = week_of(day := day or attendance.today())
    stmt = _allowed(user).join(AcademicSession, AcademicSession.id == ClassOffering.academic_session_id).where(
        AcademicSession.start_date <= last, AcademicSession.end_date >= first)
    if section_id is not None:
        return _week(db, list(db.scalars(stmt.where(ClassOffering.section_id == section_id)).unique()), day)
    offerings = list(db.scalars(stmt).unique())
    if teacher_id is not None:
        return _week(db, offerings, day, lambda m: teacher_id in m.teacher_ids or teacher_id in {t.id for t in m.offering.teachers})
    return _week(db, offerings, day, lambda m: room_key(m.room) == room_key(room))


def choices(db: Session, user: User) -> TimetableChoices:
    program = timetable_program(user)
    allowed = _allowed(user).with_only_columns(ClassOffering.id)
    sections = db.execute(select(Section.id, Program.code, Section.name).join(Program, Program.id == Section.program_id).where(
        Section.id.in_(select(ClassOffering.section_id).where(ClassOffering.id.in_(allowed)))).order_by(Program.code, Section.name, Section.id)).all()
    teachers = db.scalars(select(User).where(User.id.in_(
        select(TeacherAssignment.teacher_id).where(TeacherAssignment.class_offering_id.in_(allowed)))).order_by(User.full_name, User.id)).unique()
    today = attendance.today()
    runs = db.scalar(select(func.count()).select_from(AcademicSession).where(AcademicSession.start_date <= today, AcademicSession.end_date >= today))
    following = db.scalar(select(func.min(AcademicSession.start_date)).where(AcademicSession.start_date > today))
    return TimetableChoices(sections=[TimetableSection(id=i, name=f"{code}-{name}") for i, code, name in sections],
                            teachers=[brief(t) for t in teachers], rooms=rooms(db, program), hours=hours_out(db),
                            start_day=today if runs or following is None else following)

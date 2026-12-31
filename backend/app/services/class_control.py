"""Class control (Stage 15): the admin moves or cancels classes, or lets another teacher take them.

- Any class, section, time, subject, or everything of a day (4.2), to any day and time of the session, but never after
  its end (4.6). The new day can be chosen later; until then the class does not count.
- Until the class starts. Less than one day before, the page warns; after the start it is a correction with a reason.
- Clashes, one class less, attendance that is already taken: warn, then allow (4.4).
- Every change goes to the class as a message in Announcements, and each person gets one notification (4.7).
- The substitute gets the class only for that day (4.8 to 4.10). When the class goes to another day, that ends.
- Everything can be taken back, for all classes of a decision or for one. A new decision replaces the old one.
"""
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta

from fastapi import BackgroundTasks, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import utcnow
from app.models import AcademicSession, AttendanceSheet, ClassAction, ClassChange, ClassOffering, User
from app.schemas.timetable import (
    ClassKey,
    ControlDayOut,
    DecidedClass,
    DecidedOut,
    DecisionIn,
    DecisionOut,
    FreeDayOut,
    FreeTeacherOut,
    MeetingOut,
    PreviewOut,
    RecordOut,
    TakeBackIn,
    WaitingOut,
)
from app.services import announcements, attendance, class_teachers, leave_days, notify, schedule
from app.services.attendance_marks import load_rule
from app.services.class_times import (
    _together,
    ask_first,
    brief,
    conflict,
    hm,
    meeting_out,
    room_words,
    same_people,
    same_spelling,
    saved_keys,
    section_name,
    wrong,
)
from app.services.schedule import Meeting, Schedule, in_order

SHOWN = 8  # clashes written out; the rest is a number
PAGE = 30


def now() -> datetime:
    return datetime.combine(attendance.today(), schedule.clock())


# ---------- words ----------
def day_words(d: date) -> str:
    return f"{d:%A}, {d.day} {d:%B %Y}"


def short_day(d: date) -> str:
    return f"{d:%a} {d.day} {d:%b}"


def class_words(o: ClassOffering) -> str:
    return f"{o.subject.name}, {section_name(o)}"


def when_words(m: Meeting) -> str:
    parts = [day_words(m.day or m.for_day)]
    if m.start:
        parts.append(f"{hm(m.start)} to {hm(m.end)}")
    if m.room:
        parts.append(room_words(m.room))
    return ", ".join(parts)


def several(n: int, one: str = "class", more: str = "classes") -> str:
    return f"{n} {one if n == 1 else more}"


# ---------- a decision, worked out before it is saved ----------
@dataclass
class Plan:
    kind: str
    before: list[Meeting]
    after: list[Meeting]
    ends: list[ClassChange] = field(default_factory=list)
    new: list[ClassChange] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    texts: dict[int, str] = field(default_factory=dict)  # class -> its message


def _load(db: Session, keys: Iterable[tuple[int, date]], lock: bool) -> list[Meeting]:
    keys = list(dict.fromkeys(keys))
    ids = {i for i, _ in keys}
    if lock:  # two admins can't decide about the same class at the same moment
        db.execute(select(ClassOffering.id).where(ClassOffering.id.in_(ids)).order_by(ClassOffering.id).with_for_update())
    offerings = {o.id: o for o in db.scalars(select(ClassOffering).where(ClassOffering.id.in_(ids))).unique()}
    if ids - offerings.keys():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Class not found")
    schedule_, out = Schedule(db, offerings.values()), []
    for i, day in keys:
        o = offerings[i]
        if o.academic_session.status == "completed":
            raise conflict(f"{o.academic_session.name} is completed, so its classes stay as they are")
        m = schedule_.meeting(o, day)
        if m is None:
            raise wrong(f"{class_words(o)} has no class on {day_words(day)}")
        out.append(m)
    return sorted(out, key=in_order)


def _shifted(meetings: list[Meeting], start: time | None, end: time | None) -> dict[tuple, tuple[time | None, time | None]]:
    """The new times. The first class of each section begins at `start`, and the others keep their distance to it."""
    if start is None:
        if end is not None:
            raise wrong("Write the start too")
        return {m.key: (m.start, m.end) for m in meetings}
    minutes = lambda t: t.hour * 60 + t.minute  # noqa: E731
    first: dict[int, int] = {}
    for m in meetings:
        if m.start is not None:
            first[m.offering.section_id] = min(first.get(m.offering.section_id, 24 * 60), minutes(m.start))
    out = {}
    for m in meetings:
        if m.start is None or len(meetings) == 1:
            length = minutes(end) - minutes(start) if end else minutes(m.end) - minutes(m.start) if m.start else None
            if length is None:
                raise wrong(f"{class_words(m.offering)} has no time in the timetable. Write the end too")
            begin = minutes(start)
        else:
            length, begin = minutes(m.end) - minutes(m.start), minutes(start) + minutes(m.start) - first[m.offering.section_id]
        if length <= 0:
            raise wrong("The end must be after the start")
        if begin + length >= 24 * 60:
            raise wrong(f"{class_words(m.offering)} would end after midnight")
        out[m.key] = (time(begin // 60, begin % 60), time((begin + length) // 60, (begin + length) % 60))
    return out


def _after_move(db: Session, body: DecisionIn, before: list[Meeting]) -> list[Meeting]:
    if body.to_day is None:
        if body.start or body.end or body.room:
            raise wrong("Choose the new day first, then the time and the room")
        return [replace(m, day=None, substitute=None, change=ClassChange(kind="move")) for m in before]
    for s in {m.offering.academic_session for m in before}:
        if not s.start_date <= body.to_day <= s.end_date:
            raise wrong(f"The new day must be inside {s.name} ({short_day(s.start_date)} to {day_words(s.end_date)})")
    times, room = _shifted(before, body.start, body.end), same_spelling(db, body.room)
    after = [replace(m, day=body.to_day, start=times[m.key][0], end=times[m.key][1], room=room or m.room,
                     substitute=m.substitute if m.day == body.to_day else None, change=ClassChange(kind="move")) for m in before]
    if all((a.day, a.start, a.end, a.room) == (m.day, m.start, m.end, m.room) for a, m in zip(after, before, strict=True)):
        raise wrong("This is the day, the time and the room that it has already")
    return after


def _substitute(db: Session, body: DecisionIn, before: list[Meeting]) -> User:
    teacher = next((t for t in class_teachers.choices(db) if t.id == body.teacher_id), None)
    if teacher is None:
        raise wrong("Choose a teacher whose login works")
    leaves, half = _leaves(db, before, teacher.id), leave_days.half_day(db)
    for m in before:
        if any(x.status == leave_days.APPROVED and leave_days.covers(x, m, half) for x in leaves):
            raise wrong(f"{teacher.full_name} is on leave on {day_words(m.day)}")
        if m.day is None:
            raise wrong(f"{class_words(m.offering)} does not take place on {day_words(m.for_day)}. Give it a day first")
        if teacher.id in {t.id for t in m.offering.teachers}:
            raise wrong(f"{teacher.full_name} is the teacher of {class_words(m.offering)} already")
        if m.substitute and m.substitute.teacher_id == teacher.id:
            raise wrong(f"{teacher.full_name} takes {class_words(m.offering)} on that day already")
    return teacher


def _leaves(db: Session, meetings: list[Meeting], teacher_id: int | None = None) -> list:
    """The leaves of teachers on the days of these classes."""
    days = [m.day for m in meetings if m.day is not None]
    return leave_days.live(db, min(days), max(days), teacher_id) if days else []


def _work_out(db: Session, body: DecisionIn, only: set[int] | None = None, lock: bool = False) -> Plan:
    before = _load(db, [(c.offering_id, c.for_day) for c in body.classes], lock)
    teacher = None
    if body.kind == "move":
        plan = Plan("move", before, _after_move(db, body, before))
    elif body.kind == "cancel":
        if all(m.state == "cancelled" for m in before):
            raise wrong("This is cancelled already")
        plan = Plan("cancel", before, [replace(m, day=None, substitute=None, change=ClassChange(kind="cancel")) for m in before])
    elif body.kind == "substitute":
        teacher = _substitute(db, body, before)
        plan = Plan("substitute", before, [replace(m, substitute=ClassChange(kind="substitute", teacher_id=teacher.id, teacher=None)) for m in before])
    else:
        plan = _back(db, before, only)
    leaves, half = _leaves(db, before) if teacher else [], leave_days.half_day(db)
    times = plan.kind != "substitute"
    for m, a in zip(plan.before, plan.after, strict=True):
        if plan.kind == "usual":
            continue
        if times and m.change:
            plan.ends.append(m.change)
        if m.substitute and (not times or a.substitute is None):
            plan.ends.append(m.substitute)
        moved = plan.kind == "move" and a.day is not None
        other_time = moved and (a.start, a.end) != _usual_time(m)
        plan.new.append(ClassChange(
            class_offering_id=m.offering.id, day=m.for_day, kind=plan.kind, to_day=a.day if moved else None,
            start_time=a.start if other_time else None, end_time=a.end if other_time else None,
            room=a.room if moved and (body.room or (m.change and m.change.room)) else None, teacher_id=teacher.id if teacher else None,
            leave_id=_because_of(leaves, m, half) if teacher else None))
    _warn(db, plan, teacher)
    _write_texts(plan, teacher, body.reason)
    return plan


def _because_of(leaves: list, m: Meeting, half: time) -> int | None:
    """The leave of the teacher who is replaced now; when a substitute is replaced, the one it was about before."""
    found = next((x.id for x in leaves if x.employee_id in {t.id for t in m.offering.teachers} and leave_days.covers(x, m, half)), None)
    return found or (m.substitute.leave_id if m.substitute else None)


def _needs_reason(plan: Plan) -> bool:
    """A substitute before the class needs none; everything else does, and so does every correction."""
    return plan.kind != "substitute" or any(_started(m) for m in plan.before)


def _usual_time(m: Meeting) -> tuple[time | None, time | None]:
    """The time without the old decision: only another time is saved, so the rest follows the timetable."""
    return (None, None) if m.change and m.change.start_time else (m.start, m.end)


def _back(db: Session, before: list[Meeting], only: set[int] | None) -> Plan:
    plan, keep = Plan("usual", [], []), Schedule(db, {m.offering.id: m.offering for m in before}.values())
    for m in before:
        ends = [c for c in (m.change, m.substitute) if c and (only is None or c.id in only)]
        if not ends:
            continue
        if m.change in ends and m.substitute and m.substitute not in ends:
            ends.append(m.substitute)  # the day is another one again
        for c in ends:
            (keep.substitutes if c.kind == "substitute" else keep.changes).pop(m.key)
        plan.ends += ends
        plan.before.append(m)
        plan.after.append(keep.meeting(m.offering, m.for_day))
    if not plan.before:
        raise wrong("These classes are as in the timetable already")
    return plan


# ---------- what the admin should know before ----------
def _started(m: Meeting) -> bool:
    today = attendance.today()
    return m.day is not None and (m.day < today or (m.day == today and m.start is not None and m.start <= schedule.clock()))


def _warn(db: Session, plan: Plan, teacher: User | None) -> None:
    before, after, w = plan.before, plan.after, plan.warnings
    goes = [(m, a) for m, a in zip(before, after, strict=True) if m.day != a.day]
    if started := [m for m in before if _started(m)]:
        w.append(f"{class_words(started[0].offering)} has started already or is over. This is a correction" if len(started) == 1 else
                 f"{len(started)} of these classes have started already or are over. This is a correction")
    coming = [datetime.combine(d, t or time(0)) for m, a in zip(before, after, strict=True) for d, t in ((m.day, m.start), (a.day, a.start))
              if d is not None and d >= attendance.today()]
    if coming and not started and (left := max(min(coming) - now(), timedelta(0))) < timedelta(days=1):
        hours = int(left.total_seconds() // 3600)
        w.append("There is less than one day left: " + (f"the first class starts in {several(hours, 'hour', 'hours')}" if hours else "the first class is very soon"))
    taken = saved_keys(db, before)
    if lost := [m for m, _ in goes if m.key in taken]:
        w.append(f"The attendance of {class_words(lost[0].offering)} is taken already. It stays in the record, but it does not count any more" if len(lost) == 1 else
                 f"The attendance of {len(lost)} classes is taken already. It stays in the record, but it does not count any more")
    if again := len(_there_again(db, goes)):
        plan.notes.append(f"{several(again)} had attendance on that day before. It counts again")
    days = {a.day for _, a in goes if a.day}
    if any(d < attendance.today() for d in days):
        w.append(f"{day_words(min(days))} is over already")
    if holiday := next((h for _, a in goes if a.day and (h := _holiday(a))), None):
        w.append(f"{day_words(next(iter(days)))} is a holiday ({holiday})")
    _one_less(db, plan, goes)
    dropped = [m for m, a in zip(before, after, strict=True) if m.substitute and a.substitute is None and plan.kind != "usual"]
    if dropped:
        w.append(f"{dropped[0].substitute.teacher.full_name} does not take {class_words(dropped[0].offering)} any more" if len(dropped) == 1 else
                 f"The substitute teachers of {len(dropped)} classes do not take them any more")
    clashes = _clashes(db, plan, teacher)
    w += clashes[:SHOWN]
    if len(clashes) > SHOWN:
        w.append(f"{len(clashes) - SHOWN} more clashes like these")


def _holiday(m: Meeting) -> str | None:
    return next((h.name for h in m.offering.academic_session.holidays if h.holiday_date == m.day), None)


def _there_again(db: Session, goes) -> set:
    wanted = {(a.offering.id, a.for_day, a.day) for _, a in goes if a.day}
    if not wanted:
        return set()
    rows = db.execute(select(AttendanceSheet.class_offering_id, AttendanceSheet.for_day, AttendanceSheet.sheet_date).where(
        AttendanceSheet.class_offering_id.in_({x[0] for x in wanted}), AttendanceSheet.sheet_date.in_({x[2] for x in wanted})))
    return wanted & {tuple(r) for r in rows}


def _one_less(db: Session, plan: Plan, goes) -> None:
    """4.3: the count of classes, and what stays 68 marks."""
    lost, won = defaultdict(int), defaultdict(int)
    for m, a in goes:
        if m.day is not None and a.day is None:
            lost[m.offering.id] += 1
        elif m.day is None and a.day is not None:
            won[m.offering.id] += 1
    offerings = {m.offering.id: m.offering for m in plan.before}
    marks = f"{load_rule(db, plan.before[0].offering).max_marks:g}"
    for counts, sign in ((lost, -1), (won, 1)):
        if not counts:
            continue
        o = offerings[next(iter(counts))]
        now_ = len(Schedule(db, [o]).held_dates(o))
        then = now_ + sign * counts[o.id]
        if len(counts) == 1:
            text = f"{class_words(o)} then has {several(then)} and not {now_}"
        else:
            text = f"{several(len(counts), 'subject', 'subjects')} of these sections then have {'fewer' if sign < 0 else 'more'} classes, for example {class_words(o)}: {then} and not {now_}"
        (plan.warnings if plan.kind == "cancel" else plan.notes).append(f"{text}. Full attendance is still {marks} marks")
    if plan.kind == "move" and any(a.day is None for a in plan.after):
        plan.notes.append("A class does not count until its new day is chosen. It waits in the list below")
    elif goes and not lost and not won:
        plan.notes.append(f"The number of classes stays the same, so 100% attendance is still {marks} marks")


def _clashes(db: Session, plan: Plan, teacher: User | None) -> list[str]:
    """What else happens on the new day at that time. Two of the chosen classes can clash with each other too."""
    there = [a for a in plan.after if a.day is not None and a.start is not None]
    if not there:
        return []
    keys, days = {a.key for a in plan.after}, {a.day for a in there}
    others = Schedule(db, _together(db, list({a.offering.academic_session for a in there})))
    by_day: dict[date, list[Meeting]] = defaultdict(list)
    for m in others.held(min(days), max(days)):
        if m.key not in keys:
            by_day[m.day].append(m)
    names = {t.id: t.full_name for o in others.offerings.values() for t in o.teachers} | {
        c.teacher_id: c.teacher.full_name for c in others.substitutes.values()}
    if teacher:
        names[teacher.id] = teacher.full_name
    out: dict[str, None] = {}
    for i, a in enumerate(there):
        for b in [*by_day[a.day], *(there[i + 1:] if plan.kind != "substitute" else ())]:
            if a.day != b.day or not a.overlaps(b):
                continue
            for text in _why(a, b, names, teacher is not None):
                out[f"{day_words(a.day)}, {hm(b.start)} to {hm(b.end)}: {text}"] = None
    return list(out)


def _why(a: Meeting, b: Meeting, names: dict[int, str], only_teacher: bool) -> list[str]:
    both = same_people(a.offering, a.teacher_ids, a.room, b.offering, b.teacher_ids, b.room, names)
    return both[:len(a.teacher_ids & b.teacher_ids)] if only_teacher else both


# ---------- the messages ----------
def _write_texts(plan: Plan, teacher: User | None, reason: str | None) -> None:
    lines = defaultdict(list)
    for m, a in zip(plan.before, plan.after, strict=True):
        what = f"The class {class_words(m.offering)} of {when_words(m)}"
        if plan.kind == "substitute":
            text = f"{what} is taken by {teacher.full_name}."
        elif plan.kind == "cancel":
            text = f"{what} does not take place. It has no new day."
        elif plan.kind == "move":
            text = f"{what} moves to {when_words(a)}." if a.day else f"{what} does not take place. The new day will be announced."
        elif a.change is not None or m.change is None:  # only the substitute goes
            text = f"{what} is taken by {' and '.join(t.full_name for t in m.offering.teachers) or 'its teacher'} again."
        elif a.day is None:
            text = f"The class {class_words(m.offering)} of {when_words(m)} does not take place. {day_words(a.for_day)} is a holiday."
        else:
            text = f"The class {class_words(m.offering)} takes place as planned again: {when_words(a)}."
        lines[m.offering.id].append(text)
    for i, texts in lines.items():
        plan.texts[i] = "Notice from the college office\n\n" + "\n".join(texts) + (f"\n\nReason: {reason.strip()}" if reason and reason.strip() else "")


def _tell(background: BackgroundTasks, db: Session, admin: User, plan: Plan) -> int:
    """One notification for each person, whatever the number of their classes."""
    theirs: dict[int, list[int]] = defaultdict(list)  # person -> places in the plan
    students: dict[int, list[int]] = {}
    for i, (m, a) in enumerate(zip(plan.before, plan.after, strict=True)):
        o = m.offering
        if o.academic_session.status != "current":
            continue
        if o.id not in students:
            students[o.id] = notify.class_students(db, o.id)
        extra = {x.teacher_id for x in (m.substitute, a.substitute) if x}
        for person in {*students[o.id], *(t.id for t in o.teachers), *extra} - {admin.id}:
            theirs[person].append(i)
    groups: dict[tuple[int, ...], list[int]] = defaultdict(list)
    for person, places in theirs.items():
        groups[tuple(places)].append(person)
    for places, people in groups.items():
        notify.on_class_change(background, db, people, plan.kind, [(plan.before[i], plan.after[i]) for i in places])
    return len(theirs)


# ---------- saving ----------
def preview(db: Session, body: DecisionIn) -> PreviewOut:
    return _preview(_work_out(db, body))


def _preview(plan: Plan) -> PreviewOut:
    told = [m.offering.id for m in plan.before if m.offering.academic_session.status == "current"]
    return PreviewOut(classes=len(plan.before), warnings=plan.warnings, notes=plan.notes,
                      message=plan.texts[told[0]] if told else None, messages=len(set(told)), needs_reason=_needs_reason(plan))


def decide(background: BackgroundTasks, db: Session, admin: User, body: DecisionIn, only: set[int] | None = None) -> DecidedOut:
    plan = _work_out(db, body, only, lock=True)
    if _needs_reason(plan) and len((body.reason or "").strip()) < 3:
        raise wrong("Write the reason")
    if plan.warnings and not body.anyway:
        db.rollback()
        ask_first(plan.warnings, False)
    reason, moment = (body.reason or "").strip() or None, utcnow()
    for c in plan.ends:
        c.ended_at, c.ended_by = moment, admin.id
        c.end_reason = reason if plan.kind == "usual" else "Another decision came after it"
    db.flush()  # first the old ones end, because a class has only one open decision
    if plan.new:
        db.add(ClassAction(kind=plan.kind, day=min(m.day or m.for_day for m in plan.before), reason=reason, warned=bool(plan.warnings),
                           made_by=admin.id, made_at=moment, changes=plan.new))
    offerings = {m.offering.id: m.offering for m in plan.before}
    for i, text in plan.texts.items():
        if offerings[i].academic_session.status == "current":
            announcements.notice(db, admin, offerings[i], text)
    db.commit()
    return DecidedOut(classes=len(plan.before), told=_tell(background, db, admin, plan))


def _of_action(db: Session, action_id: int, body: TakeBackIn) -> tuple[DecisionIn, set[int]]:
    action = db.get(ClassAction, action_id)
    if action is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This decision was not found")
    wanted = [c for c in action.changes if c.ended_at is None and (body.changes is None or c.id in body.changes)]
    if not wanted:
        raise conflict("This was taken back or changed already")
    return DecisionIn(classes=[ClassKey(offering_id=c.class_offering_id, for_day=c.day) for c in wanted], kind="usual",
                      reason=body.reason, anyway=body.anyway), {c.id for c in wanted}


def preview_back(db: Session, action_id: int, body: TakeBackIn) -> PreviewOut:
    return _preview(_work_out(db, *_of_action(db, action_id, body)))


def take_back(background: BackgroundTasks, db: Session, admin: User, action_id: int, body: TakeBackIn) -> DecidedOut:
    decision, only = _of_action(db, action_id, body)
    return decide(background, db, admin, decision, only)


# ---------- the page ----------
def _sessions(db: Session, *where) -> list[ClassOffering]:
    return list(db.scalars(select(ClassOffering).join(AcademicSession, AcademicSession.id == ClassOffering.academic_session_id).where(*where)).unique())


def on_day(db: Session, day: date | None) -> ControlDayOut:
    """Every class of this class day, also those that went to another day, and those that came to it."""
    day = day or attendance.today()
    plan = Schedule(db, _sessions(db, AcademicSession.start_date <= day, AcademicSession.end_date >= day))
    found = plan.between(day, day)
    saved = saved_keys(db, found)
    holidays = {plan.holiday(o, day) for o in plan.offerings.values()}
    leaves, half = _leaves(db, found), leave_days.half_day(db)
    return ControlDayOut(day=day, today=attendance.today(), holiday=holidays.pop() if len(holidays) == 1 else None,
                         classes=[with_leave(meeting_out(plan, m, m.key in saved), leave_days.away(leaves, m, half)) for m in found])


def with_leave(out: MeetingOut, leave) -> MeetingOut:
    if leave is not None:
        out.leave = "approved" if leave.status == leave_days.APPROVED else "waiting"
    return out


def free_days(db: Session, keys: list[ClassKey], start: time | None) -> list[FreeDayOut]:
    """Every day until the end of the session, and how many of these classes clash there. A class without a time counts
    as a clash when its section or teacher has something on that day, because nobody knows when."""
    chosen = _load(db, [(k.offering_id, k.for_day) for k in keys], lock=False)
    times = _shifted(chosen, start, None) if start else {m.key: (m.start, m.end) for m in chosen}
    sessions = list({m.offering.academic_session for m in chosen})
    first, last = max(attendance.today(), *(s.start_date for s in sessions)), min(s.end_date for s in sessions)
    if first > last:
        return []
    plan, mine = Schedule(db, _together(db, sessions)), {m.key for m in chosen}
    by_day: dict[date, list[Meeting]] = defaultdict(list)
    for m in plan.held(first, last):
        if m.key not in mine:
            by_day[m.day].append(m)
    out, today, clock = [], attendance.today(), schedule.clock()
    for i in range((last - first).days + 1):
        day = first + timedelta(days=i)
        if day == today and any(s is None or s <= clock for s, _ in times.values()):
            continue
        if all(m.day == day for m in chosen):
            continue
        clashes = sum(any(_in_the_way(m, times[m.key], b) for b in by_day[day]) for m in chosen)
        out.append(FreeDayOut(date=day, clashes=clashes, holiday=next((h for m in chosen if (h := plan.holiday(m.offering, day))), None)))
    return out


def _in_the_way(m: Meeting, at: tuple[time | None, time | None], b: Meeting) -> bool:
    same = (m.offering.section_id == b.offering.section_id or bool({t.id for t in m.offering.teachers} & b.teacher_ids)
            or (bool(m.room) and schedule.room_key(m.room) == schedule.room_key(b.room)))
    return same and (at[0] is None or b.start is None or schedule.times_overlap(*at, b.start, b.end))


def free_teachers(db: Session, keys: list[ClassKey]) -> list[FreeTeacherOut]:
    """Who can take these classes: the free teachers first."""
    chosen = [m for m in _load(db, [(k.offering_id, k.for_day) for k in keys], lock=False) if m.day is not None]
    if not chosen:
        raise wrong("These classes do not take place. Give them a day first")
    own, mine = {t.id for m in chosen for t in m.offering.teachers}, {m.key for m in chosen}
    busy: dict[int, str] = {}
    days = {m.day for m in chosen}
    for b in Schedule(db, _together(db, list({m.offering.academic_session for m in chosen}))).held(min(days), max(days)):
        if b.key not in mine and any(b.day == m.day and m.overlaps(b) for m in chosen):
            for t in b.teacher_ids:
                busy.setdefault(t, f"{class_words(b.offering)}, {hm(b.start)} to {hm(b.end)}")
    leaves, half, away = _leaves(db, chosen), leave_days.half_day(db), set()
    for x in leaves:
        if any(leave_days.covers(x, m, half) for m in chosen):
            if x.status == leave_days.APPROVED:  # not offered at all
                away.add(x.employee_id)
            else:
                busy.setdefault(x.employee_id, "Asked for leave on this day")
    out = [FreeTeacherOut(teacher=brief(t), busy=busy.get(t.id)) for t in class_teachers.choices(db) if t.id not in own | away]
    return sorted(out, key=lambda x: x.busy is not None)


def record(db: Session, before_id: int | None) -> RecordOut:
    stmt = select(ClassAction).where(ClassAction.changes.any()).order_by(ClassAction.id.desc()).limit(PAGE + 1)
    actions = db.scalars(stmt.where(ClassAction.id < before_id) if before_id else stmt).unique().all()
    offerings = {o.id: o for o in db.scalars(select(ClassOffering).where(ClassOffering.id.in_(
        {c.class_offering_id for a in actions for c in a.changes}))).unique()}
    enders = {u.id: u.full_name for u in db.scalars(select(User).where(User.id.in_({c.ended_by for a in actions for c in a.changes if c.ended_by}))).unique()}
    return RecordOut(waiting=[] if before_id else waiting(db), more=len(actions) > PAGE,
                     decisions=[_decision(a, offerings, enders) for a in actions[:PAGE]])


def _decision(a: ClassAction, offerings: dict[int, ClassOffering], enders: dict[int, str]) -> DecisionOut:
    classes = []
    for c in a.changes:
        o = offerings[c.class_offering_id]
        classes.append(DecidedClass(
            change_id=c.id, offering_id=o.id, for_day=c.day, subject=o.subject.name, section=section_name(o), to_day=c.to_day,
            start=c.start_time, end=c.end_time, room=c.room, teacher=c.teacher.full_name if c.teacher else None, open=c.ended_at is None,
            ended_by=enders.get(c.ended_by), end_reason=c.end_reason))
    return DecisionOut(id=a.id, kind=a.kind, day=a.day, reason=a.reason, made_by=a.maker.full_name, made_at=a.made_at, warned=a.warned, classes=classes,
                       can_take_back=any(c.open and offerings[c.offering_id].academic_session.status != "completed" for c in classes))


def waiting(db: Session) -> list[WaitingOut]:
    """Classes without a day: it is chosen later, or a holiday of the session took them and nobody decided yet."""
    plan, groups = Schedule(db, _sessions(db, AcademicSession.status != "completed")), defaultdict(list)
    for (offering_id, day), c in plan.changes.items():
        if c.kind == "move" and c.to_day is None and (m := plan.meeting(plan.offerings[offering_id], day)):
            groups[day, None, c.action.reason].append(m)
    for o in plan.offerings.values():
        for h in o.academic_session.holidays:
            m = plan.meeting(o, h.holiday_date)
            if m is not None and m.change is None:
                groups[h.holiday_date, h.name, None].append(m)
    return [WaitingOut(day=day, holiday=holiday, reason=reason, classes=[meeting_out(plan, m) for m in sorted(ms, key=in_order)])
            for (day, holiday, reason), ms in sorted(groups.items(), key=lambda x: x[0][0])]

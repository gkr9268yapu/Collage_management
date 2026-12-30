"""When each class really takes place (Stage 15). Only reads; class_times.py and class_control.py write.

A class of the timetable is known by its class day: "the class of Friday 1 January". It stays that class when it is
moved to Saturday, or cancelled. So one class day of the session is always one class, and the total stays right:

- nothing decided:       it takes place on its class day, unless that day is a holiday of the session
- moved:                 it takes place on the new day, and counts there
- new day chosen later:  it does not count until the day is chosen
- cancelled:             it does not count, and its attendance (if any) stays in the record without counting

`counts()` says the same as a condition of the database, for the queries over many students.
"""
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session, aliased

from app.models import AttendanceSheet, ClassChange, ClassOffering, ClassTime
from app.services.calendar import parse_weekdays


def clock() -> time:
    """The time at the college now. (Tests replace this.)"""
    return datetime.now().time().replace(microsecond=0)


def is_open(change=ClassChange):
    return change.ended_at.is_(None)


def counts():
    """This attendance sheet belongs to a class that takes place on this day."""
    c = aliased(ClassChange)
    decided = select(c.id).where(c.class_offering_id == AttendanceSheet.class_offering_id, c.day == AttendanceSheet.for_day,
                                 is_open(c), c.kind != "substitute").correlate(AttendanceSheet)
    return or_(and_(AttendanceSheet.for_day == AttendanceSheet.sheet_date, ~decided.exists()),
               decided.where(c.to_day == AttendanceSheet.sheet_date).exists())


# two classes of a subject on one day go in the order of the timetable (for "3 late in a row")
IN_ORDER = (AttendanceSheet.sheet_date, AttendanceSheet.for_day)


@dataclass(frozen=True)
class Meeting:
    """One class of one class day."""

    offering: ClassOffering
    for_day: date
    day: date | None  # when it takes place; None = cancelled, waits for its new day, or a holiday
    start: time | None  # None = no time in the timetable yet
    end: time | None
    room: str | None
    change: ClassChange | None = None  # moved or cancelled
    substitute: ClassChange | None = None
    holiday: str | None = None

    @property
    def key(self) -> tuple[int, date]:
        return self.offering.id, self.for_day

    @property
    def state(self) -> str:
        if self.change is None:
            return "holiday" if self.holiday else "usual"
        if self.change.kind == "cancel":
            return "cancelled"
        return "waits" if self.day is None else "moved"

    @property
    def teacher_ids(self) -> set[int]:
        """Who really teaches it."""
        return {self.substitute.teacher_id} if self.substitute else {t.id for t in self.offering.teachers}

    def overlaps(self, other: "Meeting") -> bool:
        return times_overlap(self.start, self.end, other.start, other.end)


def times_overlap(s1: time | None, e1: time | None, s2: time | None, e2: time | None) -> bool:
    return None not in (s1, e1, s2, e2) and s1 < e2 and s2 < e1


def room_key(room: str | None) -> str:
    """"Room 204" and "room  204" are the same room."""
    return " ".join((room or "").split()).casefold()


class Schedule:
    """The timetable of some classes with everything that was decided for single days."""

    def __init__(self, db: Session, offerings: Iterable[ClassOffering]):
        self.offerings = {o.id: o for o in offerings}
        self.times: dict[int, dict[int, ClassTime]] = defaultdict(dict)
        self.changes: dict[tuple[int, date], ClassChange] = {}
        self.substitutes: dict[tuple[int, date], ClassChange] = {}
        self._holidays: dict[int, dict[date, str]] = {}
        self._weekdays: dict[int, set[int]] = {}
        ids = list(self.offerings)
        if not ids:
            return
        for t in db.scalars(select(ClassTime).where(ClassTime.class_offering_id.in_(ids))):
            self.times[t.class_offering_id][t.weekday] = t
        for c in db.scalars(select(ClassChange).where(ClassChange.class_offering_id.in_(ids), is_open())):
            (self.substitutes if c.kind == "substitute" else self.changes)[c.class_offering_id, c.day] = c

    def usual(self, offering: ClassOffering, day: date) -> ClassTime | None:
        """The time of this weekday: its own one, or the one for every class day."""
        mine = self.times.get(offering.id, {})
        return mine.get(day.isoweekday()) or mine.get(0)

    def holiday(self, offering: ClassOffering, day: date) -> str | None:
        s = offering.academic_session
        if s.id not in self._holidays:
            self._holidays[s.id] = {h.holiday_date: h.name for h in s.holidays}
        return self._holidays[s.id].get(day)

    def is_class_day(self, offering: ClassOffering, day: date) -> bool:
        """A class day of the timetable, also when it is a holiday."""
        s = offering.academic_session
        if s.id not in self._weekdays:
            self._weekdays[s.id] = set(parse_weekdays(s.class_weekdays))
        return s.start_date <= day <= s.end_date and day.isoweekday() in self._weekdays[s.id]

    def meeting(self, offering: ClassOffering, for_day: date) -> Meeting | None:
        """The class of this class day, or None when the timetable has no class on it."""
        if not self.is_class_day(offering, for_day):
            return None
        usual, change = self.usual(offering, for_day), self.changes.get((offering.id, for_day))
        holiday = self.holiday(offering, for_day)
        start, end, room = (usual.starts, usual.ends, usual.room) if usual else (None, None, None)
        day = None if holiday else for_day
        if change is not None:
            day = change.to_day
            if change.kind == "move":
                start, end = (change.start_time, change.end_time) if change.start_time else (start, end)
                room = change.room or room
        return Meeting(offering, for_day, day, start, end, room, change, self.substitutes.get((offering.id, for_day)), holiday)

    def of(self, offering: ClassOffering, first: date | None = None, last: date | None = None) -> list[Meeting]:
        """Every class of these class days (default: the whole session), also those that do not take place."""
        s = offering.academic_session
        day, last = max(s.start_date, first or s.start_date), min(s.end_date, last or s.end_date)
        out = []
        while day <= last:
            if (m := self.meeting(offering, day)) is not None:
                out.append(m)
            day += timedelta(days=1)
        return out

    def held_dates(self, offering: ClassOffering) -> list[date]:
        """The days on which this class takes place in the session, one for each class, in order."""
        return sorted(m.day for m in self.of(offering) if m.day is not None)

    def between(self, first: date, last: date) -> list[Meeting]:
        """The classes whose class day is in this time, and those that were moved into it."""
        found = {m.key: m for o in self.offerings.values() for m in self.of(o, first, last)}
        for (offering_id, day), c in self.changes.items():
            if c.to_day is not None and first <= c.to_day <= last and (offering_id, day) not in found:
                if (m := self.meeting(self.offerings[offering_id], day)) is not None:
                    found[m.key] = m
        return sorted(found.values(), key=in_order)

    def held(self, first: date, last: date) -> list[Meeting]:
        """The classes that take place in this time."""
        return [m for m in self.between(first, last) if m.day is not None and first <= m.day <= last]


def in_order(m: Meeting):
    return (m.day or m.for_day, m.start is None, m.start or time(0), m.offering.subject.name, m.offering.section.name, m.for_day)

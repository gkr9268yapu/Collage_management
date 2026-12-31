"""The timetable: hours of the college, when a class meets, and the week as a page shows it (Stage 15)."""
from datetime import date, datetime, time
from typing import Annotated, Literal

from pydantic import AfterValidator, Field, model_validator

from app.schemas.academics import Weekday
from app.schemas.common import InModel, OutModel, SectionBrief, SubjectBrief, UserBrief

MeetingState = Literal["usual", "holiday", "cancelled", "waits", "moved"]
Room = Annotated[str, AfterValidator(lambda v: " ".join(v.split()) or None), Field(max_length=40)]
Clock = Annotated[time, AfterValidator(lambda v: v.replace(second=0, microsecond=0, tzinfo=None))]


# ---------- the fixed list of hours ----------
class ClassHourIn(InModel):
    id: int | None = None  # None = a new one
    shift: str = Field(min_length=1, max_length=40)
    start: Clock
    end: Clock

    @model_validator(mode="after")
    def in_order(self):
        if self.end <= self.start:
            raise ValueError("the end must be after the start")
        return self


class ClassHoursIn(InModel):
    hours: list[ClassHourIn] = Field(max_length=100)


class ClassHourOut(OutModel):
    id: int
    shift: str
    number: int  # the 1st, 2nd ... class of the shift
    start: time
    end: time
    used: int = 0  # how many classes use it: they follow when the time changes


# ---------- when a class meets ----------
class TimeIn(InModel):
    """Either an hour of the list, or a start and an end typed freely."""

    hour_id: int | None = None
    start: Clock | None = None
    end: Clock | None = None
    room: Room | None = None

    @model_validator(mode="after")
    def one_of_them(self):
        if self.hour_id is None and (self.start is None or self.end is None):
            raise ValueError("choose a class hour, or write the start and the end")
        if self.hour_id is None and self.end <= self.start:
            raise ValueError("the end must be after the start")
        return self


class DayTimeIn(TimeIn):
    weekday: Weekday


class ClassTimesIn(InModel):
    usual: TimeIn | None = None  # every class day
    days: list[DayTimeIn] = Field(default=[], max_length=7)  # single weekdays that are different
    anyway: bool = False  # save although something clashes

    @model_validator(mode="after")
    def each_day_once(self):
        if len({d.weekday for d in self.days}) != len(self.days):
            raise ValueError("a weekday is listed twice")
        return self


class TimeOut(OutModel):
    hour_id: int | None
    start: time
    end: time
    room: str | None


class DayTimeOut(TimeOut):
    weekday: int


class ClassTimesOut(OutModel):
    offering_id: int
    class_weekdays: list[int]
    usual: TimeOut | None
    days: list[DayTimeOut]


# ---------- the week ----------
class MeetingOut(OutModel):
    """One class of one class day."""

    offering_id: int
    for_day: date  # its class day in the timetable
    day: date | None  # when it takes place; None = it does not
    start: time | None
    end: time | None
    room: str | None
    state: MeetingState
    holiday: str | None  # the name of the holiday on its class day
    reason: str | None  # why it was moved or cancelled
    subject: SubjectBrief
    program: str
    section: SectionBrief
    session_id: int
    session_status: str
    teachers: list[UserBrief]
    substitute: UserBrief | None  # takes it instead of the teacher
    substitute_change_id: int | None = None
    change_id: int | None = None  # the open decision of Class control
    usual_start: time | None = None  # as in the timetable, before the change
    usual_end: time | None = None
    usual_room: str | None = None
    saved: bool = False  # attendance is taken
    # only on the page Class control: the teacher is on leave, or the leave is not confirmed yet
    leave: Literal["approved", "waiting"] | None = None


class ClassWithoutTime(OutModel):
    offering_id: int
    subject: SubjectBrief
    program: str
    section: SectionBrief
    teachers: list[UserBrief]


class WeekDay(OutModel):
    date: date
    holiday: str | None


class WeekOut(OutModel):
    first: date  # a Sunday
    last: date
    today: date
    days: list[WeekDay]
    classes: list[MeetingOut]
    no_time: list[ClassWithoutTime]  # their time is not in the timetable yet


class TimetableSection(OutModel):
    id: int
    name: str  # "BIT-N"


class TimetableChoices(OutModel):
    sections: list[TimetableSection]
    teachers: list[UserBrief]
    rooms: list[str]
    hours: list[ClassHourOut]
    start_day: date  # a good first week: today, or the first day of the next session when nothing runs


# ---------- class control ----------
class ClassKey(InModel):
    offering_id: int
    for_day: date


class ClassesIn(InModel):
    classes: list[ClassKey] = Field(min_length=1, max_length=2000)


class FreeDaysIn(ClassesIn):
    start: Clock | None = None  # at another time than usual


class DecisionIn(ClassesIn):
    """move: `to_day` empty = the day is chosen later. usual: everything back to the timetable."""

    kind: Literal["move", "cancel", "substitute", "usual"]
    to_day: date | None = None
    start: Clock | None = None  # empty = the usual time. Several classes of a section keep their distances
    end: Clock | None = None  # only for a class without a time in the timetable, or another length
    room: Room | None = None
    teacher_id: int | None = None
    reason: str | None = Field(default=None, max_length=300)
    anyway: bool = False


class TakeBackIn(InModel):
    changes: list[int] | None = Field(default=None, min_length=1, max_length=2000)  # None = the whole decision
    reason: str | None = Field(default=None, max_length=300)
    anyway: bool = False


class PreviewOut(OutModel):
    classes: int
    warnings: list[str]
    notes: list[str]
    message: str | None  # the first one of the messages that will be sent; None = nobody is told
    messages: int
    needs_reason: bool  # saving asks for a written reason


class DecidedOut(OutModel):
    classes: int
    told: int  # how many people got a notification


class ControlDayOut(OutModel):
    day: date
    today: date
    holiday: str | None
    classes: list[MeetingOut]


class FreeDayOut(OutModel):
    date: date
    clashes: int  # how many of the chosen classes clash there; 0 = free for everybody
    holiday: str | None


class FreeTeacherOut(OutModel):
    teacher: UserBrief
    busy: str | None  # what this teacher has at that time; None = free


class DecidedClass(OutModel):
    change_id: int
    offering_id: int
    for_day: date
    subject: str
    section: str  # "BIT-N"
    to_day: date | None
    start: time | None
    end: time | None
    room: str | None
    teacher: str | None
    open: bool  # still valid
    ended_by: str | None
    end_reason: str | None


class DecisionOut(OutModel):
    id: int
    kind: Literal["move", "cancel", "substitute"]
    day: date
    reason: str | None
    made_by: str
    made_at: datetime
    warned: bool
    can_take_back: bool
    classes: list[DecidedClass]


class WaitingOut(OutModel):
    """Classes that wait for a new day: chosen later, or lost by a holiday of the session."""

    day: date
    holiday: str | None
    reason: str | None
    classes: list[MeetingOut]


class RecordOut(OutModel):
    waiting: list[WaitingOut]
    decisions: list[DecisionOut]  # the newest first
    more: bool

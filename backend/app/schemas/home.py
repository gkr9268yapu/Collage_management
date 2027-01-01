"""The blue "Upcoming activities" card on the home screen (Stage 10a): GET /me/home."""
from datetime import date, datetime, time

from app.schemas.common import OutModel
from app.schemas.notices import ComingUp
from app.schemas.resources import OpenQuestion


class UpcomingWorkOut(OutModel):
    assignment_id: int
    offering_id: int
    subject_code: str
    section_name: str | None
    title: str
    kind: str  # assignment / discussion
    due_at: datetime
    end_at: datetime | None
    late: bool  # the due date has passed; it can still be handed in until end_at (late cut applies)


class TodayClassOut(OutModel):
    offering_id: int
    subject_code: str
    subject_name: str
    section_name: str | None
    taken: bool  # attendance of today is saved
    for_day: date  # the class day of the timetable: another date when the class was moved to today
    start: time | None = None  # None = no time in the timetable yet
    end: time | None = None
    room: str | None = None
    moved: bool = False
    teacher: str | None = None  # somebody else takes the class today
    substitute: bool = False  # ...and that is me: I can open only this class, only today


class HomeOut(OutModel):
    coming_up: list[ComingUp] = []  # notices with a date that is not over, for everybody
    questions: list[OpenQuestion] = []  # teacher: questions of my students without an answer, the oldest first
    # student: my work not handed in yet. admin: work due in the next 7 days, all classes.
    work: list[UpcomingWorkOut] = []
    # teacher: my classes today. admin: today's classes whose attendance is NOT taken yet.
    classes_today: list[TodayClassOut] = []
    classes_total: int = 0  # how many classes meet today (teacher: mine; admin: all)
    classes_taken: int = 0  # ...of which attendance is taken

"""Response shapes of the academic history (all sessions of one student)."""
from datetime import date
from typing import Literal

from app.schemas.common import OutModel, StudyStatus
from app.schemas.grades import StudentBrief


class HistoryCourse(OutModel):
    code: str
    name: str
    credits: float | None  # the course's credits; None = the admin has not set them
    earned: float  # credits earned: 0 until completed and passed
    letter: str | None  # None until the grades are published
    points: float | None
    # enrolled = the session is running · waiting = it ended, grades not published yet
    # dropped_out / not_finished / study_break = it was running when the student dropped out / passed out / began a
    # study break: no grade
    status: Literal["enrolled", "waiting", "completed", "dropped_out", "not_finished", "study_break"]


class HistorySession(OutModel):
    name: str
    start_date: date
    end_date: date
    running: bool  # the session is not completed yet
    courses: list[HistoryCourse]
    credits: float  # earned
    gpa: float | None
    letter: str | None
    gpa_in_all: float | None  # the GPA of this session and all the ones before it


class HistoryProgram(OutModel):
    code: str
    name: str
    total_credits: float | None  # needed to finish
    started: date | None  # first day of the student's first session
    active: bool  # still studying (for older versions of the app)
    status: StudyStatus
    status_on: date | None  # when the student dropped out or passed out, or the break began


class HistoryOut(OutModel):
    student: StudentBrief
    program: HistoryProgram
    gpa: float | None  # None = no published grade yet
    letter: str | None
    credits: float  # earned
    credits_missing: bool  # a graded course has no credits set, so it is not in the GPA
    sessions: list[HistorySession]  # oldest first

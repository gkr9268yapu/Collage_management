"""Turns a student's P / LP / A days into a percentage and marks.

The college's rule (all numbers come from the settings table):
- P  = 1 point.
- LP = lp_weight points (this college: 1, so LP counts as present).
- Every `late_streak_absent` LPs on back-to-back class days (this college: 3) make ONE of
  those days count as absent. The other LPs of the streak still count as LP.
  A P or an A in between starts the count again. 6 LPs in a row = 2 absents.
- Out of ALL the class days of the session (see app.services.calendar), counted from the day
  the student joined the class (joining late is not punished). So the % grows during the session:
  present 2 days of 40 -> 5 %.

    percent = points / class days x 100
    marks   = points / class days x the class's attendance max (68 unless the admin set another)

Example: 40 class days, 37 P + 3 LP in a row -> points = 37 + 2 = 39 -> 97.5 %, 66.3 of 68.
"""
from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.services.settings import get_float, get_int


@dataclass(frozen=True)
class MarksRule:
    lp_weight: float = 1.0
    max_marks: float = 68.0
    late_streak: int = 3  # 0 = off


def load_rule(db: Session, offering=None) -> MarksRule:
    """The college's rule; with `offering`, that class's attendance max (if the admin set one)."""
    max_marks = get_float(db, "attendance_max_marks", 68.0)
    if offering is not None and offering.attendance_max_marks is not None:
        max_marks = float(offering.attendance_max_marks)
    return MarksRule(
        lp_weight=get_float(db, "lp_weight", 1.0),
        max_marks=max_marks,
        late_streak=get_int(db, "late_streak_absent", 3),
    )


@dataclass(frozen=True)
class Score:
    days: int
    present: int
    late: int
    absent: int
    late_as_absent: int  # how many absents the late streaks added
    class_days: int  # the class days this student is counted out of (whole session, from joining)
    points: float
    percent: float
    marks: float


def score(statuses_in_date_order: Iterable[str], rule: MarksRule, class_days: int | None = None) -> Score:
    """class_days=None: out of the days marked (only used where no calendar is known)."""
    statuses = list(statuses_in_date_order)
    present = statuses.count("P")
    late = statuses.count("LP")
    absent = statuses.count("A")

    late_as_absent = 0
    streak = 0
    for status in statuses:
        if status == "LP":
            streak += 1
            if rule.late_streak and streak == rule.late_streak:
                late_as_absent += 1
                streak = 0
        else:
            streak = 0

    days = len(statuses)
    points = present + (late - late_as_absent) * rule.lp_weight
    out_of = max(class_days if class_days is not None else days, days)  # never above 100 %
    fraction = points / out_of if out_of else 0.0
    return Score(
        days=days,
        present=present,
        late=late,
        absent=absent,
        late_as_absent=late_as_absent,
        class_days=out_of,
        points=round(points, 2),
        percent=round(fraction * 100, 1),
        marks=round(fraction * rule.max_marks, 2),
    )

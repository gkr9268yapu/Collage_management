"""The class days of an academic session.

The admin sets, per session: start date, end date, the weekdays with class (e.g. Mon-Fri)
and holidays. The class days are every date from start to end on one of those weekdays,
minus the holidays. They are worked out every time (never stored), so changing the end date
or adding a holiday changes the total at once.

Example: Mon 4 Jan - Fri 26 Feb 2027, Mon-Fri, no holidays -> 8 weeks x 5 = 40 class days.

Weekdays use ISO numbers: 1 = Monday ... 7 = Sunday.
"""
from datetime import date, timedelta

from app.models import AcademicSession

DAY_NAMES = {1: "Monday", 2: "Tuesday", 3: "Wednesday", 4: "Thursday", 5: "Friday", 6: "Saturday", 7: "Sunday"}


def parse_weekdays(text: str | None) -> list[int]:
    return sorted({int(x) for x in (text or "1,2,3,4,5").split(",") if x.strip()})


def weekdays_text(days: list[int]) -> str:
    return ",".join(str(d) for d in sorted(set(days)))


def class_dates(start: date, end: date, weekdays: list[int], holidays: set[date],
                from_date: date | None = None) -> list[date]:
    """Every class day from max(start, from_date) to end."""
    day = max(start, from_date) if from_date else start
    wanted = set(weekdays)
    out = []
    while day <= end:
        if day.isoweekday() in wanted and day not in holidays:
            out.append(day)
        day += timedelta(days=1)
    return out


def session_class_dates(session: AcademicSession, from_date: date | None = None) -> list[date]:
    return class_dates(session.start_date, session.end_date, parse_weekdays(session.class_weekdays),
                       {h.holiday_date for h in session.holidays}, from_date)


def not_a_class_day(session: AcademicSession, day: date) -> str | None:
    """Why `day` has no class in this session (holiday / weekday without class), or None."""
    for h in session.holidays:
        if h.holiday_date == day:
            return f"{day} is a holiday ({h.name}); there is no class to mark"
    if day.isoweekday() not in parse_weekdays(session.class_weekdays):
        return f"{day} is a {DAY_NAMES[day.isoweekday()]}; this session has no class on {DAY_NAMES[day.isoweekday()]}s"
    return None

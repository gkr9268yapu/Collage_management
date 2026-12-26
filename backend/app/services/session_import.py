"""Academic sessions from a file or pasted rows (see services/table_import.py). All start as planned.

Needed: session (its name), start_date, end_date. Can be empty:
- weeks: worked out from the dates.
- class_days: "Mon-Fri", "Sun-Fri" or "Mon, Wed, Fri". Empty = Monday to Friday.
- holidays: "2026-12-25 Christmas; 2027-01-11 Prithvi Jayanti".

Dates: 2026-12-07, 7 Dec 2026, or a real Excel date. 25/12/2026 is read too, but 7/12/2026 could be
7 December or 12 July: that is only accepted when another date in the same file shows the order.
"""
import re
from datetime import date

from fastapi import HTTPException, status
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import commit_or_409
from app.models import AcademicSession, SessionHoliday
from app.schemas.academics import AcademicSessionIn, HolidayOut, SessionImportResult, SessionImportRow
from app.services.calendar import session_class_dates, weekdays_text
from app.services.table_import import read_table

MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]  # ISO: Monday = 1
_ISO = r"\d{4}[-/.]\d{1,2}[-/.]\d{1,2}"
_NUMBERS = r"\d{1,2}[-/.]\d{1,2}[-/.]\d{4}"
_WORDS = r"\d{1,2}[ -]+[A-Za-z]{3,9}[ ,-]+\d{4}"
_DATE = re.compile(rf"(?:{_ISO}|{_NUMBERS}|{_WORDS})(?!\d)")


def which_order(texts: list[str]) -> bool | None:
    """Whether 7/12/2026 means 7 December in this file. None = no date in it shows that."""
    orders = set()
    for text in texts:
        for found in re.findall(rf"(?<!\d){_NUMBERS}(?!\d)", text):
            a, b, _ = map(int, re.split(r"[-/.]", found))
            if a > 12:
                orders.add(True)
            elif b > 12:
                orders.add(False)
    if len(orders) > 1:
        raise ValueError("the file mixes day/month and month/day dates; write them like 2026-12-07")
    return orders.pop() if orders else None


def read_date(text: str, day_first: bool | None) -> date:
    text = text.strip()
    try:
        if re.fullmatch(_ISO, text):
            return date(*map(int, re.split(r"[-/.]", text)))
        if re.fullmatch(_WORDS, text):
            d, month, year = re.split(r"[ ,-]+", text)
            return date(int(year), MONTHS.index(month[:3].lower()) + 1, int(d))
        if re.fullmatch(_NUMBERS, text):
            a, b, year = map(int, re.split(r"[-/.]", text))
            if day_first is None and a != b:
                raise LookupError
            return date(year, b, a) if day_first else date(year, a, b)
    except LookupError:
        raise ValueError(f"{text!r} could be two different days; write it like 2026-12-07") from None
    except ValueError:
        pass
    raise ValueError(f"{text!r} is not a date; write it like 2026-12-07")


def _weekdays(text: str) -> list[int]:
    def number(word: str) -> int:
        if len(word) < 3 or word[:3].lower() not in DAYS:
            raise ValueError(f"class_days: {word!r} is not a day; write for example Mon-Fri or Sun, Mon, Tue")
        return DAYS.index(word[:3].lower()) + 1

    if not text.strip():
        return [1, 2, 3, 4, 5]
    days = set()
    text = re.sub(r"\s*(?:-|\u2013|\bto\b)\s*", "-", text.strip(), flags=re.IGNORECASE)
    for part in re.split(r"[\s,;/&]+", text):
        if not part:
            continue
        ends = [number(w) for w in part.split("-")]
        if len(ends) > 2:
            raise ValueError(f"class_days: {part!r} is not clear; write for example Mon-Fri")
        first, last = ends[0], ends[-1]
        days.update((first - 1 + i) % 7 + 1 for i in range((last - first) % 7 + 1))  # Sun-Fri goes round
    return sorted(days)


def _holidays(text: str, day_first: bool | None) -> list[dict]:
    out = []
    for part in filter(None, (p.strip() for p in re.split(r"[;\n]", text))):
        found = _DATE.match(part)
        if not found:
            raise ValueError(f"holidays: {part!r} must start with a date, like 2026-12-25 Christmas")
        name = part[found.end():].strip(" :,-\u2013")
        out.append({"date": read_date(found.group(), day_first), "name": name or "Holiday"})
    return out


def _message(e: ValueError) -> str:
    if isinstance(e, ValidationError):
        return "; ".join(x["msg"].removeprefix("Value error, ") if not x["loc"] else f"{x['loc'][0]}: {x['msg']}"
                         for x in e.errors())
    return str(e)


def import_sessions(db: Session, content: bytes, preview: bool = False) -> SessionImportResult:
    """All-or-nothing: if any row has a problem, nothing is saved and every problem is listed."""
    table = read_table(db, content, ["session", "start_date", "end_date"], ["weeks", "class_days", "holidays"])
    known = {n.lower() for n in db.scalars(select(AcademicSession.name))}
    seen: dict[str, int] = {}
    new: list[AcademicSession] = []
    errors: list[dict] = []
    try:
        day_first = which_order([row.get(k, "") for _, row in table.rows for k in ("start_date", "end_date", "holidays")])
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)[0].upper() + str(e)[1:]) from None
    for line, row in table.rows:
        try:
            start, end = read_date(row["start_date"], day_first), read_date(row["end_date"], day_first)
            data = AcademicSessionIn(
                name=row["session"], start_date=start, end_date=end,
                weeks=row.get("weeks") or max(1, -(-((end - start).days + 1) // 7)),
                class_weekdays=_weekdays(row.get("class_days", "")),
                holidays=_holidays(row.get("holidays", ""), day_first))
            outside = [h.date.isoformat() for h in data.holidays if not start <= h.date <= end]
            if outside:
                raise ValueError(f"holidays outside the session: {', '.join(outside)}")
        except ValueError as e:  # also pydantic's ValidationError
            errors.append({"line": line, "error": _message(e)})
            continue
        key = data.name.lower()
        if key in seen:
            errors.append({"line": line, "error": f"session {data.name} repeated (line {seen[key]})"})
        elif key in known:
            errors.append({"line": line, "error": f"session {data.name} already exists"})
        seen.setdefault(key, line)
        new.append(AcademicSession(
            name=data.name, start_date=start, end_date=end, weeks=data.weeks, status="planned",
            class_weekdays=weekdays_text(data.class_weekdays),
            holidays=[SessionHoliday(holiday_date=h.date, name=h.name) for h in data.holidays]))
    if errors:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, {"message": "Nothing was imported", "errors": errors})
    created = [SessionImportRow(
        name=s.name, start_date=s.start_date, end_date=s.end_date, weeks=s.weeks,
        class_weekdays=[int(d) for d in s.class_weekdays.split(",")],
        holidays=[HolidayOut(date=h.holiday_date, name=h.name) for h in s.holidays],
        class_days=len(session_class_dates(s))) for s in new]
    if not preview:
        db.add_all(new)
        commit_or_409(db, "A session with this name already exists")
    return SessionImportResult(created=created, preview=preview, columns=table.columns)

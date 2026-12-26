"""The full details of a student (Stage 12a): checking what comes in, and sending them with their names.

Who gets them: the admin, and the student (only to read). A teacher never does.
"""
import re
from collections.abc import Mapping
from datetime import date

from pydantic import TypeAdapter, ValidationError
from pydantic.networks import EmailStr

from app.core.student_fields import DETAILS, GROUPS, IN_USERS, LONG_LABELS, Detail
from app.models import StudentProfile, User
from app.schemas.students import DetailField, DetailGroup

_EMAIL = TypeAdapter(EmailStr)
_NAME_PARTS = ("first_name", "middle_name", "last_name")


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _value(d: Detail, text: str):
    """The text of a form or a file as it is saved. A ValueError says what is wrong."""
    if len(text) > d.max:
        raise ValueError(f"is too long (at most {d.max} letters)")
    if d.kind == "date":
        try:
            day = date.fromisoformat(text)
        except ValueError:
            raise ValueError("is not a date; write it like 2006-05-14") from None
        if not 1900 <= day.year <= 2200:
            raise ValueError("has a year that can't be right")
        return day
    if d.kind == "year":
        if not text.isdigit() or not 1900 <= int(text) <= 2200:
            raise ValueError("is not a year, like 2026")
        return int(text)
    if d.kind == "choice":
        hits = [o for o in d.options if _norm(o) == _norm(text)] or [o for o in d.options if _norm(o).startswith(_norm(text) or "-")]
        if len(hits) != 1:
            raise ValueError(f"must be {', '.join(d.options[:-1])} or {d.options[-1]}")
        return hits[0]
    if d.kind == "email":
        try:
            return str(_EMAIL.validate_python(text))
        except ValidationError:
            raise ValueError("is not an email address") from None
    return text


def clean(raw: Mapping[str, str | None]) -> tuple[dict, list[str]]:
    """({key: value to save}, [what is wrong]). Empty text means: nothing known."""
    out, wrong = {}, []
    for key, text in raw.items():
        if key not in DETAILS:
            wrong.append(f"{key} is not a detail of a student")
            continue
        text = (text or "").strip()
        try:
            out[key] = _value(DETAILS[key], text) if text else None
        except ValueError as e:
            wrong.append(f"{LONG_LABELS[key]} {e}")
    return out, wrong


def put(user: User, values: Mapping[str, object]) -> None:
    """Save the checked values. A changed first, middle or last name also changes the name that is shown everywhere."""
    p: StudentProfile = user.student_profile
    parts_before = [getattr(p, k) for k in _NAME_PARTS]
    for key, value in values.items():
        setattr(user if key in IN_USERS else p, key, value)
    parts = [getattr(p, k) for k in _NAME_PARTS]
    if parts != parts_before and p.first_name and p.last_name:
        user.full_name = " ".join(x for x in parts if x)


def groups(user: User | None) -> list[DetailGroup]:
    """All groups with their names and values, in the order of the pages. No user = an empty form."""
    def value(key: str) -> str | None:
        v = None if user is None else getattr(user if key in IN_USERS else user.student_profile, key)
        return None if v is None or v == "" else v.isoformat() if isinstance(v, date) else str(v)

    return [DetailGroup(key=g.key, title=g.title, fields=[
        DetailField(key=f.key, label=f.label, column=LONG_LABELS[f.key], kind=f.kind, max=f.max,
                    options=list(f.options), value=value(f.key))
        for f in g.fields]) for g in GROUPS]

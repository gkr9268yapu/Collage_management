"""The full details of a student (Stage 12a): checking what comes in, and sending them with their names.

Who gets them: the admin, and the student (only to read). A teacher never does.
"""
import re
from collections.abc import Callable, Mapping
from datetime import date

from pydantic import TypeAdapter, ValidationError
from pydantic.networks import EmailStr

from app.core import nepal
from app.core.student_fields import DETAILS, GROUPS, IN_USERS, LONG_LABELS, PLACES, PROVINCE_NAMES, Detail
from app.models import StudentProfile, User
from app.schemas.students import DetailField, DetailGroup

_EMAIL = TypeAdapter(EmailStr)
_NAME_PARTS = ("first_name", "middle_name", "last_name")
_COUNTRY_OF = {key: country for *places, country in PLACES for key in places if key}
_PROVINCE_OF = {district: province for province, district, _ in PLACES if district}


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


def _places(out: dict, known: object | None) -> list[str]:
    """In Nepal a province and a district come from the list, and they fit together. A district alone gives the province.
    Only an address that is being changed is looked at. `known` is what is saved now."""
    wrong = []
    for keys in PLACES:
        province, district, country = keys
        if not any(k in out for k in keys if k):
            continue
        now = {k: out[k] if k in out else getattr(known, k, None) for k in keys if k}
        if not nepal.is_nepal(now[country]):
            continue
        for key, kind in ((province, "province"), (district, "district")):
            if key and now[key]:
                try:
                    now[key] = out[key] = nepal.find(kind, now[key])
                except ValueError as e:
                    wrong.append(f"{LONG_LABELS[key]} {e}")
                    now[key] = None
        if district and now[district]:
            right = nepal.PROVINCE_OF[now[district]]
            if not now[province]:
                if not any(w.startswith(LONG_LABELS[province]) for w in wrong):
                    out[province] = right
            elif now[province] != right:
                wrong.append(f"{LONG_LABELS[district]} {now[district]} is in {right}, not in {now[province]}")
    return wrong


def clean(raw: Mapping[str, str | None], known: object | None = None) -> tuple[dict, list[str]]:
    """({key: value to save}, [what is wrong]). Empty text means: nothing known. `known`: the student as saved now."""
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
    return out, wrong + _places(out, known)


def put(user: User, values: Mapping[str, object]) -> None:
    """Save the checked values. A changed first, middle or last name also changes the name that is shown everywhere."""
    p: StudentProfile = user.student_profile
    parts_before = [getattr(p, k) for k in _NAME_PARTS]
    for key, value in values.items():
        setattr(user if key in IN_USERS else p, key, value)
    parts = [getattr(p, k) for k in _NAME_PARTS]
    if parts != parts_before and p.first_name and p.last_name:
        user.full_name = " ".join(x for x in parts if x)


def text_of(v: object) -> str | None:
    """A saved value as the pages and forms get it."""
    return None if v is None or v == "" else v.isoformat() if isinstance(v, date) else str(v)


def groups(user: User | None) -> list[DetailGroup]:
    """All groups with their names and values, in the order of the pages. No user = an empty form."""
    return groups_of(lambda key: None if user is None else text_of(getattr(user if key in IN_USERS else user.student_profile, key)))


def groups_of(value: Callable[[str], str | None]) -> list[DetailGroup]:
    return [DetailGroup(key=g.key, title=g.title, fields=[
        DetailField(key=f.key, label=f.label, column=LONG_LABELS[f.key], kind=f.kind, max=f.max,
                    options=list(PROVINCE_NAMES if f.key.endswith("_province") else f.options), value=value(f.key),
                    country=_COUNTRY_OF.get(f.key), within=(province := _PROVINCE_OF.get(f.key)),
                    districts={p: list(ds) for p, ds in nepal.PROVINCES.items()} if province else {})
        for f in g.fields]) for g in GROUPS]

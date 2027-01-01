"""Global settings stored in the `settings` table (LP weight, 68 marks, ...)."""
from datetime import time

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Setting

# key -> (type, minimum, maximum)
RULES: dict[str, tuple[type, float, float]] = {
    "lp_weight": (float, 0, 1),
    "attendance_max_marks": (float, 1, 1000),
    "past_edit_days": (int, 0, 365),
    "late_streak_absent": (int, 0, 50),
    "late_penalty_percent": (float, 0, 100),
    "late_days": (int, 0, 60),
    "weeks_per_session": (int, 1, 52),
    "assignments_per_week": (int, 0, 20),
    "dq_per_week_min": (int, 0, 20),
    "dq_per_week_max": (int, 0, 20),
    "session_days": (int, 1, 365),
    "temp_password_days": (int, 1, 90),
    "keep_deleted_days": (int, 30, 3650),
    "known_device_days": (int, 1, 365),
    "study_break_max_days": (int, 0, 3650),  # 0 = no limit
    "paid_leave_days": (float, 0, 366),
    "sick_leave_days": (float, 0, 366),  # 0 = sick days are part of the paid days
    "leave_year_month": (int, 1, 12),
    "leave_year_day": (int, 1, 31),
    "half_day_hour": (int, 6, 20),
    "late_minutes": (int, 0, 120),
    "scan_reminder_minutes": (int, 0, 120),
    "salary_day_divisor": (int, 20, 31),
    "salary_late_days": (int, 0, 31),  # 0 = late days cost nothing
    "salary_late_cost": (float, 0, 31),
    "salary_absent_cost": (float, 0, 5),
}
TIMES = ("work_start", "work_end")  # a time like 10:00
SHOWN = (*RULES, *TIMES)


def all_settings(db: Session) -> dict[str, Setting]:
    return {s.setting_key: s for s in db.scalars(select(Setting).order_by(Setting.setting_key))}


def get_int(db: Session, key: str, default: int) -> int:
    row = db.get(Setting, key)
    try:
        return int(row.setting_value) if row else default
    except ValueError:
        return default


def get_float(db: Session, key: str, default: float) -> float:
    row = db.get(Setting, key)
    try:
        return float(row.setting_value) if row else default
    except ValueError:
        return default


def get_time(db: Session, key: str, default: time) -> time:
    row = db.get(Setting, key)
    try:
        return time.fromisoformat(row.setting_value) if row else default
    except ValueError:
        return default


def _time(key: str, value) -> str:
    try:
        t = time.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        t = None
    if t is None or t.tzinfo or t.second or t.microsecond:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"{key} must be a time like 10:00")
    return f"{t:%H:%M}"


def _parse(key: str, value) -> str:
    if key in TIMES:
        return _time(key, value)
    if key not in RULES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Unknown setting: {key}")
    kind, lo, hi = RULES[key]
    try:
        if isinstance(value, bool):
            raise ValueError
        number = kind(value)
        if kind is int and float(value) != number:
            raise ValueError
    except (TypeError, ValueError):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"{key} must be a {kind.__name__}"
        ) from None
    if not lo <= number <= hi:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"{key} must be between {lo:g} and {hi:g}"
        )
    return str(number) if kind is int else format(number, "g")


def update_settings(db: Session, changes: dict) -> dict[str, Setting]:
    """Validate every value first; save only if all are valid."""
    if not changes:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "No settings given")
    parsed = {key: _parse(key, value) for key, value in changes.items()}
    current = all_settings(db)
    merged = {k: s.setting_value for k, s in current.items()} | parsed
    if int(merged.get("dq_per_week_min", 0)) > int(merged.get("dq_per_week_max", 0)):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "dq_per_week_min cannot be more than dq_per_week_max"
        )
    if merged.get("work_start", "10:00") == merged.get("work_end", "17:00"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "The work can’t begin and end at the same time")
    for key, value in parsed.items():
        if key in current:
            current[key].setting_value = value
        else:
            db.add(Setting(setting_key=key, setting_value=value))
    db.commit()
    return all_settings(db)

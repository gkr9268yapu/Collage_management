"""The change history in plain words: "Deleted the subject Programming in Python (CSE101)"."""
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.levels import LEVELS
from app.models import ChangeRow
from app.services.change_log import BY_NAME, NOISE, Row, read

KINDS = {"access": "Access", "people": "People", "programs": "Programs, subjects and sections",
         "sessions": "Sessions and holidays", "classes": "Classes and their teachers",
         "enrollments": "Students in classes", "grades": "Mark parts and letter grades", "settings": "Settings"}
TICKS = {"see_reports": "See reports and charts", "see_students": "See student records", "see_employees": "See employees",
         "see_salaries": "See salaries", "see_ratings": "See teacher ratings", "decide_leave": "Decide leave",
         "decide_section": "Decide section shifts", "decide_salaries": "Decide salaries",
         "decide_access": "Give access and new logins"}
SETTINGS = {  # the same words as on the page Settings
    "lp_weight": "One late day (LP) counts as", "late_streak_absent": "LPs in a row that make one absent day",
    "attendance_max_marks": "Marks for 100% attendance", "past_edit_days": "Days a teacher can still correct attendance",
    "late_penalty_percent": "Marks cut per late day (%)", "late_days": "Days late work is accepted",
    "assignments_per_week": "Assignments in a usual week", "dq_per_week_min": "DQs in a usual week, at least",
    "dq_per_week_max": "DQs in a usual week, at most", "weeks_per_session": "Weeks in a new session",
    "session_days": "Days a login is remembered", "temp_password_days": "Days a temporary password works",
    "requests_answered_by": "Who answers the requests",
}
WHAT = {
    "programs": "Program", "subjects": "Subject", "sections": "Section", "academic_sessions": "Session",
    "session_holidays": "Holiday", "users": "Person", "student_profiles": "Student", "teacher_profiles": "Teacher",
    "user_levels": "Access level", "management_rights": "Tick of management", "program_heads": "Head of program",
    "class_offerings": "Class", "teacher_assignments": "Teacher of a class", "enrollments": "Student in a class",
    "grade_components": "Mark part", "grade_scale": "Letter grade", "settings": "Setting",
}
FIELDS = {
    "code": "Code", "name": "Name", "total_credits": "Credits for the degree", "credits": "Credits", "is_active": "In use",
    "batch_year": "Batch", "start_date": "First day", "end_date": "Last day", "weeks": "Weeks", "class_weekdays": "Class days",
    "status": "Status", "holiday_date": "Date", "full_name": "Name", "job_title": "Position", "designation": "Position",
    "email": "Email", "phone": "Phone", "student_no": "Student ID", "employee_no": "Employee ID", "login_id": "Login ID",
    "date_of_birth": "Date of birth", "guardian_name": "Guardian", "guardian_phone": "Guardian phone", "address": "Address",
    "program_id": "Program", "section_id": "Section", "subject_id": "Subject", "academic_session_id": "Session",
    "class_offering_id": "Class", "teacher_id": "Teacher", "student_id": "Student", "attendance_max_marks": "Attendance marks",
    "grades_published_at": "Grades published", "may_see": "See all classes and students",
    "may_correct": "Correct marks and attendance", "may_teachers": "Choose the teachers of classes",
    "may_move": "Move classes and choose substitutes", "type": "Filled from", "max_marks": "Full marks",
    "letter": "Letter", "min_percent": "From %", "points": "Points", "description": "Description", "setting_value": "Value",
}
REFERS = {"program_id": "programs", "section_id": "sections", "subject_id": "subjects",
          "academic_session_id": "academic_sessions", "class_offering_id": "class_offerings",
          "teacher_id": "users", "student_id": "users"}
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
PROFILES = ("student_profiles", "teacher_profiles")


def day_text(d: date) -> str:
    return f"{d.day} {d:%b %Y}"


def many(n: int, one: str, more: str | None = None) -> str:
    return f"{n} {one if n == 1 else more or one + 's'}"


class Names:
    """Names of rows: from the change itself, else from the database, else from the history (deleted long ago)."""

    def __init__(self, db: Session, rows: list[Row] = ()):
        self.db = db
        self._seen = {(r.table, r.key): r.all for r in rows if r.op != "changed"}
        wanted: dict[str, set[str]] = {}
        for r in rows:  # all at once: an import can have thousands
            for column, table in REFERS.items():
                if value := (r.all or {}).get(column):
                    wanted.setdefault(table, set()).add(str(value))
            if r.op == "changed":
                wanted.setdefault(r.table, set()).add(r.key)
            if r.table in PROFILES:
                wanted.setdefault("users", set()).add(r.key)
        for table, keys in wanted.items():
            self._load(table, keys)

    def _load(self, table: str, keys: set[str]) -> None:
        keys = {k for k in keys if (table, k) not in self._seen}
        if not keys or "," in next(iter(keys)):
            return
        kind = int if table != "settings" else str
        for key, values in read(self.db, BY_NAME[table], [(kind(k),) for k in keys]).items():
            self._seen[(table, str(key[0]))] = values

    def find(self, table: str, key) -> dict | None:
        key = str(key)
        if (table, key) not in self._seen:
            self._load(table, {key})
        if (table, key) not in self._seen:
            self._seen[(table, key)] = self.db.connection().scalar(
                select(ChangeRow.__table__.c.old_values).where(
                    ChangeRow.__table__.c.table_name == table, ChangeRow.__table__.c.row_key == key,
                    ChangeRow.__table__.c.new_values.is_(None)).order_by(ChangeRow.__table__.c.id.desc()).limit(1))
        return self._seen[(table, key)]

    def name(self, table: str, key) -> str:
        if key is None:
            return "–"
        v = self.find(table, key)
        if v is None:
            return "no longer there"
        if table == "users":
            return f"{v['full_name']} ({v['login_id']})"
        if table == "subjects":
            return f"{v['name']} ({v['code']})"
        if table == "sections":
            return f"{self._code(v)}-{v['name']}"
        if table == "class_offerings":
            subject = self.find("subjects", v["subject_id"]) or {"name": "?"}
            return f"{subject['name']}, {self.name('sections', v['section_id'])}, {self.name('academic_sessions', v['academic_session_id'])}"
        return v["code"] if table == "programs" else v["name"]

    def _code(self, v: dict) -> str:
        return (self.find("programs", v["program_id"]) or {"code": "?"})["code"]

    def row(self, r: Row) -> str:
        """What this one row is about."""
        v, first = r.all, r.key.split(",")[0]
        if r.table in ("users", *PROFILES):
            return self.name("users", first)
        if r.table == "user_levels":
            return f"{self.name('users', first)}: {LEVELS[r.key.split(',')[1]]}"
        if r.table == "management_rights":
            return f"{self.name('users', first)}: {TICKS[r.key.split(',')[1]]}"
        if r.table == "program_heads":
            return self.name("users", first)
        if r.table == "settings":
            return SETTINGS.get(r.key, r.key)
        if r.table in ("teacher_assignments", "enrollments", "session_holidays", "grade_components", "grade_scale") and r.op == "changed":
            v = self.find(r.table, r.key) or v
        if r.table in ("teacher_assignments", "enrollments"):
            return self.name("users", v.get("teacher_id") or v.get("student_id"))
        if r.table == "session_holidays":
            return f"{day_text(date.fromisoformat(v['holiday_date']))}, {v['name']}"
        if r.table == "grade_scale":
            return v["letter"]
        return v["name"] if r.table == "grade_components" else self.name(r.table, r.key)

    def value(self, column: str, value) -> str:
        """One value for the page."""
        if value is None or value == "":
            return "–"
        if column in REFERS:
            return self.name(REFERS[column], value)
        if isinstance(value, bool):
            return "Yes" if value else "No"
        if column == "class_weekdays":
            return ", ".join(DAYS[int(d) - 1] for d in value.split(","))
        if column in ("start_date", "end_date", "holiday_date", "date_of_birth"):
            return day_text(date.fromisoformat(value))
        if column == "grades_published_at":
            return "Yes"
        if column == "setting_value" and value in ("both", "management"):
            return "The founder and management" if value == "both" else "Only management"
        text = str(value)
        return text.rstrip("0").rstrip(".") if column in ("max_marks", "attendance_max_marks", "min_percent", "credits", "total_credits") and "." in text else text


# ---------- the title of one action ----------
_DONE = {"added": "Added", "changed": "Changed", "deleted": "Deleted"}


def title_of(names: Names, rows: list[Row]) -> tuple[str, str]:
    """(kind, title). The most important table decides: an import of classes also adds students to them."""
    by: dict[str, list[Row]] = {}
    for r in rows:
        by.setdefault(r.table, []).append(r)

    def counted(table: str, one: str, more: str | None = None) -> str:
        """Added the subject X / Added 5 subjects"""
        rs = by[table]
        op = rs[0].op if len({r.op for r in rs}) == 1 else "changed"
        return f"{_DONE[op]} the {one} {names.row(rs[0])}" if len(rs) == 1 else f"{_DONE[op]} {many(len(rs), one, more)}"

    if people := _people(names, by):
        return people
    if "academic_sessions" in by or "session_holidays" in by:
        return "sessions", _session(names, by, counted)
    if "class_offerings" in by:
        extra = [many(len(by["enrollments"]), "student")] if "enrollments" in by else []
        return "classes", counted("class_offerings", "class", "classes") + (f", with {extra[0]}" if extra else "")
    if "teacher_assignments" in by and "enrollments" not in by:
        return "classes", _members(names, by["teacher_assignments"], "teacher")
    if "enrollments" in by:
        return "enrollments", _members(names, by["enrollments"], "student")
    for table, one in (("programs", "program"), ("subjects", "subject"), ("sections", "section")):
        if table in by:
            return "programs", counted(table, one)
    if "grade_components" in by:
        part = by["grade_components"][0]
        subject = (names.find("grade_components", part.key) or part.all)["subject_id"]
        return "grades", f"Changed the mark parts of {names.name('subjects', subject)}"
    if "grade_scale" in by:
        return "grades", "Changed the letter grades"
    if [r.key for r in by["settings"]] == ["requests_answered_by"]:
        return "access", "Changed who answers the requests"
    return "settings", f"Changed the {'setting' if len(by['settings']) == 1 else 'settings'}: " + ", ".join(names.row(r) for r in by["settings"])


def _people(names: Names, by: dict[str, list[Row]]) -> tuple[str, str] | None:
    accounts = by.get("users", [])
    new_or_gone = [r for r in accounts if r.op != "changed"]
    access = [r for t in ("user_levels", "management_rights", "program_heads") for r in by.get(t, [])]
    if access and not new_or_gone:
        ids = list(dict.fromkeys(r.key.split(",")[0] for r in access))
        who = names.name("users", ids[0]) if len(ids) == 1 else many(len(ids), "person", "people")
        return "access", f"Changed the access of {who}"
    ids = list(dict.fromkeys(r.key for t in ("users", *PROFILES) for r in by.get(t, [])))
    if not ids:
        return None
    roles = {(names.find("users", i) or {}).get("role") for i in ids}
    one = {"student": "student", "teacher": "teacher"}.get(next(iter(roles)), "person") if len(roles) == 1 else "person"
    who = f"the {one} {names.name('users', ids[0])}" if len(ids) == 1 else many(len(ids), one, "people" if one == "person" else None)
    if new_or_gone:
        return "people", f"{_DONE[new_or_gone[0].op]} {who}"
    whom = names.name("users", ids[0]) if len(ids) == 1 else who
    if all(set(r.new) == {"is_active"} for r in accounts) and accounts and not any(t in by for t in PROFILES):
        return "people", f"Turned {'on' if accounts[0].new['is_active'] else 'off'} the login of {whom}"
    return "people", f"Changed the details of {whom}"


def _session(names: Names, by: dict[str, list[Row]], counted) -> str:
    rows = by.get("academic_sessions", [])
    if not rows:
        ids = {(names.find("session_holidays", r.key) or r.all)["academic_session_id"] for r in by["session_holidays"]}
        return f"Changed the holidays of {names.name('academic_sessions', next(iter(ids)))}"
    if len(rows) == 1 and rows[0].op == "changed" and set(rows[0].new) == {"status"}:
        return f"Set the session {names.row(rows[0])} to {rows[0].new['status']}"
    return counted("academic_sessions", "session")


def _members(names: Names, rows: list[Row], one: str) -> str:
    """Added the student Asha Rai (260001) to Python, BIT-N, Nov-Dec 2026"""
    def joined(r: Row) -> bool:
        return r.op == "added" or (r.op == "changed" and r.new.get("status") == "active")

    classes = {(names.find(r.table, r.key) if r.op == "changed" else r.all)["class_offering_id"] for r in rows}
    where = names.name("class_offerings", next(iter(classes))) if len(classes) == 1 else many(len(classes), "class", "classes")
    if len({joined(r) for r in rows}) > 1:
        return f"Changed the {one}s of {where}"
    who = f"the {one} {names.row(rows[0])}" if len(rows) == 1 else many(len(rows), one)
    return f"Added {who} to {where}" if joined(rows[0]) else f"Removed {who} from {where}"


# ---------- the details ----------
def fields_of(names: Names, r: Row) -> list[tuple[str, str | None, str | None]]:
    """(field, old value, new value). None: there was no value, because the row is new or gone."""
    out = []
    for column, label in FIELDS.items():
        if column in NOISE or column not in (r.new or r.old):
            continue
        old = names.value(column, r.old[column]) if r.old is not None else None
        new = names.value(column, r.new[column]) if r.new is not None else None
        if r.op != "changed" and (old or new) == "–":
            continue
        out.append((label, old, new))
    return out


def when_text(utc: datetime) -> str:
    local = utc.replace(tzinfo=UTC).astimezone()
    return f"{day_text(local)}, {local:%H:%M}"

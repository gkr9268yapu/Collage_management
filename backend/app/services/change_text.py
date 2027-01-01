"""The change history in plain words: "Deleted the subject Programming in Python (CSE101)"."""
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.employee_fields import LABELS as EMPLOYEE_LABELS, PRIVATE
from app.core.levels import LEVELS
from app.core.student_fields import DETAILS, DROPPED_OUT, LONG_LABELS, ON_BREAK, PASSED_OUT, STUDY_STATUS
from app.models import ChangeRow, ClassOffering, StoredFile
from app.services.change_log import BY_NAME, NOISE, PUBLISHED, Row, read

KINDS = {"access": "Access", "people": "People", "programs": "Programs, subjects and sections",
         "sessions": "Sessions and holidays", "classes": "Classes and their teachers",
         "enrollments": "Students in classes", "grades": "Mark parts and letter grades", "settings": "Settings",
         "attendance": "Attendance", "marks": "Marks", "work": "Assignments and DQs", "resources": "Resources", "notices": "Notices",
         "requests": "Requests of students", "leave": "Leave of employees", "times": "Arrival times", "salary": "Salary", "calls": "Calls of Reception", "timetable": "Timetable and class control", "applicants": "Inquiries and applications"}
TICKS = {"see_reports": "See reports and charts", "see_students": "See student records", "see_employees": "See employees",
         "see_salaries": "See salaries", "see_ratings": "See teacher ratings", "decide_leave": "Decide leave",
         "decide_section": "Decide section changes and study breaks", "decide_salaries": "Decide salaries",
         "decide_access": "Give access and new logins"}
SETTINGS = {  # the same words as on the page Settings
    "lp_weight": "One late day (LP) counts as", "late_streak_absent": "LPs in a row that make one absent day",
    "attendance_max_marks": "Marks for 100% attendance", "past_edit_days": "Days a teacher can still correct attendance",
    "late_penalty_percent": "Marks cut per late day (%)", "late_days": "Days late work is accepted",
    "assignments_per_week": "Assignments in a usual week", "dq_per_week_min": "DQs in a usual week, at least",
    "dq_per_week_max": "DQs in a usual week, at most", "weeks_per_session": "Weeks in a new session",
    "session_days": "Days a login is remembered", "temp_password_days": "Days a temporary password works",
    "requests_answered_by": "Who answers the requests", "keep_deleted_days": "Days a deleted file is kept",
    "known_device_days": "Days a device stays known", "study_break_max_days": "Longest study break in days (0 = no limit)",
    "paid_leave_days": "Paid leave days a year", "sick_leave_days": "Paid sick days a year, counted apart (0 = part of the paid days)",
    "leave_year_month": "The leave year begins in month", "leave_year_day": "The leave year begins on day",
    "half_day_hour": "The second half of a day begins at (hour)",
    "work_start": "The work of employees begins", "work_end": "The work of employees ends", "late_minutes": "Minutes late that are still on time",
    "scan_reminder_minutes": "Minutes until a teacher is reminded to scan", "college_networks": "More networks of the college",
    "salary_day_divisor": "One day of salary is the monthly salary divided by", "salary_late_days": "Late days in a month that cost something (0 = nothing)",
    "salary_late_cost": "What these late days cost, in days of salary", "salary_absent_cost": "What a day of absence costs, in days of salary",
}
WHAT = {
    "programs": "Program", "subjects": "Subject", "sections": "Section", "academic_sessions": "Session",
    "session_holidays": "Holiday", "users": "Person", "student_profiles": "Student", "teacher_profiles": "Teacher",
    "student_statuses": "Status of a student", "employees": "Employee", "departments": "Department", "employee_leaves": "Leave of an employee",
    "qr_screens": "QR screen", "staff_days": "Times of a day", "classes_taught": "Class without attendance",
    "salary_terms": "Amount of a salary", "salary_rates": "Amount for a subject", "salary_lines": "Line of a salary", "salary_accounts": "Bank account",
    "user_levels": "Access level", "management_rights": "Tick of management", "program_heads": "Head of program",
    "class_offerings": "Class", "teacher_assignments": "Teacher of a class", "enrollments": "Student in a class",
    "grade_components": "Mark part", "grade_scale": "Letter grade", "settings": "Setting",
    "attendance_sheets": "Attendance of a day", "attendance_records": "Attendance", "component_marks": "Mark",
    "submissions": "Handed-in work", "assignments": "Assignment or DQ", "assignment_questions": "Question",
    "resources": "Resource", "resource_questions": "Question or answer", "notices": "Notice", "discussion_replies": "Reply in a DQ", "student_requests": "Request of a student",
    "absence_calls": "Call to an absent student",
    "applicants": "Inquiry or application", "applicant_notes": "Note of a call", "applicant_documents": "Document of an applicant",
    "document_kinds": "Document for an application", "student_logins": "Way to the login",
    "class_hours": "Class hour", "class_times": "Time of a class", "class_actions": "Decision in Class control", "class_changes": "Class of one day",
}
FIELDS = {
    "code": "Code", "name": "Name", "total_credits": "Credits for the degree", "credits": "Credits", "is_active": "In use",
    "batch_year": "Batch", "start_date": "First day", "end_date": "Last day", "weeks": "Weeks", "class_weekdays": "Class days",
    "status": "Status", "holiday_date": "Date", "full_name": "Name", "job_title": "Position", "designation": "Position",
    "email": "Email", "phone": "Phone", "student_no": "Student ID", "employee_no": "Employee ID", "login_id": "Login ID",
    "program_id": "Program", "section_id": "Section", "subject_id": "Subject", "academic_session_id": "Session",
    "class_offering_id": "Class", "teacher_id": "Teacher", "student_id": "Student", "attendance_max_marks": "Attendance marks",
    "grades_published_at": "Grades published", "may_see": "See all classes and students",
    "may_correct": "Correct marks and attendance", "may_teachers": "Choose the teachers of classes",
    "may_move": "Move classes and choose substitutes", "type": "Filled from", "max_marks": "Full marks",
    "letter": "Letter", "min_percent": "From %", "points": "Points", "description": "Description", "setting_value": "Value",
    "sheet_date": "Date", "marks": "Mark", "feedback": "Feedback", "penalty_waived": "Late penalty removed",
    "waive_reason": "Why it was removed", "avatar_file_id": "Photo", "kind": "Kind", "week_no": "Week",
    "due_at": "Due date", "end_at": "Closes", "published_at": "Students see it", "question_text": "Question",
    "url": "Web address", "file_id": "File", "body": "Reply", "deleted_at": "Removed",
    "returned_at": "Given back to the student", "return_note": "Message to the student",
    "study_status": "Status", "on_date": "Date", "reason": "Reason", "first_day": "First day", "last_day": "Last day", "answer": "Answer to the student",
    "from_section_id": "Old section", "to_section_id": "New section", "takes_effect": "From when", "marks_rule": "Marks",
    "advice": "What the student should do", "back_on": "Wants to come back", "done_at": "Took effect",
    "absent_on": "Absent on", "result": "Result of the call",
    "province": "Province", "district": "District", "wish": "Wish", "how": "Asked", "asked_on": "Asked on", "next_call": "Next call",
    "left_why": "Why not coming", "left_text": "In words", "papers_asked_at": "Asked for missing papers", "is_right": "Checked, it is right",
    "removed_at": "Removed", "event_date": "Date of the event", "sort_order": "Place in the list", "applicant_id": "Applicant", "kind_id": "Document",
    "seats": "Seats", "no_login": "Waits for a login", "came_back": "Came back after dropping out", "old_section_id": "Section before",
    "shift": "Shift", "hour_id": "Class hour", "start_time": "Start", "end_time": "End", "room": "Room", "day": "Class day", "to_day": "New day",
    "ended_at": "Taken back", "end_reason": "Why it was taken back",
    "placed_at": "Section chosen", "accounts_at": "The accounts office confirmed", "made_at": "Login made",
    "department_id": "Department", "part_time": "Part time", "weekdays": "Working days", "paid_days": "Paid leave days a year",
    "left_reason": "Why the person left", "pan": EMPLOYEE_LABELS["pan"], "contact_name": EMPLOYEE_LABELS["contact_name"],
    "contact_relationship": EMPLOYEE_LABELS["contact_relationship"], "contact_phone": EMPLOYEE_LABELS["contact_phone"],
    "asked_kind": "Asked for", "part": "Part of the day", "extra_reason": "Why more paid days", "note": "Note of HR",
    "arrived_at": "Arrived", "left_at": "Left", "absent": "Was not here", "from_month": "From", "pay_kind": "Paid by the", "amount": "Amount", "line_kind": "Kind", "first_month": "First month",
    "last_month": "Last month", "bank": "Bank", "account_name": "Name of the account", "account_number": "Account number", "work_start": "Work begins", "work_end": "Work ends",
    **LONG_LABELS,  # the details of a student
}
FIELDS_OF = {("employees", "address"): "Address", ("employees", "first_day"): "First day at the college",  # other words in this table
             ("employees", "last_day"): "Last day at the college", ("employee_leaves", "answer"): "Answer",
             ("notices", "body"): "Text", ("resource_questions", "body"): "Text"}
HIDDEN = {("submissions", "status"), ("submissions", "student_id"), ("component_marks", "student_id"),
          ("component_marks", "class_offering_id"), ("attendance_records", "student_id"),
          ("assignments", "class_offering_id"), ("resources", "class_offering_id"), ("applicant_notes", "applicant_id"),
          ("applicant_documents", "applicant_id"), ("applicant_documents", "kind_id"), ("users", "sort_order"),
          ("class_times", "class_offering_id"), ("class_changes", "class_offering_id"), ("class_changes", "day"),
          ("staff_days", "day"), ("staff_days", "work_start"), ("staff_days", "work_end"), ("classes_taught", "class_offering_id"),
          *((t, c) for t in ("salary_terms", "salary_rates", "salary_lines", "salary_accounts") for c in ("user_id", "term_id", "subject_id", "id"))}  # the label says it already
ENROLLED = {"active": "In the class", "dropped": "Dropped out", "passed_out": "Not finished", "on_break": "Study break", "moved": "Went to another section"}
REQUEST = {"leave": "leave", "section_change": "section change", "study_break": "study break", "come_back": "request to come back"}
TAKES_EFFECT = {"next_session": "From the next session on", "now": "Now"}
MARKS_RULE = {"by_week": "Matched by week", "attendance_only": "Only the attendance goes along"}
REQUEST_STATUS = {"waiting": "Waiting", "with_office": "With the office", "approved": "Approved", "refused": "Refused",
                  "taken_back": "Taken back"}
LEAVE_KIND = {"paid": "Paid leave", "sick": "Paid sick leave", "unpaid": "Leave with deduction"}
LEAVE_PART = {"day": "Whole days", "first": "First half of the day", "second": "Second half of the day"}
LEAVE_STATUS = {"waiting": "Waits for HR", "sent": "Waits for approval", "approved": "Approved", "refused": "Refused", "taken_back": "Taken back"}
CONTROL = {"move": "Moved", "cancel": "Cancelled", "substitute": "Another teacher"}
APPLICANT = {"asked": "Asked", "not_coming": "Not coming", "applied": "Applied", "accepted": "Accepted", "refused": "Refused"}
LEFT = {"other_college": "Other college", "too_expensive": "Too expensive", "too_far": "Too far", "other": "Other reason"}
HOW = {"phone": "By phone", "college": "At the college"}
CALL = {"reason": "Told the reason", "no_answer": "No answer"}
ATTENDANCE = {"P": "Present", "LP": "Late", "A": "Absent"}
REFERS = {"program_id": "programs", "section_id": "sections", "from_section_id": "sections", "to_section_id": "sections", "subject_id": "subjects",
          "academic_session_id": "academic_sessions", "hour_id": "class_hours", "class_offering_id": "class_offerings",
          "teacher_id": "users", "student_id": "users", "sheet_id": "attendance_sheets",
          "component_id": "grade_components", "assignment_id": "assignments",
          "submission_id": "submissions", "author_id": "users", "applicant_id": "applicants", "kind_id": "document_kinds", "old_section_id": "sections",
          "department_id": "departments", "employee_id": "users", "term_id": "salary_terms"}
DATE_DETAILS = [k for k, d in DETAILS.items() if d.kind == "date"]
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
PROFILES = ("student_profiles", "teacher_profiles", "employees")


def day_text(d: date) -> str:
    return f"{d.day} {d:%b %Y}"


def month_text(value: str) -> str:
    return f"{date.fromisoformat(value):%B %Y}"


def many(n: int, one: str, more: str | None = None) -> str:
    return f"{n} {one if n == 1 else more or one + 's'}"


def _short(text: str) -> str:
    words = " ".join(text.split())
    return words[:80] + "…" if len(words) > 80 else words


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
        more: dict[str, set[str]] = {}
        for r in rows:  # and the names that the changed rows need
            for column, table in REFERS.items():
                if r.op == "changed" and (value := (self._seen.get((r.table, r.key)) or {}).get(column)):
                    more.setdefault(table, set()).add(str(value))
        for table, keys in more.items():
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
        if table == "attendance_sheets":
            moved = f" (class of {day_text(date.fromisoformat(v['for_day']))})" if v.get("for_day", v["sheet_date"]) != v["sheet_date"] else ""
            return day_text(date.fromisoformat(v["sheet_date"])) + moved
        if table == "class_hours":
            return f"{v['shift']}, {v['start_time'][:5]} to {v['end_time'][:5]}"
        if table in ("assignments", "resources"):
            return v["title"]
        if table == "applicants":
            return v["full_name"]
        if table == "notices":
            return f"“{_short(v['body'])}” for {v['sent_to']}"
        if table == "resource_questions":
            return f"{self.name('users', v['author_id'])}: “{_short(v['body'])}”"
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
        if r.table in ("teacher_assignments", "enrollments", "session_holidays", "grade_components", "grade_scale",
                       "attendance_records", "component_marks", "submissions", "assignment_questions", "discussion_replies",
                       "student_requests", "employee_leaves", "absence_calls", "applicant_notes", "applicant_documents", "student_logins",
                       "class_times", "class_changes", "salary_terms", "salary_rates", "salary_lines") and r.op == "changed":
            v = self.find(r.table, r.key) or v
        if r.table == "student_requests":
            if v["kind"] == "section_change":
                to = f" to {self.name('sections', v['to_section_id'])}" if v.get("to_section_id") else ""
                return f"{self.name('users', v['student_id'])}, {self.name('sections', v['from_section_id'])}{to}"
            days = [day_text(date.fromisoformat(v[c])) for c in ("first_day", "last_day")]
            return f"{self.name('users', v['student_id'])}, {' to '.join(dict.fromkeys(days))}"
        if r.table == "employee_leaves":
            days = [day_text(date.fromisoformat(v[c])) for c in ("first_day", "last_day")]
            return f"{self.name('users', v['employee_id'])}, {' to '.join(dict.fromkeys(days))}"
        if r.table in ("staff_days", "classes_taught"):  # the key says it: whose, and which day
            who, day = r.key.split(",")
            return f"{self.name('users' if r.table == 'staff_days' else 'class_offerings', who)}, {day_text(date.fromisoformat(day))}"
        if r.table == "salary_accounts":
            return self.name("users", first)
        if r.table == "salary_terms":
            return f"{self.name('users', v['user_id'])}, from {month_text(v['from_month'])}"
        if r.table == "salary_rates":
            return self.name("subjects", v["subject_id"])
        if r.table == "salary_lines":
            return f"{self.name('users', v['user_id'])}: {v['name']}"
        if r.table == "absence_calls":
            return f"{self.name('users', v['student_id'])}, absent on {day_text(date.fromisoformat(v['absent_on']))}"
        if r.table == "student_logins":
            return self.name("users", v["student_id"])
        if r.table == "class_times":
            return self.name("class_offerings", v["class_offering_id"]) + (f", {DAYS[v['weekday'] - 1]}" if v["weekday"] else "")
        if r.table == "class_changes":
            return f"{self.name('class_offerings', v['class_offering_id'])}, {day_text(date.fromisoformat(v['day']))}"
        if r.table == "class_actions":
            return day_text(date.fromisoformat(v["day"]))
        if r.table == "applicant_notes":
            return f"{self.name('applicants', v['applicant_id'])}: “{_short(v['body'])}”"
        if r.table == "applicant_documents":
            return f"{self.name('applicants', v['applicant_id'])}, {self.name('document_kinds', v['kind_id'])}"
        if r.table in ("teacher_assignments", "enrollments", "student_statuses"):
            return self.name("users", v.get("teacher_id") or v.get("student_id"))
        if r.table == "attendance_records":
            return self.name("users", v["student_id"])
        if r.table == "component_marks":
            return f"{self.name('users', v['student_id'])}, {self.name('grade_components', v['component_id'])}"
        if r.table == "submissions":
            return f"{self.name('users', v['student_id'])}, {self.name('assignments', v['assignment_id'])}"
        if r.table == "assignment_questions":
            return f"{self.name('assignments', v['assignment_id'])}, question {v['order_no']}"
        if r.table == "discussion_replies":
            return f"{self.name('users', v['author_id'])}: “{_short(v['body'])}”"
        if r.table == "session_holidays":
            return f"{day_text(date.fromisoformat(v['holiday_date']))}, {v['name']}"
        if r.table == "grade_scale":
            return v["letter"]
        return v["name"] if r.table == "grade_components" else self.name(r.table, r.key)

    def value(self, column: str, value, table: str) -> str:
        """One value for the page."""
        if column == "published_at":
            return "No" if value is None else "Yes"
        if value is None or value == "":
            return "–"
        if column == "file_id":
            return self.db.connection().scalar(select(StoredFile.__table__.c.original_name).where(
                StoredFile.__table__.c.id == value)) or "A file that is not kept any more"
        if column == "avatar_file_id":
            return "A photo"
        if column in ("due_at", "end_at"):
            return when_text(datetime.fromisoformat(value))
        if column == "kind" and table == "student_requests":
            return REQUEST[value].capitalize()
        if table == "employee_leaves" and column in ("kind", "asked_kind", "part", "status"):
            return {"part": LEAVE_PART, "status": LEAVE_STATUS}.get(column, LEAVE_KIND)[value]
        if column in ("pay_kind", "line_kind"):
            return {"month": "Month", "class": "Class", "day": "Day", "add": "Addition", "deduct": "Deduction", "tax": "Tax"}[value]
        if column in ("from_month", "first_month", "last_month"):
            return month_text(value)
        if column == "amount" and table.startswith("salary"):
            return f"Rs {value}"
        if column == "kind" and value in CONTROL:
            return CONTROL[value]
        if column in ("arrived_at", "left_at"):
            return value[11:16]
        if column in ("start_time", "end_time", "work_start", "work_end"):
            return value[:5]
        if column == "kind":
            return "DQ" if value == "discussion" else "Assignment"
        if column in REFERS:
            return self.name(REFERS[column], value)
        if isinstance(value, bool):
            return "Yes" if value else "No"
        if column in ("class_weekdays", "weekdays"):
            return ", ".join(DAYS[int(d) - 1] for d in value.split(","))
        if column == "status" and value in ATTENDANCE:
            return ATTENDANCE[value]
        if column == "status" and table == "enrollments":
            return ENROLLED[value]
        if column == "status" and table == "student_requests":
            return REQUEST_STATUS[value]
        if column == "status" and table == "applicants":
            return APPLICANT[value]
        if column in ("left_why", "how"):
            return LEFT.get(value) or HOW[value]
        if column == "result":
            return CALL[value]
        if column in ("takes_effect", "marks_rule"):
            return TAKES_EFFECT.get(value) or MARKS_RULE[value]
        if value in STUDY_STATUS and (column, table) in (("study_status", "student_profiles"), ("status", "student_statuses")):
            return STUDY_STATUS[value]
        if column in ("start_date", "end_date", "holiday_date", "sheet_date", "on_date", "back_on", "first_day", "last_day", "absent_on", "asked_on", "next_call", "day", "to_day", "event_date", *DATE_DETAILS):
            return day_text(date.fromisoformat(value))
        if column in ("grades_published_at", "returned_at", "deleted_at", "done_at", "papers_asked_at", "removed_at", "placed_at", "accounts_at", "made_at", "ended_at"):
            return "Yes"
        if column == "setting_value" and value in ("both", "management"):
            return "The founder and management" if value == "both" else "Only management"
        text = str(value)
        return text.rstrip("0").rstrip(".") if column in ("marks", "max_marks", "attendance_max_marks", "min_percent", "credits", "total_credits", "paid_days") and "." in text else text


# ---------- the title of one action ----------
_DONE = {"added": "Added", "changed": "Changed", "deleted": "Deleted"}


def by_class(names: Names, rows: list[Row]) -> dict[int | None, list[Row]]:
    """The rows of each class, if all of this is work in classes: attendance, marks, its own mark parts, publishing
    grades, assignments, resources, replies. {None: all rows} = the work of the office."""
    found: dict[int | None, list[Row]] = {}
    for r in rows:
        v = (names.find(r.table, r.key) if r.op == "changed" else r.all) or {}
        if r.table == "attendance_records":
            v = names.find("attendance_sheets", v["sheet_id"])
        elif r.table in ("submissions", "assignment_questions"):
            v = names.find("assignments", v["assignment_id"])
        elif r.table == "discussion_replies":
            v = names.find("assignments", names.find("submissions", v["submission_id"])["assignment_id"])
        elif r.table == "resource_questions":
            v = names.find("resources", v["resource_id"])
        elif r.table == "notices":  # to classes: it is seen with the changes of the first one; else the work of the office
            first = next(iter(v["target_ids"]), None) if v["audience"] == "classes" else None
            v = {"class_offering_id": first if first and names.db.get(ClassOffering, first) else None}
        elif r.table == "class_offerings" and r.op == "changed" and set(r.new) <= PUBLISHED:
            v = {"class_offering_id": int(r.key)}
        elif r.table not in ("attendance_sheets", "component_marks", "grade_components", "assignments", "resources"):
            return {None: rows}
        found.setdefault(v["class_offering_id"], []).append(r)
    return {None: rows} if None in found else found


def _class_title(names: Names, by: dict[str, list[Row]], class_id: int) -> tuple[str, str]:
    where = names.name("class_offerings", class_id)

    def who(rows: list[Row]) -> str:
        ids = list(dict.fromkeys(((names.find(r.table, r.key) if r.op == "changed" else r.all) or {})["student_id"] for r in rows))
        return names.name("users", ids[0]) if len(ids) == 1 else many(len(ids), "student")

    if "attendance_sheets" in by:
        r = by["attendance_sheets"][0]
        return "attendance", f"{'Took' if r.op == 'added' else 'Deleted'} the attendance of {names.row(r)}: {where}"
    if "attendance_records" in by:
        rows = by["attendance_records"]
        sheet = (names.find("attendance_records", rows[0].key) if rows[0].op == "changed" else rows[0].all)["sheet_id"]
        return "attendance", f"Changed the attendance of {who(rows)} on {names.name('attendance_sheets', sheet)}: {where}"
    if "grade_components" in by:
        return "marks", f"Changed the extra mark parts of {where}"
    if "assignments" in by or "assignment_questions" in by:
        return "work", f"{_work(names, by)}: {where}"
    if "resources" in by:
        rows = by["resources"]
        what = f"the resource {names.row(rows[0])}" if len(rows) == 1 else many(len(rows), "resource")
        gone = (rows[0].new or {}).get("removed_at", "") if rows[0].op == "changed" else ""
        return "resources", f"{'Put back' if gone is None else 'Deleted' if gone else _DONE[rows[0].op]} {what}: {where}"
    if "resource_questions" in by:
        r = by["resource_questions"][0]
        v = names.find(r.table, r.key)
        gone = r.new.get("removed_at", "")
        done = "Put back" if gone is None else "Removed" if gone else "Changed"
        what = f"{'an answer' if v['answer_to'] else 'a question'} of {names.name('users', v['author_id'])}"
        return "resources", f"{done} {what} under {names.name('resources', v['resource_id'])}: {where}"
    if "notices" in by:
        return "notices", _notice(names, by["notices"][0])
    if "discussion_replies" in by:
        r = by["discussion_replies"][0]
        v = names.find(r.table, r.key)
        dq = names.name("assignments", names.find("submissions", v["submission_id"])["assignment_id"])
        done = "Removed" if r.new.get("deleted_at") else "Put back"
        return "work", f"{done} a reply of {names.name('users', v['author_id'])} in {dq}: {where}"
    if "class_offerings" in by:
        done = by["class_offerings"][0].new.get("grades_published_at")
        return "marks", f"{'Published' if done else 'Took back'} the grades of {where}"
    rows = by.get("component_marks") or by["submissions"]
    ops = {"added" if r.op == "changed" and "marks" in r.old and r.old["marks"] is None else
           "deleted" if r.op == "changed" and "marks" in r.new and r.new["marks"] is None else r.op for r in rows}
    done = {"added": "Gave marks to", "deleted": "Removed the marks of"}.get(next(iter(ops)) if len(ops) == 1 else "", "Changed the marks of")
    for_what = names.row(rows[0]).split("), ", 1)[-1]
    if all(r.op == "changed" and r.new.get("returned_at") for r in rows):
        return "work", f"Gave back the work of {who(rows)} for {for_what}: {where}"
    return "marks", f"{done} {who(rows)} for {for_what}: {where}"


def _notice(names: Names, r: Row) -> str:
    gone = r.new.get("removed_at", "")
    return f"{'Put back' if gone is None else 'Removed' if gone else 'Changed'} the notice {names.row(r)}"


def _work(names: Names, by: dict[str, list[Row]]) -> str:
    r = by.get("assignments", [None])[0]
    if r is None:
        q = by["assignment_questions"][0]
        v = names.find(q.table, q.key) if q.op == "changed" else q.all
        return f"Changed the questions of {names.name('assignments', v['assignment_id'])}"
    v = names.find(r.table, r.key) if r.op == "changed" else r.all
    done = _DONE[r.op]
    if r.op == "changed" and set(r.new) == {"published_at"} and "assignment_questions" not in by:
        done = "Published" if r.new["published_at"] else "Hid"
    kind = "DQ" if v["kind"] == "discussion" else "assignment"
    return f"{done} {v['title']}" if v["title"].lower().startswith(kind.lower()) else f"{done} the {kind} {v['title']}"


def title_of(names: Names, rows: list[Row], class_id: int | None) -> tuple[str, str]:
    """(kind, title). The most important table decides: an import of classes also adds students to them."""
    by: dict[str, list[Row]] = {}
    for r in rows:
        by.setdefault(r.table, []).append(r)
    if class_id is not None:
        return _class_title(names, by, class_id)

    def counted(table: str, one: str, more: str | None = None) -> str:
        """Added the subject X / Added 5 subjects"""
        rs = by[table]
        op = rs[0].op if len({r.op for r in rs}) == 1 else "changed"
        return f"{_DONE[op]} the {one} {names.row(rs[0])}" if len(rs) == 1 else f"{_DONE[op]} {many(len(rs), one, more)}"

    # leaving the college also closes the requests of the student, and "come back" is the answer to a request
    status = by["student_statuses"][0].all["status"] if "student_statuses" in by else None
    if "student_requests" in by and status in (None, ON_BREAK):
        r = by["student_requests"][0]
        v = names.find(r.table, r.key) or r.all
        new = r.new or {}
        done = {"approved": "Approved", "refused": "Refused", "with_office": "Sent on"}.get(new.get("status"), "Changed")
        if r.op == "added":
            done = "Asked for"
        elif "done_at" in new and "status" not in new:
            done = "Started"
        return "requests", f"{done} the {REQUEST[v['kind']]} of {names.row(r)}"
    if "student_logins" in by:
        return "applicants", _login_step(names, by)
    if "applicants" in by or "applicant_notes" in by or "applicant_documents" in by:
        return "applicants", _applicant(names, by)
    if "employee_leaves" in by:
        r = by["employee_leaves"][0]
        new = (r.new or {}).get("status")
        done = {"sent": "Sent on" if r.op == "changed" else "Wrote", "waiting": "Took back", "approved": "Approved", "refused": "Refused"}.get(new, "Changed")
        if r.op == "changed" and new == "sent" and r.old["status"] in ("approved", "refused"):
            done = "Took back the answer to"
        return "leave", f"{done} the leave of {names.row(r)}"
    if "staff_days" in by:
        r = by["staff_days"][0]
        return "times", f"{'Corrected' if r.all.get('reason') or r.op == 'added' else 'Took back the correction of'} the times of {names.row(r)}"
    if salary := [by[t] for t in ("salary_terms", "salary_rates", "salary_lines", "salary_accounts") if t in by]:
        return "salary", _salary(names, by, salary[0])
    if "classes_taught" in by:
        r = by["classes_taught"][0]
        return "times", f"{'Took back that this class was taught' if r.op == 'deleted' else 'Confirmed that this class was taught'}: {names.row(r)}"
    if "notices" in by:
        return "notices", _notice(names, by["notices"][0])
    if "qr_screens" in by:
        return "times", counted("qr_screens", "QR screen", "QR screens")
    if "departments" in by and "users" not in by and "employees" not in by:
        return "settings", "Changed the list of departments"
    if "document_kinds" in by:
        return "settings", "Changed the documents that an application needs"
    if people := _people(names, by):
        return people
    if "class_offerings" not in by and ("class_actions" in by or "class_changes" in by):
        return "timetable", _control(names, by)
    if "absence_calls" in by:
        r = by["absence_calls"][0]
        done = "Removed" if (r.new or {}).get("result", "") is None else "Wrote" if r.op == "added" or r.old.get("result", "") is None else "Corrected"
        return "calls", f"{done} the result of the call to {names.row(r)}"
    if "academic_sessions" in by or "session_holidays" in by:
        return "sessions", _session(names, by, counted)
    if "class_offerings" in by:
        extra = [many(len(by["enrollments"]), "student")] if "enrollments" in by else []
        return "classes", counted("class_offerings", "class", "classes") + (f", with {extra[0]}" if extra else "")
    if "class_hours" in by:
        return "timetable", "Changed the class hours of the college"
    if "class_times" in by:
        ids = {(names.find(r.table, r.key) or r.all)["class_offering_id"] if r.op == "changed" else r.all["class_offering_id"] for r in by["class_times"]}
        return "timetable", "Changed the time of " + (names.name("class_offerings", next(iter(ids))) if len(ids) == 1 else many(len(ids), "class", "classes"))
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


def _salary(names: Names, by: dict[str, list[Row]], rows: list[Row]) -> str:
    """Never an amount: the title is also read by people who only answer requests."""
    r = rows[0]
    v = names.find(r.table, r.key) or r.all if r.op == "changed" else r.all
    if r.table == "salary_rates":
        v = names.find("salary_terms", v["term_id"]) or {}
    if r.table == "salary_lines":
        whom = names.name("users", v["user_id"]) if len(rows) == 1 else many(len(rows), "person", "people")
        return f"{_DONE[r.op]} {v['name']} in the salary of {whom}"
    what = "bank account" if r.table == "salary_accounts" else "salary"
    done = {"added": "Wrote", "deleted": "Deleted"}.get(r.op if r.table != "salary_rates" else "changed", "Changed")
    return f"{done} the {what} of {names.name('users', r.key if r.table == 'salary_accounts' else v.get('user_id'))}"


def _people(names: Names, by: dict[str, list[Row]]) -> tuple[str, str] | None:
    if marked := by.get("student_statuses"):
        now, ids = marked[0].all["status"], [r.all["student_id"] for r in marked]
        whom = names.name("users", ids[0]) if len(ids) == 1 else many(len(ids), "student")
        done = {DROPPED_OUT: f"Marked {whom} as dropped out", PASSED_OUT: f"Marked {whom} as passed out",
                ON_BREAK: f"Started the study break of {whom}"}
        return "people", done.get(now) or f"Brought {whom} back to study"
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
    if len(work := by.get("employees", [])) == 1 and "last_day" in (work[0].new or {}):
        last = work[0].new["last_day"]
        return "people", f"Marked {whom} as left, last day {day_text(date.fromisoformat(last))}" if last else f"Brought {whom} back to the college"
    if all(set(r.new) == {"avatar_file_id"} for r in accounts) and accounts and not any(t in by for t in PROFILES):
        return "people", f"{'Changed' if accounts[0].new['avatar_file_id'] else 'Removed'} the photo of {whom}"
    if all(set(r.new) == {"is_active"} for r in accounts) and accounts and not any(t in by for t in PROFILES):
        return "people", f"Turned {'on' if accounts[0].new['is_active'] else 'off'} the login of {whom}"
    return "people", f"Changed the details of {whom}"


def _control(names: Names, by: dict[str, list[Row]]) -> str:
    """A decision of Class control, or taking it back."""
    new = [r for r in by.get("class_changes", []) if r.op == "added"]
    rows = new or by["class_changes"]
    whom = names.row(rows[0]) if len(rows) == 1 else many(len(rows), "class", "classes")
    if not new:
        return f"Took back a decision in Class control: {whom}"
    v = new[0].all
    if v["kind"] == "move" and v["to_day"] is None:
        return f"Cancelled {whom}, the new day is chosen later"
    return {"move": f"Moved {whom}" + (f" to {day_text(date.fromisoformat(v['to_day']))}" if v["to_day"] else ""), "cancel": f"Cancelled {whom}",
            "substitute": f"Gave {whom} to {names.name('users', v['teacher_id'])}"}[v["kind"]]


def _login_step(names: Names, by: dict[str, list[Row]]) -> str:
    """The section of a new student, and the login."""
    rows = by["student_logins"]
    r = rows[0]
    whom = names.row(r) if len(rows) == 1 else f"{len(rows)} students"
    if r.op == "added":
        return f"Chose the section of {whom}" if r.new["placed_at"] and not r.new["made_at"] and "users" in by else (
            f"{whom} comes back: added to the list New students" if r.new["came_back"] else f"Closed the login of {whom} again")
    if r.op == "deleted":
        return f"{whom} does not come back: taken off the list New students" if r.old["came_back"] else f"Put {whom} back in the list New students"
    if "made_at" in r.new:
        return f"Made the login of {whom}" if r.new["made_at"] else f"Closed the login of {whom} again"
    if "placed_at" in r.new:
        return f"Chose the section of {whom}" if r.new["placed_at"] else f"Put {whom} back in the list New students"
    return f"{'Ticked' if r.new['accounts_at'] else 'Took the tick away'}: the accounts office confirmed {whom}"


def _applicant(names: Names, by: dict[str, list[Row]]) -> str:
    r = by.get("applicants", [None])[0]
    if r is not None:
        who, what = names.row(r), "application" if (names.find(r.table, r.key) or r.all)["direct"] else "inquiry"
        if r.op != "changed":
            return f"{_DONE[r.op]} the {what} of {who}"
        old, new = r.old.get("status"), r.new.get("status")
        done = {"not_coming": f"Marked {who} as not coming", "accepted": f"Accepted {who}", "refused": f"Refused {who}",
                "asked": f"Took {who} back from admission" if old == "applied" else f"Opened the inquiry of {who} again",
                "applied": f"Sent {who} to admission" if old == "asked" else f"Took back the answer to {who}"}
        if new:
            return done[new]
        if "papers_asked_at" in r.new:
            return f"{'Asked' if r.new['papers_asked_at'] else 'Took away the mark: asked'} {who} for the missing papers"
        if "applicant_notes" not in by:
            return f"Chose another day to call {who}" if set(r.new) == {"next_call"} else f"Changed the {what} of {who}"
    if "applicant_notes" in by:
        n = by["applicant_notes"][0]
        whom = names.name("applicants", (names.find(n.table, n.key) or n.all)["applicant_id"])
        return f"{ {'added': 'Wrote', 'changed': 'Corrected', 'deleted': 'Deleted'}[n.op]} a note about {whom}"
    d = by["applicant_documents"][0]
    done = _DONE[d.op]
    if d.op == "changed":
        done = ("Removed" if d.new["removed_at"] else "Put back") if "removed_at" in d.new else "Checked" if d.new.get("is_right") else "Took away the tick of"
    v = names.find(d.table, d.key) or d.all
    return f"{done} a document of {names.name('applicants', v['applicant_id'])}: {names.name('document_kinds', v['kind_id'])}"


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
def fields_of(names: Names, r: Row, private: bool = False) -> list[tuple[str, str | None, str | None]]:
    """(field, old value, new value). None: there was no value, because the row is new or gone.
    private: the person may see the national ID and PAN of employees; everybody else reads that they are hidden."""
    out = []
    for column, label in FIELDS.items():
        if column in NOISE or (r.table, column) in HIDDEN or column not in (r.new or r.old):
            continue
        old = names.value(column, r.old[column], r.table) if r.old is not None else None
        new = names.value(column, r.new[column], r.table) if r.new is not None else None
        if r.op != "changed" and (old or new) == "–":
            continue
        if r.table == "employees" and column in PRIVATE and not private:
            old, new = (v if v in (None, "–") else "Hidden" for v in (old, new))
        if column == "avatar_file_id" and old == new:
            old, new = "The old photo", "A new photo"
        out.append((FIELDS_OF.get((r.table, column), label), old, new))
    if r.table == "applicants" and "details" in (r.new or r.old):  # one line for each detail that is different
        old, new = ((v or {}).get("details") or {} for v in (r.old, r.new))
        out += [(LONG_LABELS.get(k, k), *(None if v is None else names.value(k, side.get(k), r.table) for v, side in ((r.old, old), (r.new, new))))
                for k in dict.fromkeys((*old, *new)) if old.get(k) != new.get(k)]
    return out


def when_text(utc: datetime) -> str:
    local = utc.replace(tzinfo=UTC).astimezone()
    return f"{day_text(local)}, {local:%H:%M}"

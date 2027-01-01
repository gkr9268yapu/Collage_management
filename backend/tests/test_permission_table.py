"""Stage 6: the permission table. EVERY endpoint of the API is listed here with who may call it.

- A new endpoint that is not in TABLE fails `test_every_endpoint_is_in_the_table`, so its
  permission rule must be written down here before the tests pass.
- Logged out -> 401 (except the public ones). Wrong role -> 403.
- "Other person's data": a teacher of ANOTHER class (teacher2) and a student NOT in the class
  (student2) must never get class it_n's data, its assignments, submissions, files or students.

Who:  public = no login · any = any logged-in user · admin · staff = admin or teacher ·
      student · access = the founder, or management with this right ·
      approvals = the founder, or management with the right to decide section changes and study breaks ·
      calls = Reception and the admin ·
      reports = Level 1, the founder, management with that right and the admin ·
      records = Level 2, the founder, management with the right for student records and the admin ·
      inquiry / admission / enrollment = that department; the founder only looks (GET) ·
      applicants = Inquiry, Admission and the founder · new = the page New students: the admin, and the founder looks ·
      own = a teacher or a student, the own week · timetable = the admin, the founder, and a head with the tick to see ·
      control = the page Class control: the admin, and the founder looks ·
      employee = everybody who works at the college, only the own page · employees = the page Employees: HR, the founder,
      management with this right, and the admin (only teachers: tests/test_employees.py) · departments = HR and the admin ·
      hr = HR changes employees and checks leave · leave = the page Leave: HR, and the founder looks ·
      leave_answers = the founder, or management with the right to decide leave ·
      times = arrival times: HR, the founder, management with one of these rights (tests/test_staff_times.py) ·
      screens = the page QR screen: HR, and the founder looks ·
      salaries = looks at every salary: HR, the founder, management with this right (tests/test_salary.py) ·
      salary_work = writes amounts and bank accounts: HR, and the founder for the only person in HR ·
      salary_answers = the founder, or management with the right to decide salaries ·
      openers = who opened a document: the teachers of the class, the admin and the founder ·
      material = the tab Study material of Reports: the admin and the founder ·
      changes = the admin, the founder, HR, management with one of these rights, and a teacher (only the work in their
      own classes)
Scope (what the ids in the path belong to, for the "other person" test):
      class = class it_n · work = an assignment of it_n · sub = student1's DQ answer in it_n ·
      file = a file of that answer · reply = student1's reply · person = student1 ·
      message = student1's chat message in it_n · poll = a poll in it_n's chat ·
      resource = a link in it_n's Resources · post = a question of student1 under it · notice = of teacher1 to it_n · teachers = the teachers of class it_n · None

Part 5 asks every address again with every access level of Stage 11a.
"""
from datetime import date, datetime

import pytest

from app.core.config import get_settings
from app.core.levels import RIGHTS
from app.main import app
from app.models import ManagementRight, ProgramHead, UserLevel
from app.services import assignments as assignment_svc
from app.services import attendance as attendance_svc
from tests.conftest import PASSWORD, auth, make_user
from tests.test_previews import pdf

API = "/api/v1"

TABLE: dict[tuple[str, str], tuple[str, str | None]] = {
    # ---- login and own account ----
    ("GET", "/health"): ("public", None),
    ("GET", "/privacy"): ("public", None),
    ("GET", "/college"): ("public", None),
    ("POST", "/door/open"): ("public", None),  # needs the link of HR, and the next one the key of the tablet (test_staff_times.py)
    ("GET", "/door/code"): ("public", None),
    ("POST", "/auth/login"): ("public", None),
    ("POST", "/auth/refresh"): ("public", None),
    ("POST", "/auth/logout"): ("public", None),  # needs the refresh token itself
    ("POST", "/auth/web/login"): ("public", None),  # the portal; the login is kept in a cookie (test_portal.py)
    ("POST", "/auth/web/refresh"): ("public", None),  # needs the cookie itself
    ("POST", "/auth/web/logout"): ("public", None),
    ("PUT", "/auth/web/password"): ("any", None),
    ("POST", "/auth/step/email"): ("public", None),  # these four need the ticket of a login (test_safe_login.py)
    ("POST", "/auth/step/resend"): ("public", None),
    ("POST", "/auth/step/code"): ("public", None),
    ("POST", "/auth/web/step/code"): ("public", None),
    ("GET", "/me/logins"): ("any", None),  # only my own devices
    ("DELETE", "/me/logins/{device_id}"): ("any", None),  # somebody else's: 404
    ("POST", "/me/backup-codes"): ("any", None),
    ("POST", "/me/email"): ("any", None),
    ("POST", "/me/email/confirm"): ("any", None),
    ("GET", "/me"): ("any", None),
    ("PUT", "/me/password"): ("any", None),
    ("POST", "/me/devices"): ("any", None),
    ("GET", "/me/due-soon"): ("student", None),
    ("GET", "/me/home"): ("any", None),  # each role gets its own card; lists start from the visible classes
    ("PUT", "/me/contact"): ("any", None),  # only my own phone/email; students are refused (tests/test_study_status.py)
    ("PUT", "/me/photo"): ("any", None),
    ("DELETE", "/me/photo"): ("any", None),
    ("GET", "/users/{user_id}/photo"): ("any", None),  # only people who share a class, and admins
    ("GET", "/search"): ("any", None),  # each role finds only its own (tests/test_search.py)
    ("GET", "/me/teachers"): ("student", None),
    ("GET", "/me/notifications"): ("any", None),  # only my own (tests/test_notifications.py)
    ("GET", "/me/notifications/unread"): ("any", None),
    ("POST", "/me/notifications/read-all"): ("any", None),
    ("POST", "/me/notifications/opened"): ("any", None),  # only my own
    ("POST", "/me/notifications/{notification_id}/read"): ("any", None),  # someone else's: 404
    ("GET", "/me/notification-settings"): ("any", None),
    ("PUT", "/me/notification-settings"): ("any", None),
    # ---- course ----
    ("GET", "/academic-sessions"): ("any", None),
    ("GET", "/offerings/mine"): ("any", None),
    ("GET", "/offerings/{offering_id}"): ("any", "class"),
    # ---- attendance ----
    ("GET", "/offerings/{offering_id}/attendance"): ("staff", "class"),
    ("GET", "/offerings/{offering_id}/attendance/day"): ("staff", "class"),
    ("PUT", "/offerings/{offering_id}/attendance/day"): ("staff", "class"),
    ("GET", "/offerings/{offering_id}/attendance/export"): ("staff", "class"),
    ("GET", "/offerings/{offering_id}/attendance/summary"): ("staff", "class"),
    ("GET", "/me/attendance"): ("student", None),
    ("GET", "/me/details"): ("student", None),
    ("GET", "/me/attendance/{offering_id}"): ("student", "class"),
    # ---- assignments and DQ ----
    ("GET", "/assignment-rules"): ("any", None),
    ("GET", "/offerings/{offering_id}/assignments"): ("any", "class"),
    ("POST", "/offerings/{offering_id}/assignments"): ("staff", "class"),
    ("GET", "/assignments/{assignment_id}"): ("any", "work"),
    ("PUT", "/assignments/{assignment_id}"): ("staff", "work"),
    ("DELETE", "/assignments/{assignment_id}"): ("staff", "work"),
    ("POST", "/assignments/{assignment_id}/publish"): ("staff", "work"),
    ("GET", "/assignments/{assignment_id}/submissions"): ("staff", "work"),
    ("PUT", "/assignments/{assignment_id}/students/{student_id}/grade"): ("staff", "work"),
    ("DELETE", "/assignments/{assignment_id}/students/{student_id}/grade"): ("staff", "work"),
    ("POST", "/assignments/{assignment_id}/submission"): ("student", "work"),
    ("POST", "/assignments/{assignment_id}/submission/versions/{version_id}/restore"): ("student", "work"),
    ("GET", "/assignments/{assignment_id}/submission/mine"): ("student", "work"),
    ("POST", "/assignments/{assignment_id}/word-text"): ("student", "work"),
    ("GET", "/assignments/{assignment_id}/discussion"): ("any", "work"),
    ("GET", "/submissions/{submission_id}"): ("any", "sub"),
    ("PUT", "/submissions/{submission_id}/grade"): ("staff", "sub"),
    ("POST", "/submissions/{submission_id}/replies"): ("any", "sub"),
    ("DELETE", "/replies/{reply_id}"): ("any", "reply"),
    ("POST", "/replies/{reply_id}/restore"): ("any", "reply"),
    ("POST", "/submissions/{submission_id}/give-back"): ("staff", "sub"),
    ("GET", "/files/{file_id}"): ("any", "file"),
    ("GET", "/files/{file_id}/preview"): ("any", "file"),
    # ---- grades ----
    ("GET", "/grade-scale"): ("any", None),
    ("GET", "/offerings/{offering_id}/grade-parts"): ("any", "class"),
    ("PUT", "/offerings/{offering_id}/grade-parts"): ("staff", "class"),
    ("GET", "/offerings/{offering_id}/grades"): ("staff", "class"),
    ("PUT", "/offerings/{offering_id}/grades"): ("staff", "class"),
    ("GET", "/offerings/{offering_id}/grades/export"): ("staff", "class"),
    ("POST", "/offerings/{offering_id}/grades/publish"): ("staff", "class"),
    ("GET", "/offerings/{offering_id}/grades/students/{student_id}"): ("staff", "class"),
    ("GET", "/me/grades"): ("student", None),
    ("GET", "/me/grades/{offering_id}"): ("student", "class"),
    ("GET", "/me/history"): ("student", None),
    ("GET", "/me/history/pdf"): ("student", None),
    # ---- student details (Stage 6) ----
    ("GET", "/students/{student_id}"): ("staff", "person"),
    # ---- announcements (Stage 7) ----
    ("GET", "/announcements"): ("any", None),
    ("GET", "/offerings/{offering_id}/messages"): ("any", "class"),
    ("POST", "/offerings/{offering_id}/messages"): ("any", "class"),
    ("POST", "/offerings/{offering_id}/polls"): ("staff", "class"),
    ("POST", "/offerings/{offering_id}/messages/read"): ("any", "class"),
    ("DELETE", "/messages/{message_id}"): ("any", "message"),
    ("POST", "/polls/{poll_id}/vote"): ("student", "poll"),
    ("GET", "/polls/{poll_id}/votes"): ("staff", "poll"),
    # ---- resources ----
    ("GET", "/offerings/{offering_id}/resources"): ("any", "class"),
    ("POST", "/offerings/{offering_id}/resources"): ("staff", "class"),
    ("PUT", "/resources/{resource_id}"): ("staff", "resource"),
    ("DELETE", "/resources/{resource_id}"): ("staff", "resource"),
    ("POST", "/resources/{resource_id}/opened"): ("any", "resource"),
    ("GET", "/resources/{resource_id}/opened"): ("openers", "resource"),
    ("POST", "/resources/{resource_id}/remind"): ("staff", "resource"),
    ("PUT", "/resources/{resource_id}/reaction"): ("student", "resource"),
    ("GET", "/resources/{resource_id}/questions"): ("any", "resource"),
    ("POST", "/resources/{resource_id}/questions"): ("student", "resource"),
    ("POST", "/questions/{post_id}/answers"): ("any", "post"),
    ("PUT", "/questions/{post_id}"): ("any", "post"),  # only the own text (test_material.py)
    ("DELETE", "/questions/{post_id}"): ("any", "post"),
    ("PUT", "/questions/{post_id}/right"): ("staff", "post"),
    ("GET", "/reports/material"): ("material", None),
    ("GET", "/reports/material/{offering_id}"): ("material", None),
    # ---- notices ----
    ("GET", "/notices"): ("any", None),  # only what was sent to me (test_notices.py)
    ("GET", "/notices/chat"): ("any", None),
    ("POST", "/notices/opened"): ("any", None),
    ("GET", "/notices/choices"): ("staff", None),  # a teacher: only the own classes
    ("POST", "/notices/count"): ("staff", None),
    ("POST", "/notices"): ("staff", None),
    ("PUT", "/notices/{notice_id}"): ("staff", "notice"),
    ("DELETE", "/notices/{notice_id}"): ("staff", "notice"),
    ("GET", "/notices/{notice_id}/people"): ("staff", "notice"),
    # ---- requests of students (tests/test_requests.py) ----
    ("GET", "/me/requests"): ("student", None),  # only my own
    ("GET", "/me/requests/classes"): ("student", None),
    ("POST", "/me/requests/leave"): ("student", None),
    ("POST", "/me/requests/{request_id}/take-back"): ("student", None),  # somebody else's: 404
    ("POST", "/me/requests/section-change"): ("student", None),
    ("POST", "/me/requests/study-break"): ("student", None),
    ("POST", "/me/requests/come-back"): ("student", None),
    ("GET", "/admin/requests"): ("admin", None),
    ("POST", "/admin/requests"): ("admin", None),
    ("POST", "/admin/requests/{request_id}/send-on"): ("admin", None),
    ("GET", "/admin/students/{user_id}/section-moves"): ("admin", None),
    ("GET", "/absent"): ("calls", None),
    ("GET", "/reports"): ("reports", None),
    **{("GET", f"/records/{p}"): ("records", None) for p in (  # only to look (tests/test_records.py)
        "choices", "students", "students/{student_id}", "students/{student_id}/history", "students/{student_id}/history/pdf")},
    ("GET", "/reports/admission"): ("reports", None),
    # ---- inquiry, admission, enrollment (tests/test_inquiries.py, test_applications.py, test_new_students.py) ----
    ("GET", "/applicants/choices"): ("applicants", None),
    ("GET", "/applicants/results"): ("applicants", None),
    **{(m, "/inquiries" + p): ("inquiry", None) for m, p in [
        ("GET", ""), ("POST", ""), ("GET", "/{applicant_id}"), ("PUT", "/{applicant_id}"), ("DELETE", "/{applicant_id}"),
        ("POST", "/{applicant_id}/notes"), ("PUT", "/{applicant_id}/notes/{note_id}"), ("DELETE", "/{applicant_id}/notes/{note_id}"),
        ("POST", "/{applicant_id}/not-coming"), ("POST", "/{applicant_id}/open-again"), ("POST", "/{applicant_id}/send"),
        ("POST", "/{applicant_id}/take-back")]},
    **{(m, "/applications" + p): ("admission", None) for m, p in [
        ("GET", ""), ("POST", ""), ("GET", "/{applicant_id}"), ("PUT", "/{applicant_id}"), ("DELETE", "/{applicant_id}"),
        ("POST", "/{applicant_id}/documents"), ("GET", "/{applicant_id}/documents/{document_id}/file"),
        ("PUT", "/{applicant_id}/documents/{document_id}"), ("DELETE", "/{applicant_id}/documents/{document_id}"),
        ("POST", "/{applicant_id}/documents/{document_id}/put-back"), ("POST", "/{applicant_id}/papers-asked"),
        ("POST", "/{applicant_id}/accept"), ("POST", "/{applicant_id}/refuse"), ("POST", "/{applicant_id}/undo")]},
    ("GET", "/new-students"): ("new", None),
    ("POST", "/new-students/section"): ("admin", None),
    ("POST", "/new-students/{user_id}/put-back"): ("admin", None),
    ("DELETE", "/new-students/{user_id}"): ("admin", None),
    ("GET", "/me/timetable"): ("own", None),  # only my own week (tests/test_class_times.py)
    ("GET", "/timetable/choices"): ("timetable", None),
    ("GET", "/timetable/week"): ("timetable", None),
    ("GET", "/class-control"): ("control", None),
    ("GET", "/class-control/record"): ("control", None),
    **{("POST", "/class-control" + p): ("admin", None) for p in ("", "/preview", "/free-days", "/free-teachers",
                                                                 "/{action_id}/preview-back", "/{action_id}/take-back")},
    ("GET", "/admin/class-hours"): ("admin", None),
    ("PUT", "/admin/class-hours"): ("admin", None),
    ("GET", "/admin/offerings/{offering_id}/times"): ("admin", None),
    ("PUT", "/admin/offerings/{offering_id}/times"): ("admin", None),
    ("GET", "/admin/document-kinds"): ("admin", None),
    ("PUT", "/admin/document-kinds"): ("admin", None),
    **{(m, "/student-logins" + p): ("enrollment", None) for m, p in [
        ("GET", ""), ("POST", ""), ("GET", "/details"), ("POST", "/import"), ("PUT", "/{user_id}/accounts"),
        ("PUT", "/{user_id}/student-no"), ("POST", "/{user_id}/password"), ("POST", "/{user_id}/close")]},
    ("PUT", "/absent/{student_id}/call"): ("calls", None),
    ("DELETE", "/absent/{student_id}/call"): ("calls", None),
    ("GET", "/approvals"): ("approvals", None),
    ("GET", "/approvals/board"): ("approvals", None),
    ("GET", "/approvals/{request_id}"): ("approvals", None),
    ("GET", "/approvals/{request_id}/section-moves"): ("approvals", None),
    ("POST", "/approvals/{request_id}/decision"): ("approvals", None),
    ("GET", "/admin/requests/{request_id}"): ("admin", None),
    ("POST", "/admin/requests/{request_id}/decision"): ("admin", None),
    # ---- choosing the teachers of a class (head of program, admin) ----
    ("GET", "/offerings/{offering_id}/teacher-choices"): ("staff", "teachers"),
    ("POST", "/offerings/{offering_id}/teachers"): ("staff", "teachers"),
    ("DELETE", "/offerings/{offering_id}/teachers/{teacher_id}"): ("staff", "teachers"),
    # ---- people and access (founder, or management with this right) ----
    ("GET", "/access"): ("access", None),
    ("POST", "/access/people"): ("access", None),
    ("PUT", "/access/people/{user_id}"): ("access", None),
    ("PUT", "/access/people/{user_id}/levels"): ("access", None),
    ("POST", "/access/people/{user_id}/reset-password"): ("access", None),
    ("PATCH", "/access/people/{user_id}/active"): ("access", None),
    ("POST", "/access/people/{user_id}/clear-email-step"): ("access", None),
    ("POST", "/admin/users/{user_id}/clear-email-step"): ("admin", None),
    ("PUT", "/access/answers"): ("access", None),
    # ---- employees and leave (tests/test_employees.py, tests/test_leave.py) ----
    **{k: ("employee", None) for k in [
        ("GET", "/me/employee"), ("PUT", "/me/employee"), ("GET", "/me/leave"), ("POST", "/me/leave"), ("POST", "/me/leave/preview"),
        ("POST", "/me/leave/{leave_id}/take-back")]},  # somebody else's: 404
    **{("GET", "/employees" + p): ("employees", None) for p in ("", "/choices", "/{user_id}", "/{user_id}/timetable", "/{user_id}/leave")},
    **{k: ("hr", None) for k in [
        ("POST", "/employees"), ("POST", "/employees/import"), ("PATCH", "/employees/{user_id}"), ("POST", "/employees/{user_id}/new-password"),
        ("GET", "/employees/{user_id}/leaving"), ("POST", "/employees/{user_id}/left"), ("POST", "/employees/{user_id}/back"),
        ("POST", "/employees/{user_id}/leave/preview"), ("POST", "/leave"), ("POST", "/leave/{leave_id}/send"), ("POST", "/leave/{leave_id}/undo")]},
    ("GET", "/departments"): ("departments", None),
    ("PUT", "/departments"): ("departments", None),
    ("GET", "/leave"): ("leave", None),
    ("GET", "/leave/answered"): ("leave", None),
    ("GET", "/leave/{leave_id}"): ("leave", None),
    **{k: ("leave_answers", None) for k in [
        ("GET", "/leave-approvals"), ("GET", "/leave-approvals/{leave_id}"), ("POST", "/leave-approvals/{leave_id}/decision"),
        ("POST", "/leave-approvals/{leave_id}/undo"), ("POST", "/leave-approvals/{leave_id}/days")]},
    ("GET", "/class-control/leaves"): ("control", None),
    # ---- arrival times (tests/test_staff_times.py) ----
    **{k: ("employee", None) for k in [
        ("POST", "/me/scan"), ("GET", "/me/times"), ("POST", "/me/times/requests"), ("POST", "/me/times/requests/{request_id}/take-back")]},
    **{k: ("times", None) for k in [
        ("GET", "/times/today"), ("GET", "/times/missing"), ("GET", "/employees/{user_id}/times"), ("PUT", "/employees/{user_id}/times/{day}"),
        ("POST", "/employees/{user_id}/times/{day}/undo"), ("DELETE", "/employees/{user_id}/phone"), ("POST", "/time-requests/{request_id}/answer"),
        ("POST", "/time-requests/{request_id}/reopen"), ("POST", "/classes-taught"), ("POST", "/classes-taught/undo")]},
    ("GET", "/qr-screens"): ("screens", None),
    **{k: ("hr", None) for k in [
        ("POST", "/qr-screens"), ("PUT", "/qr-screens/networks"), ("PATCH", "/qr-screens/{screen_id}"), ("POST", "/qr-screens/{screen_id}/link")]},
    # ---- salary (tests/test_salary.py) ----
    **{k: ("employee", None) for k in [
        ("GET", "/me/salary"), ("GET", "/me/salary/{slip_id}/pdf"), ("POST", "/me/salary/{slip_id}/questions"),
        ("DELETE", "/me/salary/questions/{question_id}")]},  # somebody else's: 404
    ("GET", "/salaries"): ("salaries", None),
    ("GET", "/employees/{user_id}/salary"): ("salaries", None),
    **{("POST", "/salaries" + p): ("hr", None) for p in ("/send", "/take-back", "/paid", "/paid/undo")},
    **{k: ("salary_work", None) for k in [
        ("GET", "/salaries/excel"), ("GET", "/salaries/questions"), ("POST", "/salaries/questions/{question_id}/answer"), ("GET", "/salaries/{slip_id}/pdf"),
        ("POST", "/salaries/teacher"), ("POST", "/salaries/lines"), ("PATCH", "/salaries/lines/{line_id}"), ("DELETE", "/salaries/lines/{line_id}"),
        ("PUT", "/employees/{user_id}/salary"), ("DELETE", "/employees/{user_id}/salary/{term_id}"),
        ("PUT", "/employees/{user_id}/bank-account"), ("DELETE", "/employees/{user_id}/bank-account")]},
    **{k: ("salary_answers", None) for k in [
        ("GET", "/salary-approvals"), ("POST", "/salary-approvals/agree"), ("POST", "/salary-approvals/undo"), ("POST", "/salary-approvals/{slip_id}/ask")]},
    # ---- change history (each level sees and reverts its own changes: test_changes.py, test_class_changes.py) ----
    ("GET", "/changes"): ("changes", None),
    ("GET", "/changes/{change_id}"): ("changes", None),
    ("POST", "/changes/{change_id}/revert"): ("changes", None),
    # ---- admin ----
    **{(m, p): ("admin", None) for m, p in [
        ("GET", "/admin/academic-sessions"), ("POST", "/admin/academic-sessions"),
        ("POST", "/admin/academic-sessions/import"),
        ("PUT", "/admin/academic-sessions/{session_id}"), ("DELETE", "/admin/academic-sessions/{session_id}"),
        ("PATCH", "/admin/academic-sessions/{session_id}/status"),
        ("PUT", "/admin/grade-scale"),
        ("GET", "/admin/offerings"), ("POST", "/admin/offerings"),
        ("PUT", "/admin/offerings/{offering_id}"), ("DELETE", "/admin/offerings/{offering_id}"),
        ("GET", "/admin/offerings/{offering_id}/enrollments"), ("POST", "/admin/offerings/{offering_id}/enrollments"),
        ("POST", "/admin/offerings/{offering_id}/enrollments/import"),
        ("POST", "/admin/offerings/{offering_id}/enrollments/whole-section"),
        ("DELETE", "/admin/offerings/{offering_id}/enrollments/{student_id}"),
        ("POST", "/admin/offerings/{offering_id}/teachers"),
        ("DELETE", "/admin/offerings/{offering_id}/teachers/{teacher_id}"),
        ("GET", "/admin/programs"), ("POST", "/admin/programs"),
        ("GET", "/admin/programs/{program_id}"), ("PUT", "/admin/programs/{program_id}"),
        ("DELETE", "/admin/programs/{program_id}"),
        ("GET", "/admin/programs/{program_id}/sections"), ("GET", "/admin/programs/{program_id}/subjects"),
        ("POST", "/admin/programs/{program_id}/subjects/import"),
        ("POST", "/admin/sections"), ("PUT", "/admin/sections/{section_id}"), ("DELETE", "/admin/sections/{section_id}"),
        ("GET", "/admin/settings"), ("PUT", "/admin/settings"),
        ("GET", "/admin/student-details"), ("POST", "/admin/students/status"), ("POST", "/admin/students/{user_id}/bring-back"),
        ("GET", "/admin/students"), ("POST", "/admin/students"), ("POST", "/admin/students/import"),
        ("GET", "/admin/students/{user_id}/history"), ("GET", "/admin/students/{user_id}/history/pdf"),
        ("GET", "/admin/students/{user_id}"), ("PUT", "/admin/students/{user_id}"),
        ("DELETE", "/admin/students/{user_id}"),
        ("POST", "/admin/subjects"), ("PUT", "/admin/subjects/{subject_id}"), ("DELETE", "/admin/subjects/{subject_id}"),
        ("GET", "/admin/subjects/{subject_id}/grade-components"),
        ("PUT", "/admin/subjects/{subject_id}/grade-components"),
        ("GET", "/admin/teachers"), ("POST", "/admin/teachers"), ("POST", "/admin/teachers/import"),
        ("GET", "/admin/teachers/{user_id}"), ("PUT", "/admin/teachers/{user_id}"),
        ("DELETE", "/admin/teachers/{user_id}"),
        ("POST", "/admin/timetable/import"),
        ("PATCH", "/admin/users/{user_id}/active"), ("POST", "/admin/users/{user_id}/reset-password"),
        ("GET", "/admin/users/temporary-passwords"), ("POST", "/admin/users/temporary-passwords"),
        ("DELETE", "/admin/users/{user_id}/photo"),
    ]},
}

ALLOWED_ROLES = {
    "any": {"admin", "teacher", "student"},
    "admin": {"admin"},
    "staff": {"admin", "teacher"},
    "student": {"student"},
    "teacher": {"teacher"},
    "own": {"teacher", "student"},
    "timetable": {"admin"},
    "control": {"admin"},
    "access": set(),
    "openers": {"admin", "teacher"},
    "material": {"admin"},
    "employee": {"admin", "teacher"},
    "employees": {"admin"},
    "departments": {"admin"},
    "hr": set(),
    "leave": set(),
    "leave_answers": set(),
    "times": set(),
    "screens": set(),
    "salaries": set(),
    "salary_work": set(),
    "salary_answers": set(),
    "approvals": set(),
    "calls": {"admin"},
    "inquiry": set(),
    "admission": set(),
    "enrollment": set(),
    "applicants": set(),
    "new": {"admin"},
    "reports": {"admin"},
    "records": {"admin"},
    "changes": {"admin", "teacher"},
}
ALL_IDS = ["offering_id", "assignment_id", "submission_id", "reply_id", "file_id", "student_id", "session_id",
           "user_id", "program_id", "section_id", "subject_id", "teacher_id", "message_id", "poll_id",
           "resource_id", "change_id", "request_id", "applicant_id", "note_id", "document_id", "action_id", "leave_id", "screen_id", "slip_id", "question_id", "post_id", "notice_id",
           "line_id", "term_id", "day"]
LOGINS = {"admin": ("admin1", "admin"), "teacher": ("T001", "teacher"), "student": ("S001", "student")}


def api_endpoints() -> set[tuple[str, str]]:
    return {(m.upper(), p.removeprefix(API)) for p, ops in app.openapi()["paths"].items() for m in ops}


def fill(path: str, ids: dict[str, int]) -> str:
    for name, value in ids.items():
        path = path.replace("{" + name + "}", str(value))
    return API + path


# ---------- 1. nothing is forgotten ----------
def test_every_endpoint_is_in_the_table():
    endpoints = api_endpoints()
    missing = sorted(endpoints - TABLE.keys())
    gone = sorted(TABLE.keys() - endpoints)
    assert not missing, f"Write the permission rule of these new endpoints in TABLE: {missing}"
    assert not gone, f"These endpoints no longer exist; remove them from TABLE: {gone}"


# ---------- 2. logged out ----------
@pytest.mark.parametrize(("method", "path"), sorted(k for k, v in TABLE.items() if v[0] != "public"))
def test_logged_out_gets_401(client, method, path):
    ids = dict.fromkeys(ALL_IDS, 1)
    r = client.request(method, fill(path, ids), json={})
    assert r.status_code == 401, f"{method} {path}: {r.status_code} {r.text}"


# ---------- 3. wrong role ----------
WRONG_ROLE = sorted(
    (method, path, role)
    for (method, path), (who, _) in TABLE.items() if who in ALLOWED_ROLES
    for role in ("admin", "teacher", "student") if role not in ALLOWED_ROLES[who]
)


@pytest.mark.parametrize(("method", "path", "role"), WRONG_ROLE)
def test_wrong_role_gets_403(client, world, method, path, role):
    ids = dict.fromkeys(ALL_IDS, world.it_n.id)
    r = client.request(method, fill(path, ids), headers=auth(client, *LOGINS[role]), json={})
    assert r.status_code == 403, f"{role} {method} {path}: {r.status_code} {r.text}"


# ---------- 4. other people's data ----------
@pytest.fixture
def records(client, db, world, admin_headers, monkeypatch, tmp_path):
    """In class it_n (teacher1, student1): a typed grade part, a published DQ with student1's
    answer (with a file) and a reply."""
    monkeypatch.setattr(assignment_svc, "now", lambda: datetime(2027, 1, 20, 10, 0))
    monkeypatch.setattr(attendance_svc, "today", lambda: date(2027, 1, 20))
    monkeypatch.setattr(get_settings(), "upload_dir", tmp_path)
    parts = client.put(f"{API}/admin/subjects/{world.it.id}/grade-components", headers=admin_headers,
                       json={"components": [{"name": "Class activity", "type": "other", "max_marks": 10}]}).json()
    t1, s1 = auth(client, "T001", "teacher"), auth(client, "S001", "student")
    dq = client.post(f"{API}/offerings/{world.it_n.id}/assignments", headers=t1, json={
        "kind": "discussion", "week_no": 1, "title": "DQ", "max_marks": 10,
        "due_at": "2027-01-25T10:00:00Z", "publish": True}).json()
    sub = client.post(f"{API}/assignments/{dq['id']}/submission", headers=s1, data={"answer_text": "my view"},
                      files=[("files", ("notes.pdf", pdf(), "application/pdf"))]).json()
    reply = client.post(f"{API}/submissions/{sub['id']}/replies", headers=s1, json={"body": "more"}).json()
    message = client.post(f"{API}/offerings/{world.it_n.id}/messages", headers=s1, data={"body": "hello"}).json()
    poll = client.post(f"{API}/offerings/{world.it_n.id}/polls", headers=t1,
                       json={"question": "Ok?", "options": ["Yes", "No"]}).json()["poll"]
    resource = client.post(f"{API}/offerings/{world.it_n.id}/resources", headers=t1,
                           data={"title": "Notes", "url": "https://example.com"}).json()
    asked = client.post(f"{API}/resources/{resource['id']}/questions", headers=s1, json={"body": "Why?"}).json()
    notice = client.post(f"{API}/notices", headers=t1, data={"audience": "classes", "ids": str(world.it_n.id), "body": "Hello"}).json()
    return {
        "resource_id": resource["id"], "post_id": asked["questions"][0]["question"]["id"], "notice_id": notice["id"],
        "offering_id": world.it_n.id, "assignment_id": dq["id"], "submission_id": sub["id"],
        "file_id": sub["files"][0]["id"], "reply_id": reply["id"], "student_id": world.student1.id,
        "component_id": parts["parts"][1]["id"], "message_id": message["id"], "poll_id": poll["id"],
        "version_id": 1, "option_id": poll["options"][0]["id"], "teacher_id": world.teacher1.id,
    }


def body_for(method: str, path: str, r: dict, world) -> dict:
    """A valid request, so the answer is about permission and not about bad data."""
    if path.endswith("/attendance/day") and method == "PUT":
        return {"json": {"date": "2027-01-20", "records": [{"student_id": world.student1.id, "status": "P"}]}}
    if path == "/offerings/{offering_id}/assignments" and method == "POST":
        return {"json": {"kind": "assignment", "week_no": 2, "title": "x", "max_marks": 10,
                         "due_at": "2027-01-25T10:00:00Z"}}
    if path.endswith("/grade-parts") and method == "PUT":
        return {"json": {"parts": [{"name": "Class participation", "max_marks": 10}]}}
    if path == "/offerings/{offering_id}/grades" and method == "PUT":
        return {"json": {"component_id": r["component_id"], "marks": [{"student_id": world.student1.id, "marks": 1}]}}
    if path.endswith("/publish"):
        return {"json": {"publish": True}}
    if path == "/assignments/{assignment_id}" and method == "PUT":
        return {"json": {"kind": "discussion", "week_no": 1, "title": "DQ!", "max_marks": 10,
                         "due_at": "2027-01-25T10:00:00Z"}}
    if path.endswith("/grade") and method == "PUT":
        return {"json": {"marks": 1}}
    if path.endswith("/give-back"):
        return {"json": {}}
    if path.endswith("/replies"):
        return {"json": {"body": "hi"}}
    if path == "/offerings/{offering_id}/messages" and method == "POST":
        return {"data": {"body": "hi"}}
    if path.endswith("/resources") and method == "POST":
        return {"data": {"title": "x", "url": "https://example.com"}}
    if path == "/resources/{resource_id}" and method == "PUT":
        return {"json": {"title": "x"}}
    if path.startswith("/questions/") or path == "/resources/{resource_id}/questions" and method == "POST":
        return {"json": {"right": True} if path.endswith("/right") else {"body": "Because"}}
    if path.endswith("/reaction"):
        return {"json": {"emoji": "like"}}
    if path == "/notices/{notice_id}":
        return {"json": {"body": "x"}}
    if path.endswith("/teachers") and method == "POST":
        return {"json": {"teacher_id": world.teacher1.id}}
    if path.endswith("/polls"):
        return {"json": {"question": "Ok?", "options": ["Yes", "No"]}}
    if path.endswith("/messages/read"):
        return {"json": {"last_message_id": r["message_id"]}}
    if path.endswith("/vote"):
        return {"json": {"option_ids": [r["option_id"]]}}
    if path.endswith("/word-text"):
        return {"files": {"file": ("a.docx", b"x")}}
    if path.endswith("/submission") and method == "POST":
        return {"data": {"answer_text": "copied"}}
    return {}


SCOPED = sorted((m, p, who) for (m, p), (who, scope) in TABLE.items() if scope)


@pytest.mark.parametrize(("method", "path", "who"), SCOPED)
def test_other_people_never_get_class_data(client, world, records, method, path, who):
    """teacher2 (another class) and student2 (not in it_n) are refused everything of it_n."""
    outsiders = [("T002", "teacher")] if who in ("staff", "any", "openers") else []
    outsiders += [("S002", "student")] if who in ("student", "any") else []
    for login in outsiders:
        r = client.request(method, fill(path, records), headers=auth(client, *login), **body_for(method, path, records, world))
        assert r.status_code in (403, 404), f"{login[0]} {method} {path}: {r.status_code} {r.text}"


READS = sorted((p, who) for (m, p), (who, scope) in TABLE.items() if scope not in (None, "teachers") and m == "GET")


@pytest.mark.parametrize(("path", "who"), READS)
def test_the_right_people_do_get_it(client, world, records, path, who):
    """...while the class's own teacher (or student) gets an answer: the table's ids are real."""
    logins = {"staff": [("T001", "teacher")], "openers": [("T001", "teacher")], "student": [("S001", "student")],
              "any": [("T001", "teacher"), ("S001", "student")]}[who]
    for login in logins:
        if path == "/assignments/{assignment_id}/submissions" and login[1] == "student":
            continue
        r = client.get(fill(path, records), headers=auth(client, *login))
        assert r.status_code == 200, f"{login[0]} GET {path}: {r.status_code} {r.text}"


# ---------- 5. every address with every access level (Stage 11a) ----------
def ask(client, headers, records, world, method, path):
    """Somebody who is let in may still hear 404 "no mark to remove"; that is not a closed door."""
    ids = {**dict.fromkeys(ALL_IDS, world.it_n.id), **records}
    return client.request(method, fill(path, ids), headers=headers, **body_for(method, path, records, world))


def web_headers(client, login_id):
    r = client.post(f"{API}/auth/web/login", json={"login_id": login_id, "password": PASSWORD})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# what everybody who is logged in may ask; none of it shows a class or another person
FOR_EVERYBODY = {k for k, (who, scope) in TABLE.items() if who == "any" and scope is None}
OFFICE = ["none", "founder", "management", "access", "numbers", "records", "inquiry", "admission", "enrollment",
          "reception", "hr"]


@pytest.mark.parametrize("level", OFFICE)
def test_every_address_with_every_level(client, db, world, records, level):
    """A person of the office reaches no class, no page of the admin, and a student only on
    the pages of the level (reports, records, calls). Only the founder, and management with the right "access", reach People and access."""
    levels = {"none": (), "access": ("management",)}.get(level, (level,))
    user = make_user(db, "staff", "X1", levels=levels)
    if level in ("access", "management"):
        db.add_all(ManagementRight(user_id=user.id, right_key=r) for r in RIGHTS
                   if level == "access" or r != "decide_access")
        db.commit()
    headers, wrong = web_headers(client, "X1"), []
    for (method, path), (who, scope) in TABLE.items():
        if who == "public" or path == "/me/password" or (method, path) == ("PUT", "/access/people/{user_id}/levels"):
            continue
        status = ask(client, headers, records, world, method, path).status_code
        opens = {"openers": ("founder",), "material": ("founder",), "access": ("founder", "access"), "changes": ("founder", "access", "management", "hr"),
                 "employee": OFFICE, "employees": ("founder", "access", "management", "hr"), "departments": ("hr",), "hr": ("hr",),
                 "leave": ("founder", "hr"), "leave_answers": ("founder", "access", "management"),
                 "times": ("founder", "access", "management", "hr"), "screens": ("founder", "hr"),
                 "salaries": ("founder", "access", "management", "hr"), "salary_work": ("founder", "hr"), "salary_answers": ("founder", "access", "management"),
                 "approvals": ("founder", "access", "management"), "calls": ("reception",), "reports": ("founder", "access", "management", "numbers"),
                 "records": ("founder", "access", "management", "records"), "applicants": ("founder", "inquiry", "admission"), "new": ("founder",), "timetable": ("founder",), "control": ("founder",),
                 **{x: (x, "founder") if method == "GET" else (x,) for x in ("inquiry", "admission", "enrollment")}}.get(who, ())
        if (method, path) in FOR_EVERYBODY or level in opens:
            if status in (401, 403) and not (level == "access" and who == "access" and method != "GET"):
                wrong.append((method, path, status, "should be open"))
        elif status not in (403, 404):
            wrong.append((method, path, status, "should be closed"))
    assert not wrong


SEES = {(m, p) for (m, p), (who, scope) in TABLE.items()
        if m == "GET" and who in ("any", "staff") and scope in ("class", "work", "sub", "person", "file", "resource")
        and "messages" not in p}
CORRECTS = {("PUT", "/offerings/{offering_id}/attendance/day"), ("PUT", "/offerings/{offering_id}/grades"),
            ("PUT", "/submissions/{submission_id}/grade"), ("POST", "/submissions/{submission_id}/give-back"),
            ("PUT", "/assignments/{assignment_id}/students/{student_id}/grade"),
            ("DELETE", "/assignments/{assignment_id}/students/{student_id}/grade")}
CHOOSES = {k for k, (_, scope) in TABLE.items() if scope == "teachers"}
TICKS = {"nothing": set(), "see": SEES, "correct": SEES | CORRECTS, "teachers": SEES | CHOOSES, "move": SEES}


@pytest.mark.parametrize("tick", TICKS)
@pytest.mark.parametrize("program", ["bit", "mba"])
def test_every_address_for_a_head_of_program(client, db, world, records, tick, program):
    """teacher2 does not teach it_n. As the head of its program (BIT) they reach exactly what was ticked, never
    the class chat; as the head of another program (MBA) nothing at all."""
    world.teacher2.level_rows.append(UserLevel(level="head"))
    world.teacher2.head_row = ProgramHead(
        program_id=getattr(world, program).id, may_see=tick != "nothing", may_correct=tick == "correct",
        may_teachers=tick == "teachers", may_move=tick == "move")
    db.commit()
    headers, wrong = auth(client, "T002", "teacher"), []
    open_to_them = TICKS[tick] if program == "bit" else set()
    for (method, path), (who, scope) in sorted(TABLE.items()):
        if who not in ("any", "staff") or scope is None:
            continue
        r = ask(client, headers, records, world, method, path)
        let_in = r.status_code not in (403, 404) or "no outside-app mark" in r.text
        if ((method, path) in open_to_them) != let_in:
            wrong.append((method, path, r.status_code))
    assert not wrong

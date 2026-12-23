"""Stage 6: the permission table. EVERY endpoint of the API is listed here with who may call it.

- A new endpoint that is not in TABLE fails `test_every_endpoint_is_in_the_table`, so its
  permission rule must be written down here before the tests pass.
- Logged out -> 401 (except the public ones). Wrong role -> 403.
- "Other person's data": a teacher of ANOTHER class (teacher2) and a student NOT in the class
  (student2) must never get class it_n's data, its assignments, submissions, files or students.

Who:  public = no login · any = any logged-in user · admin · staff = admin or teacher ·
      student
Scope (what the ids in the path belong to, for the "other person" test):
      class = class it_n · work = an assignment of it_n · sub = student1's DQ answer in it_n ·
      file = a file of that answer · reply = student1's reply · person = student1 ·
      message = student1's chat message in it_n · poll = a poll in it_n's chat ·
      resource = a link in it_n's Resources · None
"""
from datetime import date, datetime

import pytest

from app.core.config import get_settings
from app.main import app
from app.services import assignments as assignment_svc
from app.services import attendance as attendance_svc
from tests.conftest import auth

API = "/api/v1"

TABLE: dict[tuple[str, str], tuple[str, str | None]] = {
    # ---- login and own account ----
    ("GET", "/health"): ("public", None),
    ("GET", "/privacy"): ("public", None),
    ("GET", "/college"): ("public", None),
    ("POST", "/auth/login"): ("public", None),
    ("POST", "/auth/refresh"): ("public", None),
    ("POST", "/auth/logout"): ("public", None),  # needs the refresh token itself
    ("POST", "/auth/web/login"): ("public", None),  # the portal; the login is kept in a cookie (test_portal.py)
    ("POST", "/auth/web/refresh"): ("public", None),  # needs the cookie itself
    ("POST", "/auth/web/logout"): ("public", None),
    ("PUT", "/auth/web/password"): ("any", None),
    ("GET", "/me"): ("any", None),
    ("PUT", "/me/password"): ("any", None),
    ("POST", "/me/devices"): ("any", None),
    ("GET", "/me/due-soon"): ("student", None),
    ("GET", "/me/home"): ("any", None),  # each role gets its own card; lists start from the visible classes
    ("PUT", "/me/contact"): ("any", None),  # only my own phone/email (tests/test_profile_photo.py)
    ("PUT", "/me/photo"): ("any", None),
    ("DELETE", "/me/photo"): ("any", None),
    ("GET", "/users/{user_id}/photo"): ("any", None),  # only people who share a class, and admins
    ("GET", "/search"): ("any", None),  # each role finds only its own (tests/test_search.py)
    ("GET", "/me/teachers"): ("student", None),
    ("GET", "/me/notifications"): ("any", None),  # only my own (tests/test_notifications.py)
    ("GET", "/me/notifications/unread"): ("any", None),
    ("POST", "/me/notifications/read-all"): ("any", None),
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
    ("GET", "/assignments/{assignment_id}/submission/mine"): ("student", "work"),
    ("POST", "/assignments/{assignment_id}/word-text"): ("student", "work"),
    ("GET", "/assignments/{assignment_id}/discussion"): ("any", "work"),
    ("GET", "/submissions/{submission_id}"): ("any", "sub"),
    ("PUT", "/submissions/{submission_id}/grade"): ("staff", "sub"),
    ("POST", "/submissions/{submission_id}/replies"): ("any", "sub"),
    ("DELETE", "/replies/{reply_id}"): ("any", "reply"),
    ("GET", "/files/{file_id}"): ("any", "file"),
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
}
ALL_IDS = ["offering_id", "assignment_id", "submission_id", "reply_id", "file_id", "student_id", "session_id",
           "user_id", "program_id", "section_id", "subject_id", "teacher_id", "message_id", "poll_id",
           "resource_id"]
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
                      files=[("files", ("notes.txt", b"hello", "text/plain"))]).json()
    reply = client.post(f"{API}/submissions/{sub['id']}/replies", headers=s1, json={"body": "more"}).json()
    message = client.post(f"{API}/offerings/{world.it_n.id}/messages", headers=s1, data={"body": "hello"}).json()
    poll = client.post(f"{API}/offerings/{world.it_n.id}/polls", headers=t1,
                       json={"question": "Ok?", "options": ["Yes", "No"]}).json()["poll"]
    resource = client.post(f"{API}/offerings/{world.it_n.id}/resources", headers=t1,
                           data={"title": "Notes", "url": "https://example.com"}).json()
    return {
        "resource_id": resource["id"],
        "offering_id": world.it_n.id, "assignment_id": dq["id"], "submission_id": sub["id"],
        "file_id": sub["files"][0]["id"], "reply_id": reply["id"], "student_id": world.student1.id,
        "component_id": parts["parts"][1]["id"], "message_id": message["id"], "poll_id": poll["id"],
        "option_id": poll["options"][0]["id"],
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
    if path.endswith("/replies"):
        return {"json": {"body": "hi"}}
    if path == "/offerings/{offering_id}/messages" and method == "POST":
        return {"data": {"body": "hi"}}
    if path.endswith("/resources") and method == "POST":
        return {"data": {"title": "x", "url": "https://example.com"}}
    if path == "/resources/{resource_id}" and method == "PUT":
        return {"json": {"title": "x"}}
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
    outsiders = [("T002", "teacher")] if who in ("staff", "any") else []
    outsiders += [("S002", "student")] if who in ("student", "any") else []
    for login in outsiders:
        r = client.request(method, fill(path, records), headers=auth(client, *login), **body_for(method, path, records, world))
        assert r.status_code in (403, 404), f"{login[0]} {method} {path}: {r.status_code} {r.text}"


READS = sorted((p, who) for (m, p), (who, scope) in TABLE.items() if scope and m == "GET")


@pytest.mark.parametrize(("path", "who"), READS)
def test_the_right_people_do_get_it(client, world, records, path, who):
    """...while the class's own teacher (or student) gets an answer: the table's ids are real."""
    logins = {"staff": [("T001", "teacher")], "student": [("S001", "student")],
              "any": [("T001", "teacher"), ("S001", "student")]}[who]
    for login in logins:
        if path == "/assignments/{assignment_id}/submissions" and login[1] == "student":
            continue
        r = client.get(fill(path, records), headers=auth(client, *login))
        assert r.status_code == 200, f"{login[0]} GET {path}: {r.status_code} {r.text}"

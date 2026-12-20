"""Assignments, DQ forum, the late rule and file submissions.

"Now" is fixed (Wed 20 Jan 2027 10:00 UTC) inside the world's current session, and uploads
go to a temporary folder.
"""
from datetime import datetime, timedelta

import pytest

from app.core.config import get_settings
from app.models import Enrollment
from app.services import assignments as svc
from tests.conftest import auth

API = "/api/v1"
NOW = datetime(2027, 1, 20, 10, 0)


class Clock:
    def __init__(self):
        self.now = NOW


@pytest.fixture(autouse=True)
def clock(monkeypatch, tmp_path):
    c = Clock()
    monkeypatch.setattr(svc, "now", lambda: c.now)
    monkeypatch.setattr(get_settings(), "upload_dir", tmp_path)
    return c


@pytest.fixture
def two_students(db, world):
    db.add(Enrollment(class_offering_id=world.it_n.id, student_id=world.student3.id))
    db.commit()
    return world


def new(client, headers, offering, **changes):
    body = {"kind": "assignment", "week_no": 3, "title": "Week 3 essay", "description": "Write about IT",
            "max_marks": 100, "due_at": "2027-01-22T10:00:00Z", "questions": ["What is a network?"],
            "publish": True} | changes
    return client.post(f"{API}/offerings/{offering.id}/assignments", json=body, headers=headers)


def hand_in(client, headers, assignment_id, text="My answer", files=None, keep=""):
    return client.post(f"{API}/assignments/{assignment_id}/submission",
                       data={"answer_text": text, "keep_file_ids": keep}, files=files or [], headers=headers)


# ---------- creating and seeing ----------
def test_draft_is_hidden_from_students_until_published(client, two_students):
    w = two_students
    t1, s1 = auth(client, "T001", "teacher"), auth(client, "S001", "student")
    r = new(client, t1, w.it_n, publish=False, questions=["Q1", "Q2"])
    assert r.status_code == 201, r.text
    a = r.json()
    assert a["published"] is False and a["questions"] == ["Q1", "Q2"]
    assert a["end_at"] == "2027-01-25T10:00:00"  # due date + 3 days (setting)
    assert a["penalty_per_day"] == 10.0
    assert a["counts"] == {"students": 2, "submitted": 0, "late": 0, "graded": 0}

    assert client.get(f"{API}/offerings/{w.it_n.id}/assignments", headers=s1).json() == []
    assert client.get(f"{API}/assignments/{a['id']}", headers=s1).status_code == 404

    r = client.post(f"{API}/assignments/{a['id']}/publish", json={"publish": True}, headers=t1)
    assert r.json()["published"] is True
    mine = client.get(f"{API}/offerings/{w.it_n.id}/assignments", headers=s1).json()
    assert [x["id"] for x in mine] == [a["id"]]
    assert mine[0]["mine"]["status"] == "missing" and mine[0]["counts"] is None and mine[0]["open"] is True


def test_only_the_class_teacher_or_admin_can_manage(client, world, admin_headers):
    t2, s1 = auth(client, "T002", "teacher"), auth(client, "S001", "student")
    assert new(client, t2, world.it_n).status_code == 403
    assert new(client, s1, world.it_n).status_code == 403
    assert new(client, {}, world.it_n).status_code == 401
    a = new(client, admin_headers, world.it_n).json()
    assert client.get(f"{API}/assignments/{a['id']}", headers=t2).status_code == 403
    assert client.get(f"{API}/assignments/{a['id']}/submissions", headers=s1).status_code == 403
    assert client.get(f"{API}/offerings/{world.it_n.id}/assignments", headers=auth(client, "S002", "student")).status_code == 403


def test_rules_and_session_weeks(client, world):
    s1 = auth(client, "S001", "student")
    assert client.get(f"{API}/assignment-rules", headers=s1).json() == {
        "assignments_per_week": 1, "dq_per_week_min": 2, "dq_per_week_max": 3,
        "late_penalty_percent": 10.0, "late_days": 3}
    assert client.get(f"{API}/offerings/{world.it_n.id}", headers=s1).json()["academic_session"]["weeks"] == 8


def test_bad_assignments_are_refused(client, world):
    t1 = auth(client, "T001", "teacher")
    assert new(client, t1, world.it_n, week_no=9).status_code == 422  # session has 8 weeks
    assert new(client, t1, world.it_n, end_at="2027-01-21T10:00:00Z").status_code == 422  # before due
    assert new(client, t1, world.it_n, questions=["  "]).status_code == 422
    assert new(client, t1, world.it_n, max_marks=0).status_code == 422


def test_completed_session_only_admin_can_add(client, world, admin_headers):
    assert new(client, auth(client, "T001", "teacher"), world.it_n_old).status_code == 403
    assert new(client, admin_headers, world.it_n_old, week_no=1).status_code == 201


# ---------- handing in and the late rule ----------
def test_on_time_answer_can_be_changed_until_the_due_date(client, two_students, clock):
    w = two_students
    t1, s1 = auth(client, "T001", "teacher"), auth(client, "S001", "student")
    a = new(client, t1, w.it_n).json()
    r = hand_in(client, s1, a["id"], "First try")
    assert r.status_code == 200, r.text
    assert r.json()["result"]["status"] == "submitted" and r.json()["result"]["late_days"] == 0
    r = hand_in(client, s1, a["id"], "Better answer")
    assert r.json()["answer_text"] == "Better answer"

    clock.now = NOW + timedelta(days=3)  # after the due date
    r = hand_in(client, s1, a["id"], "Too late to change")
    assert r.status_code == 409 and "until the due date" in r.json()["detail"]


def test_late_answer_loses_10_percent_per_day_and_teacher_can_remove_it(client, two_students, clock):
    w = two_students
    t1, s1 = auth(client, "T001", "teacher"), auth(client, "S001", "student")
    a = new(client, t1, w.it_n).json()  # due 22 Jan 10:00
    clock.now = datetime(2027, 1, 23, 15, 0)  # 1 day 5 hours late -> 2 started days
    sub = hand_in(client, s1, a["id"]).json()
    assert sub["result"]["status"] == "late" and sub["result"]["late_days"] == 2

    r = client.put(f"{API}/submissions/{sub['id']}/grade", json={"marks": 95, "feedback": "Good"}, headers=t1)
    res = r.json()["result"]
    assert (res["marks"], res["penalty_percent"], res["final_marks"]) == (95.0, 20.0, 76.0)

    # genuine reason: the teacher removes the penalty (a reason is required)
    r = client.put(f"{API}/submissions/{sub['id']}/grade", json={"marks": 95, "waive_penalty": True}, headers=t1)
    assert r.status_code == 422
    r = client.put(f"{API}/submissions/{sub['id']}/grade",
                   json={"marks": 95, "waive_penalty": True, "waive_reason": "Hospital note"}, headers=t1)
    res = r.json()["result"]
    assert (res["final_marks"], res["penalty_waived"], res["waive_reason"]) == (95.0, True, "Hospital note")

    # the student sees the same result
    mine = client.get(f"{API}/assignments/{a['id']}/submission/mine", headers=s1).json()
    assert mine["result"]["final_marks"] == 95.0
    assert mine["result"]["feedback"] is None  # the second marking sent no feedback
    assert hand_in(client, s1, a["id"]).status_code == 409  # marked: can't change


def test_moving_the_due_date_recalculates_lateness(client, two_students, clock, admin_headers):
    w = two_students
    t1, s1 = auth(client, "T001", "teacher"), auth(client, "S001", "student")
    a = new(client, t1, w.it_n).json()
    clock.now = datetime(2027, 1, 23, 9, 0)  # 1 day late
    hand_in(client, s1, a["id"])
    body = {k: a[k] for k in ("kind", "week_no", "title", "description", "max_marks", "questions")}
    r = client.put(f"{API}/assignments/{a['id']}", headers=admin_headers,  # admin extends it too
                   json=body | {"due_at": "2027-01-24T10:00:00Z", "end_at": "2027-01-27T10:00:00Z"})
    assert r.status_code == 200, r.text
    rows = client.get(f"{API}/assignments/{a['id']}/submissions", headers=t1).json()
    assert rows[0]["result"]["late_days"] == 0


def test_after_the_end_date_nobody_can_hand_in(client, two_students, clock):
    w = two_students
    a = new(client, auth(client, "T001", "teacher"), w.it_n).json()  # end 25 Jan 10:00
    clock.now = datetime(2027, 1, 25, 10, 1)
    r = hand_in(client, auth(client, "S001", "student"), a["id"])
    assert r.status_code == 403 and "closed" in r.json()["detail"]
    assert client.get(f"{API}/assignments/{a['id']}", headers=auth(client, "S001", "student")).json()["open"] is False


def test_marks_rules_and_protecting_answered_work(client, two_students):
    w = two_students
    t1, s1 = auth(client, "T001", "teacher"), auth(client, "S001", "student")
    a = new(client, t1, w.it_n, max_marks=10).json()
    sub = hand_in(client, s1, a["id"]).json()
    assert client.put(f"{API}/submissions/{sub['id']}/grade", json={"marks": 11}, headers=t1).status_code == 422
    assert client.put(f"{API}/submissions/{sub['id']}/grade", json={"marks": 8}, headers=s1).status_code == 403
    assert client.delete(f"{API}/assignments/{a['id']}", headers=t1).status_code == 409
    assert client.post(f"{API}/assignments/{a['id']}/publish", json={"publish": False}, headers=t1).status_code == 409
    draft = new(client, t1, w.it_n, publish=False).json()
    assert client.delete(f"{API}/assignments/{draft['id']}", headers=t1).status_code == 204


def test_submissions_list_shows_everyone(client, two_students):
    w = two_students
    t1 = auth(client, "T001", "teacher")
    a = new(client, t1, w.it_n).json()
    hand_in(client, auth(client, "S003", "student"), a["id"])
    rows = client.get(f"{API}/assignments/{a['id']}/submissions", headers=t1).json()
    assert [(r["student"]["login_id"], r["result"]["status"]) for r in rows] == [("S001", "missing"), ("S003", "submitted")]


# ---------- files ----------
def test_files_are_saved_and_only_the_right_people_can_download(client, two_students):
    w = two_students
    t1, s1, s3 = (auth(client, "T001", "teacher"), auth(client, "S001", "student"), auth(client, "S003", "student"))
    a = new(client, t1, w.it_n).json()
    r = hand_in(client, s1, a["id"], text="", files=[("files", ("essay.pdf", b"%PDF-1.4 hello", "application/pdf"))])
    assert r.status_code == 200, r.text
    f = r.json()["files"][0]
    assert (f["name"], f["size_bytes"]) == ("essay.pdf", 14)

    assert client.get(f"{API}/files/{f['id']}", headers=t1).content == b"%PDF-1.4 hello"
    assert client.get(f"{API}/files/{f['id']}", headers=s1).status_code == 200
    assert client.get(f"{API}/files/{f['id']}", headers=s3).status_code == 403  # classmate, not a DQ
    assert client.get(f"{API}/files/{f['id']}", headers=auth(client, "T002", "teacher")).status_code == 403

    # changing the answer: keep the file, add a photo
    r = hand_in(client, s1, a["id"], text="Now with text", keep=str(f["id"]),
                files=[("files", ("page.jpg", b"\xff\xd8\xffjpgdata", "image/jpeg"))])
    assert [x["name"] for x in r.json()["files"]] == ["essay.pdf", "page.jpg"]


def test_bad_files_are_refused(client, two_students, monkeypatch):
    w = two_students
    s1 = auth(client, "S001", "student")
    a = new(client, auth(client, "T001", "teacher"), w.it_n).json()
    r = hand_in(client, s1, a["id"], files=[("files", ("virus.exe", b"MZ", "application/octet-stream"))])
    assert r.status_code == 422
    monkeypatch.setattr(get_settings(), "max_upload_bytes", 10)
    r = hand_in(client, s1, a["id"], files=[("files", ("big.pdf", b"x" * 11, "application/pdf"))])
    assert r.status_code == 413
    assert hand_in(client, s1, a["id"], text="").status_code == 422  # nothing handed in


# ---------- DQ forum ----------
def test_dq_answers_are_visible_after_posting_and_replies_count_for_marking(client, two_students):
    w = two_students
    t1, s1, s3 = (auth(client, "T001", "teacher"), auth(client, "S001", "student"), auth(client, "S003", "student"))
    dq = new(client, t1, w.it_n, kind="discussion", title="DQ 1", max_marks=10).json()

    assert hand_in(client, s1, dq["id"], text="").status_code == 422  # a DQ needs text
    post1 = hand_in(client, s1, dq["id"], "Asha's view").json()
    r = client.get(f"{API}/assignments/{dq['id']}/discussion", headers=s3)
    assert r.status_code == 403 and "Post your answer first" in r.json()["detail"]
    post3 = hand_in(client, s3, dq["id"], "Bikash's view").json()

    forum = client.get(f"{API}/assignments/{dq['id']}/discussion", headers=s3).json()
    assert [p["answer_text"] for p in forum] == ["Asha's view", "Bikash's view"]

    r = client.post(f"{API}/submissions/{post1['id']}/replies", json={"body": "Nice point"}, headers=s3)
    assert r.status_code == 201
    reply_id = r.json()["id"]
    client.post(f"{API}/submissions/{post3['id']}/replies", json={"body": "Teacher here"}, headers=t1)
    forum = client.get(f"{API}/assignments/{dq['id']}/discussion", headers=s1).json()
    assert [r["body"] for r in forum[0]["replies"]] == ["Nice point"]
    assert [r["author"]["role"] for r in forum[1]["replies"]] == ["teacher"]

    # marking Bikash's DQ: the teacher also sees the replies he wrote to classmates
    client.put(f"{API}/submissions/{post3['id']}/grade", json={"marks": 9}, headers=t1)
    seen = client.get(f"{API}/submissions/{post3['id']}", headers=t1).json()
    assert [r["body"] for r in seen["replies_written"]] == ["Nice point"]
    # classmates never see each other's marks
    forum = client.get(f"{API}/assignments/{dq['id']}/discussion", headers=s1).json()
    assert forum[1]["result"]["marks"] is None and forum[1]["result"]["status"] == "submitted"

    # a reply can be removed by its author, not by another student
    assert client.delete(f"{API}/replies/{reply_id}", headers=s1).status_code == 403
    assert client.delete(f"{API}/replies/{reply_id}", headers=s3).status_code == 204
    forum = client.get(f"{API}/assignments/{dq['id']}/discussion", headers=s1).json()
    assert forum[0]["replies"] == []


def test_dq_files_visible_to_classmates_who_posted(client, two_students):
    w = two_students
    s1, s3 = auth(client, "S001", "student"), auth(client, "S003", "student")
    dq = new(client, auth(client, "T001", "teacher"), w.it_n, kind="discussion").json()
    f = hand_in(client, s1, dq["id"], "See chart", files=[("files", ("chart.png", b"\x89PNG\r\n\x1a\npng", "image/png"))]).json()["files"][0]
    assert client.get(f"{API}/files/{f['id']}", headers=s3).status_code == 403  # not posted yet
    hand_in(client, s3, dq["id"], "My view")
    assert client.get(f"{API}/files/{f['id']}", headers=s3).status_code == 200


def test_replies_rules(client, two_students, world):
    w = two_students
    s1, s3 = auth(client, "S001", "student"), auth(client, "S003", "student")
    a = new(client, auth(client, "T001", "teacher"), w.it_n).json()  # an assignment, not a DQ
    sub = hand_in(client, s1, a["id"]).json()
    assert client.post(f"{API}/submissions/{sub['id']}/replies", json={"body": "hi"}, headers=s3).status_code in (403, 404)
    dq = new(client, auth(client, "T001", "teacher"), w.it_n, kind="discussion").json()
    post = hand_in(client, s1, dq["id"], "Answer").json()
    assert client.post(f"{API}/submissions/{post['id']}/replies", json={"body": "hi"}, headers=s3).status_code == 403
    s2 = auth(client, "S002", "student")  # not in the class
    assert client.post(f"{API}/submissions/{post['id']}/replies", json={"body": "hi"}, headers=s2).status_code == 403

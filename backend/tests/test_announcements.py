"""Announcements (Stage 7): class chats, files, polls, removing and unread counts.

it_n: teacher1 + student1. py_m: teacher2 + student2. it_n_old: a completed session (read-only).
"""
from datetime import datetime

import pytest

from app.core.config import get_settings
from app.models import Enrollment
from app.services import announcements as svc
from app.services import assignments as assignment_svc
from tests.conftest import auth

API = "/api/v1"
NOW = datetime(2027, 1, 20, 10, 0)


@pytest.fixture(autouse=True)
def clock(monkeypatch, tmp_path):
    monkeypatch.setattr(svc, "now", lambda: NOW)
    monkeypatch.setattr(assignment_svc, "now", lambda: NOW)
    monkeypatch.setattr(get_settings(), "upload_dir", tmp_path)


@pytest.fixture
def people(client, world):
    return {
        "t1": auth(client, "T001", "teacher"), "t2": auth(client, "T002", "teacher"),
        "s1": auth(client, "S001", "student"), "s2": auth(client, "S002", "student"),
        "s3": auth(client, "S003", "student"),
    }


def send(client, headers, offering, text=None, file=None):
    return client.post(f"{API}/offerings/{offering.id}/messages", headers=headers,
                       data={"body": text} if text is not None else {}, files={"file": file} if file else None)


def poll(client, headers, offering, **extra):
    body = {"question": "Extra class on Saturday?", "options": ["Yes", "No", "Maybe"], **extra}
    return client.post(f"{API}/offerings/{offering.id}/polls", headers=headers, json=body)


def chat(client, headers, offering, **params):
    return client.get(f"{API}/offerings/{offering.id}/messages", headers=headers, params=params)


def test_teacher_and_students_chat_in_their_class(client, world, people, admin_headers):
    r = send(client, people["t1"], world.it_n, "Exam on Friday")
    assert r.status_code == 201, r.text
    assert (r.json()["type"], r.json()["body"], r.json()["sender"]["login_id"]) == ("text", "Exam on Friday", "T001")
    assert send(client, people["s1"], world.it_n, "Which chapters?").status_code == 201  # students reply
    assert send(client, admin_headers, world.it_n, "Admin here").status_code == 201

    page = chat(client, people["s1"], world.it_n).json()
    assert [m["body"] for m in page["messages"]] == ["Exam on Friday", "Which chapters?", "Admin here"]  # oldest first
    assert (page["can_post"], page["can_poll"], page["read_only_reason"]) == (True, False, None)
    assert chat(client, people["t1"], world.it_n).json()["can_poll"] is True


def test_outsiders_get_nothing(client, world, people):
    send(client, people["t1"], world.it_n, "Exam on Friday")
    for who in ("t2", "s2", "s3"):  # another class's teacher, another class's student, not enrolled
        assert chat(client, people[who], world.it_n).status_code == 403, who
        assert send(client, people[who], world.it_n, "hi").status_code == 403, who
    assert client.get(f"{API}/offerings/{world.it_n.id}/messages").status_code == 401


def test_a_student_who_left_the_class_loses_access(client, db, world, people):
    e = db.query(Enrollment).filter_by(class_offering_id=world.it_n.id, student_id=world.student1.id).one()
    e.status = "dropped"
    db.commit()
    assert chat(client, people["s1"], world.it_n).status_code == 403


def test_files_and_photos(client, world, people):
    r = send(client, people["t1"], world.it_n, "Week 1 notes", ("notes.pdf", b"%PDF-1", "application/pdf"))
    assert r.status_code == 201, r.text
    m = r.json()
    assert (m["type"], m["body"], m["file"]["name"]) == ("file", "Week 1 notes", "notes.pdf")
    photo = send(client, people["s1"], world.it_n, file=("board.jpg", b"\xff\xd8\xffjpg", "image/jpeg")).json()
    assert photo["type"] == "image" and photo["body"] is None

    file_url = f"{API}/files/{m['file']['id']}"
    assert client.get(file_url, headers=people["s1"]).content == b"%PDF-1"  # classmates can download
    assert client.get(file_url, headers=people["s2"]).status_code == 403  # other class: no
    assert client.get(file_url, headers=people["t2"]).status_code == 403

    bad = send(client, people["t1"], world.it_n, file=("virus.exe", b"MZ", "application/octet-stream"))
    assert bad.status_code == 422 and "not allowed" in bad.json()["detail"]
    big = send(client, people["t1"], world.it_n, file=("big.pdf", b"x" * (10 * 1024 * 1024 + 1), "application/pdf"))
    assert big.status_code == 413
    assert send(client, people["t1"], world.it_n, "   ").status_code == 422  # nothing to send
    assert send(client, people["t1"], world.it_n, "x" * 4001).status_code == 422


def test_completed_sessions_are_read_only(client, db, world, people, admin_headers):
    send(client, people["t1"], world.it_n, "Last message")
    world.current.status = "completed"
    db.commit()
    page = chat(client, people["s1"], world.it_n).json()
    assert page["messages"][0]["body"] == "Last message"  # still readable
    assert (page["can_post"], page["can_poll"]) == (False, False)
    assert "read-only" in page["read_only_reason"]
    for h in (people["t1"], people["s1"], admin_headers):
        r = send(client, h, world.it_n, "late")
        assert r.status_code == 409 and "read-only" in r.json()["detail"]
    assert poll(client, people["t1"], world.it_n).status_code == 409
    msg_id = page["messages"][0]["id"]
    assert page["messages"][0]["can_delete"] is False
    assert client.delete(f"{API}/messages/{msg_id}", headers=admin_headers).status_code == 409


def test_polls(client, world, people, admin_headers):
    r = poll(client, people["t1"], world.it_n, closes_at="2027-01-21T10:00:00Z")
    assert r.status_code == 201, r.text
    p = r.json()["poll"]
    yes, no, maybe = (o["id"] for o in p["options"])
    assert (p["is_open"], p["voters"], p["can_vote"]) == (True, 0, False)  # teachers do not vote

    def vote(who, *ids):
        return client.post(f"{API}/polls/{p['id']}/vote", headers=people[who], json={"option_ids": list(ids)})

    assert vote("s1", yes).json()["poll"]["my_votes"] == [yes]
    assert vote("s1", yes, no).status_code == 422  # one choice only
    changed = vote("s1", no).json()["poll"]  # changing the vote
    assert changed["my_votes"] == [no] and [o["votes"] for o in changed["options"]] == [0, 1, 0]
    assert changed["voters"] == 1
    assert vote("s2", yes).status_code == 403  # not in the class
    assert client.post(f"{API}/polls/{p['id']}/vote", headers=people["t1"], json={"option_ids": [yes]}).status_code == 403
    assert vote("s1", 999999).status_code == 422

    # who voted: staff of the class only
    who = client.get(f"{API}/polls/{p['id']}/votes", headers=people["t1"]).json()
    assert [(o["text"], [s["login_id"] for s in o["students"]]) for o in who] == [("Yes", []), ("No", ["S001"]),
                                                                                  ("Maybe", [])]
    assert client.get(f"{API}/polls/{p['id']}/votes", headers=people["s1"]).status_code == 403
    assert client.get(f"{API}/polls/{p['id']}/votes", headers=people["t2"]).status_code == 403
    # students see the counts but not who
    seen = chat(client, people["s1"], world.it_n).json()["messages"][0]["poll"]
    assert "students" not in str(seen) and seen["options"][1]["votes"] == 1

    # students cannot create polls; bad polls are refused
    assert poll(client, people["s1"], world.it_n).status_code == 403
    assert poll(client, people["t1"], world.it_n, options=["Only one"]).status_code == 422
    assert poll(client, people["t1"], world.it_n, options=["A", "a"]).status_code == 422
    assert poll(client, people["t1"], world.it_n, closes_at="2027-01-19T10:00:00Z").status_code == 422
    assert poll(client, admin_headers, world.it_n).status_code == 201


def test_multiple_choice_and_closing(client, monkeypatch, world, people):
    p = poll(client, people["t1"], world.it_n, allow_multiple=True, closes_at="2027-01-20T12:00:00Z").json()["poll"]
    a, b, _ = (o["id"] for o in p["options"])
    r = client.post(f"{API}/polls/{p['id']}/vote", headers=people["s1"], json={"option_ids": [a, b]})
    assert r.json()["poll"]["my_votes"] == sorted([a, b])
    monkeypatch.setattr(svc, "now", lambda: datetime(2027, 1, 20, 12, 0))  # closing time reached
    r = client.post(f"{API}/polls/{p['id']}/vote", headers=people["s1"], json={"option_ids": [a]})
    assert r.status_code == 409 and "closed" in r.json()["detail"]
    closed = chat(client, people["s1"], world.it_n).json()["messages"][0]["poll"]
    assert (closed["is_open"], closed["can_vote"], closed["voters"]) == (False, False, 1)


def test_removing_messages(client, world, people, admin_headers):
    ids = {}
    for who, text in [("t1", "teacher"), ("s1", "student"), ("admin", "admin")]:
        h = admin_headers if who == "admin" else people[who]
        ids[who] = send(client, h, world.it_n, text).json()["id"]
    file_msg = send(client, people["s1"], world.it_n, file=("a.pdf", b"%PDF", "application/pdf")).json()

    def remove(headers, mid):
        return client.delete(f"{API}/messages/{mid}", headers=headers)

    assert remove(people["s1"], ids["t1"]).status_code == 403  # a student: only their own
    assert remove(people["t1"], ids["admin"]).status_code == 403  # a teacher: not the admin's
    assert remove(people["t2"], ids["s1"]).status_code == 403  # another class's teacher
    assert remove(people["t1"], ids["s1"]).status_code == 204  # the class teacher removes a student's
    assert remove(people["s1"], file_msg["id"]).status_code == 204  # own message
    assert remove(admin_headers, ids["t1"]).status_code == 204  # admin: any
    assert remove(admin_headers, 999999).status_code == 404

    msgs = {m["id"]: m for m in chat(client, people["s1"], world.it_n).json()["messages"]}
    removed = msgs[ids["s1"]]
    assert (removed["removed"], removed["body"], removed["can_delete"]) == (True, None, False)
    assert removed["removed_by"] == world.teacher1.full_name
    assert msgs[ids["t1"]]["removed_by"] == "the admin"
    assert msgs[file_msg["id"]]["file"] is None
    # the file of a removed message is locked for others (the sender and admin keep it)
    file_url = f"{API}/files/{file_msg['file']['id']}"
    assert client.get(file_url, headers=people["t1"]).status_code == 403
    assert client.get(file_url, headers=people["s1"]).status_code == 200
    assert client.get(file_url, headers=admin_headers).status_code == 200


def test_chat_list_and_unread_counts(client, world, people, admin_headers):
    for text in ("one", "two", "three"):
        send(client, people["t1"], world.it_n, text)
    send(client, people["s1"], world.it_n, "mine")  # my own messages are not "new" for me

    mine = client.get(f"{API}/announcements", headers=people["s1"]).json()
    assert [(c["offering"]["id"], c["unread"]) for c in mine] == [(world.it_n.id, 3)]
    assert mine[0]["last_message"] == {"sender": world.student1.full_name, "preview": "mine",
                                       "at": "2027-01-20T10:00:00"}
    last = chat(client, people["s1"], world.it_n).json()["messages"][-1]["id"]
    assert client.post(f"{API}/offerings/{world.it_n.id}/messages/read", headers=people["s1"],
                       json={"last_message_id": last}).status_code == 204
    assert client.get(f"{API}/announcements", headers=people["s1"]).json()[0]["unread"] == 0
    send(client, people["t1"], world.it_n, "four")
    assert client.get(f"{API}/announcements", headers=people["s1"]).json()[0]["unread"] == 1
    # the teacher wrote them all: 1 new (the student's)
    t1 = client.get(f"{API}/announcements", headers=people["t1"]).json()
    assert [(c["offering"]["id"], c["unread"], c["can_post"]) for c in t1] == [(world.it_n.id, 1, True)]
    # earlier sessions and the admin's session picker
    old = client.get(f"{API}/announcements", headers=people["t1"], params={"academic_session": world.completed.id})
    assert [(c["offering"]["id"], c["can_post"]) for c in old.json()] == [(world.it_n_old.id, False)]
    admin = client.get(f"{API}/announcements", headers=admin_headers).json()
    assert sorted(c["offering"]["id"] for c in admin) == sorted([world.it_n.id, world.py_m.id])


def test_paging_older_messages(client, world, people):
    for i in range(35):
        send(client, people["t1"], world.it_n, f"m{i}")
    first = chat(client, people["s1"], world.it_n).json()
    assert len(first["messages"]) == 30 and first["has_more"] is True
    assert first["messages"][-1]["body"] == "m34"
    older = chat(client, people["s1"], world.it_n, before=first["messages"][0]["id"]).json()
    assert [m["body"] for m in older["messages"]] == [f"m{i}" for i in range(5)] and older["has_more"] is False

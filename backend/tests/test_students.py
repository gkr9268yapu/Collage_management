"""Student details (Stage 6): who may open which student, and what they see.

student1 is in it_n (teacher1) and - for these tests - also in py_m (teacher2).
"""
from datetime import date, datetime

import pytest

from app.core.config import get_settings
from app.models import AttendanceRecord, AttendanceSheet, Enrollment, SessionHoliday
from app.services import assignments as assignment_svc
from app.services import attendance as attendance_svc
from tests.conftest import auth

API = "/api/v1"


@pytest.fixture(autouse=True)
def clock(monkeypatch, tmp_path):
    monkeypatch.setattr(assignment_svc, "now", lambda: datetime(2027, 1, 20, 10, 0))
    monkeypatch.setattr(attendance_svc, "today", lambda: date(2027, 1, 20))
    monkeypatch.setattr(get_settings(), "upload_dir", tmp_path)


@pytest.fixture
def w(db, world):
    db.add(Enrollment(class_offering_id=world.py_m.id, student_id=world.student1.id))
    p = world.student1.student_profile
    p.date_of_birth, p.guardian_name, p.guardian_phone, p.address = date(2005, 5, 1), "Ram Rai", "9800000000", "Pokhara"
    db.commit()
    return world


def url(w, student=None, session=None):
    return f"{API}/students/{(student or w.student1).id}" + (f"?academic_session={session}" if session else "")


def mark(db, offering, student, day, status, teacher):
    sheet = AttendanceSheet(class_offering_id=offering.id, sheet_date=day, taken_by=teacher.id)
    db.add(sheet)
    db.flush()
    db.add(AttendanceRecord(sheet_id=sheet.id, student_id=student.id, status=status, marked_by=teacher.id,
                            client_marked_at=datetime(day.year, day.month, day.day, 9)))
    db.commit()


def test_admin_sees_everything_with_a_session_picker(client, w, admin_headers):
    r = client.get(url(w), headers=admin_headers)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["student"]["student_no"] == "S001"
    assert d["student"]["private"].pop("details")  # tests/test_student_details.py
    assert d["student"]["private"] == {"statuses": [], "date_of_birth": "2005-05-01", "guardian_name": "Ram Rai",
                                       "guardian_phone": "9800000000", "address": "Pokhara",
                                       "breaks": {"breaks": [], "days": 0}}
    assert sorted(c["offering"]["id"] for c in d["classes"]) == sorted([w.it_n.id, w.py_m.id])  # current
    assert {s["status"] for s in d["sessions"]} == {"current", "planned", "completed"}
    old = client.get(url(w, session=w.completed.id), headers=admin_headers).json()
    assert [c["offering"]["id"] for c in old["classes"]] == [w.it_n_old.id]
    assert old["academic_session_id"] == w.completed.id


def test_a_teacher_sees_only_their_classes_and_no_private_details(client, w):
    t1 = auth(client, "T001", "teacher")
    d = client.get(url(w), headers=t1).json()
    assert [c["offering"]["id"] for c in d["classes"]] == [w.it_n.id]  # not py_m (teacher2's class)
    assert d["student"]["private"] is None
    assert "guardian" not in str(d) and "Pokhara" not in str(d)
    assert {s["status"] for s in d["sessions"]} == {"current", "completed"}  # never planned
    # an earlier class they taught: read-only view
    old = client.get(url(w, session=w.completed.id), headers=t1).json()
    assert [c["offering"]["id"] for c in old["classes"]] == [w.it_n_old.id]
    # the planned class is not shown to teachers even when asked for
    assert client.get(url(w, session=w.planned.id), headers=t1).json()["classes"] == []

    t2 = auth(client, "T002", "teacher")
    assert [c["offering"]["id"] for c in client.get(url(w), headers=t2).json()["classes"]] == [w.py_m.id]


def test_who_may_not_open_a_student(client, w):
    t1, t2 = auth(client, "T001", "teacher"), auth(client, "T002", "teacher")
    r = client.get(url(w, w.student3), headers=t1)  # not in any of teacher1's classes
    assert r.status_code == 403 and "not in any of your classes" in r.json()["detail"]
    assert client.get(url(w, w.student2), headers=t1).status_code == 403  # teacher2's student
    assert client.get(url(w, w.student1), headers=auth(client, "S001", "student")).status_code == 403  # students: never
    assert client.get(url(w, w.student2), headers=auth(client, "S001", "student")).status_code == 403
    assert client.get(url(w, w.teacher1), headers=t2).status_code == 404  # not a student
    assert client.get(f"{API}/students/999999", headers=t1).status_code == 404
    assert client.get(url(w)).status_code == 401
    assert client.get(url(w, session="soon"), headers=t1).status_code == 422


def test_attendance_work_and_grade_of_one_class(client, db, w):
    t1, s1 = auth(client, "T001", "teacher"), auth(client, "S001", "student")
    mark(db, w.it_n, w.student1, date(2027, 1, 18), "P", w.teacher1)
    mark(db, w.it_n, w.student1, date(2027, 1, 19), "A", w.teacher1)
    a = client.post(f"{API}/offerings/{w.it_n.id}/assignments", headers=t1, json={
        "kind": "assignment", "week_no": 1, "title": "Essay", "max_marks": 100,
        "due_at": "2027-01-18T10:00:00Z", "publish": True}).json()
    sub = client.post(f"{API}/assignments/{a['id']}/submission", data={"answer_text": "mine"}, headers=s1).json()
    client.put(f"{API}/submissions/{sub['id']}/grade", json={"marks": 95}, headers=t1)
    client.post(f"{API}/offerings/{w.it_n.id}/assignments", headers=t1, json={  # a draft: not shown
        "kind": "discussion", "week_no": 1, "title": "Draft DQ", "max_marks": 10, "due_at": "2027-01-25T10:00:00Z"})

    c = client.get(url(w), headers=t1).json()["classes"][0]
    assert c["enrolled"] is True
    att = c["attendance"]
    assert [(d["date"], d["status"]) for d in att["days"]] == [("2027-01-18", "P"), ("2027-01-19", "A")]
    assert (att["score"]["class_days"], att["score"]["percent"], att["score"]["marks"]) == (40, 2.5, None)
    assert [(x["title"], x["submission_id"] is not None) for x in c["work"]] == [("Essay", True)]
    res = c["work"][0]["result"]
    assert (res["late_days"], res["marks"], res["penalty_percent"], res["final_marks"]) == (2, 95.0, 20.0, 76.0)  # exactly 2 days after the due time
    assert c["grade"] is None  # during the session only the total so far: 1 of 40 days, and the essay
    assert [p["earned"] for p in c["parts"]] == [1.7, 76.0] and c["so_far"] == {"total": 77.7, "max_total": 168.0}

    w.current.status = "completed"
    db.commit()
    c = client.get(url(w, session=w.current.id), headers=t1).json()["classes"][0]
    assert c["attendance"]["score"]["marks"] == 1.7  # 1 of 40 x 68
    assert c["grade"]["total"] == 77.7 and c["parts"][0]["earned"] == 1.7  # with the real marks of the essay


def test_every_class_comes_with_the_calendar_of_its_session(client, db, w):
    """What the pages need to draw every week: class days, holidays, and the day the student joined."""
    db.add(SessionHoliday(academic_session_id=w.current.id, holiday_date=date(2027, 1, 15), name="Maghe Sankranti"))
    db.commit()
    mark(db, w.it_n, w.student1, date(2027, 1, 18), "LP", w.teacher1)
    t1, s1 = auth(client, "T001", "teacher"), auth(client, "S001", "student")
    att = client.get(url(w), headers=t1).json()["classes"][0]["attendance"]
    assert (att["session_start"], att["session_end"], att["today"]) == (
        str(w.current.start_date), str(w.current.end_date), "2027-01-20")
    assert att["class_weekdays"] == [1, 2, 3, 4, 5]
    assert att["holidays"] == [{"date": "2027-01-15", "name": "Maghe Sankranti"}]
    # the same days that the student sees of themself
    mine = client.get(f"{API}/me/attendance/{w.it_n.id}", headers=s1).json()
    assert {k: att[k] for k in att if k != "score"} == {k: mine[k] for k in att if k != "score"}

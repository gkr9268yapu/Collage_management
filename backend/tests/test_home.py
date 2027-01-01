"""Stage 10a: the blue "Upcoming activities" card on the home screen (GET /me/home).

"Now" is Wed 20 Jan 2027 10:00 (the assignment clock) and "today" is the same date, inside the
world's current session (Mon-Fri classes).
"""
from datetime import date, datetime

import pytest

from app.models import AttendanceSheet, Enrollment, SessionHoliday
from app.services import attendance as attendance_service
from tests.conftest import auth
from tests.test_assignments import clock, hand_in, new  # noqa: F401  (clock: the fixed "now")

API = "/api/v1"
TODAY = date(2027, 1, 20)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(attendance_service, "today", lambda: TODAY)


def home(client, headers) -> dict:
    r = client.get(f"{API}/me/home", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def take_attendance(db, offering, teacher):
    db.add(AttendanceSheet(class_offering_id=offering.id, sheet_date=TODAY, taken_by=teacher.id))
    db.commit()


# ---------- student ----------
def test_student_sees_open_work_soonest_first_until_handed_in(client, world):
    t1, s1 = auth(client, "T001", "teacher"), auth(client, "S001", "student")
    later = new(client, t1, world.it_n, title="Week 3 essay", due_at="2027-01-25T10:00:00Z").json()
    soon = new(client, t1, world.it_n, kind="discussion", title="DQ 1.1", due_at="2027-01-21T10:00:00Z").json()
    new(client, t1, world.it_n, title="Draft", publish=False)
    new(client, t1, world.it_n, title="Old", due_at="2027-01-10T10:00:00Z", end_at="2027-01-12T10:00:00Z")  # closed
    late = new(client, t1, world.it_n, title="Late one", due_at="2027-01-19T10:00:00Z",
               end_at="2027-01-22T10:00:00Z").json()  # past due, still open

    work = home(client, s1)["work"]
    assert [w["title"] for w in work] == ["Late one", "DQ 1.1", "Week 3 essay"]
    assert [w["late"] for w in work] == [True, False, False]
    assert work[1] | {"due_at": None} == {
        "assignment_id": soon["id"], "offering_id": world.it_n.id, "subject_code": "IT101", "section_name": "N",
        "title": "DQ 1.1", "kind": "discussion", "due_at": None, "end_at": work[1]["end_at"], "late": False,
    }

    hand_in(client, s1, late["id"])
    assert [w["assignment_id"] for w in home(client, s1)["work"]] == [soon["id"], later["id"]]


def test_student_sees_only_their_own_classes(client, world):
    t2 = auth(client, "T002", "teacher")
    new(client, t2, world.py_m, title="Python lab")  # student2's class
    assert home(client, auth(client, "S001", "student"))["work"] == []
    assert [w["title"] for w in home(client, auth(client, "S002", "student"))["work"]] == ["Python lab"]
    # nothing at all: an empty card ("No upcoming activity")
    assert home(client, auth(client, "S003", "student")) == {
        "work": [], "classes_today": [], "classes_total": 0, "classes_taken": 0,
        "coming_up": [], "questions": []}


def test_dropped_student_no_longer_sees_the_work(client, db, world):
    new(client, auth(client, "T001", "teacher"), world.it_n)
    db.query(Enrollment).filter_by(class_offering_id=world.it_n.id, student_id=world.student1.id).one().status = "dropped"
    db.commit()
    assert home(client, auth(client, "S001", "student"))["work"] == []


# ---------- teacher ----------
def test_teacher_sees_today_classes_and_which_are_taken(client, db, world):
    t1 = auth(client, "T001", "teacher")
    card = home(client, t1)
    # only the current session's class (not the planned or completed one)
    assert card["classes_today"] == [{"offering_id": world.it_n.id, "subject_code": "IT101",
                                      "subject_name": "Information Technology", "section_name": "N", "taken": False, "for_day": "2027-01-20",
                                      "start": None, "end": None, "room": None, "moved": False, "teacher": None, "substitute": False}]
    assert (card["classes_total"], card["classes_taken"], card["work"]) == (1, 0, [])

    take_attendance(db, world.it_n, world.teacher1)
    card = home(client, t1)
    assert card["classes_today"][0]["taken"] is True and card["classes_taken"] == 1
    # teacher2 only sees their own class
    assert [c["subject_code"] for c in home(client, auth(client, "T002", "teacher"))["classes_today"]] == ["PY101"]


def test_no_classes_on_a_holiday_or_a_day_without_class(client, db, world, monkeypatch):
    t1 = auth(client, "T001", "teacher")
    db.add(SessionHoliday(academic_session_id=world.current.id, holiday_date=TODAY, name="Maghe Sankranti"))
    db.commit()
    assert home(client, t1)["classes_today"] == []
    monkeypatch.setattr(attendance_service, "today", lambda: date(2027, 1, 23))  # a Saturday
    assert home(client, t1)["classes_today"] == []
    monkeypatch.setattr(attendance_service, "today", lambda: date(2027, 3, 3))  # after the session ended
    assert home(client, t1)["classes_today"] == []


# ---------- admin ----------
def test_admin_sees_attendance_of_all_classes_and_work_due_this_week(client, db, world, admin_headers):
    t1, t2 = auth(client, "T001", "teacher"), auth(client, "T002", "teacher")
    new(client, t1, world.it_n, title="This week", due_at="2027-01-24T10:00:00Z")
    new(client, t2, world.py_m, title="Tomorrow", due_at="2027-01-21T10:00:00Z")
    new(client, t1, world.it_n, title="Next month", due_at="2027-02-20T10:00:00Z")
    new(client, t1, world.it_n, title="Draft", due_at="2027-01-22T10:00:00Z", publish=False)
    take_attendance(db, world.py_m, world.teacher2)

    card = home(client, admin_headers)
    assert [w["title"] for w in card["work"]] == ["Tomorrow", "This week"]
    assert (card["classes_total"], card["classes_taken"]) == (2, 1)
    assert [c["subject_code"] for c in card["classes_today"]] == ["IT101"]  # only the ones not taken yet

    take_attendance(db, world.it_n, world.teacher1)
    card = home(client, admin_headers)
    assert (card["classes_total"], card["classes_taken"], card["classes_today"]) == (2, 2, [])  # "All taken ✓"


def test_home_needs_a_login(client, world):
    assert client.get(f"{API}/me/home").status_code == 401


def test_clock_is_the_assignment_clock(clock):  # noqa: F811
    assert clock.now == datetime(2027, 1, 20, 10, 0)

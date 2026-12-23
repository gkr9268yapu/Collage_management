"""Attendance API: who may see and mark what, the date rules, history, summary, export
and the student's own view.

"Today" is fixed to Wed 20 Jan 2027, inside the world's current session (4 Jan - 26 Feb,
Mon-Fri = 40 class days). Every % is out of those 40 days (from the day a student joined).
"""
from datetime import UTC, date, datetime

import pytest
from sqlalchemy import select

from app.core.database import local_day
from app.models import AttendanceAudit, AttendanceRecord, Enrollment
from app.services import attendance as attendance_service
from tests.conftest import auth

API = "/api/v1"
TODAY = date(2027, 1, 20)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(attendance_service, "today", lambda: TODAY)


@pytest.fixture
def two_students(db, world):
    """it_n has student1 and student3 (student3 joined late, on Mon 18 Jan = 30 class days left)."""
    db.add(Enrollment(class_offering_id=world.it_n.id, student_id=world.student3.id,
                      created_at=datetime(2027, 1, 18, 8, 0)))
    db.commit()
    return world


def day_url(offering) -> str:
    return f"{API}/offerings/{offering.id}/attendance/day"


def save(client, headers, offering, day, marks: dict) -> object:
    body = {"date": str(day), "records": [{"student_id": k, "status": v} for k, v in marks.items()]}
    return client.put(day_url(offering), json=body, headers=headers)


# ---------- one day ----------
def test_teacher_opens_today_before_anything_is_saved(client, two_students):
    w = two_students
    r = client.get(day_url(w.it_n), headers=auth(client, "T001", "teacher"))
    assert r.status_code == 200, r.text
    day = r.json()
    assert day["date"] == day["today"] == "2027-01-20"
    assert (day["session_start"], day["session_end"]) == ("2027-01-04", "2027-02-26")
    assert day["saved"] is False and day["can_edit"] is True
    assert [(s["student_no"], s["status"]) for s in day["students"]] == [("S001", None), ("S003", None)]


def test_teacher_saves_and_changes_a_day_and_every_change_is_audited(client, db, two_students):
    w = two_students
    t1 = auth(client, "T001", "teacher")
    r = save(client, t1, w.it_n, TODAY, {w.student1.id: "P", w.student3.id: "A"})
    assert r.status_code == 200, r.text
    assert r.json()["saved"] is True and r.json()["counts"] == {"P": 1, "LP": 0, "A": 1}
    assert r.json()["taken_by"] == "teacher T001"

    # change one student, leave the other the same
    r = save(client, t1, w.it_n, TODAY, {w.student1.id: "P", w.student3.id: "LP"})
    assert [s["status"] for s in r.json()["students"]] == ["P", "LP"]

    audit = db.scalars(select(AttendanceAudit).order_by(AttendanceAudit.id)).all()
    assert [(a.old_status, a.new_status, a.source) for a in audit] == [
        (None, "P", "online"), (None, "A", "online"), ("A", "LP", "online"),
    ]
    record = db.scalar(select(AttendanceRecord).where(AttendanceRecord.student_id == w.student3.id))
    assert record.version == 2


def test_teacher_cannot_touch_a_class_they_do_not_teach(client, two_students):
    w = two_students
    t2 = auth(client, "T002", "teacher")
    assert client.get(day_url(w.it_n), headers=t2).status_code == 403
    assert save(client, t2, w.it_n, TODAY, {w.student1.id: "P"}).status_code == 403
    for path in ("", "/summary", "/export"):
        assert client.get(f"{API}/offerings/{w.it_n.id}/attendance{path}", headers=t2).status_code == 403


def test_teacher_cannot_see_a_planned_session(client, world):
    t1 = auth(client, "T001", "teacher")  # assigned to it_n_planned, but it is not started
    assert client.get(day_url(world.it_n_planned), headers=t1).status_code == 403


def test_students_cannot_use_the_teacher_endpoints(client, two_students):
    w = two_students
    s1 = auth(client, "S001", "student")
    assert client.get(day_url(w.it_n), headers=s1).status_code == 403
    assert save(client, s1, w.it_n, TODAY, {w.student1.id: "P"}).status_code == 403
    assert client.get(f"{API}/offerings/{w.it_n.id}/attendance/summary", headers=s1).status_code == 403
    assert client.get(day_url(w.it_n)).status_code == 401


def test_date_rules_for_teachers(client, two_students):
    w = two_students
    t1 = auth(client, "T001", "teacher")
    mark = {w.student1.id: "P"}
    assert save(client, t1, w.it_n, date(2027, 1, 21), mark).status_code == 422  # tomorrow
    assert save(client, t1, w.it_n, date(2027, 1, 13), mark).status_code == 200  # 7 days ago
    r = save(client, t1, w.it_n, date(2027, 1, 12), mark)  # 8 days ago
    assert r.status_code == 403 and "last 7 days" in r.json()["detail"]
    r = client.get(day_url(w.it_n), params={"date": "2027-01-12"}, headers=t1)
    assert r.json()["can_edit"] is False and "ask the admin" in r.json()["reason"]
    assert save(client, t1, w.it_n, date(2027, 1, 1), mark).status_code == 422  # before the session


def test_admin_can_fix_older_days_but_not_the_future(client, two_students, admin_headers, db):
    w = two_students
    mark = {w.student1.id: "LP"}
    assert save(client, admin_headers, w.it_n, date(2027, 1, 5), mark).status_code == 200
    assert save(client, admin_headers, w.it_n, date(2027, 1, 21), mark).status_code == 422
    assert db.scalar(select(AttendanceAudit.source)) == "admin"


def test_completed_session_is_read_only_for_teachers(client, world, admin_headers):
    t1 = auth(client, "T001", "teacher")
    old_day = date(2026, 12, 1)
    assert save(client, admin_headers, world.it_n_old, old_day, {world.student1.id: "P"}).status_code == 200
    r = client.get(day_url(world.it_n_old), params={"date": str(old_day)}, headers=t1)
    assert r.status_code == 200 and r.json()["can_edit"] is False
    assert r.json()["students"][0]["status"] == "P"
    assert save(client, t1, world.it_n_old, old_day, {world.student1.id: "A"}).status_code == 403


def test_bad_marks_are_refused_and_nothing_is_saved(client, db, two_students):
    w = two_students
    t1 = auth(client, "T001", "teacher")
    assert save(client, t1, w.it_n, TODAY, {w.student1.id: "P", w.student2.id: "P"}).status_code == 422
    assert save(client, t1, w.it_n, TODAY, {w.student1.id: "X"}).status_code == 422
    body = {"date": str(TODAY), "records": [{"student_id": w.student1.id, "status": "P"}] * 2}
    assert client.put(day_url(w.it_n), json=body, headers=t1).status_code == 422
    assert client.put(day_url(w.it_n), json={"date": str(TODAY), "records": []}, headers=t1).status_code == 422
    assert db.scalars(select(AttendanceRecord)).all() == []


def test_a_student_who_left_keeps_old_marks_but_cannot_be_marked(client, db, two_students):
    w = two_students
    t1 = auth(client, "T001", "teacher")
    save(client, t1, w.it_n, date(2027, 1, 19), {w.student1.id: "P", w.student3.id: "P"})
    enrollment = db.scalar(select(Enrollment).where(Enrollment.student_id == w.student3.id,
                                                    Enrollment.class_offering_id == w.it_n.id))
    enrollment.status = "dropped"
    db.commit()
    old = client.get(day_url(w.it_n), params={"date": "2027-01-19"}, headers=t1).json()
    assert [(s["student_no"], s["enrolled"]) for s in old["students"]] == [("S001", True), ("S003", False)]
    today = client.get(day_url(w.it_n), headers=t1).json()
    assert [s["student_no"] for s in today["students"]] == ["S001"]
    assert save(client, t1, w.it_n, TODAY, {w.student3.id: "P"}).status_code == 422


# ---------- history, summary, export ----------
def fill_week(client, headers, w):
    """student1: LP LP LP P  (3 lates in a row = 1 absent) -> 3 points of 40 days -> 7.5 %, 5.1 marks
    student3: joined 18 Jan (30 class days left): P A -> 1 of 30 -> 3.3 %, 2.27 marks"""
    days = [date(2027, 1, d) for d in (14, 15, 18, 19)]
    save(client, headers, w.it_n, days[0], {w.student1.id: "LP"})
    save(client, headers, w.it_n, days[1], {w.student1.id: "LP"})
    save(client, headers, w.it_n, days[2], {w.student1.id: "LP", w.student3.id: "P"})
    save(client, headers, w.it_n, days[3], {w.student1.id: "P", w.student3.id: "A"})


def test_history_newest_first(client, two_students):
    w = two_students
    t1 = auth(client, "T001", "teacher")
    fill_week(client, t1, w)
    r = client.get(f"{API}/offerings/{w.it_n.id}/attendance", headers=t1)
    assert [d["date"] for d in r.json()] == ["2027-01-19", "2027-01-18", "2027-01-15", "2027-01-14"]
    assert r.json()[0]["counts"] == {"P": 1, "LP": 0, "A": 1}
    r = client.get(f"{API}/offerings/{w.it_n.id}/attendance",
                   params={"date_from": "2027-01-15", "date_to": "2027-01-18"}, headers=t1)
    assert [d["date"] for d in r.json()] == ["2027-01-18", "2027-01-15"]


def end_session(db, w):
    """The admin marks the session completed: only then do attendance marks exist."""
    w.it_n.academic_session.status = "completed"
    db.commit()


def test_summary_uses_the_college_late_rule_and_only_days_marked(client, db, two_students):
    w = two_students
    t1 = auth(client, "T001", "teacher")
    fill_week(client, t1, w)
    s = client.get(f"{API}/offerings/{w.it_n.id}/attendance/summary", headers=t1).json()
    assert s["total_days"] == 4
    assert s["rule"] == {"lp_weight": 1.0, "max_marks": 68.0, "late_streak": 3}
    one, three = s["students"]
    # during the session: days and % only, no marks; % is out of ALL 40 class days, so it grows
    assert (one["days"], one["late"], one["late_as_absent"], one["class_days"], one["percent"], one["marks"]) == (
        4, 3, 1, 40, 7.5, None)
    assert (three["days"], three["class_days"], three["percent"]) == (2, 30, 3.3)  # joined late

    end_session(db, w)
    one, three = client.get(f"{API}/offerings/{w.it_n.id}/attendance/summary", headers=t1).json()["students"]
    assert (one["percent"], one["marks"]) == (7.5, 5.1)
    assert (three["percent"], three["marks"]) == (3.3, 2.27)


def test_summary_follows_changed_settings(client, two_students, admin_headers):
    w = two_students
    fill_week(client, admin_headers, w)
    client.put(f"{API}/admin/settings", json={"late_streak_absent": 0, "lp_weight": 0.5}, headers=admin_headers)
    s = client.get(f"{API}/offerings/{w.it_n.id}/attendance/summary", headers=admin_headers).json()
    assert s["students"][0]["points"] == 2.5  # 1 P + 3 LP x 0.5


def test_export_csv(client, db, two_students):
    w = two_students
    t1 = auth(client, "T001", "teacher")
    fill_week(client, t1, w)
    during = client.get(f"{API}/offerings/{w.it_n.id}/attendance/export", headers=t1).text.lstrip("\ufeff").splitlines()
    assert during[0].endswith(",late_as_absent,class_days,percent")  # no marks column yet
    assert during[1] == "S001,student S001,2027-01-04,LP,LP,LP,P,1,3,0,1,40,7.5"
    end_session(db, w)
    r = client.get(f"{API}/offerings/{w.it_n.id}/attendance/export", headers=t1)
    assert r.status_code == 200
    assert "attachment" in r.headers["content-disposition"] and ".csv" in r.headers["content-disposition"]
    lines = r.text.lstrip("﻿").splitlines()
    assert lines[0] == ("student_no,name,joined_on,2027-01-14,2027-01-15,2027-01-18,2027-01-19,"
                        "P,LP,A,late_as_absent,class_days,percent,marks_of_68")
    assert lines[1] == "S001,student S001,2027-01-04,LP,LP,LP,P,1,3,0,1,40,7.5,5.1"
    assert lines[2] == "S003,student S003,2027-01-18,,,P,A,1,0,1,0,30,3.3,2.27"


def test_summary_says_when_each_student_joined(client, two_students):
    """So nobody wonders why one is counted out of 40 days and another out of 30."""
    w = two_students
    s = client.get(f"{API}/offerings/{w.it_n.id}/attendance/summary", headers=auth(client, "T001", "teacher")).json()
    assert (s["session_start"], s["session_days"]) == ("2027-01-04", 40)
    assert [(x["student_no"], x["joined_on"], x["class_days"]) for x in s["students"]] == [
        ("S001", "2027-01-04", 40),  # enrolled before the session: counted from its first day
        ("S003", "2027-01-18", 30)]


def test_joining_date_is_the_colleges_date_not_utc():
    utc = datetime(2027, 1, 17, 23, 30)
    assert local_day(utc) == utc.replace(tzinfo=UTC).astimezone().date()


# ---------- the student's own view ----------
def test_student_sees_only_their_own_attendance(client, two_students):
    w = two_students
    fill_week(client, auth(client, "T001", "teacher"), w)
    s1 = auth(client, "S001", "student")
    mine = client.get(f"{API}/me/attendance", headers=s1).json()
    assert [m["offering"]["id"] for m in mine] == [w.it_n.id]
    # the Attendance tile shows days and %, never marks (those are in Grade once published)
    assert (mine[0]["score"]["percent"], mine[0]["score"]["class_days"], mine[0]["score"]["marks"]) == (7.5, 40, None)

    detail = client.get(f"{API}/me/attendance/{w.it_n.id}", headers=s1).json()
    assert [(d["date"], d["status"]) for d in detail["days"]] == [
        ("2027-01-14", "LP"), ("2027-01-15", "LP"), ("2027-01-18", "LP"), ("2027-01-19", "P"),
    ]
    assert "students" not in detail  # nobody else's marks
    assert detail["score"]["marks"] is None
    assert detail["class_weekdays"] == [1, 2, 3, 4, 5] and detail["holidays"] == []
    assert detail["joined_on"] == "2027-01-04"  # enrolled before the start -> counted from day 1
    assert (detail["session_start"], detail["session_end"], detail["today"]) == ("2027-01-04", "2027-02-26", "2027-01-20")

    s2 = auth(client, "S002", "student")  # not in it_n
    assert client.get(f"{API}/me/attendance/{w.it_n.id}", headers=s2).status_code == 403
    assert client.get(f"{API}/me/attendance", headers=auth(client, "T001", "teacher")).status_code == 403


def test_student_previous_sessions(client, world, admin_headers):
    save(client, admin_headers, world.it_n_old, date(2026, 12, 1), {world.student1.id: "A"})
    s1 = auth(client, "S001", "student")
    old = client.get(f"{API}/me/attendance", params={"academic_session": world.completed.id}, headers=s1).json()
    assert [(m["offering"]["id"], m["score"]["percent"]) for m in old] == [(world.it_n_old.id, 0.0)]
    planned = client.get(f"{API}/me/attendance", params={"academic_session": world.planned.id}, headers=s1).json()
    assert planned == []


# ---------- class days of the session (holidays, weekdays, per-class marks) ----------
def test_class_days_follow_the_dates_weekdays_and_holidays(client, world, admin_headers):
    sid = world.it_n.academic_session_id
    url = f"{API}/admin/academic-sessions/{sid}"
    s = next(x for x in client.get(f"{API}/admin/academic-sessions", headers=admin_headers).json() if x["id"] == sid)
    assert (s["class_weekdays"], s["class_days"]) == ([1, 2, 3, 4, 5], 40)  # 8 weeks x 5 days

    r = client.put(url, json={"end_date": "2027-02-19"}, headers=admin_headers)  # one week shorter
    assert r.status_code == 200 and r.json()["class_days"] == 35
    r = client.put(url, json={"holidays": [{"date": "2027-01-15", "name": "Maghe Sankranti"}]}, headers=admin_headers)
    assert r.json()["class_days"] == 34 and r.json()["holidays"] == [{"date": "2027-01-15", "name": "Maghe Sankranti"}]
    r = client.put(url, json={"class_weekdays": [7, 1, 2, 3, 4]}, headers=admin_headers)  # Sun-Thu
    assert r.json()["class_weekdays"] == [1, 2, 3, 4, 7] and r.json()["class_days"] == 34

    assert client.put(url, json={"holidays": [{"date": "2027-03-10", "name": "x"}]},
                      headers=admin_headers).status_code == 422  # outside the session
    assert client.put(url, json={"class_weekdays": []}, headers=admin_headers).status_code == 422
    # the students' and teachers' list shows the same
    teacher_list = client.get(f"{API}/academic-sessions", headers=auth(client, "T001", "teacher")).json()
    assert next(x for x in teacher_list if x["id"] == sid)["class_days"] == 34


def test_saving_again_with_a_holiday_already_saved(client, world, admin_headers):
    """Editing a session keeps the holidays it already has (this used to fail with a server error)."""
    url = f"{API}/admin/academic-sessions/{world.it_n.academic_session_id}"
    first = [{"date": "2027-01-15", "name": "Maghe Sankranti"}]
    assert client.put(url, json={"holidays": first}, headers=admin_headers).status_code == 200
    again = [{"date": "2027-01-15", "name": "Maghe Sankranti (renamed)"}, {"date": "2027-01-22", "name": "Puja"}]
    r = client.put(url, json={"name": "Jan-Feb 2027", "holidays": again}, headers=admin_headers)
    assert r.status_code == 200, r.text
    assert r.json()["holidays"] == again and r.json()["class_days"] == 38
    r = client.put(url, json={"holidays": again[1:]}, headers=admin_headers)  # one removed
    assert r.status_code == 200 and r.json()["holidays"] == again[1:]
    twice = [{"date": "2027-01-22", "name": "a"}, {"date": "2027-01-22", "name": "b"}]
    r = client.put(url, json={"holidays": twice}, headers=admin_headers)
    assert r.status_code == 422
    r = client.post(f"{API}/admin/academic-sessions", headers=admin_headers, json={
        "name": "Dup 2027", "start_date": "2027-03-01", "end_date": "2027-04-23", "weeks": 8,
        "holidays": [{"date": "2027-03-08", "name": "a"}, {"date": "2027-03-08", "name": "b"}]})
    assert r.status_code == 422


def test_new_session_with_weekdays_and_holidays(client, admin_headers):
    r = client.post(f"{API}/admin/academic-sessions", headers=admin_headers, json={
        "name": "Test session 2027", "start_date": "2027-03-01", "end_date": "2027-04-23", "weeks": 8,
        "class_weekdays": [1, 2, 3, 4, 5, 6], "holidays": [{"date": "2027-03-08", "name": "Women's day"}]})
    assert r.status_code == 201, r.text
    assert r.json()["class_days"] == 46  # Mon 1 Mar - Fri 23 Apr, Mon-Sat: 8 x 6 - last Saturday - 1 holiday


def test_no_attendance_on_a_holiday_or_a_day_without_class(client, world, admin_headers):
    t1 = auth(client, "T001", "teacher")
    sid = world.it_n.academic_session_id
    client.put(f"{API}/admin/academic-sessions/{sid}", headers=admin_headers,
               json={"holidays": [{"date": "2027-01-15", "name": "Maghe Sankranti"}]})
    r = save(client, t1, world.it_n, date(2027, 1, 15), {world.student1.id: "P"})
    assert r.status_code == 422 and "holiday" in r.json()["detail"]
    r = save(client, admin_headers, world.it_n, date(2027, 1, 16), {world.student1.id: "P"})  # Saturday
    assert r.status_code == 422 and "Saturday" in r.json()["detail"]


def test_a_day_with_attendance_cannot_become_a_holiday(client, world, admin_headers):
    t1 = auth(client, "T001", "teacher")
    assert save(client, t1, world.it_n, date(2027, 1, 18), {world.student1.id: "P"}).status_code == 200
    url = f"{API}/admin/academic-sessions/{world.it_n.academic_session_id}"
    r = client.put(url, json={"holidays": [{"date": "2027-01-18", "name": "x"}]}, headers=admin_headers)
    assert r.status_code == 409 and "2027-01-18" in r.json()["detail"]
    assert client.put(url, json={"class_weekdays": [2, 3, 4, 5]}, headers=admin_headers).status_code == 409  # a Monday
    assert client.put(url, json={"start_date": "2027-01-19"}, headers=admin_headers).status_code == 409
    # nothing changed
    s = next(x for x in client.get(f"{API}/admin/academic-sessions", headers=admin_headers).json()
             if x["id"] == world.it_n.academic_session_id)
    assert (s["holidays"], s["class_weekdays"], s["start_date"]) == ([], [1, 2, 3, 4, 5], "2027-01-04")


def test_each_class_can_have_its_own_attendance_marks(client, db, two_students, admin_headers):
    w = two_students
    o = client.get(f"{API}/admin/offerings", headers=admin_headers).json()
    it_n = next(x for x in o if x["id"] == w.it_n.id)
    assert it_n["attendance_max_marks"] is None  # = the college setting, 68
    body = {"subject_id": w.it.id, "section_id": w.it_n.section_id,
            "academic_session_id": w.it_n.academic_session_id, "attendance_max_marks": 50}
    r = client.put(f"{API}/admin/offerings/{w.it_n.id}", json=body, headers=admin_headers)
    assert r.status_code == 200 and r.json()["attendance_max_marks"] == 50
    # sending the class again without the field keeps 50
    body.pop("attendance_max_marks")
    assert client.put(f"{API}/admin/offerings/{w.it_n.id}", json=body, headers=admin_headers).json()[
        "attendance_max_marks"] == 50

    fill_week(client, admin_headers, w)
    end_session(db, w)
    s = client.get(f"{API}/offerings/{w.it_n.id}/attendance/summary", headers=admin_headers).json()
    assert s["rule"]["max_marks"] == 50
    assert s["students"][0]["marks"] == 3.75  # 3 points of 40 days x 50
    parts = client.get(f"{API}/offerings/{w.it_n.id}/grade-parts", headers=admin_headers).json()
    assert parts["parts"][0] == {"id": None, "name": "Attendance", "type": "attendance", "max_marks": 50.0,
                                 "typed": False, "class_only": False}

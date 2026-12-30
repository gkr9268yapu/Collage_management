"""Stage 15 part 1: class hours, when and where a class meets, the week, and the import with times.

"Today" is Wed 20 Jan 2027, 09:00, inside the current session of the world (4 Jan - 26 Feb, Mon-Fri)."""
from datetime import date, time

import pytest
from sqlalchemy import select

from app.models import ClassOffering, ClassTime, Enrollment, ProgramHead, TeacherAssignment, UserLevel
from app.services import attendance as attendance_service
from app.services import schedule
from app.services.timetable import read_time
from tests.conftest import auth, make_user
from tests.test_permission_table import web_headers

API = "/api/v1"
ADMIN = f"{API}/admin"
TODAY = date(2027, 1, 20)


@pytest.fixture(autouse=True)
def fixed_now(monkeypatch):
    monkeypatch.setattr(attendance_service, "today", lambda: TODAY)
    monkeypatch.setattr(schedule, "clock", lambda: time(9, 0))


def ok(r):
    assert r.status_code < 300, r.text
    return r.json() if r.content else None


def times(client, h, offering, start=None, end=None, room=None, days=(), **more):
    usual = {"start": start, "end": end, "room": room} if start else None
    return client.put(f"{ADMIN}/offerings/{offering.id}/times", headers=h, json={"usual": usual, "days": list(days), **more})


def hours(client, h, *rows):
    return client.put(f"{ADMIN}/class-hours", headers=h, json={"hours": [
        dict(zip(("shift", "start", "end", "id"), r, strict=False)) for r in rows]})


@pytest.fixture
def py_n(db, world) -> ClassOffering:
    """A second subject of section N, by teacher2, with student1 in it."""
    o = ClassOffering(subject_id=world.py.id, section_id=world.sec_n.id, academic_session_id=world.current.id)
    db.add(o)
    db.flush()
    db.add_all([TeacherAssignment(class_offering_id=o.id, teacher_id=world.teacher2.id), Enrollment(class_offering_id=o.id, student_id=world.student1.id)])
    db.commit()
    return o


# ---------- the hours of the college ----------
def test_hours_are_numbered_by_their_time_in_each_shift(client, world, admin_headers):
    rows = ok(hours(client, admin_headers, ("Day", "11:35", "12:35"), ("Morning", "06:15", "07:15"), ("day", "10:30", "11:30")))
    assert [(r["shift"], r["number"], r["start"]) for r in rows] == [("Morning", 1, "06:15:00"), ("Day", 1, "10:30:00"), ("Day", 2, "11:35:00")]


@pytest.mark.parametrize(("rows", "why"), [
    ([("Day", "11:30", "10:30")], "end must be after the start"),
    ([("", "10:30", "11:30")], "at least 1 character"),
    ([("Day", "10:30", "11:30"), ("DAY", "10:30", "11:30")], "in the list twice"),
])
def test_wrong_hours_are_refused(client, world, admin_headers, rows, why):
    r = hours(client, admin_headers, *rows)
    assert r.status_code == 422 and why in r.text


def test_a_class_follows_its_hour_and_keeps_it_when_the_hour_is_taken_off(client, world, admin_headers):
    first, second = ok(hours(client, admin_headers, ("Day", "10:30", "11:30"), ("Day", "11:35", "12:35")))
    ok(client.put(f"{ADMIN}/offerings/{world.it_n.id}/times", headers=admin_headers, json={"usual": {"hour_id": first["id"], "room": "204"}}))
    rows = ok(hours(client, admin_headers, ("Day", "10:15", "11:15", first["id"]), ("Day", "11:35", "12:35", second["id"])))
    assert [r["used"] for r in rows] == [1, 0]
    assert ok(client.get(f"{ADMIN}/offerings/{world.it_n.id}/times", headers=admin_headers))["usual"]["start"] == "10:15:00"
    assert [r["id"] for r in ok(hours(client, admin_headers, ("Day", "11:35", "12:35", second["id"])))] == [second["id"]]
    assert ok(client.get(f"{ADMIN}/offerings/{world.it_n.id}/times", headers=admin_headers))["usual"]["end"] == "11:15:00"
    # another class can't choose it any more; the one that has it can still get another room
    assert client.put(f"{ADMIN}/offerings/{world.py_m.id}/times", headers=admin_headers, json={"usual": {"hour_id": first["id"]}}).status_code == 422
    ok(client.put(f"{ADMIN}/offerings/{world.it_n.id}/times", headers=admin_headers, json={"usual": {"hour_id": first["id"], "room": "205"}}))
    assert hours(client, admin_headers, ("Day", "10:15", "11:15", 999999)).status_code == 409
    assert [r["id"] for r in ok(hours(client, admin_headers, ("Day", "10:15", "11:15")))] == [first["id"]]  # back in the list, the same one


# ---------- when a class meets ----------
def test_one_time_for_the_session_and_one_day_that_is_different(client, world, admin_headers):
    out = ok(times(client, admin_headers, world.it_n, "10:30", "11:30", " Room  204 ", [{"weekday": 5, "start": "13:00", "end": "14:00", "room": "Lab"}]))
    assert out["usual"] == {"hour_id": None, "start": "10:30:00", "end": "11:30:00", "room": "Room 204"}
    assert out["days"] == [{"weekday": 5, "hour_id": None, "start": "13:00:00", "end": "14:00:00", "room": "Lab"}]
    week = ok(client.get(f"{API}/me/timetable", headers=auth(client, "S001", "student")))
    assert (week["first"], week["last"]) == ("2027-01-17", "2027-01-23")  # Sunday to Saturday
    assert [(c["day"], c["start"], c["room"], c["state"]) for c in week["classes"]] == [
        *((f"2027-01-{d}", "10:30:00", "Room 204", "usual") for d in (18, 19, 20, 21)), ("2027-01-22", "13:00:00", "Lab", "usual")]
    assert week["no_time"] == []


@pytest.mark.parametrize(("body", "why"), [
    ({"usual": {"start": "10:30"}}, "choose a class hour"),
    ({"usual": {"start": "11:30", "end": "10:30"}}, "after the start"),
    ({"usual": {"hour_id": 99}}, "not in the list"),
    ({"days": [{"weekday": 6, "start": "10:30", "end": "11:30"}]}, "has no class on Saturday"),
    ({"days": [{"weekday": 5, "start": "10:30", "end": "11:30"}, {"weekday": 5, "start": "12:30", "end": "13:30"}]}, "twice"),
])
def test_wrong_times_are_refused(client, world, admin_headers, body, why):
    r = client.put(f"{ADMIN}/offerings/{world.it_n.id}/times", headers=admin_headers, json=body)
    assert r.status_code == 422 and why in r.text


def test_a_finished_session_stays(client, world, admin_headers):
    assert times(client, admin_headers, world.it_n_old, "10:30", "11:30").status_code == 409


def test_a_clash_warns_and_the_admin_decides(client, db, world, admin_headers, py_n):
    """4.4: the same section, teacher or room at one time."""
    db.add(TeacherAssignment(class_offering_id=py_n.id, teacher_id=world.teacher1.id))
    db.commit()
    ok(times(client, admin_headers, world.it_n, "10:30", "11:30", "204"))
    r = times(client, admin_headers, py_n, "11:00", "12:00", "204")
    assert r.status_code == 409
    assert r.json()["detail"]["warnings"] == [
        "teacher T001 teaches Information Technology, BIT-N at the same time, 10:30 to 11:30 (every class day)",
        "BIT-N has Information Technology at the same time, 10:30 to 11:30 (every class day)",
        "Room 204 is used by Information Technology, BIT-N at the same time, 10:30 to 11:30 (every class day)"]
    assert ok(client.get(f"{ADMIN}/offerings/{py_n.id}/times", headers=admin_headers))["usual"] is None  # nothing was saved
    ok(times(client, admin_headers, py_n, "11:00", "12:00", "204", anyway=True))
    ok(times(client, admin_headers, py_n, "11:30", "12:30", "204"))  # directly after it is no clash
    r = times(client, admin_headers, py_n, "11:30", "12:30", "204", [{"weekday": 5, "start": "10:00", "end": "11:00"}])
    assert "(Friday)" in r.json()["detail"]["warnings"][0]


def test_another_session_at_another_time_of_the_year_is_no_clash(client, world, admin_headers):
    ok(times(client, admin_headers, world.it_n, "10:30", "11:30", "204"))
    ok(times(client, admin_headers, world.it_n_planned, "10:30", "11:30", "204"))


def test_a_room_keeps_its_first_spelling(client, world, admin_headers):
    ok(times(client, admin_headers, world.it_n, "10:30", "11:30", "Lab 2"))
    assert ok(times(client, admin_headers, world.py_m, "12:30", "13:30", "lab  2"))["usual"]["room"] == "Lab 2"
    assert ok(client.get(f"{API}/timetable/choices", headers=admin_headers))["rooms"] == ["Lab 2"]


# ---------- the week ----------
def test_a_class_without_a_time_is_listed_apart(client, world, admin_headers):
    week = ok(client.get(f"{API}/timetable/week?section_id={world.sec_n.id}", headers=admin_headers))
    assert week["classes"] == [] and [c["subject"]["code"] for c in week["no_time"]] == ["IT101"]


def test_the_week_of_a_section_a_teacher_and_a_room(client, world, admin_headers, py_n):
    ok(times(client, admin_headers, world.it_n, "10:30", "11:30", "204"))
    ok(times(client, admin_headers, py_n, "11:35", "12:35", "Lab 1"))
    ok(times(client, admin_headers, world.py_m, "10:30", "11:30", "Lab 1"))

    def subjects(**params):
        week = ok(client.get(f"{API}/timetable/week", headers=admin_headers, params={"day": "2027-01-20", **params}))
        return sorted({f"{c['subject']['code']}-{c['section']['name']}" for c in week["classes"]})

    assert subjects(section_id=world.sec_n.id) == ["IT101-N", "PY101-N"]
    assert subjects(teacher_id=world.teacher2.id) == ["PY101-M", "PY101-N"]
    assert subjects(room="lab 1") == ["PY101-M", "PY101-N"]
    assert subjects(section_id=world.sec_n.id, day="2027-06-01") == []
    for params in ({}, {"section_id": 1, "room": "204"}):
        assert client.get(f"{API}/timetable/week", headers=admin_headers, params=params).status_code == 422


def test_a_teacher_and_a_student_see_only_their_own_week(client, world, admin_headers, py_n):
    for o, start, end in ((world.it_n, "10:30", "11:30"), (py_n, "11:35", "12:35"), (world.py_m, "13:00", "14:00"), (world.it_n_planned, "10:30", "11:30")):
        ok(times(client, admin_headers, o, start, end))
    own = lambda login, role, day="2027-01-20": sorted({f"{c['subject']['code']}-{c['section']['name']}" for c in ok(  # noqa: E731
        client.get(f"{API}/me/timetable?day={day}", headers=auth(client, login, role)))["classes"]})
    assert own("T001", "teacher") == ["IT101-N"]
    assert own("T002", "teacher") == ["PY101-M", "PY101-N"]
    assert own("S001", "student") == ["IT101-N", "PY101-N"]
    assert own("S002", "student") == ["PY101-M"]
    assert own("S003", "student") == []
    assert own("S001", "student", "2027-03-03") == []  # a planned session is for the admin only
    assert client.get(f"{API}/me/timetable", headers=admin_headers).status_code == 403


def test_a_head_sees_the_own_program_and_the_founder_everything(client, db, world, admin_headers):
    mb = ClassOffering(subject_id=world.mb.id, section_id=world.sec_x.id, academic_session_id=world.current.id)
    db.add(mb)
    db.add(UserLevel(user_id=world.teacher2.id, level="head"))
    head = ProgramHead(user_id=world.teacher2.id, program_id=world.mba.id, may_see=True, may_correct=False, may_teachers=False, may_move=False)
    db.add(head)
    db.commit()
    ok(times(client, admin_headers, mb, "10:30", "11:30", "301"))
    ok(times(client, admin_headers, world.it_n, "10:30", "11:30", "204"))
    make_user(db, "staff", "F1", levels=("founder",))
    h, founder = auth(client, "T002", "teacher"), web_headers(client, "F1")
    seen = ok(client.get(f"{API}/timetable/choices", headers=h))
    assert [s["name"] for s in seen["sections"]] == ["MBA-X"] and seen["rooms"] == ["301"] and seen["teachers"] == []
    assert len(ok(client.get(f"{API}/timetable/choices", headers=founder))["sections"]) == 3

    def count(headers, **params):
        return len(ok(client.get(f"{API}/timetable/week", headers=headers, params=params))["classes"])

    assert count(h, section_id=world.sec_x.id) == 5 and count(h, section_id=world.sec_n.id) == 0
    assert count(h, room="204") == 0 and count(h, teacher_id=world.teacher1.id) == 0
    assert count(founder, section_id=world.sec_n.id) == 5
    head.may_see = False
    db.commit()
    assert client.get(f"{API}/timetable/choices", headers=h).status_code == 403


def test_holidays_stand_in_the_week(client, world, admin_headers):
    ok(times(client, admin_headers, world.it_n, "10:30", "11:30"))
    ok(client.put(f"{ADMIN}/academic-sessions/{world.current.id}", headers=admin_headers, json={"holidays": [{"date": "2027-01-22", "name": "Festival"}]}))
    week = ok(client.get(f"{API}/me/timetable", headers=auth(client, "S001", "student")))
    assert [d["holiday"] for d in week["days"]] == [None] * 5 + ["Festival", None]
    friday = week["classes"][-1]
    assert (friday["state"], friday["day"], friday["for_day"]) == ("holiday", None, "2027-01-22")


# ---------- the import ----------
def upload(client, h, text, preview=False):
    return client.post(f"{ADMIN}/timetable/import?preview={str(preview).lower()}", headers=h, files={"file": ("t.csv", text.encode(), "text/csv")})


@pytest.mark.parametrize(("text", "want"), [("10:30", time(10, 30)), ("10.30", time(10, 30)), ("2:15 PM", time(14, 15)), ("12:05 am", time(0, 5)),
                                            ("14:15:00", time(14, 15)), ("1900-01-01 14:15:00", time(14, 15)), ("7 am", time(7, 0))])
def test_times_are_read_in_every_usual_way(text, want):
    assert read_time(text) == want


@pytest.mark.parametrize("text", ["", "10", "25:00", "10:75", "soon"])
def test_no_time(text):
    with pytest.raises(ValueError):
        read_time(text)


def test_the_import_sets_times_and_rooms(client, db, world, admin_headers):
    ok(hours(client, admin_headers, ("Day", "10:30", "11:30"), ("Day", "11:35", "12:35"), ("Morning", "06:15", "07:15")))
    csv = ("Session,Subject Code,Section,Class Hour,Start Time,End Time,Room,Days\n"
           "Jan-Feb 2027,IT101,N,Day 1,,,204,\n"
           "Jan-Feb 2027,IT101,N,,1:00 PM,2:00 PM,Lab,Fri\n"
           "Jan-Feb 2027,PY101,M,Day 2nd class,,,204,Mon-Fri\n")
    assert ok(upload(client, admin_headers, csv, preview=True))["times_set"] == 2 and not db.scalars(select(ClassTime)).all()
    out = ok(upload(client, admin_headers, csv))
    assert (out["times_set"], out["warnings"]) == (2, [])
    got = ok(client.get(f"{ADMIN}/offerings/{world.it_n.id}/times", headers=admin_headers))
    assert (got["usual"]["start"], got["usual"]["room"], got["days"][0]["weekday"], got["days"][0]["start"]) == ("10:30:00", "204", 5, "13:00:00")
    assert ok(client.get(f"{ADMIN}/offerings/{world.py_m.id}/times", headers=admin_headers))["days"] == []  # all class days = the usual time
    assert ok(upload(client, admin_headers, csv))["times_set"] == 0
    # a file of before, without times: they stay
    assert ok(upload(client, admin_headers, "session,subject_code,section_name\nJan-Feb 2027,IT101,N\n"))["times_set"] == 0
    assert ok(client.get(f"{ADMIN}/offerings/{world.it_n.id}/times", headers=admin_headers))["usual"]["room"] == "204"


def test_the_import_warns_about_clashes_and_goes_on(client, world, admin_headers):
    out = ok(upload(client, admin_headers, "session,subject_code,section_name,employee_no,start_time,end_time,room\n"
                    "Jan-Feb 2027,IT101,N,T001,10:30,11:30,204\nJan-Feb 2027,PY101,M,T001,11:00,12:00,204\n"))
    assert len(out["warnings"]) == 2 and "teacher T001 teaches Basic of Python, BIT-M" in out["warnings"][0]
    out = ok(upload(client, admin_headers, "session,subject_code,section_name,room\nJan-Feb 2027,IT101,N,205\n"))
    assert out["times_set"] == 0 and "room is not saved" in out["warnings"][0]


@pytest.mark.parametrize(("row", "why"), [
    ("Day 7,,,,", "unknown class hour"), (",10:30,,,", "a time needs"), (",soon,later,,", "is not a time"), (",11:30,10:30,,", "after start_time"),
    ("Day 1,10:30,11:30,,", "write either"), (",10:30,11:30,,Sat", "no class on all of these days"), (",10:30,11:30,,Foo", "is not a day"),
])
def test_the_import_explains_what_is_wrong(client, world, admin_headers, row, why):
    ok(hours(client, admin_headers, ("Day", "10:30", "11:30")))
    r = upload(client, admin_headers, f"session,subject_code,section_name,hour,start_time,end_time,room,on_days\nJan-Feb 2027,IT101,N,{row}\n")
    assert r.status_code == 422 and why in r.text


def test_two_times_for_one_day_are_refused(client, world, admin_headers):
    r = upload(client, admin_headers, "session,subject_code,section_name,start_time,end_time\nJan-Feb 2027,IT101,N,10:30,11:30\nJan-Feb 2027,IT101,N,12:30,13:30\n")
    assert r.status_code == 422 and "two different times" in r.text

"""The page Reports (Stage 13): the counts are right, and nobody finds a name in them."""
from datetime import date

import pytest

from app.models import AcademicSession, Enrollment, Program, StudentProfile, StudentStatus
from tests.conftest import auth, make_user
from tests.test_access_levels import boss, founder, manager, web  # noqa: F401  (fixtures)

API = "/api/v1"


@pytest.fixture
def maya(client, db, world):
    make_user(db, "staff", "L1", levels=("numbers",), full_name="Maya Numbers")
    return web(client, "L1")


def numbers(client, h, **choose) -> dict:
    r = client.get(f"{API}/reports", headers=h, params=choose)
    assert r.status_code == 200, r.text
    return r.json()


def details(db, student, **values):
    for k, v in values.items():
        setattr(db.get(StudentProfile, student.id), k, v)
    db.commit()


def leaves(db, w, student, status, day):
    p = db.get(StudentProfile, student.id)
    p.study_status = status
    db.add(StudentStatus(student_id=student.id, status=status, on_date=day, made_by=w.admin.id))
    db.commit()


def bars(r) -> dict:
    return {s["name"]: (s["added"], s["dropped_out"], s["passed_out"]) for s in r["by_session"]}


def table(r) -> dict:
    return {(p["code"], s["name"]): (s["studying"], s["added"], s["dropped_out"], s["passed_out"])
            for p in r["by_program"] for s in p["sections"]}


def test_added_is_the_first_session_with_a_class(client, db, world, maya):
    r = numbers(client, maya)
    assert [s["name"] for s in r["sessions"]] == ["Jan-Feb 2027", "Nov-Dec 2026"]  # a planned session has no numbers yet
    assert r["session_id"] == world.current.id  # the running one, if nobody chose
    assert bars(r) == {"Nov-Dec 2026": (1, 0, 0), "Jan-Feb 2027": (1, 0, 0)}  # student1 was there before
    assert (r["studying"]["total"], r["studying"]["no_class"]) == (4, 2)
    # only in a planned class: not added yet
    db.add(Enrollment(class_offering_id=world.it_n_planned.id, student_id=world.student3.id))
    db.commit()
    assert numbers(client, maya)["studying"]["no_class"] == 2
    # an older session: it is the last bar, and the table shows its numbers
    old = numbers(client, maya, session_id=world.completed.id)
    assert bars(old) == {"Nov-Dec 2026": (1, 0, 0)}
    assert table(old)[("BIT", "N")] == (2, 1, 0, 0) and table(old)[("BIT", "M")] == (1, 0, 0, 0)


def test_dropped_out_and_passed_out(client, db, world, maya):
    w = world
    leaves(db, w, w.student1, "passed_out", date(2026, 12, 28))  # between two sessions: belongs to the one before
    leaves(db, w, w.student2, "dropped_out", date(2027, 1, 12))
    leaves(db, w, w.student2, "studying", date(2027, 1, 14))  # came back: studies now, and did drop out
    leaves(db, w, w.student2, "dropped_out", date(2027, 1, 20))  # twice in one session is one student
    leaves(db, w, w.mba1, "on_break", date(2027, 1, 11))
    leaves(db, w, w.student3, "dropped_out", date(2020, 1, 1))  # before all sessions: in no chart
    r = numbers(client, maya)
    assert bars(r) == {"Nov-Dec 2026": (1, 0, 1), "Jan-Feb 2027": (1, 1, 0)}
    assert (r["studying"]["total"], r["studying"]["on_break"]) == (0, 1)
    assert table(r) == {("BIT", "M"): (0, 1, 1, 0), ("BIT", "N"): (0, 0, 0, 0), ("MBA", "X"): (0, 0, 0, 0)}
    leaves(db, w, w.student2, "studying", date(2027, 1, 25))
    assert table(numbers(client, maya))[("BIT", "M")] == (1, 1, 1, 0)


def test_studying_at_the_end_of_each_session(client, db, world, maya):
    w = world

    def studying(**choose):
        return {s["name"]: s["studying"] for s in numbers(client, maya, **choose)["by_session"]}

    assert studying() == {"Nov-Dec 2026": 1, "Jan-Feb 2027": 2}  # two of the four have no class yet
    leaves(db, w, w.student1, "dropped_out", date(2027, 1, 12))  # was still there at the end of the first one
    assert studying() == {"Nov-Dec 2026": 1, "Jan-Feb 2027": 1}
    leaves(db, w, w.student1, "studying", date(2027, 1, 20))  # came back
    assert studying() == {"Nov-Dec 2026": 1, "Jan-Feb 2027": 2}
    leaves(db, w, w.student2, "on_break", date(2027, 1, 20))
    assert studying() == {"Nov-Dec 2026": 1, "Jan-Feb 2027": 1}
    assert studying(session_id=w.completed.id) == {"Nov-Dec 2026": 1}  # an older session: its own last day, not today
    assert studying(program_id=w.mba.id) == {"Nov-Dec 2026": 0, "Jan-Feb 2027": 0}


def test_who_left_between_two_sessions_is_gone_at_the_end_of_the_first(client, db, world, maya):
    leaves(db, world, world.student1, "passed_out", date(2026, 12, 28))
    r = numbers(client, maya)["by_session"]
    assert [(s["added"], s["passed_out"], s["studying"]) for s in r] == [(1, 1, 0), (1, 0, 1)]


def test_women_and_men_always_add_up(client, db, world, maya):
    w = world
    for s, g in ((w.student1, "Female"), (w.student2, "Male"), (w.student3, "Other")):
        details(db, s, gender=g)
    s = numbers(client, maya)["studying"]
    assert (s["women"], s["men"], s["other"], s["unknown"], s["total"]) == (1, 1, 1, 1, 4)


def test_where_students_come_from(client, db, world, maya):
    w = world
    details(db, w.student1, permanent_province="Koshi", permanent_district="Morang", address_province="Bagmati")
    details(db, w.student2, permanent_province="Koshi", permanent_country="Nepal")
    details(db, w.student3, permanent_country="india", permanent_province="Bihar", permanent_district="Patna")
    r = numbers(client, maya)["provinces"]
    assert r[0] == {"kind": "nepal", "name": "Koshi", "count": 2, "places": [{"name": "Morang", "count": 1}, {"name": "Not filled in", "count": 1}]}
    assert [p["name"] for p in r[1:7]] == ["Bagmati", "Gandaki", "Karnali", "Lumbini", "Madhesh", "Sudurpashchim"]
    assert r[7:] == [{"kind": "abroad", "name": "Another country", "count": 1, "places": [{"name": "India", "count": 1}]},
                     {"kind": "unknown", "name": "Not filled in", "count": 1, "places": [{"name": "Not filled in", "count": 1}]}]
    assert sum(p["count"] for p in r) == 4
    leaves(db, w, w.student1, "dropped_out", date(2027, 1, 12))
    assert numbers(client, maya)["provinces"][0]["count"] == 1  # only who studies now


def test_one_program(client, db, world, maya):
    r = numbers(client, maya, program_id=world.mba.id)
    assert r["studying"]["total"] == 1 and table(r) == {("MBA", "X"): (1, 0, 0, 0)}
    assert bars(r) == {"Nov-Dec 2026": (0, 0, 0), "Jan-Feb 2027": (0, 0, 0)}
    assert [p["code"] for p in r["programs"]] == ["BIT", "MBA"]  # still all to choose from
    details(db, world.mba1, section_id=None)
    assert table(numbers(client, maya, program_id=world.mba.id))[("MBA", None)] == (1, 0, 0, 0)
    for wrong in ({"program_id": 999999}, {"session_id": 999999}, {"session_id": world.planned.id}):
        assert client.get(f"{API}/reports", headers=maya, params=wrong).status_code == 404


def test_five_sessions_at_most(client, db, world, maya):
    db.add_all(AcademicSession(name=f"Old {m}", start_date=date(2025, m, 1), end_date=date(2025, m, 28), weeks=4, status="completed") for m in range(1, 8))
    db.commit()
    assert list(bars(numbers(client, maya))) == ["Old 5", "Old 6", "Old 7", "Nov-Dec 2026", "Jan-Feb 2027"]


def test_a_new_college_without_anything(client, db):
    make_user(db, "staff", "L1", levels=("numbers",))
    r = numbers(client, web(client, "L1"))
    assert (r["sessions"], r["session_id"], r["by_session"], r["by_program"], r["studying"]["total"]) == ([], None, [], [], 0)


def test_no_name_no_id(client, db, world, maya):
    details(db, world.student1, national_id="12-34", permanent_province="Koshi", permanent_district="Morang", permanent_city="Biratnagar")
    text = client.get(f"{API}/reports", headers=maya).text
    for s in (world.student1, world.student2, world.student3, world.mba1):
        assert s.full_name not in text and s.login_id not in text
    assert "12-34" not in text and "Biratnagar" not in text
    # and no other door is open to Level 1
    assert client.get(f"{API}/search?q=S001", headers=maya).json()["hits"] == []
    for path in ("/admin/students", f"/students/{world.student1.id}", "/absent", "/changes", "/admin/student-details"):
        assert client.get(f"{API}{path}", headers=maya).status_code in (403, 404), path


def test_who_may_open_it(client, db, world, boss, admin_headers):
    manager(db, "M1", "see_reports")
    manager(db, "M2", "see_students", "decide_access")
    make_user(db, "staff", "L2", levels=("records",))
    for h in (boss, admin_headers, web(client, "M1")):
        assert numbers(client, h)["studying"]["total"] == 4
    for h in (web(client, "M2"), web(client, "L2"), auth(client, "T001", "teacher"), auth(client, "S001", "student")):
        assert client.get(f"{API}/reports", headers=h).status_code == 403
    assert client.get(f"{API}/reports").status_code == 401

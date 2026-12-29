"""Stage 14 part 3: the numbers of the page Results and of the tab Admission in Reports. Never a name."""
from datetime import date

import pytest

from app.models import Applicant
from tests.conftest import auth, make_user
from tests.test_access_levels import boss, founder, manager, web  # noqa: F401  (fixtures)
from tests.test_applications import folder  # noqa: F401  (fixture)
from tests.test_changes import API, ok
from tests.test_inquiries import day, ram, sarita  # noqa: F401  (fixtures)
from tests.test_new_students import make, nita, place  # noqa: F401  (fixtures)

URL = f"{API}/reports/admission"


def add(db, world, status="asked", n=1, session="planned", program=None, **more) -> list[Applicant]:
    chosen = getattr(world, session).id if session else None
    out = [Applicant(full_name=f"Secret Name {i}", phone=f"98{i:08}", phone_key=f"98{i:08}", program_id=(program or world.bit).id,
                     academic_session_id=chosen, status=status, asked_on=date(2027, 1, 10), details={}, created_by=world.admin.id, **more) for i in range(n)]
    db.add_all(out)
    db.commit()
    return out


@pytest.fixture
def college(client, db, world, admin_headers, nita):  # noqa: F811
    """Mar-Apr 2027: 20 asked, 9 applied, 6 accepted, 3 enrolled. Two of the current session, one without a session."""
    add(db, world, n=5, gender="Female", province="Bagmati", district="Kathmandu", next_call=date(2027, 1, 20))
    add(db, world, n=2, gender="Male", province="Bagmati", district="Lalitpur", next_call=date(2027, 1, 25))
    add(db, world, "not_coming", n=3, left_why="too_far")
    add(db, world, "not_coming", n=1, left_why="other", left_text="Secret reason")
    add(db, world, "applied", n=2, gender="Female", province="Gandaki", district="Kaski")
    add(db, world, "refused", n=1, program=world.mba, gender="Other")
    a = add(db, world, "accepted", n=6, gender="Male", province="Bagmati", district="Kathmandu")
    add(db, world, "accepted", n=2, session="current")
    add(db, world, n=1, session=None)
    ok(client.post(f"{API}/new-students/section", headers=admin_headers, json={"applicant_ids": [x.id for x in a[:4]], "section_id": world.sec_m.id}))
    db.expire_all()
    students = [db.get(Applicant, x.id).student_id for x in a[:3]]
    ok(make(client, nita, *[(s, f"S01{i}") for i, s in enumerate(students)]))


def steps(x) -> tuple:
    return x["asked"], x["applied"], x["accepted"], x["enrolled"]


def test_the_four_steps(client, world, college, admin_headers):
    r = ok(client.get(URL, headers=admin_headers)).json()
    assert r["session_id"] == world.planned.id  # the session that people apply for now
    assert [(s["name"], steps(s)) for s in r["by_session"]] == [
        ("Nov-Dec 2026", (0, 0, 0, 0)), ("Jan-Feb 2027", (2, 2, 2, 0)), ("Mar-Apr 2027", (20, 9, 6, 3))]
    assert [(p["code"], steps(p)) for p in r["by_program"]] == [("BIT", (19, 8, 6, 3)), ("MBA", (1, 1, 0, 0))]
    assert r["genders"] == {"women": 7, "men": 8, "other": 1, "unknown": 4} and r["no_session"] == 1
    shown = [(p["name"], p["count"], [(x["name"], x["count"]) for x in p["places"]]) for p in r["provinces"] if p["count"]]
    assert shown == [("Bagmati", 13, [("Kathmandu", 11), ("Lalitpur", 2)]), ("Gandaki", 2, [("Kaski", 2)]),
                     (shown[2][0], 5, shown[2][2])] and r["provinces"][-1]["kind"] == "unknown"
    assert [(w["why"], w["count"]) for w in r["not_coming"]] == [("too_far", 3), ("other", 1)]
    assert r["waiting"] == {"calls": 5, "applications": 2, "sections": 4, "logins": 1}


def test_choosing_a_session_and_a_program(client, world, college, admin_headers):
    r = ok(client.get(URL, headers=admin_headers, params={"session_id": world.current.id})).json()
    assert [s["name"] for s in r["by_session"]] == ["Nov-Dec 2026", "Jan-Feb 2027"] and steps(r["by_session"][-1]) == (2, 2, 2, 0)
    r = ok(client.get(URL, headers=admin_headers, params={"program_id": world.mba.id})).json()
    assert steps(r["by_session"][-1]) == (1, 1, 0, 0) and [p["code"] for p in r["by_program"]] == ["MBA"]
    assert r["waiting"] == {"calls": 0, "applications": 0, "sections": 0, "logins": 0}
    for wrong in ({"session_id": 9999}, {"program_id": 9999}):
        assert client.get(URL, headers=admin_headers, params=wrong).status_code == 404


def test_an_empty_college(client, world, admin_headers):
    r = ok(client.get(URL, headers=admin_headers)).json()
    assert all(steps(s) == (0, 0, 0, 0) for s in r["by_session"] + r["by_program"]) and r["not_coming"] == []


def test_results_for_the_departments(client, world, college, sarita, ram, boss, nita, admin_headers):  # noqa: F811
    for h in (sarita, ram, boss):
        r = ok(client.get(f"{API}/applicants/results", headers=h)).json()
        assert [(x["session"], x["program"], steps(x)) for x in r] == [
            ("Mar-Apr 2027", "BIT", (19, 8, 6, 3)), ("Mar-Apr 2027", "MBA", (1, 1, 0, 0)),
            ("Jan-Feb 2027", "BIT", (2, 2, 2, 0)), (None, "BIT", (1, 0, 0, 0))]
    for h in (nita, admin_headers):
        assert client.get(f"{API}/applicants/results", headers=h).status_code == 403


def test_only_numbers_and_only_for_who_sees_reports(client, db, world, college, admin_headers, boss, sarita):  # noqa: F811
    text = client.get(URL, headers=admin_headers).text
    assert "Secret" not in text and "98000" not in text
    make_user(db, "staff", "L1", levels=("numbers",))
    make_user(db, "staff", "L2", levels=("records",))
    see = [client.get(API + "/reports", headers=h).status_code for h in (web(client, "L1"), web(client, "L2"), boss, sarita)]
    assert see == [client.get(URL, headers=h).status_code for h in (web(client, "L1"), web(client, "L2"), boss, sarita)]
    assert see[0] == see[2] == 200 and see[3] == 403
    for h in (auth(client, "T001", "teacher"), auth(client, "S001", "student")):
        assert client.get(URL, headers=h).status_code == 403

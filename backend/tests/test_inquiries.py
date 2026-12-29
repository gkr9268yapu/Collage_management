"""Stage 14 part 1: who asked about the college, the calls, and the way to admission."""
from datetime import date

import pytest

from app.models import Applicant
from app.services import attendance as attendance_svc
from tests.conftest import make_user
from tests.test_access_levels import boss, founder, web  # noqa: F401  (fixtures)
from tests.test_changes import API, detail, last, ok, revert

IN = f"{API}/inquiries"


@pytest.fixture
def day(monkeypatch):
    """A clock that the test moves."""
    now = {"day": date(2027, 1, 20)}
    monkeypatch.setattr(attendance_svc, "today", lambda: now["day"])
    return now


@pytest.fixture
def sarita(client, db, world, day):
    make_user(db, "staff", "Q1", levels=("inquiry",), full_name="Sarita Inquiry")
    return web(client, "Q1")


@pytest.fixture
def ram(client, db, world, day):
    make_user(db, "staff", "D1", levels=("admission",), full_name="Ram Admission")
    return web(client, "D1")


def ask(client, h, world, name="Asha Rai", phone="9841000111", **more):
    return client.post(IN, headers=h, json={"full_name": name, "phone": phone, "program_id": world.bit.id, **more})


def lists(client, h, **choose) -> dict:
    return ok(client.get(IN, headers=h, params=choose)).json()


def names(client, h, show, **choose) -> list[str]:
    r = ok(client.get(IN, headers=h, params={"show": show, **choose}))
    assert r.headers["X-Total-Count"] == str(r.json()["total"])
    return [x["full_name"] for x in r.json()["inquiries"]]


def do(client, h, who, what, method="POST", **body):
    return client.request(method, f"{IN}/{who if isinstance(who, int) else who['id']}/{what}".rstrip("/"), headers=h, json=body)


def test_only_name_phone_and_program_are_needed(client, world, sarita):
    a = ok(ask(client, sarita, world)).json()
    assert (a["full_name"], a["program"], a["status"], a["asked_on"], a["next_call"], a["how"], a["notes"]) == (
        "Asha Rai", "BIT", "asked", "2027-01-20", None, None, [])
    for gone in ("full_name", "phone", "program_id"):
        body = {"full_name": "X", "phone": "9841000112", "program_id": world.bit.id}
        body.pop(gone)
        assert client.post(IN, headers=sarita, json=body).status_code == 422
    assert ask(client, sarita, world, phone="none yet").status_code == 422
    assert ask(client, sarita, world, program_id=999).status_code == 422


def test_everything_that_can_be_filled_in(client, world, sarita):
    a = ok(ask(client, sarita, world, gender="female", province="bagmati", district="KATHMANDU", how="college", wish="Morning classes",
               academic_session_id=world.planned.id, note="Asked about the price", next_call="2027-01-22")).json()
    assert (a["gender"], a["province"], a["district"], a["place"], a["session"], a["wish"], a["next_call"]) == (
        "Female", "Bagmati", "Kathmandu", "Kathmandu, Bagmati", "Mar-Apr 2027", "Morning classes", "2027-01-22")
    assert [(n["text"], n["by"]) for n in a["notes"]] == [("Asked about the price", "Sarita Inquiry")]
    assert ask(client, sarita, world, phone="9841000112", province="Bagmati", district="Kaski").status_code == 422  # Kaski is in Gandaki
    assert "not over" in ask(client, sarita, world, phone="9841000112", academic_session_id=world.completed.id).json()["detail"]
    assert "over already" in ask(client, sarita, world, phone="9841000112", next_call="2027-01-19").json()["detail"]


def test_the_same_phone_twice_warns_and_can_still_be_saved(client, world, sarita):
    ok(ask(client, sarita, world))
    r = ask(client, sarita, world, "Maya Rai", "+977 984-1000111")
    assert r.status_code == 409 and r.json()["detail"] == "Asha Rai (BIT) has the same phone number"
    b = ok(ask(client, sarita, world, "Maya Rai", "+977 984-1000111", same_phone_ok=True)).json()
    # correcting something else does not ask again
    ok(do(client, sarita, b, "", "PUT", full_name="Maya K. Rai", phone="+977 984-1000111", program_id=world.bit.id))
    assert names(client, sarita, "all", search="9841000111") == ["Maya K. Rai", "Asha Rai"] and names(client, sarita, "all", search="asha") == ["Asha Rai"]


def test_the_three_lists(client, world, sarita, day):
    a = ok(ask(client, sarita, world, "Today", "9841000001", next_call="2027-01-20")).json()
    ok(ask(client, sarita, world, "Later", "9841000002", next_call="2027-01-25"))
    ok(ask(client, sarita, world, "No day", "9841000003"))
    assert names(client, sarita, "today") == ["Today"]
    assert names(client, sarita, "later") == ["Later", "No day"]  # nobody is forgotten
    assert names(client, sarita, "all") == ["No day", "Later", "Today"]
    day["day"] = date(2027, 1, 26)
    assert names(client, sarita, "today") == ["Today", "Later"]  # the one who waits longest first
    ok(do(client, sarita, a, "notes", text="Will think about it", next_call="2027-01-30"))
    x = lists(client, sarita)
    assert (x["today"], x["call_today"], x["later"], x["all"], x["total"]) == ("2027-01-26", 1, 2, 3, 1)


def test_a_note_and_the_next_day(client, world, sarita, day):
    a = ok(ask(client, sarita, world, next_call="2027-01-20")).json()
    a = ok(do(client, sarita, a, "notes", text="Father wants to visit first", next_call="2027-01-23")).json()
    assert a["next_call"] == "2027-01-23" and [n["text"] for n in a["notes"]] == ["Father wants to visit first"]
    assert do(client, sarita, a, "notes", text="", next_call="2027-01-23").status_code == 422  # nothing to save
    assert do(client, sarita, a, "notes", text="x", next_call="2027-01-01").status_code == 422
    assert ok(do(client, sarita, a, "notes", text=None, next_call=None)).json()["next_call"] is None  # only the day
    note = a["notes"][0]["id"]
    a = ok(do(client, sarita, a, f"notes/{note}", "PUT", text="Father visits on Friday")).json()
    assert a["notes"][0]["text"] == "Father visits on Friday"
    assert ok(do(client, sarita, a, f"notes/{note}", "DELETE")).json()["notes"] == []
    b = ok(ask(client, sarita, world, "Other", "9841000009", note="mine")).json()
    assert do(client, sarita, a, f"notes/{b['notes'][0]['id']}", "PUT", text="x").status_code == 404  # the note of another person


def test_not_coming_and_open_again(client, world, sarita):
    a = ok(ask(client, sarita, world, next_call="2027-01-22")).json()
    assert do(client, sarita, a, "not-coming", why="other").status_code == 422
    assert do(client, sarita, a, "not-coming", why="no idea").status_code == 422
    a = ok(do(client, sarita, a, "not-coming", why="other", text="Goes abroad")).json()
    assert (a["status"], a["left_why"], a["left_text"], a["next_call"]) == ("not_coming", "other", "Goes abroad", None)
    for closed in ("send", "notes", "not-coming"):
        assert do(client, sarita, a, closed, why="too_far", next_call=None).status_code in (409, 422)
    assert names(client, sarita, "today") == names(client, sarita, "later") == [] and names(client, sarita, "all") == ["Asha Rai"]
    a = ok(do(client, sarita, a, "open-again")).json()
    assert (a["status"], a["left_why"], a["left_text"], a["next_call"]) == ("asked", None, None, "2027-01-20")
    assert do(client, sarita, a, "open-again").status_code == 409


def test_send_to_admission_and_take_it_back(client, world, sarita, ram):
    a = ok(ask(client, sarita, world, note="Good marks")).json()
    a = ok(do(client, sarita, a, "send")).json()
    assert (a["status"], a["can_take_back"], a["can_delete"]) == ("applied", True, False)
    there = ok(client.get(f"{API}/applications/{a['id']}", headers=ram)).json()
    assert (there["full_name"], there["phone"], [n["text"] for n in there["notes"]]) == ("Asha Rai", "9841000111", ["Good marks"])
    for closed in ("send", "open-again"):
        assert "with admission now" in do(client, sarita, a, closed).json()["detail"]
    assert do(client, sarita, a, "", "DELETE").status_code == 409
    ok(do(client, sarita, a, f"notes/{a['notes'][0]['id']}", "PUT", text="Very good marks"))  # a mistake is still corrected
    a = ok(do(client, sarita, a, "take-back")).json()
    assert (a["status"], a["next_call"]) == ("asked", "2027-01-20")
    assert client.get(f"{API}/applications/{a['id']}", headers=ram).status_code == 404
    ok(do(client, sarita, a, "send"))
    ok(client.post(f"{API}/applications/{a['id']}/papers-asked", headers=ram, json={"asked": True}))  # admission has started
    r = do(client, sarita, a, "take-back")
    assert r.status_code == 409 and "has started" in r.json()["detail"]


def test_a_person_added_by_mistake_is_deleted(client, db, world, sarita, boss, day):  # noqa: F811
    a = ok(ask(client, sarita, world, note="wrong")).json()
    assert do(client, sarita, a, "", "DELETE").status_code == 204
    assert lists(client, sarita)["all"] == 0
    c = last(client, boss)
    assert c["title"] == "Deleted the inquiry of Asha Rai"
    ok(revert(client, boss, c["id"]))
    assert ok(client.get(f"{IN}/{a['id']}", headers=sarita)).json()["notes"][0]["text"] == "wrong"  # with the notes


def test_the_numbers_on_top(client, world, sarita, ram):
    people = [ok(ask(client, sarita, world, f"P{i}", f"98410000{i}0", academic_session_id=world.planned.id if i < 4 else None)).json()
              for i in range(6)]
    ok(do(client, sarita, people[0], "send"))
    ok(do(client, sarita, people[1], "send"))
    ok(client.post(f"{API}/applications/{people[1]['id']}/refuse", headers=ram, json={"reason": "Too few marks"}))
    ok(do(client, sarita, people[2], "not-coming", why="too_far"))
    s = lists(client, sarita, session_id=world.planned.id)["steps"]
    assert (s["asked"], s["open"], s["not_coming"], s["applied"], s["waiting"], s["refused"], s["accepted"], s["direct"]) == (4, 1, 1, 2, 1, 1, 0, 0)
    assert lists(client, sarita)["steps"]["asked"] == 6 and lists(client, sarita, program_id=world.mba.id)["steps"]["asked"] == 0


def test_somebody_who_came_directly_is_not_an_inquiry(client, world, sarita, ram):
    a = ok(client.post(f"{API}/applications", headers=ram, json={"full_name": "Direct", "phone": "9841000555", "program_id": world.bit.id})).json()
    assert client.get(f"{IN}/{a['id']}", headers=sarita).status_code == 404 and names(client, sarita, "all") == []
    assert do(client, sarita, a, "take-back").status_code == 404


def test_the_founder_only_looks(client, world, sarita, boss):  # noqa: F811
    a = ok(ask(client, sarita, world)).json()
    assert lists(client, boss, show="all")["total"] == 1 and ok(client.get(f"{IN}/{a['id']}", headers=boss)).json()["full_name"] == "Asha Rai"
    r = ask(client, boss, world, phone="9841000999")
    assert r.status_code == 403 and r.json()["detail"] == "You can only look here"


def test_everything_is_in_the_change_history(client, db, world, sarita, boss):  # noqa: F811
    a = ok(ask(client, sarita, world, next_call="2027-01-22")).json()

    def title():
        return last(client, boss)["title"]
    assert title() == "Added the inquiry of Asha Rai"
    ok(do(client, sarita, a, "", "PUT", full_name="Asha R. Rai", phone="9841000111", program_id=world.bit.id))
    assert title() == "Changed the inquiry of Asha R. Rai"
    a = ok(do(client, sarita, a, "notes", text="First text", next_call="2027-01-25")).json()
    assert title() == "Wrote a note about Asha R. Rai"
    note = a["notes"][0]["id"]
    ok(do(client, sarita, a, f"notes/{note}", "PUT", text="Better text"))
    c = last(client, boss)
    assert c["title"] == "Corrected a note about Asha R. Rai" and "First text" in str(detail(client, boss, c["id"]))  # the old text stays
    ok(do(client, sarita, a, "notes", next_call="2027-01-28"))
    assert title() == "Chose another day to call Asha R. Rai"
    ok(do(client, sarita, a, "not-coming", why="too_expensive"))
    c = last(client, boss)
    assert c["title"] == "Marked Asha R. Rai as not coming" and "Too expensive" in str(detail(client, boss, c["id"]))
    ok(revert(client, boss, c["id"]))
    db.rollback()
    x = db.get(Applicant, a["id"])
    assert (x.status, x.left_why, x.next_call) == ("asked", None, date(2027, 1, 28))
    ok(do(client, sarita, a, "send"))
    assert title() == "Sent Asha R. Rai to admission"

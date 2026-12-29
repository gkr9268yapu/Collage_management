"""Stage 14 parts 2 and 3: the admin chooses the section, Enrollment makes the ID and the login, and coming back."""
from datetime import date

import pytest
from sqlalchemy import select

from app.models import (
    Applicant,
    Enrollment,
    Notification,
    StudentProfile,
    StudentStatus,
    User,
)
from tests.conftest import PASSWORD, auth, make_user
from tests.test_access_levels import boss, founder, web  # noqa: F401  (fixtures)
from tests.test_applications import accepted, act, all_right, change, come, folder, get  # noqa: F401  (fixtures)
from tests.test_changes import ADMIN, API, detail, last, ok, picture, revert
from tests.test_inquiries import day, ram  # noqa: F401  (fixtures)

NEW, LOG = f"{API}/new-students", f"{API}/student-logins"
NO_ID = "No ID yet"


@pytest.fixture
def nita(client, db, world, day):  # noqa: F811
    make_user(db, "staff", "E1", levels=("enrollment",), full_name="Nita Enrollment")
    return web(client, "E1")


def place(client, h, section, *people, **more):
    ids = {"applicant_ids": [p["id"] for p in people if isinstance(p, dict)], "student_ids": [p.id for p in people if isinstance(p, User)]}
    return client.post(f"{NEW}/section", headers=h, json={**ids, "section_id": section.id, **more})


def new(client, h) -> dict:
    r = ok(client.get(NEW, headers=h))
    assert r.headers["X-Total-Count"] == str(len(r.json()["students"]))
    return r.json()


def names(client, h) -> list[str]:
    return [s["full_name"] for s in new(client, h)["students"]]


def logins(client, h, show="waiting", **choose) -> dict:
    r = ok(client.get(LOG, headers=h, params={"show": show, **choose}))
    assert r.headers["X-Total-Count"] == str(r.json()["total"])
    return r.json()


def row(client, h, name, show="waiting") -> dict:
    return next(s for s in logins(client, h, show)["students"] if s["full_name"] == name)


def make(client, h, *who):
    return client.post(LOG, headers=h, json={"students": [{"id": i, "student_no": no} if no else {"id": i} for i, no in who]})


def login(client, no, password):
    return client.post(f"{API}/auth/login", json={"login_id": no, "password": password})


def student_id(db, a) -> int:
    db.rollback()
    return db.get(Applicant, a["id"]).student_id


def roster(client, h, offering, on="2027-01-20") -> dict:
    r = ok(client.get(f"{API}/offerings/{offering.id}/attendance/day", headers=h, params={"date": on})).json()
    return {s["full_name"]: (s["student_no"], s["status"]) for s in r["students"]}


def take(client, h, offering, on, **marks):
    return client.put(f"{API}/offerings/{offering.id}/attendance/day", headers=h, json={
        "date": on, "records": [{"student_id": int(k[1:]), "status": v} for k, v in marks.items()]})


# ---------- the list and the section ----------
def test_accepted_people_wait_by_program(client, db, world, ram, admin_headers):  # noqa: F811
    accepted(client, ram, world, wish="Morning", academic_session_id=world.planned.id)
    accepted(client, ram, world, "Mira MBA", "9841000223", program_id=world.mba.id)
    come(client, ram, world, "Still waiting", "9841000224")
    world.sec_n.seats = 40
    db.commit()
    p = new(client, admin_headers)
    assert [(x["code"], x["waiting"]) for x in p["programs"]] == [("BIT", 1), ("MBA", 1)]
    s = p["students"][0]
    assert (s["full_name"], s["wish"], s["session"], s["student_no"], s["phone"]) == ("Bikash Lama", "Morning", "Mar-Apr 2027", None, "9841000222")
    n = next(x for x in p["sections"] if x["name"] == "N")
    assert (n["students"], n["seats"], n["classes"]) == (2, 40, ["Jan-Feb 2027: Information Technology", "Mar-Apr 2027: Information Technology"])


def test_the_section_makes_a_student_without_an_id(client, db, world, ram, admin_headers):  # noqa: F811
    a = come(client, ram, world)
    ok(change(client, ram, a, details={"date_of_birth": "2008-05-14", "guardian_name": "Hari Lama", "email": "bikash@example.com", "gender": "Male"}))
    all_right(client, ram, a)
    ok(act(client, ram, a, "accept"))
    r = ok(place(client, admin_headers, world.sec_n, a)).json()
    assert r == {"section": "BIT-N", "students": ["Bikash Lama"], "classes": ["Jan-Feb 2027: Information Technology", "Mar-Apr 2027: Information Technology"]}
    assert names(client, admin_headers) == []
    s = ok(client.get(f"{ADMIN}/students/{student_id(db, a)}", headers=admin_headers)).json()
    assert (s["student_no"], s["login_id"], s["no_login"], s["is_active"], s["section"]["name"], s["date_of_birth"], s["guardian_name"], s["email"], s["phone"]) == (
        NO_ID, NO_ID, True, False, "N", "2008-05-14", "Hari Lama", "bikash@example.com", "9841000222")
    raw = db.execute(select(User.__table__.c.login_id).where(User.id == s["id"], User.login_id.is_(None))).all()
    assert len(raw) == 1  # really empty in the database, so several students can wait
    assert ok(get_app(client, ram, a)).json()["is_student"]
    assert change(client, ram, a, wish="x").status_code == 409  # the record of the student counts now
    assert "in the list first" in act(client, ram, a, "undo", reason="oops").json()["detail"]


def get_app(client, h, a):
    return client.get(f"{API}/applications/{a['id']}", headers=h)


def test_who_applied_for_the_next_session_starts_there(client, db, world, ram, admin_headers):  # noqa: F811
    a = accepted(client, ram, world, academic_session_id=world.planned.id)
    assert ok(place(client, admin_headers, world.sec_n, a)).json()["classes"] == ["Mar-Apr 2027: Information Technology"]
    s = student_id(db, a)
    assert set(db.scalars(select(Enrollment.class_offering_id).where(Enrollment.student_id == s))) == {world.it_n_planned.id}


def test_a_section_of_the_right_program(client, db, world, ram, admin_headers):  # noqa: F811
    a, b = accepted(client, ram, world), accepted(client, ram, world, "Mira MBA", "9841000223", program_id=world.mba.id)
    before = picture(db)
    r = place(client, admin_headers, world.sec_n, a, b)
    assert r.status_code == 422 and "Mira MBA wants to study MBA" in r.json()["detail"]
    assert picture(db) == before  # all or nobody
    assert place(client, admin_headers, world.sec_n).status_code == 422
    world.sec_n.is_active = False
    db.commit()
    assert place(client, admin_headers, world.sec_n, a).status_code == 422
    ok(place(client, admin_headers, world.sec_m, a))
    assert place(client, admin_headers, world.sec_m, a).status_code == 409  # twice


def test_an_email_that_somebody_else_has(client, db, world, ram, admin_headers):  # noqa: F811
    world.student1.email = "same@example.com"
    db.merge(world.student1)
    db.commit()
    a = accepted(client, ram, world)
    ok(change(client, ram, a, details={"email": "same@example.com"}))
    r = place(client, admin_headers, world.sec_n, a)
    assert r.status_code == 409 and "belongs to another account" in r.json()["detail"]


def test_a_full_section_warns_and_the_admin_decides(client, db, world, ram, admin_headers):  # noqa: F811
    r = client.put(f"{ADMIN}/sections/{world.sec_n.id}", headers=admin_headers, json={"seats": 3})
    assert ok(r).json()["seats"] == 3 and client.put(f"{ADMIN}/sections/{world.sec_n.id}", headers=admin_headers, json={"seats": 0}).status_code == 422
    a, b = accepted(client, ram, world), accepted(client, ram, world, "Chandra Gurung", "9841000223")
    r = place(client, admin_headers, world.sec_n, a, b)  # two students are there
    assert r.status_code == 409 and r.json()["detail"] == "Section N has 3 seats and 2 students. With these 2 it has 4"
    ok(place(client, admin_headers, world.sec_n, a))  # exactly full is fine
    assert place(client, admin_headers, world.sec_n, b).status_code == 409
    ok(place(client, admin_headers, world.sec_n, b, full_ok=True))
    ok(client.put(f"{ADMIN}/sections/{world.sec_n.id}", headers=admin_headers, json={"seats": None}))  # no limit


def test_enrollment_hears_about_it(client, db, world, ram, admin_headers, nita):  # noqa: F811
    ok(place(client, admin_headers, world.sec_n, accepted(client, ram, world), accepted(client, ram, world, "Chandra Gurung", "9841000223")))
    db.rollback()
    n = db.scalars(select(Notification).where(Notification.data.contains("new_login"))).all()
    assert [(x.title, x.body) for x in n] == [("2 new students need a login", "BIT-N: Bikash Lama, Chandra Gurung")]
    ok(client.post(f"{API}/me/notifications/opened", headers=nita, json={"page": "logins"}))
    assert ok(client.get(f"{API}/me/notifications/unread", headers=nita)).json()["unread"] == 0


# ---------- before the login exists (2.5) ----------
def test_2_5_attendance_before_the_id(client, db, world, ram, admin_headers, nita):  # noqa: F811
    a, b = accepted(client, ram, world), accepted(client, ram, world, "Chandra Gurung", "9841000223")
    ok(place(client, admin_headers, world.sec_n, a, b))
    t, i, j = auth(client, "T001", "teacher"), student_id(db, a), student_id(db, b)
    assert roster(client, t, world.it_n) == {"student S001": ("S001", None), "Bikash Lama": (NO_ID, None), "Chandra Gurung": (NO_ID, None)}
    assert list(roster(client, t, world.it_n))[0] == "student S001"  # who has an ID first
    ok(take(client, t, world.it_n, "2027-01-20", **{f"s{world.student1.id}": "P", f"s{i}": "P", f"s{j}": "LP"}))
    assert ok(client.get(f"{API}/students/{i}", headers=t)).json()["student"]["student_no"] == NO_ID
    assert ok(client.get(f"{API}/search", headers=admin_headers, params={"q": "Bikash"})).json()["hits"][0]["subtitle"] == "No ID yet · BIT · no login yet"
    ok(make(client, nita, (i, "S010")))
    assert roster(client, t, world.it_n)["Bikash Lama"] == ("S010", "P")  # the attendance stays with the student


def test_nobody_logs_in_without_a_login(client, db, world, ram, admin_headers, nita):  # noqa: F811
    a = accepted(client, ram, world)
    ok(place(client, admin_headers, world.sec_n, a))
    i = student_id(db, a)
    for no in (NO_ID, "None", ""):
        assert login(client, no, "!").status_code in (401, 422)
    assert client.patch(f"{ADMIN}/users/{i}/active", headers=admin_headers, json={"is_active": True}).status_code == 409
    assert client.post(f"{ADMIN}/users/{i}/reset-password", headers=admin_headers).status_code == 409
    assert client.put(f"{ADMIN}/students/{i}", headers=admin_headers, json={"student_no": "S010"}).status_code == 409
    ok(client.put(f"{ADMIN}/students/{i}", headers=admin_headers, json={"phone": "9800000001"}))  # the rest can be changed
    r = client.delete(f"{ADMIN}/students/{i}", headers=admin_headers)
    assert r.status_code == 409 and "New students" in r.json()["detail"]
    assert NO_ID not in [x["login_id"] for x in ok(client.get(f"{ADMIN}/students", headers=admin_headers, params={"show": "login_off"})).json()]


# ---------- the way back of the section ----------
def test_put_back_until_attendance_is_taken(client, db, world, ram, admin_headers, day):  # noqa: F811
    a, b = accepted(client, ram, world), accepted(client, ram, world, "Chandra Gurung", "9841000223")
    before = picture(db)
    ok(place(client, admin_headers, world.sec_m, a))
    assert [(p["full_name"], p["section"], p["stays"]) for p in new(client, admin_headers)["placed"]] == [("Bikash Lama", "M", None)]
    assert client.post(f"{NEW}/{student_id(db, a)}/put-back", headers=admin_headers).status_code == 204
    assert picture(db) == before and names(client, admin_headers) == ["Bikash Lama", "Chandra Gurung"]  # exactly as before
    assert last(client, admin_headers)["title"] == f"Put Bikash Lama ({NO_ID}) back in the list New students"
    ok(place(client, admin_headers, world.sec_n, a, b))
    i = student_id(db, a)
    ok(take(client, auth(client, "T001", "teacher"), world.it_n, "2027-01-20", **{f"s{i}": "A"}))
    r = client.post(f"{NEW}/{i}/put-back", headers=admin_headers)
    assert r.status_code == 409 and "Attendance was taken" in r.json()["detail"]
    stays = {p["full_name"]: p["stays"] for p in new(client, admin_headers)["placed"]}
    assert stays["Bikash Lama"] and stays["Chandra Gurung"] is None


def test_put_back_only_without_a_login(client, db, world, ram, admin_headers, nita):  # noqa: F811
    a = accepted(client, ram, world)
    ok(place(client, admin_headers, world.sec_n, a))
    i = student_id(db, a)
    ok(make(client, nita, (i, "S010")))
    assert client.post(f"{NEW}/{i}/put-back", headers=admin_headers).status_code == 409
    assert client.post(f"{NEW}/{world.student1.id}/put-back", headers=admin_headers).status_code == 404
    ok_empty(client.post(f"{LOG}/{i}/close", headers=nita))
    ok_empty(client.post(f"{NEW}/{i}/put-back", headers=admin_headers))
    assert names(client, admin_headers) == ["Bikash Lama"]


def ok_empty(r):
    assert r.status_code == 204, r.text


# ---------- Enrollment ----------
def test_the_accounts_office_is_only_a_tick(client, db, world, ram, admin_headers, nita):  # noqa: F811
    a, b = accepted(client, ram, world), accepted(client, ram, world, "Chandra Gurung", "9841000223")
    ok(place(client, admin_headers, world.sec_n, a, b))
    i, j = student_id(db, a), student_id(db, b)
    ok_empty(client.put(f"{LOG}/{i}/accounts", headers=nita, json={"confirmed": True}))
    x = row(client, nita, "Bikash Lama")
    assert (x["accounts_by"], x["accounts_at"] is not None, x["student_no"], x["section"], x["classes_start"]) == ("Nita Enrollment", True, None, "N", "2027-01-04")
    assert last_title(client, db, world) == f"Ticked: the accounts office confirmed Bikash Lama ({NO_ID})"
    ok_empty(client.put(f"{LOG}/{i}/accounts", headers=nita, json={"confirmed": False}))
    assert row(client, nita, "Bikash Lama")["accounts_at"] is None
    ok(make(client, nita, (j, "S011")))  # without the tick: a warning on the page, but possible, and it is saved who did it
    d = row(client, nita, "Chandra Gurung", "done")
    assert (d["accounts_at"], d["made_by"], d["student_no"], d["logged_in"]) == (None, "Nita Enrollment", "S011", False)
    assert client.put(f"{LOG}/{j}/accounts", headers=nita, json={"confirmed": True}).status_code == 409


def last_title(client, db, world) -> str:
    if db.scalar(select(User.id).where(User.login_id == "F1")) is None:
        make_user(db, "staff", "F1", levels=("founder",))
    return last(client, web(client, "F1"))["title"]


def test_the_id_and_the_first_password(client, db, world, ram, admin_headers, nita):  # noqa: F811
    a, b = accepted(client, ram, world), accepted(client, ram, world, "Chandra Gurung", "9841000223")
    ok(place(client, admin_headers, world.sec_n, a, b))
    i, j = student_id(db, a), student_id(db, b)
    assert make(client, nita, (i, None)).status_code == 422  # no ID typed
    assert make(client, nita, (i, "S010"), (j, "s010")).status_code == 422  # the same one twice
    assert make(client, nita, (i, "S010"), (i, "S011")).status_code == 422
    assert make(client, nita, (i, "No ID")).status_code == 422  # spaces
    for taken in ("S001", "s001", "T001"):
        r = make(client, nita, (j, "S012"), (i, taken))
        assert r.status_code == 409 and "belongs to" in r.json()["detail"]
    assert logins(client, nita)["waiting"] == 2  # all or nobody
    made = ok(make(client, nita, (i, "S010"), (j, "S011"))).json()
    assert [(m["login_id"], m["full_name"]) for m in made] == [("S010", "Bikash Lama"), ("S011", "Chandra Gurung")]
    r = login(client, "S010", made[0]["temporary_password"])
    assert ok(r).json()["user"]["must_change_password"] and login(client, "S010", "wrong").status_code == 401
    assert make(client, nita, (i, "S020")).status_code == 409  # has one already
    x = logins(client, nita)
    assert (x["waiting"], x["students"]) == (0, []) and x["done"] == 6  # with the four of before
    assert last_title(client, db, world) == "Made the login of 2 students"


def test_the_next_free_number(client, db, world, nita):
    def nxt():
        return logins(client, nita)["next_no"]
    assert nxt() == "M002"  # the newest student is M001
    make_user(db, "student", "115472", program=world.bit)
    make_user(db, "teacher", "115480")  # IDs are unique for everybody
    assert nxt() == "115481"
    make_user(db, "student", "BIT-2026-09", program=world.bit)
    assert nxt() == "BIT-2026-10"
    make_user(db, "student", "BIT-2026-99", program=world.bit)
    assert nxt() == "BIT-2026-100"
    make_user(db, "student", "ASHA", program=world.bit)
    assert nxt() is None


def test_correct_the_id_until_the_first_login(client, db, world, ram, admin_headers, nita):  # noqa: F811
    a = accepted(client, ram, world)
    ok(place(client, admin_headers, world.sec_n, a))
    i = student_id(db, a)
    url = f"{LOG}/{i}/student-no"
    assert client.put(url, headers=nita, json={"student_no": "S010"}).status_code == 409  # no ID yet
    password = ok(make(client, nita, (i, "S010"))).json()[0]["temporary_password"]
    assert client.put(url, headers=nita, json={"student_no": "S001"}).status_code == 409
    ok_empty(client.put(url, headers=nita, json={"student_no": "S011"}))
    ok(login(client, "S011", password))
    r = client.put(url, headers=nita, json={"student_no": "S012"})
    assert r.status_code == 409 and "Only the admin" in r.json()["detail"]
    ok(client.put(f"{ADMIN}/students/{i}", headers=admin_headers, json={"student_no": "S012"}))


def test_a_new_first_password_and_closing(client, db, world, ram, admin_headers, nita):  # noqa: F811
    a = accepted(client, ram, world)
    ok(place(client, admin_headers, world.sec_n, a))
    i = student_id(db, a)
    old = ok(make(client, nita, (i, "S010"))).json()[0]["temporary_password"]
    fresh = ok(client.post(f"{LOG}/{i}/password", headers=nita)).json()["temporary_password"]
    assert login(client, "S010", old).status_code == 401
    ok_empty(client.post(f"{LOG}/{i}/close", headers=nita))
    r = login(client, "S010", fresh)
    assert r.status_code in (401, 403)
    x = row(client, nita, "Bikash Lama")
    assert (x["student_no"], x["made_at"], logins(client, nita)["waiting"]) == ("S010", None, 1)
    assert client.post(f"{LOG}/{i}/password", headers=nita).status_code == 409
    assert make(client, nita, (i, "S099")).status_code == 409  # keeps the ID
    again = ok(make(client, nita, (i, None))).json()[0]
    assert again["login_id"] == "S010" and login(client, "S010", fresh).status_code == 401
    ok(login(client, "S010", again["temporary_password"]))
    for closed in ("close", "password"):
        assert client.post(f"{LOG}/{i}/{closed}", headers=nita).status_code == 409
    # somebody who was imported and never logged in can get a new first password too
    ok(client.post(f"{ADMIN}/students", headers=admin_headers, json={"student_no": "S050", "full_name": "Old One", "program_id": world.bit.id}))
    old_one = row(client, nita, "Old One", "done")
    ok(client.post(f"{LOG}/{old_one['id']}/password", headers=nita))
    assert client.post(f"{LOG}/{world.student1.id}/password", headers=nita).status_code == 409  # has an own password


def test_the_lists_of_enrollment(client, db, world, ram, admin_headers, nita):  # noqa: F811
    ok(place(client, admin_headers, world.sec_n, accepted(client, ram, world)))
    ok(place(client, admin_headers, world.sec_x, accepted(client, ram, world, "Mira MBA", "9841000223", program_id=world.mba.id)))
    x = logins(client, nita, program_id=world.mba.id)
    assert ([s["full_name"] for s in x["students"]], x["total"], x["waiting"], x["done"], x["password_days"]) == (["Mira MBA"], 1, 2, 4, 7)
    assert [s["full_name"] for s in logins(client, nita, search="bika")["students"]] == ["Bikash Lama"]
    assert [s["student_no"] for s in logins(client, nita, "done", search="S00")["students"]] == ["S003", "S002", "S001"]


def test_enrollment_imports_old_students(client, world, nita):
    file = {"file": ("s.csv", b"student_no,full_name,program_code,section_name\nS100,Old Student,BIT,N\n", "text/csv")}
    assert ok(client.post(f"{LOG}/import", headers=nita, params={"preview": True}, files=file)).json()["created"][0]["temporary_password"] is None
    r = ok(client.post(f"{LOG}/import", headers=nita, files=file)).json()["created"][0]
    ok(login(client, "S100", r["temporary_password"]))
    assert len(ok(client.get(f"{LOG}/details", headers=nita)).json()) > 3


# ---------- coming back after dropping out (3.5) ----------
def drop(client, h, student, on="2027-01-15"):
    return ok(client.post(f"{ADMIN}/students/status", headers=h, json={"student_ids": [student.id], "status": "dropped_out", "on_date": on, "reason": "Moved"}))


def back(client, h, student, **more):
    return client.post(f"{ADMIN}/students/{student.id}/bring-back", headers=h, json={"reason": "Wants to study again", **more})


def test_3_5_who_dropped_out_goes_through_the_list(client, db, world, admin_headers, nita):
    t = auth(client, "T001", "teacher")
    ok(take(client, admin_headers, world.it_n, "2027-01-11", **{f"s{world.student1.id}": "P"}))
    drop(client, admin_headers, world.student1)
    assert back(client, admin_headers, world.student1, section_id=world.sec_m.id).status_code == 422
    r = ok(back(client, admin_headers, world.student1)).json()
    assert (r["study_status"], r["coming_back"]) == ("dropped_out", True)
    assert back(client, admin_headers, world.student1).status_code == 409  # waits already
    s = new(client, admin_headers)["students"]
    assert [(x["student_no"], x["full_name"], x["reason"], x["old_section"], x["applicant_id"]) for x in s] == [("S001", "student S001", "Wants to study again", "BIT-N", None)]
    assert place(client, admin_headers, world.sec_x, world.student1).status_code == 422  # MBA
    joined = ok(place(client, admin_headers, world.sec_n, world.student1)).json()
    assert joined["classes"] == ["Jan-Feb 2027: Information Technology", "Mar-Apr 2027: Information Technology"]
    assert login(client, "S001", PASSWORD).status_code == 403  # Enrollment opens the login
    x = row(client, nita, "student S001")
    assert (x["came_back"], x["student_no"]) == (True, "S001")
    assert make(client, nita, (world.student1.id, "S999")).status_code == 409  # the same ID
    p = ok(make(client, nita, (world.student1.id, None))).json()[0]
    assert p["login_id"] == "S001" and login(client, "S001", PASSWORD).status_code == 401
    ok(login(client, "S001", p["temporary_password"]))
    assert roster(client, t, world.it_n, "2027-01-11")["student S001"] == ("S001", "P")  # the record is still there
    s = ok(client.get(f"{ADMIN}/students/{world.student1.id}", headers=admin_headers)).json()
    assert (s["study_status"], s["no_login"], s["is_active"], s["coming_back"]) == ("studying", False, True, False)


@pytest.mark.parametrize("login_works", [True, False])
def test_3_5_the_ways_back(client, db, world, admin_headers, nita, login_works):
    ok(client.patch(f"{ADMIN}/users/{world.student1.id}/active", headers=admin_headers, json={"is_active": login_works}))
    drop(client, admin_headers, world.student1)
    before = picture(db)
    ok(back(client, admin_headers, world.student1))
    assert last(client, admin_headers)["title"] == "student S001 (S001) comes back: added to the list New students"
    ok_empty(client.delete(f"{NEW}/{world.student1.id}", headers=admin_headers))  # does not come back after all
    assert picture(db) == before and client.delete(f"{NEW}/{world.student1.id}", headers=admin_headers).status_code == 404
    ok(back(client, admin_headers, world.student1))
    waits = picture(db)
    ok(place(client, admin_headers, world.sec_m, world.student1))
    ok_empty(client.post(f"{NEW}/{world.student1.id}/put-back", headers=admin_headers))
    assert picture(db) == waits
    ok(place(client, admin_headers, world.sec_n, world.student1))  # the same section as before
    ok_empty(client.post(f"{NEW}/{world.student1.id}/put-back", headers=admin_headers))
    db.rollback()
    e = dict(db.execute(select(Enrollment.class_offering_id, Enrollment.status).where(Enrollment.student_id == world.student1.id)).all())
    assert e == {world.it_n_old.id: "active", world.it_n.id: "dropped"}


def test_a_study_break_needs_no_enrollment(client, db, world, admin_headers, nita, day):  # noqa: F811
    p = db.get(StudentProfile, world.student1.id)
    p.study_status = "on_break"
    db.add(StudentStatus(student_id=world.student1.id, status="on_break", on_date=date(2027, 1, 10), made_by=world.admin.id))
    db.commit()
    assert back(client, admin_headers, world.student1).status_code == 422  # the section, as before
    ok(back(client, admin_headers, world.student1, section_id=world.sec_n.id))
    ok(login(client, "S001", PASSWORD))
    assert logins(client, nita)["waiting"] == 0


# ---------- who may what ----------
def test_the_founder_only_looks(client, db, world, ram, admin_headers, nita, boss):  # noqa: F811
    a = accepted(client, ram, world)
    assert names(client, boss) == ["Bikash Lama"] and place(client, boss, world.sec_n, a).status_code == 403
    ok(place(client, admin_headers, world.sec_n, a))
    i = student_id(db, a)
    assert logins(client, boss)["waiting"] == 1
    r = make(client, boss, (i, "S010"))
    assert r.status_code == 403 and r.json()["detail"] == "You can only look here"
    for h in (admin_headers, ram):  # the admin does not make logins (2.3)
        assert client.get(LOG, headers=h).status_code == 403
    for h in (nita, ram):
        assert client.get(NEW, headers=h).status_code == 403


def test_the_change_history_sends_to_the_pages(client, db, world, ram, admin_headers, nita, boss):  # noqa: F811
    a = accepted(client, ram, world)
    accept = last(client, boss)
    ok(place(client, admin_headers, world.sec_n, a))
    placed = last(client, boss)
    assert placed["title"] == f"Chose the section of Bikash Lama ({NO_ID})" and NO_ID in str(detail(client, boss, placed["id"]))
    r = revert(client, boss, placed["id"])
    assert r.status_code == 409 and "New students" in r.json()["detail"]
    r = revert(client, boss, accept["id"])
    assert r.status_code == 409 and "The admin chose a section" in r.json()["detail"]
    ok(make(client, nita, (student_id(db, a), "S010")))
    made = last(client, boss)
    assert made["title"] == "Made the login of Bikash Lama (S010)"
    r = revert(client, boss, made["id"])
    assert r.status_code == 409 and "pages of Enrollment" in r.json()["detail"]
    text = str([detail(client, boss, c["id"]) for c in ok(client.get(f"{API}/changes", headers=boss)).json()])
    assert "password" not in text.lower() or "hash" not in text.lower()


def test_the_numbers_of_every_step(client, db, world, ram, admin_headers, nita):  # noqa: F811
    a, b = accepted(client, ram, world), accepted(client, ram, world, "Chandra Gurung", "9841000223")
    come(client, ram, world, "Waits", "9841000224")

    def steps():
        s = ok(client.get(f"{API}/applications", headers=ram)).json()["steps"]
        return s["accepted"], s["no_section"], s["no_login"], s["enrolled"]
    assert steps() == (2, 2, 0, 0)
    ok(place(client, admin_headers, world.sec_n, a, b))
    assert steps() == (2, 0, 2, 0)
    ok(make(client, nita, (student_id(db, a), "S010")))
    assert steps() == (2, 0, 1, 1)
    drop(client, admin_headers, db.get(User, student_id(db, a)), on="2027-01-20")
    assert steps() == (2, 0, 1, 1)  # was enrolled

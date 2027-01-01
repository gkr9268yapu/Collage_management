"""Stage 16 part 1: employees. Everybody and everything here is made up. "Today" is Wed 20 Jan 2027."""
from datetime import date

import pytest
from sqlalchemy import select

from app.models import ChangeLog, Employee, ManagementRight, Notification, Program, User
from app.services import attendance as attendance_service
from app.services import employees as svc
from tests.conftest import PASSWORD, auth, make_user
from tests.test_permission_table import web_headers

API = "/api/v1"


class Day:
    now = date(2027, 1, 20)


@pytest.fixture(autouse=True)
def day(monkeypatch) -> Day:
    d = Day()
    monkeypatch.setattr(attendance_service, "today", lambda: d.now)
    return d


def ok(r):
    assert r.status_code < 300, r.text
    return r.json() if r.content else None


def refused(r, code: int, text: str):
    assert r.status_code == code and text in r.text, r.text


@pytest.fixture
def hr(client, db, world) -> dict:
    world.hr = make_user(db, "staff", "H1", levels=("hr",), full_name="Hira Rai")
    return web_headers(client, "H1")


@pytest.fixture
def boss(client, db, world) -> dict:
    make_user(db, "staff", "F1", levels=("founder",), full_name="First Founder")
    return web_headers(client, "F1")


def manager(client, db, login: str, *rights: str) -> dict:
    u = make_user(db, "staff", login, levels=("management",), full_name=f"Manager {login}")
    db.add_all(ManagementRight(user_id=u.id, right_key=r) for r in rights)
    db.commit()
    return web_headers(client, login)


def add(client, h, name="Gita Lama", kind="other", **more):
    return client.post(f"{API}/employees", headers=h, json={"kind": kind, "full_name": name, **more})


def one(client, h, user_id):
    return ok(client.get(f"{API}/employees/{user_id}", headers=h))


def listed(client, h, **params):
    return ok(client.get(f"{API}/employees", headers=h, params=params))


def value(employee, key):
    return next(f["value"] for g in employee["details"] for f in g["fields"] if f["key"] == key)


def departments(client, h, *names):
    old = {d["name"]: d["id"] for d in ok(client.get(f"{API}/departments", headers=h))}
    return ok(client.put(f"{API}/departments", headers=h, json={"departments": [{"id": old.get(n), "name": n} for n in names]}))


# ---------- adding ----------
def test_hr_adds_a_guard_and_a_teacher(client, db, world, hr):
    office = departments(client, hr, "Security", "IT")
    new = ok(add(client, hr, position="Guard", department_id=office[0]["id"], part_time=False, weekdays=[7, 1, 1, 2], first_day="2026-12-01",
                 details={"gender": "Female", "phone": "9800000001", "national_id": "11-22", "pan": "334455", "contact_name": "Ram Lama"}))
    e = new["employee"]
    assert (e["login_id"], e["kind"], e["position"], e["department"], e["weekdays"], e["part_time"]) == ("E-1001", "other", "Guard", "Security", [1, 2, 7], False)
    assert (value(e, "pan"), value(e, "contact_name"), e["waits_for_login"], e["state"]) == ("334455", "Ram Lama", True, "working")
    assert "First day at the college" not in e["missing"] and "Date of birth" in e["missing"]
    user = db.get(User, e["id"])
    assert (user.role, user.levels) == ("staff", set())  # no access: only the founder or management gives it
    t = ok(add(client, hr, "Tara Sen", "teacher", program_id=world.bit.id, position="Lecturer"))["employee"]
    assert (t["login_id"], t["program"], t["position"], t["tabs"]) == ("T-1001", "BIT", "Lecturer", ["overview", "timetable", "times", "leave", "salary"])
    assert ok(add(client, hr, "Uma Sen", "teacher"))["employee"]["login_id"] == "T-1002"
    # the first password works, in the app too
    r = client.post(f"{API}/auth/login", json={"login_id": "E-1001", "password": new["temporary_password"]})
    assert ok(r)["user"]["must_change_password"] is True


@pytest.mark.parametrize(("more", "why"), [
    ({"department_id": 999}, "Department not found"),
    ({"program_id": 1}, "Only a teacher has a program"),
    ({"details": {"gender": "Tall"}}, "Gender"),
    ({"details": {"date_of_birth": "2030-01-01"}}, "Date of birth must be before today"),
    ({"details": {"salary": "5"}}, "salary is not a detail"),
    ({"paid_days": 1.3}, "0.5"),
])
def test_what_is_wrong_is_said_and_nothing_is_saved(client, db, world, hr, more, why):
    refused(add(client, hr, **more), 422, why)
    assert db.scalar(select(User.id).where(User.full_name == "Gita Lama")) is None


def test_an_email_belongs_to_one_person(client, world, hr):
    ok(add(client, hr, details={"email": "gita@example.com"}))
    refused(add(client, hr, "Other", details={"email": "GITA@example.com"}), 409, "already used")
    e = ok(add(client, hr, "Third"))["employee"]
    refused(client.patch(f"{API}/employees/{e['id']}", headers=hr, json={"details": {"email": "gita@example.com"}}), 409, "already used")


# ---------- who sees what ----------
def test_the_two_lists_the_filters_and_the_numbers(client, world, hr):
    it, guard = departments(client, hr, "IT", "Security")
    ok(add(client, hr, "Gita Lama", department_id=guard["id"], part_time=True))
    teachers = listed(client, hr, kind="teacher")
    assert [e["login_id"] for e in teachers["employees"]] == ["T001", "T002"]
    assert (teachers["teachers"], teachers["others"], teachers["total"], teachers["missing"]) == (2, 3, 2, 2)  # admin1, H1, Gita
    assert [e["full_name"] for e in listed(client, hr, kind="other", search="gita")["employees"]] == ["Gita Lama"]
    assert [e["full_name"] for e in listed(client, hr, department_id=guard["id"])["employees"]] == ["Gita Lama"]
    assert [e["full_name"] for e in listed(client, hr, part_time=True)["employees"]] == ["Gita Lama"]
    assert listed(client, hr, part_time=False)["total"] == 4  # not written yet counts as full time
    assert listed(client, hr, show="left")["total"] == 0


def test_the_admin_sees_only_teachers_and_no_private_numbers(client, db, world, hr, admin_headers):
    ok(client.patch(f"{API}/employees/{world.teacher1.id}", headers=hr, json={
        "paid_days": 15, "details": {"national_id": "11-22", "pan": "334455", "address": "Lalitpur"}}))
    page = listed(client, admin_headers)
    assert {e["kind"] for e in page["employees"]} == {"teacher"} and page["others"] == 0
    assert listed(client, admin_headers, kind="other")["employees"] == []
    e = one(client, admin_headers, world.teacher1.id)
    keys = {f["key"] for g in e["details"] for f in g["fields"]}
    assert "address" in keys and not keys & {"national_id", "pan"}
    assert not {"PAN", "National ID number"} & set(e["missing"])
    assert (e["paid_days"], e["tabs"], e["may_change"]) == (None, ["overview", "timetable"], False)
    assert client.get(f"{API}/employees/{world.hr.id}", headers=admin_headers).status_code == 404
    assert client.get(f"{API}/employees/{world.teacher1.id}/leave", headers=admin_headers).status_code == 403
    assert client.get(f"{API}/employees/{world.student1.id}", headers=hr).status_code == 404
    assert one(client, hr, world.teacher1.id)["paid_days"] == 15


def test_management_looks_with_the_tick_and_without_private_numbers(client, db, world, hr, boss):
    ok(client.patch(f"{API}/employees/{world.teacher1.id}", headers=hr, json={"details": {"pan": "334455"}}))
    see, blind = manager(client, db, "M1", "see_employees"), manager(client, db, "M2", "decide_leave")
    assert client.get(f"{API}/employees", headers=blind).status_code == 403
    e = one(client, see, world.teacher1.id)
    assert "334455" not in str(e) and e["may_change"] is False and e["tabs"][-1] == "leave"
    assert client.patch(f"{API}/employees/{world.teacher1.id}", headers=see, json={"position": "x"}).status_code == 403
    assert value(one(client, boss, world.teacher1.id), "pan") == "334455"
    refused(client.patch(f"{API}/employees/{world.teacher1.id}", headers=boss, json={"position": "x"}), 403, "only look")


def test_the_timetable_of_a_teacher(client, world, hr):
    week = ok(client.get(f"{API}/employees/{world.teacher1.id}/timetable", headers=hr))
    assert [c["offering_id"] for c in week["no_time"]] == [world.it_n.id]
    assert client.get(f"{API}/employees/{world.hr.id}/timetable", headers=hr).status_code == 404


# ---------- changing ----------
def test_hr_changes_details_and_the_history_can_revert_it(client, db, world, hr, boss):
    url = f"{API}/employees/{world.teacher1.id}"
    ok(client.patch(url, headers=hr, json={"position": "Lecturer", "first_day": "2025-01-01", "details": {"phone": "9811111111", "pan": "1"}}))
    e = ok(client.patch(url, headers=hr, json={"full_name": "New Name", "part_time": True, "details": {"phone": "", "pan": "2"}}))
    assert (e["full_name"], e["part_time"], e["phone"], value(e, "pan"), e["position"]) == ("New Name", True, None, "2", "Lecturer")
    line = ok(client.get(f"{API}/changes", headers=hr))[0]
    assert (line["title"], line["level"], line["kind"]) == ("Changed the details of New Name (T001)", "HR department", "people")
    back = ok(client.post(f"{API}/changes/{line['id']}/revert", headers=hr, json={"reason": "wrong person"}))
    assert back["change"]["title"].startswith("Reverted: ")
    e = one(client, hr, world.teacher1.id)
    assert (e["full_name"], e["part_time"], e["phone"], value(e, "pan")) == ("teacher T001", None, "9811111111", "1")


def test_hr_reverts_adding_a_person(client, db, world, hr):
    e = ok(add(client, hr))["employee"]
    line = ok(client.get(f"{API}/changes", headers=hr))[0]
    assert line["title"] == "Added the person Gita Lama (E-1001)"
    ok(client.post(f"{API}/changes/{line['id']}/revert", headers=hr, json={"reason": "twice"}))
    assert client.get(f"{API}/employees/{e['id']}", headers=hr).status_code == 404


def test_the_history_hides_private_numbers_and_hr_sees_only_its_own_level(client, db, world, hr, boss, admin_headers):
    ok(client.patch(f"{API}/employees/{world.teacher2.id}", headers=hr, json={"details": {"pan": "778899"}}))
    ok(client.post(f"{API}/admin/programs", headers=admin_headers, json={"code": "XX", "name": "New", "total_credits": 1}))
    assert {x["level"] for x in ok(client.get(f"{API}/changes", headers=hr))} == {"HR department"}
    t = ok(add(client, hr, "Gone Soon", "teacher", details={"pan": "123123"}))["employee"]
    ok(client.delete(f"{API}/admin/teachers/{t['id']}", headers=admin_headers))
    line = ok(client.get(f"{API}/changes", headers=admin_headers))[0]
    seen = client.get(f"{API}/changes/{line['id']}", headers=admin_headers).text
    assert "Gone Soon" in seen and "123123" not in seen and "Hidden" in seen
    assert "123123" in client.get(f"{API}/changes/{line['id']}", headers=boss).text
    ok(client.post(f"{API}/changes/{line['id']}/revert", headers=admin_headers, json={"reason": "by mistake"}))
    assert db.scalar(select(Employee.pan).join(User).where(User.full_name == "Gone Soon")) == "123123"


def test_nobody_decides_about_the_own_work(client, world, hr):
    url = f"{API}/employees/{world.hr.id}"
    for change in ({"paid_days": 100}, {"part_time": True}, {"weekdays": [1]}, {"first_day": "2020-01-01"}):
        refused(client.patch(url, headers=hr, json=change), 403, "your own")
    ok(client.patch(url, headers=hr, json={"position": "HR officer", "part_time": None, "details": {"address": "Patan"}}))
    refused(client.post(f"{url}/left", headers=hr, json={"last_day": "2027-01-01", "reason": "bye bye"}), 403, "themself")


def test_departments_stay_with_the_people_in_them(client, world, hr, admin_headers):
    it, guard = departments(client, admin_headers, "IT", "Security")
    e = ok(add(client, hr, department_id=guard["id"]))["employee"]
    assert [d["people"] for d in ok(client.get(f"{API}/departments", headers=hr))] == [0, 1]
    assert [d["name"] for d in departments(client, hr, "IT")] == ["IT"]
    assert one(client, hr, e["id"])["department"] == "Security"
    ok(client.patch(f"{API}/employees/{e['id']}", headers=hr, json={"department_id": guard["id"]}))  # the same again: fine
    refused(add(client, hr, "X", department_id=guard["id"]), 422, "Department not found")
    again = departments(client, hr, "Security", "IT")
    assert again[0]["id"] == guard["id"] and again[0]["people"] == 1
    refused(client.put(f"{API}/departments", headers=hr, json={"departments": [{"name": "A"}, {"name": "a"}]}), 422, "same name")


def test_a_new_first_password(client, db, world, hr):
    new = ok(add(client, hr))
    url = f"{API}/employees/{new['employee']['id']}/new-password"
    assert new["employee"]["may_give_password"] is True
    again = ok(client.post(url, headers=hr))["temporary_password"]
    assert client.post(f"{API}/auth/login", json={"login_id": "E-1001", "password": new["temporary_password"]}).status_code == 401
    ok(client.post(f"{API}/auth/login", json={"login_id": "E-1001", "password": again}))
    make_user(db, "staff", "R1", levels=("reception",), must_change=True)
    for login in ("T001", "R1"):  # chose the own password already; has a level
        u = db.scalar(select(User).where(User.login_id == login))
        assert client.post(f"{API}/employees/{u.id}/new-password", headers=hr).status_code == 403


# ---------- left, and back ----------
def test_a_teacher_leaves_and_comes_back(client, db, world, hr, day, admin_headers):
    url = f"{API}/employees/{world.teacher1.id}"
    phone = client.post(f"{API}/auth/login", json={"login_id": "T001", "password": PASSWORD}).json()
    t1 = {"Authorization": f"Bearer {phone['access_token']}"}
    before = ok(client.get(f"{url}/leaving", headers=hr, params={"last_day": "2027-01-22"}))
    assert before["closes_now"] is False and [c["id"] for c in before["classes"]] == [world.it_n.id, world.it_n_planned.id]
    e = ok(client.post(f"{url}/left", headers=hr, json={"last_day": "2027-01-22", "reason": "New work in Pokhara"}))
    assert (e["state"], e["last_day"], e["is_active"]) == ("leaving", "2027-01-22", True)
    n = db.scalars(select(Notification).where(Notification.user_id == world.admin.id)).one()
    assert (n.title, "2 classes need another teacher" in n.body) == ("teacher T001 leaves the college", True)
    assert client.get(f"{API}/me", headers=t1).status_code == 200  # still works on the last days
    day.now = date(2027, 1, 23)
    assert client.get(f"{API}/me", headers=t1).status_code == 401  # also before the 15-minute job ran
    refused(client.post(f"{API}/auth/login", json={"login_id": "T001", "password": PASSWORD}), 403, "last day at the college is over")
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": phone["refresh_token"]}).status_code == 401
    assert (svc.close_logins(db), svc.close_logins(db)) == (1, 0)
    assert [e["login_id"] for e in listed(client, hr, show="left")["employees"]] == ["T001"]
    assert "T001" not in [e["login_id"] for e in listed(client, hr, kind="teacher")["employees"]]
    refused(client.patch(f"{API}/admin/users/{world.teacher1.id}/active", headers=admin_headers, json={"is_active": True}), 409, "HR brings the person back")
    refused(client.post(f"{API}/offerings/{world.py_m.id}/teachers", headers=admin_headers, json={"teacher_id": world.teacher1.id}), 422, "")
    e = ok(client.post(f"{url}/back", headers=hr))
    assert (e["login_id"], e["state"], e["is_active"], e["last_day"], e["left_reason"]) == ("T001", "working", True, None, None)
    auth(client, "T001", "teacher")
    refused(client.post(f"{url}/back", headers=hr), 409, "works at the college")


def test_a_past_last_day_closes_the_login_at_once_and_has_its_own_way_back(client, db, world, hr, boss):
    e = ok(add(client, hr, first_day="2026-01-05"))["employee"]
    url = f"{API}/employees/{e['id']}"
    refused(client.post(f"{url}/left", headers=hr, json={"last_day": "2025-01-05", "reason": "bye"}), 422, "before the first day")
    assert client.post(f"{url}/left", headers=hr, json={"last_day": "2027-01-05"}).status_code == 422
    assert ok(client.post(f"{url}/left", headers=hr, json={"last_day": "2027-01-19", "reason": "Moved away"}))["state"] == "left"
    assert db.get(User, e["id"]).is_active is False
    assert db.scalar(select(Notification.id)) is None  # no classes, so the admin hears nothing
    line = ok(client.get(f"{API}/changes", headers=hr))[0]
    assert line["title"] == "Marked Gita Lama (E-1001) as left, last day 19 Jan 2027"
    assert "own way back" in ok(client.get(f"{API}/changes/{line['id']}", headers=hr))["why_not"]
    ok(client.post(f"{url}/back", headers=hr))
    assert ok(client.get(f"{API}/changes", headers=hr))[0]["title"] == "Brought Gita Lama (E-1001) back to the college"


def test_hr_never_closes_the_founder_or_management(client, db, world, hr, boss):
    manager(client, db, "M1", "see_employees")
    for login in ("F1", "M1"):
        u = db.scalar(select(User).where(User.login_id == login))
        assert "more access than HR" in one(client, hr, u.id)["why_not_leave"]
        refused(client.post(f"{API}/employees/{u.id}/left", headers=hr, json={"last_day": "2027-01-19", "reason": "bye"}), 403, "more access than HR")


# ---------- my own page ----------
def test_everybody_reads_the_own_details_and_changes_three_things(client, db, world, hr):
    ok(client.patch(f"{API}/employees/{world.teacher1.id}", headers=hr, json={"first_day": "2025-02-02", "details": {"pan": "334455"}}))
    t1 = auth(client, "T001", "teacher")
    me = ok(client.get(f"{API}/me/employee", headers=t1))
    assert (value(me, "pan"), me["first_day"], me["weekdays"]) == ("334455", "2025-02-02", [1, 2, 3, 4, 5])
    me = ok(client.put(f"{API}/me/employee", headers=t1, json={"details": {"phone": "9812345678", "address": "Patan", "contact_name": "Maya"}}))
    assert (value(me, "phone"), value(me, "address"), value(me, "contact_name")) == ("9812345678", "Patan", "Maya")
    refused(client.put(f"{API}/me/employee", headers=t1, json={"details": {"pan": "1"}}), 403, "HR changes this for you: PAN")
    assert client.get(f"{API}/me/employee", headers=auth(client, "S001", "student")).status_code == 403


def test_the_app_opens_for_every_employee(client, db, world):
    for level in ("reception", "inquiry", "numbers", "records", "hr"):
        make_user(db, "staff", f"L-{level}", levels=(level,))
        assert ok(client.post(f"{API}/auth/login", json={"login_id": f"L-{level}", "password": PASSWORD}))["user"]["levels"] == [level]


# ---------- import ----------
def upload(client, h, text: str, preview=False):
    return client.post(f"{API}/employees/import", headers=h, params={"preview": preview}, files={"file": ("e.csv", text.encode(), "text/csv")})


def test_import(client, db, world, hr):
    departments(client, hr, "Security")
    text = ("Name,Type,Post,Department,Program,Full or part time,Joining date,PAN,Employee ID,Emergency contact name\n"
            "Asha KC,Teacher,Lecturer,,BIT,Part time,2026-02-01,11,,\n"
            "Bir Thapa,other,Guard,security,,Full time,2026-02-03,,G-7,Hari Thapa\n"
            "Chet Rai,Teacher,,,,,,,,\n").replace("Employee ID", "employee_no")
    look = ok(upload(client, hr, text, True))
    assert [c["login_id"] for c in look["created"]] == ["T-1001", "G-7", "T-1002"] and look["created"][0]["temporary_password"] is None
    assert db.scalar(select(User.id).where(User.full_name == "Asha KC")) is None
    made = ok(upload(client, hr, text))
    assert [c["login_id"] for c in made["created"]] == ["T-1001", "G-7", "T-1002"]
    asha, bir = (one(client, hr, c["id"]) for c in made["created"][:2])
    assert (asha["program"], asha["part_time"], asha["position"], asha["first_day"]) == ("BIT", True, "Lecturer", "2026-02-01")
    assert (bir["department"], bir["part_time"], value(bir, "contact_name")) == ("Security", False, "Hari Thapa")
    assert ok(client.get(f"{API}/changes", headers=hr))[0]["title"].startswith("Added 3 people")
    r = upload(client, hr, "full_name,kind,department,program_code,employee_no\nA,boss,,,\nB,other,Moon,,\nC,teacher,,ZZZ,G-7\n")
    assert r.status_code == 422
    errors = [(e["line"], e["error"]) for e in r.json()["detail"]["errors"]]
    assert [x for x, _ in errors] == [2, 3, 4, 4] and "unknown department" in errors[1][1] and "already exists" in errors[3][1]
    assert db.scalar(select(ChangeLog.id).where(ChangeLog.title.contains("ZZZ"))) is None and db.scalar(select(Program.id).where(Program.code == "ZZZ")) is None

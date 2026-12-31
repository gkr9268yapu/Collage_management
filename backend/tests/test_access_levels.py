"""Access levels (Stage 11a). The number in each test's name is the number of the rule on the college paper."""
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.core.database import utcnow
from app.core.levels import LEVELS
from app.models import ManagementRight, TeacherAssignment, User, UserLevel
from app.services import access as svc
from scripts import create_founder
from tests.conftest import PASSWORD, auth, make_user

API = "/api/v1"
ALL = ["see_reports", "see_students", "see_employees", "see_salaries", "see_ratings",
       "decide_leave", "decide_section", "decide_salaries", "decide_access"]


def web(client, login_id: str, password: str = PASSWORD) -> dict:
    """Headers of somebody logged in on the website."""
    r = client.post(f"{API}/auth/web/login", json={"login_id": login_id, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def manager(db, login_id: str, *rights: str, levels: tuple[str, ...] = ()) -> User:
    user = make_user(db, "admin" if "admin" in levels else "staff", login_id, levels=("management", *levels))
    db.add_all(ManagementRight(user_id=user.id, right_key=r) for r in rights)
    db.commit()
    return user


@pytest.fixture
def founder(db, world) -> User:
    return make_user(db, "staff", "F1", levels=("founder",), full_name="First Founder")


@pytest.fixture
def boss(client, founder) -> dict:
    return web(client, "F1")


def give(client, headers, user, levels, rights=(), head=None):
    return client.put(f"{API}/access/people/{user.id}/levels", headers=headers,
                      json={"levels": list(levels), "rights": list(rights), "head": head})


def me(client, headers) -> dict:
    r = client.get(f"{API}/me", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


# ---------- 1.1 to 1.4: the founder and management ----------
def test_1_1_management_can_decide_too(client, db, boss):
    person = make_user(db, "staff", "E-1001")
    r = give(client, boss, person, ["management"], ["decide_leave", "decide_access"])
    assert r.status_code == 200, r.text
    mine = me(client, web(client, "E-1001"))
    assert mine["levels"] == ["management"] and mine["rights"] == ["decide_leave", "decide_access"]


def test_1_2_the_founder_chooses_what_management_sees_and_decides(client, db, boss):
    person = make_user(db, "staff", "E-1001")
    headers = web(client, "E-1001")
    assert client.get(f"{API}/access", headers=headers).status_code == 403
    give(client, boss, person, ["management"], ["decide_access"])
    assert client.get(f"{API}/access", headers=headers).status_code == 200  # at once, without a new login
    give(client, boss, person, ["management"], [])
    assert client.get(f"{API}/access", headers=headers).status_code == 403
    assert me(client, boss)["rights"] == ALL  # the founder has them all


def test_1_3_each_person_in_management_has_their_own_ticks(client, db, boss):
    a, b = make_user(db, "staff", "E-1001"), make_user(db, "staff", "E-1002")
    give(client, boss, a, ["management"], ["see_reports"])
    give(client, boss, b, ["management"], ["see_employees", "see_salaries"])
    assert me(client, web(client, "E-1001"))["rights"] == ["see_reports"]
    assert me(client, web(client, "E-1002"))["rights"] == ["see_employees", "see_salaries"]
    give(client, boss, a, ["hr"], ["see_reports"])  # the ticks belong to the level management
    assert me(client, web(client, "E-1001"))["rights"] == []


@pytest.mark.parametrize(("levels", "right", "word"), [(["management", "hr"], "decide_salaries", "HR"),
                                                       (["management", "admin"], "decide_section", "Admin")])
def test_1_3_nobody_agrees_to_their_own_work(client, db, boss, levels, right, word):
    person = make_user(db, "staff", "E-1001")
    r = give(client, boss, person, levels, [right])
    assert r.status_code == 422 and word in r.json()["detail"]
    db.expire_all()
    assert db.get(User, person.id).levels == frozenset()  # nothing is half saved


def test_1_3_who_decides_salaries_also_sees_them(client, db, boss):
    person = make_user(db, "staff", "E-1001")
    assert give(client, boss, person, ["management"], ["decide_salaries"]).json()["rights"] == ["see_salaries", "decide_salaries"]


def test_1_4_the_founder_can_leave_requests_to_management(client, db, boss, admin_headers):
    assert client.get(f"{API}/access", headers=boss).json()["answered_by"] == "both"
    assert client.put(f"{API}/access/answers", headers=boss, json={"answered_by": "management"}).status_code == 200
    assert client.get(f"{API}/access", headers=boss).json()["answered_by"] == "management"
    manager(db, "M1", "decide_access")
    r = client.put(f"{API}/access/answers", headers=web(client, "M1"), json={"answered_by": "both"})
    assert r.status_code == 403
    assert client.put(f"{API}/access/answers", headers=boss, json={"answered_by": "nobody"}).status_code == 422
    # it is not one of the settings of the admin
    assert "requests_answered_by" not in {s["key"] for s in client.get(f"{API}/admin/settings", headers=admin_headers).json()}
    assert client.put(f"{API}/admin/settings", headers=admin_headers, json={"requests_answered_by": 1}).status_code == 422


# ---------- 1.5, 1.6: a new person ----------
@pytest.mark.parametrize("who", ["founder", "management"])
def test_1_5_the_system_makes_the_login_and_the_first_password(client, db, boss, who):
    headers = boss
    if who == "management":
        manager(db, "M1", "decide_access")
        headers = web(client, "M1")
    body = {"full_name": " Bimala Gharti ", "job_title": "Front office"}
    first = client.post(f"{API}/access/people", headers=headers, json=body)
    assert first.status_code == 201, first.text
    first, second = first.json(), client.post(f"{API}/access/people", headers=headers, json=body).json()
    assert [first["person"]["login_id"], second["person"]["login_id"]] == ["E-1001", "E-1002"]
    assert first["person"]["full_name"] == "Bimala Gharti" and first["person"]["levels"] == []
    assert first["temporary_password"] != second["temporary_password"]


def test_1_5_the_number_follows_the_highest_one(client, db, boss):
    make_user(db, "teacher", "E-2040")
    make_user(db, "staff", "E-x1")
    r = client.post(f"{API}/access/people", headers=boss, json={"full_name": "A B", "job_title": "Guard"}).json()
    assert r["person"]["login_id"] == "E-2041"


def test_1_5_a_name_and_a_position_are_needed(client, boss):
    for body in ({"full_name": "A B"}, {"full_name": " ", "job_title": "x"}, {"full_name": "A", "job_title": ""}):
        assert client.post(f"{API}/access/people", headers=boss, json=body).status_code == 422


def test_1_6_the_first_password_works_for_7_days_and_must_be_changed(client, db, boss):
    new = client.post(f"{API}/access/people", headers=boss, json={"full_name": "A B", "job_title": "Guard"}).json()
    login = {"login_id": new["person"]["login_id"], "password": new["temporary_password"]}
    r = client.post(f"{API}/auth/web/login", json=login)
    assert r.status_code == 200 and r.json()["user"]["must_change_password"]
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get(f"{API}/me/notifications", headers=headers).status_code == 403  # first the new password
    user = db.get(User, new["person"]["id"])
    assert timedelta(days=6, hours=23) < user.temp_password_expires_at - utcnow() <= timedelta(days=7)
    user.temp_password_expires_at = utcnow() - timedelta(minutes=1)
    db.commit()
    assert client.post(f"{API}/auth/web/login", json=login).status_code == 403


def test_a_wrong_name_can_be_corrected(client, db, boss, world):
    person = make_user(db, "staff", "E-1001")
    r = client.put(f"{API}/access/people/{person.id}", headers=boss, json={"full_name": "Right Name", "job_title": "Guard"})
    assert r.status_code == 200 and (r.json()["full_name"], r.json()["job_title"]) == ("Right Name", "Guard")
    r = client.put(f"{API}/access/people/{world.teacher1.id}", headers=boss, json={"full_name": "x", "job_title": "y"})
    assert r.status_code == 409  # that is the admin's page
    assert client.put(f"{API}/access/people/{world.student1.id}", headers=boss,
                      json={"full_name": "x", "job_title": "y"}).status_code == 404


# ---------- 1.9: nobody gives more access than they have ----------
@pytest.mark.parametrize("level", ["founder", "management", "head"])
def test_1_9_only_the_founder_gives_these_levels(client, db, world, level):
    manager(db, "M1", *ALL, levels=())
    head = {"program_id": world.bit.id, "may": ["see"]} if level == "head" else None
    r = give(client, web(client, "M1"), world.teacher1, [level], head=head)
    assert r.status_code == 403 and "Only the founder" in r.json()["detail"]


@pytest.mark.parametrize(("rights", "level", "ok"), [
    (["see_reports"], "numbers", True), ([], "numbers", False),
    (["see_students"], "records", True), (["see_reports"], "records", False),
    (["see_students"], "reception", True), ([], "enrollment", False),
    (["see_employees", "see_salaries"], "hr", True), (["see_employees"], "hr", False),
    (ALL, "admin", False),
])
def test_1_9_management_gives_only_what_it_has(client, db, world, rights, level, ok):
    manager(db, "M1", "decide_access", *rights if "decide_access" not in rights else [r for r in rights if r != "decide_access"])
    person = make_user(db, "staff", "E-1001")
    headers = web(client, "M1")
    r = give(client, headers, person, [level])
    assert r.status_code == (200 if ok else 403), r.text
    shown = {x["key"]: x["why_not"] for x in client.get(f"{API}/access", headers=headers).json()["levels"]}
    assert (shown[level] is None) == ok  # the page says the same as the server


def test_1_9_an_admin_in_management_can_make_another_admin(client, db, world):
    manager(db, "M1", "decide_access", levels=("admin",))
    person = make_user(db, "staff", "E-1001")
    assert give(client, web(client, "M1"), person, ["admin"]).status_code == 200


def test_1_9_taking_away_needs_the_same_as_giving(client, db, world):
    manager(db, "M1", "decide_access")
    hr = make_user(db, "staff", "H1", levels=("hr",))
    assert give(client, web(client, "M1"), hr, []).status_code == 403


def test_1_9_management_does_not_change_itself_or_other_management(client, db, founder):
    one, two = manager(db, "M1", *ALL), manager(db, "M2", "see_reports")
    headers = web(client, "M1")
    assert give(client, headers, one, ["management", "hr"], ALL).status_code == 403
    assert give(client, headers, two, ["management"], ALL).status_code == 403
    assert give(client, headers, founder, []).status_code == 403


def test_1_9_nobody_takes_over_a_login_with_more_access(client, db, world, founder, admin_headers):
    """A new password for the founder would open everything to whoever made it."""
    boss2, hr = manager(db, "M2", "see_reports"), make_user(db, "staff", "H1", levels=("hr",))
    hr_teacher = make_user(db, "teacher", "T9", levels=("hr",))
    manager(db, "M1", "decide_access")
    for target in (founder, boss2, hr, hr_teacher):
        for headers, base in ((admin_headers, "admin/users"), (web(client, "M1"), "access/people")):
            assert client.post(f"{API}/{base}/{target.id}/reset-password", headers=headers).status_code == 403
            r = client.patch(f"{API}/{base}/{target.id}/active", headers=headers, json={"is_active": False})
            assert r.status_code == 403
    assert client.delete(f"{API}/admin/teachers/{hr_teacher.id}", headers=admin_headers).status_code == 409
    # not in the list of temporary passwords either
    hr_teacher.must_change_password = True
    db.commit()
    waiting = client.get(f"{API}/admin/users/temporary-passwords?role=teacher", headers=admin_headers).json()
    assert waiting == []
    r = client.post(f"{API}/admin/users/temporary-passwords", headers=admin_headers, json={"user_ids": [hr_teacher.id]})
    assert r.status_code == 403
    assert client.post(f"{API}/access/people/{world.teacher1.id}/reset-password", headers=web(client, "M1")).status_code == 403


def test_a_login_is_turned_off_and_on_again(client, db, boss):
    person = make_user(db, "staff", "E-1001")
    headers = web(client, "E-1001")
    off = client.patch(f"{API}/access/people/{person.id}/active", headers=boss, json={"is_active": False})
    assert off.status_code == 200 and off.json()["is_active"] is False
    assert client.get(f"{API}/me", headers=headers).status_code == 401
    client.patch(f"{API}/access/people/{person.id}/active", headers=boss, json={"is_active": True})
    assert me(client, web(client, "E-1001"))["login_id"] == "E-1001"


def test_a_new_first_password(client, db, boss, founder):
    person = make_user(db, "staff", "E-1001")
    r = client.post(f"{API}/access/people/{person.id}/reset-password", headers=boss)
    assert r.status_code == 200
    assert me(client, web(client, "E-1001", r.json()["temporary_password"]))["must_change_password"]
    assert client.post(f"{API}/access/people/{founder.id}/reset-password", headers=boss).status_code == 422


# ---------- 1.20: who adds whom ----------
def test_1_20_the_admin_adds_teachers_and_students_and_nobody_else(client, db, world, boss, admin_headers):
    teacher = {"employee_no": "T77", "full_name": "New Teacher"}
    assert client.post(f"{API}/admin/teachers", headers=admin_headers, json=teacher).status_code == 201
    student = {"student_no": "S77", "full_name": "New Student", "program_id": world.bit.id}
    assert client.post(f"{API}/admin/students", headers=admin_headers, json=student).status_code == 201
    other = {"full_name": "A B", "job_title": "Guard"}
    assert client.post(f"{API}/access/people", headers=admin_headers, json=other).status_code == 403
    assert client.post(f"{API}/access/people", headers=boss, json=other).status_code == 201


# ---------- 1.21, 1.22: titles and heads of program ----------
def test_1_21_a_title_gives_no_access(client, db, world):
    world.teacher2.teacher_profile.designation = "Head of program"
    db.commit()
    mine = me(client, auth(client, "T002", "teacher"))
    assert mine["teacher"]["designation"] == "Head of program" and mine["levels"] == [] and mine["head"] is None
    assert client.get(f"{API}/offerings/{world.it_n.id}", headers=auth(client, "T002", "teacher")).status_code == 403


def head(client, boss, world, *ticks):
    """teacher2 becomes the head of BIT. They teach py_m, and do not teach it_n."""
    r = give(client, boss, world.teacher2, ["head"], head={"program_id": world.bit.id, "may": list(ticks)})
    assert r.status_code == 200, r.text
    return auth(client, "T002", "teacher")


def test_1_22_a_head_gets_one_program(client, db, world, boss):
    mb = make_class(db, world)
    h = head(client, boss, world, "see")
    assert me(client, h)["head"] == {"program": {"id": world.bit.id, "code": "BIT", "name": "Bachelor of IT"}, "may": ["see"]}
    assert client.get(f"{API}/offerings/{world.it_n.id}", headers=h).status_code == 200
    assert client.get(f"{API}/students/{world.student1.id}", headers=h).status_code == 200
    assert client.get(f"{API}/students/{world.student1.id}", headers=h).json()["student"]["private"] is None
    assert client.get(f"{API}/offerings/{mb.id}", headers=h).status_code == 403  # another program
    assert client.get(f"{API}/offerings/{mb.id}/attendance/day?date=2027-01-20", headers=h).status_code == 403


def make_class(db, world):
    from app.models import ClassOffering
    mb = ClassOffering(subject_id=world.mb.id, section_id=world.sec_x.id, academic_session_id=world.current.id)
    db.add(mb)
    db.commit()
    return mb


def test_1_22_lists_stay_short_unless_everything_is_asked(client, world, boss):
    """The phone app keeps showing a head only the classes they teach."""
    h = head(client, boss, world, "see")
    ids = lambda path: {o["id"] for o in client.get(f"{API}{path}", headers=h).json()}  # noqa: E731
    assert ids("/offerings/mine") == {world.py_m.id}
    assert ids("/offerings/mine?everything=true") == {world.py_m.id, world.it_n.id}
    assert {c["offering"]["id"] for c in client.get(f"{API}/announcements", headers=h).json()} == {world.py_m.id}
    hits = lambda more: {x["id"] for x in client.get(f"{API}/search?q=IT101{more}", headers=h).json()["hits"]}  # noqa: E731
    assert hits("") == set() and world.it_n.id in hits("&everything=true")
    names = lambda more: {s["name"] for s in client.get(f"{API}/academic-sessions{more}", headers=h).json()}  # noqa: E731
    assert "Mar-Apr 2027" not in names("") and "Mar-Apr 2027" in names("?everything=true")
    t1 = auth(client, "T001", "teacher")  # a teacher without a level gets nothing more by asking
    assert {o["id"] for o in client.get(f"{API}/offerings/mine?everything=true", headers=t1).json()} == {world.it_n.id}
    assert "Mar-Apr 2027" not in {s["name"] for s in client.get(f"{API}/academic-sessions?everything=true", headers=t1).json()}


def test_1_22_the_ticks_are_checked_one_by_one(client, world, boss, monkeypatch):
    from datetime import date

    from app.services import attendance
    monkeypatch.setattr(attendance, "today", lambda: date(2027, 1, 20))
    day = f"{API}/offerings/{world.it_n.id}/attendance/day"
    mark = {"date": "2027-01-20", "records": [{"student_id": world.student1.id, "status": "P"}]}
    teach = f"{API}/offerings/{world.it_n.id}/teachers"

    h = head(client, boss, world, "see")
    shown = client.get(f"{day}?date=2027-01-20", headers=h).json()
    assert shown["can_edit"] is False and "not change" in shown["reason"]
    assert client.put(day, headers=h, json=mark).status_code == 403
    assert client.get(f"{API}/offerings/{world.it_n.id}/grades", headers=h).json()["can_edit"] is False
    assert client.get(f"{teach[:-1]}-choices", headers=h).status_code == 403

    h = head(client, boss, world, "correct")  # seeing comes with it
    assert client.get(f"{day}?date=2027-01-20", headers=h).json()["can_edit"] is True
    assert client.put(day, headers=h, json=mark).status_code == 200
    book = client.get(f"{API}/offerings/{world.it_n.id}/grades", headers=h).json()
    assert book["can_edit"] is True and book["can_change_parts"] is False and book["can_publish"] is False
    assert client.put(day, headers=h, json={**mark, "date": "2027-01-11"}).status_code == 200  # 1.26: also after 7 days
    assert client.post(teach, headers=h, json={"teacher_id": world.teacher2.id}).status_code == 403

    h = head(client, boss, world, "teachers")
    assert client.put(day, headers=h, json=mark).status_code == 403
    assert {t["login_id"] for t in client.get(f"{teach[:-1]}-choices", headers=h).json()} == {"T001", "T002"}
    assert client.post(teach, headers=h, json={"teacher_id": world.teacher2.id}).status_code == 201
    assert client.delete(f"{teach}/{world.teacher2.id}", headers=h).status_code == 204
    planned = f"{API}/offerings/{world.it_n_planned.id}/teachers"
    assert client.post(planned, headers=h, json={"teacher_id": world.teacher2.id}).status_code == 201
    old = f"{API}/offerings/{world.it_n_old.id}/teachers"
    assert client.post(old, headers=h, json={"teacher_id": world.teacher2.id}).status_code == 403


def test_1_22_taking_the_level_away_works_at_once(client, world, boss):
    h = head(client, boss, world, "see")
    give(client, boss, world.teacher2, [])
    assert client.get(f"{API}/offerings/{world.it_n.id}", headers=h).status_code == 403
    assert client.get(f"{API}/offerings/{world.py_m.id}", headers=h).status_code == 200  # still their own class


def test_1_22_a_head_must_be_a_teacher_and_have_a_program(client, db, world, boss):
    person = make_user(db, "staff", "E-1001")
    where = {"program_id": world.bit.id, "may": ["see"]}
    assert give(client, boss, person, ["head"], head=where).status_code == 422
    assert give(client, boss, world.teacher2, ["head"]).status_code == 422
    assert give(client, boss, world.teacher2, ["head"], head={"program_id": 999999, "may": []}).status_code == 422
    assert give(client, boss, world.student1, ["numbers"]).status_code == 404  # never a student


def test_1_22_only_the_founder_changes_the_ticks_of_a_head(client, db, world, boss):
    head(client, boss, world, "see")
    manager(db, "M1", *ALL)
    r = give(client, web(client, "M1"), world.teacher2, ["head"], head={"program_id": world.bit.id, "may": ["see", "correct"]})
    assert r.status_code == 403
    same = {"program_id": world.bit.id, "may": ["see"]}
    assert give(client, web(client, "M1"), world.teacher2, ["head", "records"], head=same).status_code == 200


# ---------- 1.23: the founder and the admin's work ----------
def test_1_23_the_founder_takes_the_level_admin_to_change_classes(client, db, world, founder, boss):
    assert client.get(f"{API}/admin/teachers", headers=boss).status_code == 403
    assert client.get(f"{API}/offerings/{world.it_n.id}", headers=boss).status_code == 403
    assert give(client, boss, founder, ["founder", "admin"]).json()["role"] == "admin"
    assert client.get(f"{API}/admin/teachers", headers=boss).status_code == 401  # the page asks for a new short token
    now = web(client, "F1")
    assert client.get(f"{API}/admin/teachers", headers=now).status_code == 200
    assert client.get(f"{API}/access", headers=now).status_code == 200
    give(client, now, founder, ["founder"])
    assert client.get(f"{API}/admin/teachers", headers=web(client, "F1")).status_code == 403


def test_an_admin_without_the_level_has_no_access(client, db, world, boss, admin_headers):
    assert give(client, boss, world.admin, []).json()["role"] == "staff"
    assert client.get(f"{API}/admin/teachers", headers=admin_headers).status_code == 401
    assert client.get(f"{API}/admin/teachers", headers=web(client, "admin1")).status_code == 403


def test_a_teacher_with_the_level_admin(client, db, world, boss):
    assert give(client, boss, world.teacher2, ["admin"]).json()["role"] == "teacher"
    h = auth(client, "T002", "teacher")
    assert client.get(f"{API}/admin/students", headers=h).status_code == 200
    assert client.get(f"{API}/offerings/{world.it_n_planned.id}", headers=h).status_code == 200
    assert {o["id"] for o in client.get(f"{API}/offerings/mine", headers=h).json()} == {world.py_m.id}
    assert client.get(f"{API}/me/home", headers=h).status_code == 200
    kinds = lambda more: {x["kind"] for x in client.get(f"{API}/search?q=S00{more}", headers=h).json()["hits"]}  # noqa: E731
    found = client.get(f"{API}/search?q=S00", headers=h).json()["hits"]
    assert [x["id"] for x in found] == [world.student2.id] and kinds("&everything=true") == {"student"}


# ---------- 1.24: always one founder ----------
def test_1_24_there_is_always_one_founder(client, db, founder, boss):
    r = give(client, boss, founder, [])
    assert r.status_code == 409 and "always be one founder" in r.json()["detail"]
    second = make_user(db, "staff", "F2")
    assert give(client, boss, second, ["founder"]).status_code == 200
    second.is_active = False
    db.commit()
    assert give(client, boss, founder, []).status_code == 409  # that one can't log in
    second.is_active = True
    db.commit()
    assert give(client, boss, founder, []).status_code == 200


def test_1_24_a_second_founder_has_no_power_over_the_first(client, db, founder, boss):
    second = make_user(db, "staff", "F2")
    give(client, boss, second, ["founder"])
    other = web(client, "F2")
    assert client.get(f"{API}/access", headers=other).status_code == 200
    assert give(client, other, founder, []).status_code == 403
    assert client.post(f"{API}/access/people/{founder.id}/reset-password", headers=other).status_code == 403
    assert client.patch(f"{API}/access/people/{founder.id}/active", headers=other, json={"is_active": False}).status_code == 403
    assert give(client, boss, second, []).status_code == 200  # the one who gave it can take it back


# ---------- logins ----------
def test_the_login_of_staff(client, db, world):
    make_user(db, "staff", "H1", levels=("hr",))
    assert client.post(f"{API}/auth/login", json={"login_id": "H1", "password": PASSWORD}).status_code == 200  # the app
    r = client.post(f"{API}/auth/login", json={"login_id": "H1", "password": "wrong"})
    assert r.status_code == 401  # a stranger learns nothing about the login
    assert me(client, web(client, "H1"))["levels"] == ["hr"]
    r = client.post(f"{API}/auth/web/refresh")  # the page is loaded again: still logged in
    assert r.status_code == 200 and r.json()["user"]["login_id"] == "H1"


def office(db, login_id: str, levels=(), rights=()) -> User:
    user = make_user(db, "staff", login_id, levels=levels)
    db.add_all(ManagementRight(user_id=user.id, right_key=r) for r in rights)
    db.commit()
    return user


def phone(client, login_id):
    return client.post(f"{API}/auth/login", json={"login_id": login_id, "password": PASSWORD})


@pytest.mark.parametrize("levels, rights, access, changes", [
    (("founder",), (), True, True),
    (("management",), ("decide_access",), True, True),
    (("management", "hr"), ("decide_access", "see_salaries"), True, True),
    (("management",), ("decide_section",), False, True),
    (("management",), ("decide_leave", "decide_salaries", "see_salaries"), False, True),
    (("hr",), (), False, True),
    # these change nothing in the app: only their own pages
    (("management",), ("see_reports", "see_students", "see_employees", "see_salaries", "see_ratings"), False, False),
    ((), (), False, False), (("numbers",), (), False, False), (("records",), (), False, False),
    (("reception",), (), False, False), (("inquiry",), (), False, False), (("admission",), (), False, False),
    (("enrollment",), (), False, False),
])
def test_the_app_opens_for_everybody_with_the_own_pages(client, db, world, levels, rights, access, changes):
    """Stage 16: everybody who works here has My leave and My details in the app. The other pages follow the levels."""
    office(db, "O1", levels, rights)
    r = phone(client, "O1")
    assert r.status_code == 200, r.text
    assert web(client, "O1")  # and the website
    body = r.json()
    assert body["user"]["role"] == "staff" and body["user"]["levels"] == sorted(levels, key=list(LEVELS).index)
    mine = {"Authorization": f"Bearer {body['access_token']}"}

    def opens(path):
        return client.get(f"{API}{path}", headers=mine).status_code
    assert opens("/me/employee") == opens("/me/leave") == opens("/me/notifications/unread") == 200
    assert opens("/access") == (200 if access else 403)
    assert opens("/changes") == (200 if changes else 403)
    assert opens("/admin/students") == 403  # the admin's pages stay closed
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": body["refresh_token"]}).status_code == 200


def test_the_pages_close_at_once_when_the_tick_goes(client, db, world, boss):
    person = office(db, "M1", ("management",), ("decide_access",))
    tokens = phone(client, "M1").json()
    mine = {"Authorization": f"Bearer {tokens['access_token']}"}
    assert give(client, boss, person, ["management"], ["see_reports"]).status_code == 200
    assert client.get(f"{API}/access", headers=mine).status_code == 403  # at once, before the token ends
    fresh = client.post(f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert fresh.status_code == 200  # still logged in, for the own pages
    mine = {"Authorization": f"Bearer {fresh.json()['access_token']}"}
    assert client.get(f"{API}/access", headers=mine).status_code == client.get(f"{API}/changes", headers=mine).status_code == 403


def test_the_admin_pages_close_at_once_when_the_admin_level_goes(client, db, world, boss):
    tokens = client.post(f"{API}/auth/login", json={"login_id": "admin1", "password": PASSWORD}).json()
    mine = {"Authorization": f"Bearer {tokens['access_token']}"}
    assert client.get(f"{API}/admin/students", headers=mine).status_code == 200
    give(client, boss, world.admin, ["hr"])
    assert client.get(f"{API}/admin/students", headers=mine).status_code == 401  # a token of an admin
    fresh = client.post(f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert fresh.status_code == 200
    mine = {"Authorization": f"Bearer {fresh.json()['access_token']}"}
    assert client.get(f"{API}/admin/students", headers=mine).status_code == 403


def test_a_teacher_with_another_level_keeps_the_app(client, db, world, boss):
    give(client, boss, world.teacher1, ["hr"])
    assert auth(client, "T001", "teacher")


# ---------- the command for the first founder ----------
@pytest.fixture
def typed(session_factory, monkeypatch):
    def run(*answers, password="Founder-pass-1"):
        left = list(answers)
        monkeypatch.setattr(create_founder, "SessionLocal", session_factory)
        monkeypatch.setattr("builtins.input", lambda _="": left.pop(0))
        monkeypatch.setattr("getpass.getpass", lambda _="": password)
        create_founder.main()
    return run


def test_the_command_makes_the_first_founder(client, db, typed):
    typed("boss", "Made Up", "Founder")
    assert me(client, web(client, "boss", "Founder-pass-1"))["levels"] == ["founder"]
    with pytest.raises(SystemExit, match="is the founder already"):
        typed("boss2", "Another One", "Founder")


def test_the_command_can_make_the_admin_the_founder(client, db, world, typed):
    with pytest.raises(SystemExit, match="Nothing was changed"):
        typed("admin1", "n")
    typed("admin1", "y")
    assert me(client, web(client, "admin1"))["levels"] == ["founder", "admin"]
    with pytest.raises(SystemExit):
        typed("S001")


def test_everybody_of_the_college_is_on_the_page_but_no_student(client, db, world, boss):
    r = client.get(f"{API}/access", headers=boss).json()
    assert {p["login_id"] for p in r["people"]} == {"F1", "admin1", "T001", "T002"}
    assert [x["key"] for x in r["levels"]] == list(LEVELS) and all(x["why_not"] is None for x in r["levels"])
    assert [p["code"] for p in r["programs"]] == ["BIT", "MBA"]
    assert r["can_choose_answers"] and svc.answered_by(db) == "both"


def test_who_gave_a_level_is_saved(client, db, founder, boss):
    person = make_user(db, "staff", "E-1001")
    give(client, boss, person, ["reception"])
    give(client, boss, person, ["reception", "inquiry"])
    rows = db.scalars(select(UserLevel).where(UserLevel.user_id == person.id)).all()
    assert {(r.level, r.given_by) for r in rows} == {("reception", founder.id), ("inquiry", founder.id)}


def test_the_admin_gets_the_notifications_of_the_level(db, world):
    from app.services.notify import admins
    extra = make_user(db, "teacher", "T9", levels=("admin",))
    assert set(admins(db)) == {world.admin.id, extra.id}
    assert db.scalar(select(TeacherAssignment).where(TeacherAssignment.teacher_id == extra.id)) is None

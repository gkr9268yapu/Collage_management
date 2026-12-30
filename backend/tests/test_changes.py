"""Change history (Stage 11b). The number in each test's name is the number of the rule on the college paper."""
import re
from datetime import date, timedelta
from pathlib import Path

import pytest
from sqlalchemy import event, select, text, update

from app.core.database import utcnow
from app.models import (
    ChangeLog,
    ChangeRow,
    ClassOffering,
    ComponentMark,
    Enrollment,
    GradeComponent,
    Program,
    Subject,
    TeacherAssignment,
    User,
    UserLevel,
)
from app.services import change_log
from app.services.change_log import NOISE, SECRET, TRACKED
from tests.conftest import PASSWORD_HASH, auth, make_user
from tests.test_access_levels import boss, founder, give, manager, web  # noqa: F401  (fixtures)

API = "/api/v1"
ADMIN = f"{API}/admin"


def ok(r):
    assert r.status_code < 300, r.text
    return r


def picture(db) -> dict:
    """Every row of every table in the history, without what is never written (passwords, times)."""
    db.rollback()
    out = {}
    for model in TRACKED:
        hidden = NOISE | SECRET.get(model.__tablename__, set())
        columns = [c for c in model.__table__.c if c.name not in hidden]
        out[model.__tablename__] = sorted(map(tuple, db.execute(select(*columns))), key=repr)
    return out


def last(client, h) -> dict:
    return ok(client.get(f"{API}/changes", headers=h)).json()[0]


def detail(client, h, change_id: int) -> dict:
    return ok(client.get(f"{API}/changes/{change_id}", headers=h)).json()


def revert(client, h, change_id: int, reason: str = "It was a mistake"):
    return client.post(f"{API}/changes/{change_id}/revert", headers=h, json={"reason": reason})


def upload(client, h, url: str, csv: str):
    return ok(client.post(f"{ADMIN}/{url}", headers=h, files={"file": ("x.csv", csv.encode(), "text/csv")}))


def _put(url, body):
    return lambda c, w, h: ok(c.put(f"{ADMIN}/{url.format(w=w)}", headers=h, json=body))


def _post(url, body):
    return lambda c, w, h: ok(c.post(f"{ADMIN}/{url}", headers=h, json=body(w)))


def _delete(url):
    return lambda c, w, h: ok(c.delete(f"{ADMIN}/{url.format(w=w)}", headers=h))


STUDENT = {"student_no": "S900", "full_name": "Asha Rai", "email": "asha@example.com", "date_of_birth": "2006-04-02"}
SCALE = {"rows": [{"letter": "A", "min_percent": 50, "points": 4, "description": "Good"}, {"letter": "F", "min_percent": 0, "points": 0}]}
# name of the case: (kind, the title, what the admin does)
ACTIONS = {
    "add a program": ("programs", "Added the program BBA", _post("programs", lambda w: {"code": "BBA", "name": "Business", "total_credits": 120})),
    "change a program": ("programs", "Changed the program BIT", _put("programs/{w.bit.id}", {"name": "Information", "is_active": False})),
    "add a subject": ("programs", "Added the subject Networks (NW1)", _post("subjects", lambda w: {"program_id": w.bit.id, "code": "NW1", "name": "Networks", "credits": 3})),
    "change a subject": ("programs", "Changed the subject", _put("subjects/{w.py.id}", {"name": "Python", "credits": 4.5})),
    "delete a subject": ("programs", "Deleted the subject Management (MB101)", _delete("subjects/{w.mb.id}")),
    "add a section": ("programs", "Added the section BIT-Q", _post("sections", lambda w: {"program_id": w.bit.id, "name": "Q", "batch_year": 2027})),
    "change a section": ("programs", "Changed the section", _put("sections/{w.sec_n.id}", {"name": "Q"})),
    "add a session": ("sessions", "Added the session May 2027", _post("academic-sessions", lambda w: {
        "name": "May 2027", "start_date": "2027-05-03", "end_date": "2027-06-25", "weeks": 8, "class_weekdays": [1, 2, 3],
        "holidays": [{"date": "2027-05-10", "name": "Festival"}]})),
    "change a session": ("sessions", "Changed the session", _put("academic-sessions/{w.planned.id}", {
        "end_date": "2027-04-30", "class_weekdays": [1, 7], "holidays": [{"date": "2027-03-08", "name": "Holi"}]})),
    "delete a session": ("sessions", "Deleted the session Jul 2027", None),
    "open a completed session": ("sessions", "Set the session Nov-Dec 2026 to current", lambda c, w, h: ok(
        c.patch(f"{ADMIN}/academic-sessions/{w.completed.id}/status", headers=h, json={"status": "current"}))),
    "add a class": ("classes", "Added the class Basic of Python, BIT-N, Mar-Apr 2027", _post("offerings", lambda w: {
        "subject_id": w.py.id, "section_id": w.sec_n.id, "academic_session_id": w.planned.id, "attendance_max_marks": 50})),
    "change a class": ("classes", "Changed the class", lambda c, w, h: ok(c.put(
        f"{ADMIN}/offerings/{w.it_n_planned.id}", headers=h, json={"subject_id": w.it.id, "section_id": w.sec_n.id,
        "academic_session_id": w.planned.id, "attendance_max_marks": 40}))),
    "delete a class": ("classes", "Deleted the class", None),
    "import the timetable": ("classes", "Added the class", lambda c, w, h: upload(
        c, h, "timetable/import", "session,subject_code,section_name,employee_no\nMar-Apr 2027,PY101,N,T002\n")),
    "import a timetable with times": ("classes", "Added the class", lambda c, w, h: upload(
        c, h, "timetable/import", "session,subject_code,section_name,start_time,end_time,room\nMar-Apr 2027,PY101,N,10:30,11:30,204\n")),
    "change the class hours": ("timetable", "Changed the class hours of the college", _put("class-hours", {
        "hours": [{"shift": "Day", "start": "10:30", "end": "11:30"}]})),
    "give a class its time": ("timetable", "Changed the time of Information Technology, BIT-N", _put("offerings/{w.it_n.id}/times", {
        "usual": {"start": "10:30", "end": "11:30", "room": "204"}, "days": [{"weekday": 5, "start": "13:00", "end": "14:00"}]})),
    "add a teacher to a class": ("classes", "Added the teacher teacher T002 (T002) to Information", _post(
        "offerings/1/teachers", lambda w: {"teacher_id": w.teacher2.id})),
    "take a teacher off a class": ("classes", "Removed the teacher teacher T001 (T001) from", _delete(
        "offerings/{w.it_n.id}/teachers/{w.teacher1.id}")),
    "add students to a class": ("enrollments", "Added the student student S003 (S003) to", lambda c, w, h: ok(
        c.post(f"{ADMIN}/offerings/{w.it_n.id}/enrollments/whole-section", headers=h))),
    "take a student out of a class": ("enrollments", "Removed the student student S001 (S001) from", _delete(
        "offerings/{w.it_n.id}/enrollments/{w.student1.id}")),
    "add a student": ("people", "Added the student Asha Rai (S900)", _post("students", lambda w: {
        **STUDENT, "program_id": w.bit.id, "section_id": w.sec_n.id})),
    "import students": ("people", "Added 2 students", lambda c, w, h: upload(
        c, h, "students/import", "student_no,full_name,program_code,section_name\nS901,Asha Rai,BIT,N\nS902,Ram Rai,BIT,N\n")),
    "change a student": ("people", "Changed the details of student S001 (S001)", _put("students/{w.student1.id}", {
        "phone": "9800000001", "address": "Biratnagar"})),
    "delete a student": ("people", "Deleted the student student S003 (S003)", _delete("students/{w.student3.id}")),
    "delete a teacher with classes": ("people", "Turned off the login of teacher T001 (T001)", _delete("teachers/{w.teacher1.id}")),
    "turn off a login": ("people", "Turned off the login of teacher T001 (T001)", lambda c, w, h: ok(
        c.patch(f"{ADMIN}/users/{w.teacher1.id}/active", headers=h, json={"is_active": False}))),
    "add a teacher": ("people", "Added the teacher Ram Rai (T900)", _post("teachers", lambda w: {
        "employee_no": "T900", "full_name": "Ram Rai", "program_id": w.bit.id, "designation": "Lecturer"})),
    "change the settings": ("settings", "Changed the settings:", _put("settings", {"lp_weight": 0.25, "late_days": 9})),
    "change the letter grades": ("grades", "Changed the letter grades", _put("grade-scale", SCALE)),
    "change the mark parts": ("grades", "Changed the mark parts of Information Technology (IT101)", _put(
        "subjects/{w.it.id}/grade-components", {"components": [{"name": "Exam", "type": "other", "max_marks": 20}]})),
}


# ---------- 1.10: every kind of change can be reverted ----------
@pytest.mark.parametrize("case", ACTIONS)
def test_1_10_every_change_can_be_reverted(client, db, world, admin_headers, case):
    kind, title, act = ACTIONS[case]
    h = admin_headers
    if case == "delete a session":
        new = ok(client.post(f"{ADMIN}/academic-sessions", headers=h, json={
            "name": "Jul 2027", "start_date": "2027-07-05", "end_date": "2027-08-27", "weeks": 8,
            "holidays": [{"date": "2027-07-06", "name": "Rain"}]})).json()["id"]
        act = _delete(f"academic-sessions/{new}")
    if case == "delete a class":
        db.execute(text("DELETE FROM enrollments WHERE class_offering_id = :i"), {"i": world.it_n_planned.id})
        db.commit()
        act = _delete("offerings/{w.it_n_planned.id}")
    if case == "add a teacher to a class":
        act = lambda c, w, h: ok(c.post(f"{ADMIN}/offerings/{w.it_n.id}/teachers", headers=h, json={"teacher_id": w.teacher2.id}))  # noqa: E731
    if case == "open a completed session":
        db.execute(update(ClassOffering).where(ClassOffering.id == world.it_n_old.id).values(
            grades_published_at=utcnow().replace(microsecond=0), grades_published_by=world.teacher1.id))
        db.commit()
    before = picture(db)
    act(client, world, h)
    after = picture(db)
    assert before != after
    change = last(client, h)
    assert change["kind"] == kind and change["title"].startswith(title), change["title"]
    page = detail(client, h, change["id"])
    assert page["can_revert"], page["why_not"]
    assert page["items"] and picture(db) == after  # looking at it changes nothing
    ok(revert(client, h, change["id"]))
    assert picture(db) == before
    # the revert is a change too: reverting that gives the action again (1.14)
    again = last(client, h)
    assert again["title"].startswith(f"Reverted: {title}") and again["reason"] == "It was a mistake"
    ok(revert(client, h, again["id"], "It was right after all"))
    assert picture(db) == after
    assert last(client, h)["title"].startswith(f"Done again: {title}")
    ok(revert(client, h, last(client, h)["id"]))
    assert picture(db) == before and last(client, h)["title"].startswith(f"Reverted: {title}")


def test_1_10_access_can_be_reverted(client, db, world, boss):
    person = make_user(db, "staff", "E-1001")
    steps = [
        lambda: give(client, boss, person, ["management", "hr"], ["see_reports", "decide_access"]),
        lambda: give(client, boss, person, ["admin", "reception"]),  # also changes the kind of login
        lambda: give(client, boss, world.teacher2, ["head"], head={"program_id": world.bit.id, "may": ["see", "teachers"]}),
        lambda: give(client, boss, world.teacher2, ["head"], head={"program_id": world.mba.id, "may": ["see"]}),
        lambda: give(client, boss, world.teacher2, []),
        lambda: client.put(f"{API}/access/answers", headers=boss, json={"answered_by": "management"}),
        lambda: client.put(f"{API}/access/people/{person.id}", headers=boss, json={"full_name": "Hari Rai", "job_title": "Clerk"}),
        lambda: client.post(f"{API}/access/people", headers=boss, json={"full_name": "Gita Rai", "job_title": "Clerk"}),
        lambda: client.patch(f"{API}/access/people/{person.id}/active", headers=boss, json={"is_active": False}),
    ]
    for step in steps:
        before = picture(db)
        ok(step())
        after, change = picture(db), last(client, boss)
        assert after != before
        ok(revert(client, boss, change["id"]))
        assert picture(db) == before, change["title"]
        ok(revert(client, boss, last(client, boss)["id"]))
        assert picture(db) == after, change["title"]


def test_1_10_a_new_password_is_told_but_not_kept(client, db, world, admin_headers):
    ok(client.post(f"{ADMIN}/users/{world.student1.id}/reset-password", headers=admin_headers))
    change = last(client, admin_headers)
    assert change["title"] == "Gave student S001 (S001) a new first password"
    page = detail(client, admin_headers, change["id"])
    assert not page["can_revert"] and "new first password again" in page["why_not"]
    assert revert(client, admin_headers, change["id"]).status_code == 403


# ---------- 1.11, 1.12, 1.24: who reverts what ----------
def test_1_11_only_the_founder_reverts_the_founder(client, db, world, boss, admin_headers):
    world.admin.level_rows.append(UserLevel(level="founder"))  # a second founder, who is also an admin
    db.commit()
    ok(client.post(f"{ADMIN}/programs", headers=admin_headers, json={"code": "BBA", "name": "Business"}))
    change = last(client, admin_headers)
    assert change["level"] == "Founder"
    other_admin = make_user(db, "admin", "admin2")
    h2 = auth(client, other_admin.login_id, "admin")
    assert client.get(f"{API}/changes", headers=h2).json() == []
    assert client.get(f"{API}/changes/{change['id']}", headers=h2).status_code == 404
    assert revert(client, h2, change["id"]).status_code == 404
    # 1.24: the other founder sees it, but each founder reverts only their own
    page = detail(client, boss, change["id"])
    assert not page["can_revert"] and "each founder" in page["why_not"]
    assert revert(client, boss, change["id"]).status_code == 403
    assert detail(client, admin_headers, change["id"])["can_revert"]
    # a founder who left can't do it any more: then the other one can
    db.execute(update(User).where(User.id == world.admin.id).values(is_active=False))
    db.commit()
    ok(revert(client, boss, change["id"]))


def test_1_12_each_level_reverts_its_own(client, db, world, boss, admin_headers):
    manager(db, "M1", "decide_access")
    m = web(client, "M1")
    ok(client.post(f"{API}/access/people", headers=m, json={"full_name": "Gita Rai", "job_title": "Clerk"}))
    ok(client.post(f"{ADMIN}/programs", headers=admin_headers, json={"code": "BBA", "name": "Business"}))
    by_admin, by_manager = last(client, admin_headers), last(client, m)
    assert (by_admin["level"], by_manager["level"]) == ("Admin", "Management")
    assert [c["id"] for c in client.get(f"{API}/changes", headers=admin_headers).json()] == [by_admin["id"]]
    assert [c["id"] for c in client.get(f"{API}/changes", headers=m).json()] == [by_manager["id"]]
    assert revert(client, m, by_admin["id"]).status_code == 404
    assert revert(client, admin_headers, by_manager["id"]).status_code == 404
    make_user(db, "admin", "admin2")
    ok(revert(client, auth(client, "admin2", "admin"), by_admin["id"]))  # another admin has the same level


def test_1_12_the_founder_helps_when_there_is_no_other_way(client, db, world, boss, admin_headers):
    ok(client.post(f"{ADMIN}/programs", headers=admin_headers, json={"code": "BBA", "name": "Business"}))
    change = last(client, boss)
    page = detail(client, boss, change["id"])
    assert page["can_revert"] and "work of the level Admin" in page["warnings"][0]
    ok(revert(client, boss, change["id"]))
    # now it is an action of the founder: the admin can't undo it
    assert last(client, boss)["level"] == "Founder"
    assert last(client, admin_headers)["id"] == change["id"]
    assert last(client, admin_headers)["reverted_by"]["actor_name"] == "First Founder"


def test_1_9_a_revert_gives_nobody_more_than_they_may_give(client, db, world, boss, admin_headers):
    """Management that lost a right can't bring a level back that only the founder gives."""
    person = make_user(db, "staff", "E-1001")
    manager(db, "M1", "decide_access", "see_students")
    m = web(client, "M1")
    ok(give(client, m, person, ["reception"]))
    given = last(client, m)
    ok(give(client, boss, person, ["management", "reception"]))
    page = detail(client, m, given["id"])
    assert not page["can_revert"] and "Only the founder" in page["why_not"]
    assert revert(client, m, given["id"]).status_code == 403


def test_1_12_heads_teachers_and_students_see_no_work_of_the_office(client, db, world, boss):
    ok(give(client, boss, world.teacher2, ["head"], head={"program_id": world.bit.id, "may": ["teachers"]}))
    t2 = auth(client, "T002", "teacher")
    ok(client.post(f"{API}/offerings/{world.it_n.id}/teachers", headers=t2, json={"teacher_id": world.teacher2.id}))
    ok(client.put(f"{API}/me/contact", headers=auth(client, "T001", "teacher"), json={"phone": "9800000009"}))
    assert ok(client.get(f"{API}/changes", headers=t2)).json() == []
    own, head = client.get(f"{API}/changes", headers=boss).json()[:2]
    assert (head["level"], own["level"]) == ("Head of program", "Teacher")
    for change in (head, own):
        ok(revert(client, boss, change["id"]))
    db.rollback()
    assert db.scalar(select(User.phone).where(User.id == world.teacher1.id)) is None


# ---------- 1.14: what is kept ----------
def test_1_14_who_when_old_new_and_reason(client, db, world, admin_headers):
    ok(client.put(f"{ADMIN}/subjects/{world.py.id}", headers=admin_headers, json={"name": "Python", "credits": 3}))
    page = detail(client, admin_headers, last(client, admin_headers)["id"])
    assert page["change"]["actor_name"] == "admin admin1" and page["change"]["reason"] is None
    assert page["items"] == [{"what": "Subject", "label": "Python (PY101)", "action": "changed", "fields": [
        {"name": "Name", "old": "Basic of Python", "new": "Python"}, {"name": "Credits", "old": "–", "new": "3"}]}]
    made = db.scalar(select(ChangeLog.made_at))
    assert abs(made - utcnow()) < timedelta(minutes=1)


@pytest.mark.parametrize("body", [{}, {"reason": ""}, {"reason": "   "}, {"reason": "no"}, {"reason": "x" * 501}])
def test_1_14_a_revert_needs_a_reason(client, db, world, admin_headers, body):
    ok(client.post(f"{ADMIN}/programs", headers=admin_headers, json={"code": "BBA", "name": "Business"}))
    url = f"{API}/changes/{last(client, admin_headers)['id']}/revert"
    assert client.post(url, headers=admin_headers, json=body).status_code == 422


def test_1_14_a_change_is_reverted_once(client, db, world, admin_headers):
    ok(client.post(f"{ADMIN}/programs", headers=admin_headers, json={"code": "BBA", "name": "Business"}))
    first = last(client, admin_headers)
    ok(revert(client, admin_headers, first["id"]))
    page = detail(client, admin_headers, first["id"])
    assert not page["can_revert"] and "already reverted this" in page["why_not"]
    assert page["change"]["reverted_by"]["id"] == last(client, admin_headers)["id"]
    assert detail(client, admin_headers, last(client, admin_headers)["id"])["reverts"]["id"] == first["id"]
    assert revert(client, admin_headers, first["id"]).status_code == 409


def test_1_14_no_password_is_ever_written(client, db, world, admin_headers):
    r = ok(client.post(f"{ADMIN}/students", headers=admin_headers, json={**STUDENT, "program_id": world.bit.id})).json()
    ok(client.delete(f"{ADMIN}/students/{world.student3.id}", headers=admin_headers))
    ok(client.post(f"{ADMIN}/users/{world.student1.id}/reset-password", headers=admin_headers))
    kept = " ".join(str(x) for x in db.execute(select(ChangeRow.old_values, ChangeRow.new_values, ChangeRow.label)))
    kept += " ".join(db.scalars(select(ChangeLog.title)))
    assert "password" not in kept.replace("new first password", "") and PASSWORD_HASH not in kept
    assert r["temporary_password"] not in kept and "$argon2" not in kept and "$2b$" not in kept


def test_1_14_nothing_is_written_when_nothing_changed(client, db, world, admin_headers):
    csv = "session,subject_code,section_name,employee_no\nMar-Apr 2027,PY101,N,T002\n"
    upload(client, admin_headers, "timetable/import?preview=true", csv)
    ok(client.put(f"{ADMIN}/programs/{world.bit.id}", headers=admin_headers, json={"name": world.bit.name}))
    assert client.post(f"{ADMIN}/programs", headers=admin_headers, json={"code": "BIT", "name": "Twice"}).status_code == 409
    assert client.get(f"{API}/changes", headers=admin_headers).json() == []


def test_1_14_nothing_goes_past_the_history():
    """db.execute(update/delete/insert) on a table of the history would not be noticed."""
    names = "|".join(m.__name__ for m in TRACKED)
    past = [f"{f.name}: {hit}" for f in Path("app").rglob("*.py") if f.name != "change_log.py"
            for hit in re.findall(rf"\b(?:update|delete|insert)\((?:{names})\b", f.read_text(encoding="utf-8"))]
    assert not past


def test_1_14_the_page_finds_by_person_date_and_kind(client, db, world, admin_headers):
    ok(client.post(f"{ADMIN}/programs", headers=admin_headers, json={"code": "BBA", "name": "Business"}))
    ok(client.put(f"{ADMIN}/settings", headers=admin_headers, json={"late_days": 9}))
    ok(client.delete(f"{ADMIN}/offerings/{world.it_n.id}/enrollments/{world.student1.id}", headers=admin_headers))

    def titles(**params):
        r = ok(client.get(f"{API}/changes", headers=admin_headers, params=params))
        assert int(r.headers["X-Total-Count"]) >= len(r.json())
        return [c["title"].split()[0] for c in r.json()]

    assert titles() == ["Removed", "Changed", "Added"]
    assert titles(kind="settings") == ["Changed"]
    assert titles(search="S001") == ["Removed"] and titles(search="admin1") == ["Removed", "Changed", "Added"]
    assert titles(search="%") == []
    assert titles(limit=1, offset=1) == ["Changed"]
    today = date.today()
    assert len(titles(first=today, last=today)) == 3
    assert titles(first=today + timedelta(days=1)) == [] and titles(last=today - timedelta(days=1)) == []


# ---------- 1.15: what was deleted can come back ----------
def test_1_15_a_deleted_student_comes_back(client, db, world, admin_headers):
    ok(client.delete(f"{ADMIN}/students/{world.student3.id}", headers=admin_headers))
    change = last(client, admin_headers)
    assert "needs a new first password" in detail(client, admin_headers, change["id"])["warnings"][0]
    ok(revert(client, admin_headers, change["id"]))
    page = ok(client.get(f"{ADMIN}/students/{world.student3.id}", headers=admin_headers)).json()
    assert page["login_id"] == "S003"
    # the old password is gone, and the admin gives a new one
    assert client.post(f"{API}/auth/login", json={"login_id": "S003", "password": "Test-pass-123"}).status_code == 401
    ok(client.post(f"{ADMIN}/users/{world.student3.id}/reset-password", headers=admin_headers))


def test_1_15_first_the_parent_then_the_child(client, db, world, admin_headers):
    program = ok(client.post(f"{ADMIN}/programs", headers=admin_headers, json={"code": "TMP", "name": "Temp"})).json()["id"]
    section = ok(client.post(f"{ADMIN}/sections", headers=admin_headers, json={"program_id": program, "name": "A"})).json()["id"]
    ok(client.delete(f"{ADMIN}/sections/{section}", headers=admin_headers))
    section_gone = last(client, admin_headers)["id"]
    ok(client.delete(f"{ADMIN}/programs/{program}", headers=admin_headers))
    program_gone = last(client, admin_headers)["id"]
    page = detail(client, admin_headers, section_gone)
    assert page["change"]["title"] == "Deleted the section TMP-A"  # the name is still known
    assert not page["can_revert"] and "Revert that deletion first" in page["why_not"]
    assert revert(client, admin_headers, section_gone).status_code == 409
    ok(revert(client, admin_headers, program_gone))
    ok(revert(client, admin_headers, section_gone))


def test_1_15_the_code_is_used_again(client, db, world, admin_headers):
    ok(client.delete(f"{ADMIN}/subjects/{world.mb.id}", headers=admin_headers))
    gone = last(client, admin_headers)["id"]
    ok(client.post(f"{ADMIN}/subjects", headers=admin_headers, json={"program_id": world.mba.id, "code": "MB101", "name": "Other"}))
    assert "is used again" in detail(client, admin_headers, gone)["why_not"]


# ---------- 1.16: first the page shows what else will change ----------
def test_1_16_somebody_changed_it_again_later(client, db, world, admin_headers):
    ok(client.put(f"{ADMIN}/subjects/{world.py.id}", headers=admin_headers, json={"name": "Python", "credits": 3}))
    first = last(client, admin_headers)["id"]
    make_user(db, "admin", "admin2", full_name="Second Admin")
    ok(client.put(f"{ADMIN}/subjects/{world.py.id}", headers=auth(client, "admin2", "admin"), json={"name": "Python 3"}))
    page = detail(client, admin_headers, first)
    assert page["can_revert"] and len(page["warnings"]) == 1
    assert "changed again by Second Admin" in page["warnings"][0]
    ok(revert(client, admin_headers, first))
    db.rollback()
    subject = db.get(Subject, world.py.id, populate_existing=True)
    assert (subject.name, subject.credits) == ("Basic of Python", None)


def test_1_16_a_lower_level_never_overwrites_the_founder(client, db, world, admin_headers):
    ok(client.put(f"{ADMIN}/subjects/{world.py.id}", headers=admin_headers, json={"name": "Python"}))
    first = last(client, admin_headers)["id"]
    make_user(db, "admin", "admin2", levels=("founder",))
    ok(client.put(f"{ADMIN}/subjects/{world.py.id}", headers=auth(client, "admin2", "admin"), json={"name": "Python 3"}))
    page = detail(client, admin_headers, first)
    assert not page["can_revert"] and "Ask the founder" in page["why_not"]
    assert revert(client, admin_headers, first).status_code == 409


def test_1_16_it_is_used_already(client, db, world, admin_headers):
    new = ok(client.post(f"{ADMIN}/subjects", headers=admin_headers, json={
        "program_id": world.bit.id, "code": "NW1", "name": "Networks"})).json()["id"]
    added = last(client, admin_headers)["id"]
    db.add(ClassOffering(subject_id=new, section_id=world.sec_n.id, academic_session_id=world.planned.id))
    db.commit()
    page = detail(client, admin_headers, added)
    assert not page["can_revert"] and page["why_not"].endswith("can’t be deleted. Turn it off instead")
    assert revert(client, admin_headers, added).status_code == 409
    db.rollback()
    assert db.get(Subject, new) is not None


def test_1_16_the_page_shows_what_goes_with_it(client, db, world, admin_headers):
    """A new class that got a teacher since: reverting takes the teacher away too, and that can come back."""
    new = ok(client.post(f"{ADMIN}/offerings", headers=admin_headers, json={
        "subject_id": world.py.id, "section_id": world.sec_n.id, "academic_session_id": world.planned.id})).json()["id"]
    added = last(client, admin_headers)["id"]
    ok(client.post(f"{ADMIN}/offerings/{new}/teachers", headers=admin_headers, json={"teacher_id": world.teacher1.id}))
    before = picture(db)
    also = detail(client, admin_headers, added)["also"]
    assert [(i["what"], i["action"], i["label"]) for i in also] == [("Teacher of a class", "deleted", "teacher T001 (T001)")]
    ok(revert(client, admin_headers, added))
    ok(revert(client, admin_headers, last(client, admin_headers)["id"]))
    assert picture(db) == before


def test_1_16_published_grades_of_a_session_that_opens_again(client, db, world, admin_headers):
    ok(client.patch(f"{ADMIN}/academic-sessions/{world.current.id}/status", headers=admin_headers, json={"status": "completed"}))
    done = last(client, admin_headers)["id"]
    db.execute(update(ClassOffering).where(ClassOffering.id == world.it_n.id).values(
        grades_published_at=utcnow(), grades_published_by=world.teacher1.id))
    db.commit()
    page = detail(client, admin_headers, done)
    assert [(i["what"], i["fields"][0]["name"]) for i in page["also"]] == [("Class", "Grades published")]
    ok(revert(client, admin_headers, done))
    db.rollback()
    assert db.scalar(select(ClassOffering.grades_published_at).where(ClassOffering.id == world.it_n.id)) is None


def test_1_16_marks_stop_a_revert(client, db, world, admin_headers):
    url = f"{ADMIN}/subjects/{world.it.id}/grade-components"
    ok(client.put(url, headers=admin_headers, json={"components": [{"name": "Exam", "type": "other", "max_marks": 20}]}))
    added = last(client, admin_headers)["id"]
    part = db.scalar(select(GradeComponent).where(GradeComponent.name == "Exam"))
    ok(client.put(url, headers=admin_headers, json={"components": [
        {"id": part.id, "name": "Exam", "type": "other", "max_marks": 50}]}))
    bigger = last(client, admin_headers)["id"]
    db.add(ComponentMark(component_id=part.id, class_offering_id=world.it_n.id, student_id=world.student1.id,
                         marks=40, entered_by=world.teacher1.id))
    db.commit()
    assert detail(client, admin_headers, added)["why_not"].endswith("so it can’t be deleted")
    assert "already has a mark of 40" in detail(client, admin_headers, bigger)["why_not"]


def test_1_16_attendance_stops_a_revert(client, db, world, admin_headers):
    """The session was made longer and attendance was taken on a new day: the old last day no longer fits."""
    ok(client.put(f"{ADMIN}/academic-sessions/{world.current.id}", headers=admin_headers, json={"end_date": "2027-03-05"}))
    longer = last(client, admin_headers)["id"]
    db.execute(text("INSERT INTO attendance_sheets (class_offering_id, sheet_date, for_day, taken_by) VALUES (:c, '2027-03-03', '2027-03-03', :t)"),
               {"c": world.it_n.id, "t": world.teacher1.id})
    db.commit()
    page = detail(client, admin_headers, longer)
    assert not page["can_revert"] and "Attendance was already taken on 2027-03-03" in page["why_not"]


# ---------- 1.24: there is always a founder ----------
def test_1_24_a_revert_never_leaves_the_college_without_a_founder(client, db, world, founder, boss):
    second = make_user(db, "staff", "F2")
    ok(give(client, boss, second, ["founder"]))
    gave = last(client, boss)["id"]
    db.execute(update(User).where(User.id == founder.id).values(is_active=False))
    db.commit()
    h2 = web(client, "F2")
    page = detail(client, h2, gave)  # the first founder left, so the second may act; but not take the last level away
    assert not page["can_revert"]
    assert revert(client, h2, gave).status_code in (403, 409)
    db.rollback()
    assert db.scalar(select(UserLevel).where(UserLevel.user_id == second.id, UserLevel.level == "founder")) is not None


def test_1_24_nobody_turns_off_their_own_login_with_a_revert(client, db, world, boss, admin_headers):
    ok(client.patch(f"{API}/access/people/{world.teacher1.id}/active", headers=boss, json={"is_active": False}))
    ok(client.patch(f"{API}/access/people/{world.teacher1.id}/active", headers=boss, json={"is_active": True}))
    on = last(client, boss)["id"]
    ok(give(client, boss, world.teacher1, ["founder"]))
    page = detail(client, web(client, "T001"), on)
    assert not page["can_revert"]


# ---------- large changes and failed saves (the work of teachers: tests/test_class_changes.py) ----------
def test_a_big_import_asks_the_database_only_a_few_times(client, db, engine, world, admin_headers):
    """300 new students: the history adds a few questions, not some for each student."""
    rows = "\n".join(f"Z{i:03},Student {i},BIT,N" for i in range(300))
    csv = f"student_no,full_name,program_code,section_name\n{rows}\n"
    seen = []

    def count(_c, _cur, statement, *_):
        if "change_log" in statement or "change_rows" in statement or statement.lstrip().upper().startswith("SELECT"):
            seen.append(statement)

    event.listen(engine, "before_cursor_execute", count)
    try:
        upload(client, admin_headers, "students/import", csv)
    finally:
        event.remove(engine, "before_cursor_execute", count)
    assert len(seen) < 60, len(seen)
    page = detail(client, admin_headers, last(client, admin_headers)["id"])
    assert page["items_total"] == 300 and len(page["items"]) == 100 and page["can_revert"]
    ok(revert(client, admin_headers, page["change"]["id"]))
    assert db.scalar(select(User.id).where(User.login_id == "Z001")) is None


def test_the_history_forgets_after_a_failed_save(session_factory, world):
    with session_factory() as s:
        change_log.acting(s, world.admin, "admin")
        s.add(Program(code="BIT", name="Twice"))
        with pytest.raises(Exception, match="Duplicate"):
            s.commit()
        s.rollback()
        s.add(Program(code="NEW", name="New"))
        s.commit()
        assert s.scalars(select(ChangeLog.title)).all() == ["Added the program NEW"]
        assert s.scalar(select(Enrollment.id).limit(1)) and s.scalar(select(TeacherAssignment.id).limit(1))

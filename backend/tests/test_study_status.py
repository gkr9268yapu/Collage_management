"""Studying, dropped out, passed out (Stage 12a, rules 3.3 to 3.6 of the college paper).

"Today" is Wed 20 Jan 2027, inside the world's current session (see test_class_changes). student1 (S001) is in it_n
(running), it_n_planned and it_n_old (completed); student3 (S003) is in it_n.
"""
from datetime import date

import pytest
from sqlalchemy import select

from app.models import AttendanceRecord, DeviceToken, Enrollment, Section, StudentStatus, User
from tests.conftest import PASSWORD, auth, login
from tests.test_access_levels import boss, founder, web  # noqa: F401  (fixtures)
from tests.test_changes import ADMIN, API, detail, last, ok, picture, revert
from tests.test_class_changes import OLD, fixed, t1, take, w  # noqa: F401  (fixtures)
from tests.test_permission_table import TABLE, ask, records  # noqa: F401  (fixture)

RUNNING = "Information Technology, BIT-N, Jan-Feb 2027"
PLANNED = "Information Technology, BIT-N, Mar-Apr 2027"


def mark(client, h, *students, status="dropped_out", on="2027-01-15", reason="Moved to Pokhara", preview=False):
    return client.post(f"{ADMIN}/students/status", headers=h, params={"preview": preview}, json={
        "student_ids": [s.id for s in students], "status": status, "on_date": on, "reason": reason})


def passed(client, h, *students, **more):
    return mark(client, h, *students, **{"status": "passed_out", "reason": None} | more)


def back(client, h, student, section, reason="Came back to study"):
    return client.post(f"{ADMIN}/students/{student.id}/bring-back", headers=h, json={"section_id": section.id, "reason": reason})


def back_from_list(client, h, student, section):
    """Who dropped out waits on the page New students until the admin chooses the section (test_new_students.py)."""
    ok(client.post(f"{ADMIN}/students/{student.id}/bring-back", headers=h, json={"reason": "Came back to study"}))
    ok(client.post(f"{API}/new-students/section", headers=h, json={"student_ids": [student.id], "section_id": section.id}))


def page(client, h, student) -> dict:
    return ok(client.get(f"{API}/students/{student.id}", headers=h)).json()["student"]


def try_login(client, login_id="S001"):
    return client.post(f"{API}/auth/login", json={"login_id": login_id, "password": PASSWORD})


def in_class(db, offering) -> dict[int, str]:
    db.rollback()
    return dict(db.execute(select(Enrollment.student_id, Enrollment.status).where(Enrollment.class_offering_id == offering.id)).all())


def sheet(client, h, offering, day="2027-01-20") -> dict:
    r = ok(client.get(f"{API}/offerings/{offering.id}/attendance/day", headers=h, params={"date": day})).json()
    return {s["student_no"]: (s["status"], s["enrolled"], s["study_status"]) for s in r["students"]}


def shown(client, h, **params) -> set[str]:
    r = ok(client.get(f"{ADMIN}/students", headers=h, params=params))
    assert r.headers["X-Total-Count"] == str(len(r.json()))
    return {s["login_id"] for s in r.json()}


def history(client, h, student) -> dict:
    return ok(client.get(f"{ADMIN}/students/{student.id}/history", headers=h)).json()


# ---------- 3.4: dropped out ----------
def test_3_4_dropping_out_closes_the_login_at_once_on_every_device(client, db, w, admin_headers):
    phone = login(client, "S001", "student")
    h = {"Authorization": f"Bearer {phone['access_token']}"}
    ok(client.post(f"{API}/me/devices", headers=h, json={"token": "firebase-token-1"}))
    web_login = client.post(f"{API}/auth/web/login", json={"login_id": "S001", "password": PASSWORD})
    assert web_login.status_code == 200
    ok(mark(client, admin_headers, w.student1))
    assert client.get(f"{API}/me", headers=h).status_code == 401
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": phone["refresh_token"]}).status_code == 401
    assert client.post(f"{API}/auth/web/refresh").status_code == 401
    assert db.scalar(select(DeviceToken.id)) is None
    r = try_login(client)
    assert (r.status_code, r.json()["detail"]) == (403, "Your account is closed. Please ask the college office")
    wrong = client.post(f"{API}/auth/login", json={"login_id": "S001", "password": "wrong-pass"})
    assert wrong.status_code == 401  # a stranger does not learn that this student left


def test_3_4_leaves_the_running_and_planned_classes_but_the_records_stay(client, db, w, admin_headers, t1):
    ok(take(client, t1, w, {"student1": "P", "student3": "A"}, date(2027, 1, 15)))
    r = ok(mark(client, admin_headers, w.student1)).json()
    assert r == [{"id": w.student1.id, "login_id": "S001", "full_name": "student S001", "classes": [RUNNING, PLANNED]}]
    assert in_class(db, w.it_n)[w.student1.id] == "dropped"
    assert w.student1.id not in in_class(db, w.it_n_planned)
    assert in_class(db, w.it_n_old)[w.student1.id] == "active"
    assert sheet(client, t1, w.it_n) == {"S003": (None, True, "studying")}
    assert sheet(client, t1, w.it_n, "2027-01-15") == {"S001": ("P", False, "dropped_out"), "S003": ("A", True, "studying")}
    assert take(client, t1, w, {"student1": "P"}).status_code == 422
    rows = {s["student_no"]: (s["enrolled"], s["study_status"], s["present"]) for s in ok(client.get(
        f"{API}/offerings/{w.it_n.id}/attendance/summary", headers=t1)).json()["students"]}
    assert rows == {"S001": (False, "dropped_out", 1), "S003": (True, "studying", 0)}


@pytest.mark.parametrize(("body", "words"), [
    ({"on": "2027-01-21"}, "future"), ({"reason": None}, "reason"), ({"reason": "   "}, "reason")])
def test_3_4_last_day_and_reason(client, db, w, admin_headers, body, words):
    r = mark(client, admin_headers, w.student1, **body)
    assert r.status_code == 422 and words in r.json()["detail"]
    ok(mark(client, admin_headers, w.student1, on="2027-01-20"))


def test_3_4_one_at_a_time_and_only_students_who_study(client, db, w, admin_headers):
    assert "one student at a time" in mark(client, admin_headers, w.student1, w.student3).json()["detail"]
    assert mark(client, admin_headers, w.teacher1).status_code == 422
    ok(mark(client, admin_headers, w.student1))
    for again in (mark, passed):
        r = again(client, admin_headers, w.student1)
        assert r.status_code == 422 and r.json()["detail"] == "student S001 (S001) has dropped out already"


def test_a_preview_saves_nothing(client, db, w, admin_headers):
    before = picture(db)
    assert ok(mark(client, admin_headers, w.student1, preview=True, reason=None)).json()[0]["classes"] == [RUNNING, PLANNED]
    assert picture(db) == before


def test_only_the_admin_may(client, db, w, boss, t1):
    s1 = auth(client, "S001", "student")
    for h in (t1, s1, boss):  # the founder does it with the level Admin (1.23)
        assert mark(client, h, w.student1).status_code == 403
        assert back(client, h, w.student1, w.sec_n).status_code == 403


# ---------- the academic history ----------
def test_the_running_class_shows_dropped_out_without_a_grade(client, db, w, admin_headers):
    before = history(client, admin_headers, w.student1)
    assert (before["program"]["status"], before["program"]["status_on"]) == ("studying", None)
    ok(mark(client, admin_headers, w.student1))
    h = history(client, admin_headers, w.student1)
    assert [(s["name"], [(c["status"], c["letter"], c["earned"]) for c in s["courses"]]) for s in h["sessions"]] == [
        ("Nov-Dec 2026", [("waiting", None, 0)]), ("Jan-Feb 2027", [("dropped_out", None, 0)])]
    assert (h["gpa"], h["credits"]) == (before["gpa"], before["credits"])
    assert (h["program"]["active"], h["program"]["status"], h["program"]["status_on"]) == (False, "dropped_out", "2027-01-15")
    assert client.get(f"{ADMIN}/students/{w.student1.id}/history/pdf", headers=admin_headers).content[:4] == b"%PDF"


def test_the_gpa_stays_when_the_dropped_session_is_completed_later(client, db, w, admin_headers):
    ok(mark(client, admin_headers, w.student1))
    ok(client.patch(f"{ADMIN}/academic-sessions/{w.current.id}/status", headers=admin_headers, json={"status": "completed"}))
    ok(client.post(f"{API}/offerings/{w.it_n.id}/grades/publish", headers=admin_headers, json={"publish": True}))
    h = history(client, admin_headers, w.student1)
    assert h["sessions"][-1]["courses"][0]["status"] == "dropped_out" and h["gpa"] is None
    assert history(client, admin_headers, w.student3)["sessions"][-1]["courses"][0]["status"] == "completed"


# ---------- who sees what ----------
def test_the_admin_sees_the_reason_the_teacher_only_the_status(client, db, w, admin_headers, t1):
    ok(mark(client, admin_headers, w.student1))
    p = page(client, admin_headers, w.student1)
    assert (p["study_status"], p["status_on"]) == ("dropped_out", "2027-01-15")
    [s] = p["private"]["statuses"]
    assert (s["status"], s["reason"], s["session"], s["made_by"]) == ("dropped_out", "Moved to Pokhara", "Jan-Feb 2027", "admin admin1")
    r = client.get(f"{API}/students/{w.student1.id}", headers=t1)
    assert r.json()["student"]["study_status"] == "dropped_out" and "Pokhara" not in r.text


def test_a_student_never_sees_the_reason(client, db, w, admin_headers):
    ok(passed(client, admin_headers, w.student1, reason="Topper of the batch"))
    h = auth(client, "S001", "student")
    for path in ("/me", "/me/details", "/me/history"):
        assert "Topper" not in client.get(f"{API}{path}", headers=h).text
    assert client.get(f"{API}/me", headers=h).json()["student"]["study_status"] == "passed_out"


def test_the_filter(client, db, w, admin_headers):
    everybody = {"S001", "S002", "S003", "M001"}
    assert shown(client, admin_headers) == shown(client, admin_headers, show="all") == everybody
    ok(mark(client, admin_headers, w.student1))
    ok(passed(client, admin_headers, w.student2))
    ok(client.patch(f"{ADMIN}/users/{w.student3.id}/active", headers=admin_headers, json={"is_active": False}))
    assert shown(client, admin_headers) == {"S003", "M001"}  # login off: still studying
    assert shown(client, admin_headers, show="dropped_out") == {"S001"}
    assert shown(client, admin_headers, show="passed_out") == {"S002"}
    assert shown(client, admin_headers, show="login_off") == {"S003"}
    assert shown(client, admin_headers, show="all") == everybody
    assert client.get(f"{ADMIN}/students", headers=admin_headers, params={"show": "x"}).status_code == 422
    found = {h["title"]: h["subtitle"] for h in ok(client.get(f"{API}/search", headers=admin_headers, params={"q": "student S"})).json()["hits"]}
    assert found["student S001"].endswith("dropped out") and found["student S002"].endswith("passed out")
    assert found["student S003"].endswith("login off")


# ---------- login off is something else ----------
def test_login_off_stays_on_the_attendance_sheet(client, db, w, admin_headers, t1):
    ok(client.patch(f"{ADMIN}/users/{w.student1.id}/active", headers=admin_headers, json={"is_active": False}))
    assert try_login(client).status_code == 403
    assert sheet(client, t1, w.it_n)["S001"] == (None, True, "studying")
    ok(take(client, t1, w, {"student1": "A", "student3": "P"}))
    assert db.scalar(select(AttendanceRecord.status).where(AttendanceRecord.student_id == w.student1.id)) == "A"
    ok(client.patch(f"{ADMIN}/users/{w.student1.id}/active", headers=admin_headers, json={"is_active": True}))
    assert try_login(client).status_code == 200


def test_a_closed_login_is_opened_only_by_bringing_back(client, db, w, admin_headers):
    w.student1.must_change_password = True
    db.commit()
    ok(mark(client, admin_headers, w.student1))
    url = f"{ADMIN}/users/{w.student1.id}"
    for r in (client.patch(f"{url}/active", headers=admin_headers, json={"is_active": True}),
              client.post(f"{url}/reset-password", headers=admin_headers),
              client.post(f"{ADMIN}/users/temporary-passwords", headers=admin_headers, json={"user_ids": [w.student1.id]})):
        assert r.status_code == 409, r.text
    assert client.get(f"{ADMIN}/users/temporary-passwords", headers=admin_headers, params={"role": "student"}).json() == []


def test_a_student_with_records_is_not_deleted_but_marked(client, db, w, admin_headers):
    r = client.delete(f"{ADMIN}/students/{w.student1.id}", headers=admin_headers)
    assert r.status_code == 409 and "dropped out instead" in r.json()["detail"]
    db.expire_all()
    assert db.get(User, w.student1.id).is_active
    ok(mark(client, admin_headers, w.mba1))  # in no class; the status itself is a record
    r = client.delete(f"{ADMIN}/students/{w.mba1.id}", headers=admin_headers)
    assert r.status_code == 409 and "stays for good" in r.json()["detail"]


# ---------- not back into a class ----------
def test_nobody_who_left_gets_into_a_class(client, db, w, admin_headers):
    ok(mark(client, admin_headers, w.student1))
    ok(passed(client, admin_headers, w.student3))
    url = f"{ADMIN}/offerings/{w.it_n.id}/enrollments"
    r = client.post(url, headers=admin_headers, json={"student_ids": [w.student1.id, w.student3.id]})
    assert r.status_code == 422 and r.json()["detail"]["errors"] == ["student S001 (S001) has dropped out", "student S003 (S003) has passed out"]
    assert ok(client.post(f"{url}/whole-section", headers=admin_headers)).json() == {"enrolled": 0, "already_enrolled": 0}
    csv = "session,subject_code,section_name\nMar-Apr 2027,PY101,N\n"
    r = ok(client.post(f"{ADMIN}/timetable/import", headers=admin_headers, files={"file": ("x.csv", csv.encode(), "text/csv")}))
    assert r.json()["students_enrolled"] == 0


# ---------- 3.6: passed out ----------
def test_3_6_a_whole_section_passes_out_together(client, db, w, admin_headers):
    r = ok(passed(client, admin_headers, w.student3, w.student1, on="2027-01-20")).json()
    assert [(x["login_id"], x["classes"]) for x in r] == [("S001", [RUNNING, PLANNED]), ("S003", [RUNNING])]
    assert in_class(db, w.it_n) == {w.student1.id: "passed_out", w.student3.id: "passed_out"}
    assert last(client, admin_headers)["title"] == "Marked 2 students as passed out"
    assert history(client, admin_headers, w.student1)["sessions"][-1]["courses"][0]["status"] == "not_finished"


def test_3_6_all_or_nobody(client, db, w, admin_headers):
    ok(mark(client, admin_headers, w.student1))
    before = picture(db)
    r = passed(client, admin_headers, w.student1, w.student3, on="2027-01-20")
    assert r.status_code == 422 and r.json()["detail"] == {
        "message": "Nobody was changed", "errors": ["student S001 (S001) has dropped out already"]}
    assert picture(db) == before


MAY = {("PUT", "/me/photo"), ("DELETE", "/me/photo"), ("PUT", "/me/password"), ("PUT", "/auth/web/password"), ("POST", "/me/devices"),
       ("DELETE", "/me/logins/{device_id}"), ("PUT", "/me/notification-settings"), ("POST", "/me/notifications/read-all"), ("POST", "/me/notifications/opened"),
       ("POST", "/me/notifications/{notification_id}/read"), ("POST", "/offerings/{offering_id}/messages/read"),
       ("POST", "/notices/opened"), ("POST", "/resources/{resource_id}/opened")}  # reading is counted, nothing else


def test_3_6_the_login_stays_but_only_to_read(client, db, w, records, admin_headers):
    """Every address of the API: a student who passed out changes nothing but the few things in MAY."""
    ok(client.patch(f"{ADMIN}/academic-sessions/{w.current.id}/status", headers=admin_headers, json={"status": "completed"}))
    ok(passed(client, admin_headers, w.student1))
    h, before, wrong = auth(client, "S001", "student"), picture(db), []
    for (method, path), (who, _) in sorted(TABLE.items()):
        if who == "public":
            continue
        if method != "GET" and (method, path) not in MAY:
            r = ask(client, h, records, w, method, path)
            if r.status_code != 403:
                wrong.append((method, path, r.status_code))
        elif who in ("any", "student") and path != "/me/logins/{device_id}" and "password" not in path:
            r = ask(client, h, records, w, method, path)
            if r.status_code in (401, 403):
                wrong.append((method, path, r.status_code))
    assert not wrong and picture(db) == before
    assert "only read" in client.post(f"{API}/submissions/{records['submission_id']}/replies", headers=h, json={"body": "x"}).json()["detail"]
    new = {"current_password": PASSWORD, "new_password": "Another-pass-456"}
    assert client.put(f"{API}/me/password", headers=h, json=new).status_code == 200


# ---------- coming back (after dropping out: test_new_students.py) ----------
def test_who_passed_out_by_mistake_studies_again(client, db, w, admin_headers):
    ok(client.patch(f"{ADMIN}/users/{w.student1.id}/active", headers=admin_headers, json={"is_active": False}))
    ok(passed(client, admin_headers, w.student1))
    assert client.post(f"{ADMIN}/students/{w.student1.id}/bring-back", headers=admin_headers, json={"section_id": w.sec_m.id, "reason": " "}).status_code == 422
    assert back(client, admin_headers, w.student1, w.sec_x).status_code == 422  # a section of MBA
    r = ok(back(client, admin_headers, w.student1, w.sec_m)).json()
    assert (r["student_no"], r["study_status"], r["is_active"], r["section"]["name"]) == ("S001", "studying", True, "M")
    assert try_login(client).status_code == 200
    p = page(client, admin_headers, w.student1)
    assert p["status_on"] is None and [(s["status"], s["on_date"]) for s in p["private"]["statuses"]] == [
        ("studying", "2027-01-20"), ("passed_out", "2027-01-15")]
    assert history(client, admin_headers, w.student1)["sessions"][-1]["courses"][0]["status"] == "not_finished"
    assert last(client, admin_headers)["title"] == "Brought student S001 (S001) back to study"
    assert back(client, admin_headers, w.student1, w.sec_m).status_code == 409
    r = mark(client, admin_headers, w.student1, on="2027-01-19")
    assert r.status_code == 422 and "came back on 20 Jan 2027" in r.json()["detail"]
    ok(client.post(f"{ADMIN}/offerings/{w.it_n.id}/enrollments", headers=admin_headers, json={"student_ids": [w.student1.id]}))
    assert in_class(db, w.it_n)[w.student1.id] == "active"


# ---------- mistakes ----------
@pytest.mark.parametrize("how", [mark, passed])
def test_a_revert_puts_the_login_and_the_classes_back(client, db, w, admin_headers, t1, how):
    before = picture(db)
    ok(how(client, admin_headers, w.student1))
    change = last(client, admin_headers)
    what = "dropped out" if how is mark else "passed out"
    assert (change["kind"], change["title"]) == ("people", f"Marked student S001 (S001) as {what}")
    d = detail(client, admin_headers, change["id"])
    assert d["can_revert"] and d["also"] == []
    words = {(i["what"], f["name"], f["old"], f["new"]) for i in d["items"] for f in i["fields"]}
    assert ("Student", "Status", "Studying", what.capitalize()) in words
    assert ("Student in a class", "Status", "In the class", "Dropped out" if how is mark else "Not finished") in words
    ok(revert(client, admin_headers, change["id"]))
    assert picture(db) == before
    assert try_login(client).status_code == 200 and "S001" in sheet(client, t1, w.it_n)
    assert page(client, admin_headers, w.student1)["private"]["statuses"] == []
    ok(revert(client, admin_headers, last(client, admin_headers)["id"]))  # done again
    assert page(client, admin_headers, w.student1)["study_status"] == ("dropped_out" if how is mark else "passed_out")


def test_a_revert_that_closes_the_login_logs_out(client, db, w, admin_headers):
    ok(mark(client, admin_headers, w.student1))
    ok(revert(client, admin_headers, last(client, admin_headers)["id"]))
    phone = login(client, "S001", "student")
    ok(revert(client, admin_headers, last(client, admin_headers)["id"]))
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": phone["refresh_token"]}).status_code == 401
    assert try_login(client).status_code == 403


def test_only_the_last_change_of_the_status_can_be_reverted(client, db, w, admin_headers):
    ok(passed(client, admin_headers, w.student1))
    first = last(client, admin_headers)["id"]
    ok(back(client, admin_headers, w.student1, w.sec_n))
    d = detail(client, admin_headers, first)
    assert not d["can_revert"] and "was changed again later" in d["why_not"]
    assert revert(client, admin_headers, first).status_code == 409


def test_a_revert_never_puts_somebody_who_left_into_a_running_class(client, db, w, admin_headers):
    ok(client.delete(f"{ADMIN}/offerings/{w.it_n.id}/enrollments/{w.student3.id}", headers=admin_headers))
    taken_out = last(client, admin_headers)["id"]
    ok(mark(client, admin_headers, w.student3))
    d = detail(client, admin_headers, taken_out)
    assert not d["can_revert"] and d["why_not"].startswith("student S003 (S003) has dropped out, so this student can't be in a class")
    ok(revert(client, admin_headers, last(client, admin_headers)["id"]))
    ok(passed(client, admin_headers, w.student3))
    # brought back and in a class: "brought back" is not reverted under that class
    ok(back(client, admin_headers, w.student3, w.sec_n))
    came_back = last(client, admin_headers)["id"]
    ok(client.post(f"{ADMIN}/offerings/{w.it_n.id}/enrollments/whole-section", headers=admin_headers))
    assert not detail(client, admin_headers, came_back)["can_revert"]


def test_a_revert_of_other_details_works_after_dropping_out(client, db, w, admin_headers):
    ok(client.put(f"{ADMIN}/students/{w.student1.id}", headers=admin_headers, json={"full_name": "Asha Rai"}))
    renamed = last(client, admin_headers)["id"]
    ok(mark(client, admin_headers, w.student1))
    ok(revert(client, admin_headers, renamed))
    assert page(client, admin_headers, w.student1)["study_status"] == "dropped_out"


def test_a_session_that_is_deleted_leaves_the_status(client, db, w, admin_headers):
    ok(mark(client, admin_headers, w.mba1, on="2026-10-01"))  # a day between two sessions
    assert db.scalar(select(StudentStatus.academic_session_id)) is None
    assert page(client, admin_headers, w.mba1)["private"]["statuses"][0]["session"] is None
    assert db.scalar(select(Section.id).where(Section.id == w.sec_x.id))


# ---------- the phone and email of a student ----------
def test_only_the_office_changes_the_phone_and_email_of_a_student(client, db, w, admin_headers, t1):
    s1 = auth(client, "S001", "student")
    r = client.put(f"{API}/me/contact", headers=s1, json={"phone": "9800000009"})
    assert r.status_code == 403 and "office" in r.json()["detail"]
    ok(client.put(f"{ADMIN}/students/{w.student1.id}", headers=admin_headers, json={"phone": "9800000009"}))
    assert client.get(f"{API}/me", headers=s1).json()["phone"] == "9800000009"
    ok(client.put(f"{API}/me/contact", headers=t1, json={"phone": "9800000008"}))


def test_reports_count_leaving_a_revert_and_coming_back(client, db, w, admin_headers):
    def numbers():
        r = ok(client.get(f"{API}/reports", headers=admin_headers)).json()
        return r["studying"]["total"], r["by_session"][-1]["added"], r["by_session"][-1]["dropped_out"]

    total, added, dropped = numbers()
    ok(mark(client, admin_headers, w.student1))
    assert numbers() == (total - 1, added, dropped + 1)
    ok(revert(client, admin_headers, last(client, admin_headers)["id"]))
    assert numbers() == (total, added, dropped)  # a mistake: it never happened
    ok(mark(client, admin_headers, w.student1))
    back_from_list(client, admin_headers, w.student1, w.sec_n)
    assert numbers() == (total, added, dropped + 1)  # studies again, and did drop out

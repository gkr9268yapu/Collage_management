"""The page "Absent today" of Reception (Stage 12b part 3). The number in a test's name is the rule of the paper.

"Today" is Wed 20 Jan 2027 (see test_class_changes). student1 (S001) and student3 (S003) are in it_n; py_n is a second
class of student1 on the same days.
"""
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.models import AbsenceCall, AttendanceSheet, Enrollment, StudentProfile
from tests.conftest import PASSWORD, make_user
from tests.test_access_levels import boss, founder, manager, web  # noqa: F401  (fixtures)
from tests.test_changes import API, detail, last, ok, revert
from tests.test_class_changes import fixed, t1, take, w  # noqa: F401  (fixtures)
from tests.test_office_requests import b, m, shift, start_break  # noqa: F401  (fixtures)
from tests.test_push import phones, sender  # noqa: F401  (fixtures)
from tests.test_requests import TODAY, ask, asked, decide, s1, s3, two  # noqa: F401  (fixtures)

YESTERDAY = "2027-01-19"


@pytest.fixture
def desk(client, db, w):
    """Somebody at Reception."""
    make_user(db, "staff", "R1", levels=("reception",), full_name="Rina Desk")
    return web(client, "R1")


def page(client, h, day=None) -> dict:
    return ok(client.get(f"{API}/absent", headers=h, params={"day": day} if day else {})).json()


def states(client, h, day=None) -> dict:
    return {s["login_id"]: s["state"] for s in page(client, h, day)["students"]}


def one(client, h, day=None) -> dict:
    [s] = page(client, h, day)["students"]
    return s


def call(client, h, student, result="reason", reason="Has a fever", day=TODAY, correct=False):
    return client.put(f"{API}/absent/{student.id}/call", headers=h, json={
        "day": day, "result": result, "reason": reason if result == "reason" else None, "correct": correct})


def remove(client, h, student, day=TODAY):
    return client.delete(f"{API}/absent/{student.id}/call", headers=h, params={"day": day})


def py(client, h, w, status="A", day=TODAY):
    ok(client.put(f"{API}/offerings/{w.py_n.id}/attendance/day", headers=h, json={
        "date": day, "records": [{"student_id": w.student1.id, "status": status}]}))


# ---------- the list ----------
def test_9_4_absent_without_a_request_is_called(client, db, w, t1, desk):
    empty = page(client, desk)
    assert (empty["day"], empty["today"], empty["students"], empty["classes_taken"]) == (TODAY, TODAY, [], 0)
    ok(take(client, t1, w, {"student1": "A", "student3": "LP"}))  # late is not absent
    now = page(client, desk)
    assert (now["classes_taken"], now["classes_total"]) == (1, empty["classes_total"])
    [s] = now["students"]
    assert (s["login_id"], s["program"], s["section"], s["state"], s["call"], s["earlier"]) == ("S001", "BIT", "N", "to_call", None, [])
    assert s["missed"] == [{"subject": "Information Technology", "section": "N", "leave": "none"}]


def test_9_9_one_line_also_when_all_classes_are_missed(client, two, t1, desk, admin_headers):
    ok(take(client, t1, two, {"student1": "A", "student3": "P"}))
    py(client, admin_headers, two)
    assert [c["subject"] for c in one(client, desk)["missed"]] == ["Basic of Python", "Information Technology"]


def test_9_10_what_reception_sees(client, db, w, t1, s1, desk, admin_headers):
    p = db.get(StudentProfile, w.student1.id)
    p.user.phone, p.mobile_phone = "01-4412345", "9841 000 111"
    p.guardian_name, p.contact1_relationship, p.guardian_phone, p.contact1_phone2 = "Ram Rai", "Father", "9841000111", "9800000002"
    p.contact2_phone = "9800000003"
    db.commit()
    ok(decide(client, admin_headers, asked(client, s1, TODAY, reason="A private matter"), False, "No"))
    ok(take(client, t1, w, {"student1": "A", "student3": "P"}))
    s = one(client, desk)
    assert [(x["who"], x["phone"]) for x in s["phones"]] == [  # the father has the number of the student: once is enough
        ("Phone", "01-4412345"), ("Mobile", "9841 000 111"), ("Ram Rai, Father", "9800000002"), ("Emergency contact 2", "9800000003")]
    assert set(s) == {"id", "login_id", "full_name", "program", "section", "phones", "missed", "state", "call", "earlier", "why_not"}
    assert "private" not in str(s)  # the reason of the leave is only for the admin
    for closed in (f"/students/{w.student1.id}", f"/offerings/{w.it_n.id}/grades", "/admin/requests", "/changes", "/admin/students"):
        assert client.get(f"{API}{closed}", headers=desk).status_code in (403, 404), closed


def test_9_5_and_9_8_leave(client, w, t1, s1, s3, desk, admin_headers):
    first, second = asked(client, s1, TODAY), asked(client, s3, YESTERDAY, TODAY)
    ok(take(client, t1, w, {"student1": "A", "student3": "A"}))
    assert states(client, desk) == {"S001": "leave_waits", "S003": "leave_waits"}
    assert "Do not call yet" in call(client, desk, w.student1).json()["detail"]
    ok(decide(client, admin_headers, first))
    ok(decide(client, admin_headers, second, False, "There is a test"))
    assert states(client, desk) == {"S003": "to_call"}
    assert one(client, desk)["missed"][0]["leave"] == "refused"
    r = call(client, desk, w.student1)
    assert (r.status_code, r.json()["detail"]) == (409, f"{w.student1.full_name} is not absent without leave on this day")


def test_leave_for_one_class_does_not_excuse_the_other(client, two, t1, s1, desk, admin_headers):
    first = asked(client, s1, TODAY, classes=[two.py_n])
    ok(take(client, t1, two, {"student1": "A", "student3": "P"}))
    py(client, admin_headers, two)
    s = one(client, desk)
    assert s["state"] == "to_call" and [c["leave"] for c in s["missed"]] == ["waiting", "none"]
    ok(decide(client, admin_headers, first))
    assert [c["subject"] for c in one(client, desk)["missed"]] == ["Information Technology"]


def test_a_request_that_was_taken_back_counts_as_none(client, w, t1, s1, desk):
    ok(client.post(f"{API}/me/requests/{asked(client, s1, TODAY)}/take-back", headers=s1))
    ok(take(client, t1, w, {"student1": "A", "student3": "P"}))
    assert one(client, desk)["missed"][0]["leave"] == "none"


def test_after_a_section_change_each_class_counts_once(client, db, b, t1, s1, m, desk, admin_headers):
    ok(take(client, t1, b, {"student1": "A", "student3": "P"}, YESTERDAY))
    shift(client, s1, admin_headers, m, b, "now", "attendance_only")
    s = one(client, desk, YESTERDAY)
    assert s["section"] == "M" and s["missed"] == [{"subject": "Information Technology", "section": "M", "leave": "none"}]


def test_nobody_calls_who_does_not_study_any_more(client, db, w, t1, s1, m, desk, admin_headers):
    ok(take(client, t1, w, {"student1": "A", "student3": "A"}))
    ok(call(client, desk, w.student3))
    db.add(Enrollment(class_offering_id=w.it_n_planned.id, student_id=w.student3.id))
    db.commit()
    start_break(client, s1, admin_headers, m)
    assert states(client, desk) == {"S003": "called"}
    assert "is on a study break" in call(client, desk, w.student1).json()["detail"]


# ---------- the result ----------
def test_9_9_the_result_once_a_day(client, db, two, t1, desk, admin_headers):
    ok(take(client, t1, two, {"student1": "A", "student3": "A"}))
    assert "Write the reason" in call(client, desk, two.student1, reason="  ").json()["detail"]
    ok(call(client, desk, two.student1))
    ok(call(client, desk, two.student3, "no_answer"))
    assert states(client, desk) == {"S001": "called", "S003": "called"}
    s = page(client, desk)["students"]
    assert {x["login_id"]: (x["call"]["result"], x["call"]["reason"], x["call"]["called_by"]) for x in s} == {
        "S001": ("reason", "Has a fever", "Rina Desk"), "S003": ("no_answer", None, "Rina Desk")}
    make_user(db, "staff", "R2", levels=("reception",), full_name="Sita Desk")
    r = call(client, web(client, "R2"), two.student1)
    assert (r.status_code, r.json()["detail"]) == (409, f"Rina Desk has written a result for {two.student1.full_name} already")
    py(client, admin_headers, two)  # the next class of the day is missed too: still called only once
    assert states(client, desk)["S001"] == "called"


def test_corrected_the_same_day_and_the_old_text_stays(client, db, w, t1, desk):
    ok(take(client, t1, w, {"student1": "A", "student3": "P"}))
    ok(call(client, desk, w.student1, "no_answer"))
    ok(call(client, desk, w.student1, reason="Is ill", correct=True))
    ok(call(client, desk, w.student1, reason="Is ill until Friday", correct=True))
    s = one(client, desk)
    assert s["call"]["reason"] == "Is ill until Friday" and s["why_not"] is None
    assert [(e["result"], e["reason"], e["called_by"]) for e in s["earlier"]] == [
        ("reason", "Is ill", "Rina Desk"), ("no_answer", None, "Rina Desk")]
    db.rollback()
    c = db.scalar(select(AbsenceCall))
    c.called_at -= timedelta(days=1)
    db.commit()
    s = one(client, desk)
    assert "only on the day it was written" in s["why_not"]
    for r in (call(client, desk, w.student1, reason="x", correct=True), remove(client, desk, w.student1)):
        assert (r.status_code, r.json()["detail"]) == (403, s["why_not"])


def test_1_11_the_admin_corrects_later_and_that_stays(client, db, w, t1, desk, admin_headers):
    ok(take(client, t1, w, {"student1": "A", "student3": "P"}))
    ok(call(client, desk, w.student1))
    db.scalar(select(AbsenceCall)).called_at -= timedelta(days=3)
    db.commit()
    assert one(client, admin_headers)["why_not"] is None
    ok(call(client, admin_headers, w.student1, reason="Was at a wedding", correct=True))
    s = one(client, desk)
    assert "wrote this as Admin, so it stays" in s["why_not"] and s["earlier"][0]["reason"] == "Has a fever"
    assert call(client, desk, w.student1, reason="x", correct=True).status_code == 403


def test_written_for_the_wrong_student(client, db, w, t1, desk, boss):
    ok(take(client, t1, w, {"student1": "A", "student3": "A"}))
    ok(call(client, desk, w.student1))
    ok(remove(client, desk, w.student1))
    s = next(x for x in page(client, desk)["students"] if x["login_id"] == "S001")
    assert (s["state"], s["call"], s["earlier"][0]["reason"]) == ("to_call", None, "Has a fever")
    assert remove(client, desk, w.student1).status_code == 404
    ok(call(client, desk, w.student1, "no_answer"))  # a new first result, not a correction
    change = last(client, boss)
    assert (change["kind"], change["level"], change["title"]) == (
        "calls", "Reception", f"Wrote the result of the call to {w.student1.full_name} (S001), absent on 20 Jan 2027")


def test_1_14_the_founder_sees_and_reverts_it(client, w, t1, desk, boss, admin_headers):
    ok(take(client, t1, w, {"student1": "A", "student3": "P"}))
    ok(call(client, desk, w.student1))
    ok(call(client, desk, w.student1, "no_answer", correct=True))
    change = last(client, boss)
    assert change["title"].startswith("Corrected the result")
    d = detail(client, boss, change["id"])
    assert {(f["name"], f["old"], f["new"]) for f in d["items"][0]["fields"]} == {
        ("Result of the call", "Told the reason", "No answer"), ("Reason", "Has a fever", "–")}
    ok(revert(client, boss, change["id"]))
    assert one(client, desk)["call"]["reason"] == "Has a fever"
    assert ok(client.get(f"{API}/changes", headers=admin_headers, params={"kind": "calls"})).json() == []  # each its own level


def test_the_teacher_corrects_the_mark_after_the_call(client, w, t1, desk):
    ok(take(client, t1, w, {"student1": "A", "student3": "P"}))
    ok(call(client, desk, w.student1))
    ok(take(client, t1, w, {"student1": "P", "student3": "P"}))
    s = one(client, desk)
    assert (s["state"], s["missed"]) == ("called", [])  # the call is not lost


# ---------- other days ----------
def test_earlier_days_can_be_opened(client, db, w, t1, desk, admin_headers):
    ok(take(client, t1, w, {"student1": "A", "student3": "P"}, YESTERDAY))
    assert states(client, desk) == {}
    for h in (desk, admin_headers):
        assert states(client, h, YESTERDAY) == {"S001": "to_call"}
    ok(call(client, desk, w.student1, day=YESTERDAY))
    assert states(client, desk, YESTERDAY) == {"S001": "called"} and states(client, desk) == {}
    r = client.get(f"{API}/absent", headers=desk, params={"day": "2027-01-21"})
    assert (r.status_code, r.json()["detail"]) == (422, "This day has not come yet")
    saturday = page(client, desk, "2027-01-16")
    assert (saturday["classes_taken"], saturday["classes_total"]) == (0, 0)
    db.add(AttendanceSheet(class_offering_id=w.it_n.id, sheet_date=date(2027, 1, 16), taken_by=w.teacher1.id))
    db.commit()
    saturday = page(client, desk, "2027-01-16")  # a class that met on a free day counts too
    assert (saturday["classes_taken"], saturday["classes_total"]) == (1, 1)


def test_who_may_open_it(client, db, w, t1, s1, boss, desk):
    manager(db, "M9", "see_students", "decide_section")
    for h in (t1, s1, boss, web(client, "M9")):
        assert client.get(f"{API}/absent", headers=h).status_code == 403
        assert call(client, h, w.student1).status_code == 403
    # the app opens for the desk too, but only with the own pages (Stage 16)
    assert client.post(f"{API}/auth/login", json={"login_id": "R1", "password": PASSWORD}).status_code == 200

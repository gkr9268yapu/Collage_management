"""Stage 18: salary. The numbers are the rules of the college paper and the examples of the plan.
Classes: it_n 10:30 (T001), py_n 11:35 (T002), py_m 10:30 (T002), on Mon-Fri from 4 Jan 2027. The leave and classes of
January are written on Wed 20 Jan; the salaries are sent on Wed 3 Feb."""
import io
from datetime import date, datetime, time, timedelta

import pytest
from sqlalchemy import func, select

from app.models import (
    AttendanceSheet,
    ChangeLog,
    Employee,
    SalarySlip,
    SalaryTerm,
    SessionHoliday,
    StaffDay,
    TeacherAssignment,
    UserLevel,
)
from tests.conftest import auth, make_user
from tests.test_class_control import FRI, THU, WED, decide, mark, now, ok, w  # noqa: F401
from tests.test_leave import approved, ask, bell, boss, hr, manager, refused, setting, t1  # noqa: F401
from tests.test_permission_table import web_headers
from tests.test_staff_times import start_on

API = "/api/v1"
S = f"{API}/salaries"
JAN, FEB, MAR = "2027-01-01", "2027-02-01", "2027-03-01"
TUE = "2027-01-19"


@pytest.fixture
def feb(now) -> None:
    now.set("2027-02-03")


def amount(client, h, u, value=40000, month=JAN, **more):
    return client.put(f"{API}/employees/{u.id}/salary", headers=h, json={"from_month": month, "amount": value, **more})


def line(client, h, *people, kind="add", name="Transport", value=2000, first=JAN, last=None):
    return client.post(f"{S}/lines", headers=h, json={"user_ids": [u.id for u in people], "kind": kind, "name": name, "amount": value,
                                                     "first_month": first, "last_month": last})


def came(db, u, *days, late=0, absent=False):
    """Written as if this person scanned at 10:00, or so many minutes later."""
    for d in days:
        d = date.fromisoformat(d)
        db.add(StaffDay(user_id=u.id, day=d, arrived_at=None if absent else datetime.combine(d, time(10)) + timedelta(minutes=late), absent=absent,
                        reason="Not here" if absent else None, work_start=time(10), work_end=time(17), allowed=10))
    db.commit()


def page(client, h, month=None) -> dict:
    return ok(client.get(S, headers=h, params={"month": month} if month else {}))


def of(client, h, u, month=None) -> dict:
    return next(p for p in page(client, h, month)["people"] if p["employee"]["id"] == u.id)


def lines(p: dict) -> dict:
    return {x["name"]: x["amount"] for x in p["lines"]}


def send(client, h, *people, month=JAN, total=None, anyway=False):
    if total is None:
        total = sum(of(client, h, u, month)["total"] for u in people)
    return client.post(f"{S}/send", headers=h, json={"month": month, "user_ids": [u.id for u in people], "total": total, "anyway": anyway})


def agree(client, h, *slips):
    return client.post(f"{API}/salary-approvals/agree", headers=h, json={"slip_ids": [s["slip_id"] for s in slips], "total": sum(s["total"] for s in slips)})


def paid(client, h, *slips, on="2027-02-03"):
    return client.post(f"{S}/paid", headers=h, json={"slip_ids": [s["slip_id"] for s in slips], "paid_on": on})


def ids(*slips) -> dict:
    return {"slip_ids": [s["slip_id"] for s in slips]}


def until_paid(client, hr, boss, u, month=JAN, on="2027-02-03") -> dict:
    ok(send(client, hr, u, month=month))
    s = of(client, hr, u, month)
    ok(agree(client, boss, s))
    ok(paid(client, hr, s, on=on))
    return of(client, hr, u, month)


def part_time(client, hr, u, **more):
    ok(client.patch(f"{API}/employees/{u.id}", headers=hr, json={"part_time": True, **more}))


def mine(client, h) -> dict:
    return ok(client.get(f"{API}/me/salary", headers=h))


# ---------- the numbers: full time ----------
def test_the_example_of_the_plan(client, db, w, hr, boss, t1, now):
    ok(amount(client, hr, w.teacher1))
    ok(line(client, hr, w.teacher1))
    ok(line(client, hr, w.teacher1, kind="tax", name="Tax", value=500))
    approved(client, t1, hr, boss, FRI, kind="unpaid")
    came(db, w.teacher1, "2027-01-11", "2027-01-12", TUE, late=15)
    now.set("2027-02-03")
    p = of(client, hr, w.teacher1)
    assert lines(p) == {"Monthly salary": 40000, "Leave with deduction": -1333.33, "Late days": -666.67, "Transport": 2000, "Tax": -500}
    assert (p["total"], p["tax"], p["state"], p["open"]) == (39500, 500, "ready", [])
    late = next(x for x in p["lines"] if x["key"] == "late")
    assert late["note"] == "3 late days = 0.5 days of salary" and [d["day"] for d in late["details"]] == ["2027-01-11", "2027-01-12", TUE]
    assert "15 minutes late" in late["details"][0]["text"]


@pytest.mark.parametrize(("n", "cost"), [(0, None), (2, 0), (3, -500), (5, -500), (6, -1000)])
def test_late_days_count_in_groups_of_three(client, db, w, hr, feb, n, cost):
    ok(amount(client, hr, w.teacher1, 30000))
    came(db, w.teacher1, *[f"2027-01-{d}" for d in (11, 12, 13, 14, 15, 18)][:n], late=30)
    came(db, w.teacher1, "2027-01-20", late=10)  # inside the 10 minutes
    assert lines(of(client, hr, w.teacher1)).get("Late days") == cost


def test_the_late_days_start_again_each_month(client, db, w, hr, now):
    ok(amount(client, hr, w.teacher1, 30000))
    came(db, w.teacher1, "2027-01-28", "2027-01-29", "2027-02-01", late=30)
    now.set("2027-03-02")
    for month in (JAN, FEB):
        assert lines(of(client, hr, w.teacher1, month))["Late days"] == 0


def test_absent_without_leave_and_the_settings(client, db, w, hr, feb):
    ok(amount(client, hr, w.teacher1, 30000))
    came(db, w.teacher1, TUE, absent=True)
    came(db, w.teacher1, "2027-01-16", absent=True)  # a Saturday costs nothing
    db.add(SessionHoliday(academic_session_id=w.current.id, holiday_date=date(2027, 1, 18), name="Festival"))
    db.commit()
    came(db, w.teacher1, "2027-01-11", "2027-01-12", late=20)
    assert lines(of(client, hr, w.teacher1)) == {"Monthly salary": 30000, "Absent without leave": -1000, "Late days": 0}
    for key, value in (("salary_day_divisor", 26), ("salary_absent_cost", 0), ("salary_late_days", 2), ("salary_late_cost", 1)):
        setting(db, key, value)
    assert lines(of(client, hr, w.teacher1)) == {"Monthly salary": 30000, "Late days": -1153.85}
    setting(db, "salary_late_days", 0)
    assert lines(of(client, hr, w.teacher1)) == {"Monthly salary": 30000}


def test_a_half_day_of_leave_and_absent_on_the_same_day(client, db, w, hr, boss, t1, now):
    ok(amount(client, hr, w.teacher1, 30000))
    approved(client, t1, hr, boss, FRI, kind="unpaid", part="first")
    came(db, w.teacher1, FRI, absent=True)
    now.set("2027-02-03")
    assert lines(of(client, hr, w.teacher1)) == {"Monthly salary": 30000, "Leave with deduction": -500, "Absent without leave": -500}


def test_paid_leave_costs_nothing(client, db, w, hr, boss, t1, now):
    ok(amount(client, hr, w.teacher1, 30000))
    approved(client, t1, hr, boss, FRI)
    now.set("2027-02-03")
    assert lines(of(client, hr, w.teacher1)) == {"Monthly salary": 30000}


def test_starting_and_leaving_in_the_month(client, db, w, hr, feb):
    ok(amount(client, hr, w.teacher1, 31000))
    db.add(Employee(user_id=w.teacher1.id, first_day=date(2027, 1, 16)))
    db.commit()
    p = of(client, hr, w.teacher1)
    assert (p["total"], p["lines"][0]["note"]) == (16000, "16 of 31 days")
    e = db.get(Employee, w.teacher1.id)
    e.first_day, e.last_day = date(2026, 1, 1), date(2027, 1, 10)
    db.commit()
    assert of(client, hr, w.teacher1)["total"] == 10000
    e.last_day = date(2026, 12, 31)
    db.commit()
    assert w.teacher1.id not in [p["employee"]["id"] for p in page(client, hr)["people"]]


def test_away_the_whole_month_is_nothing_and_never_below_0(client, db, w, hr, boss, feb):
    ok(amount(client, hr, w.teacher1, 31000))
    work = [f"2027-01-{d:02}" for d in range(1, 32) if date(2027, 1, d).isoweekday() < 6]
    came(db, w.teacher1, *work, absent=True)
    p = of(client, hr, w.teacher1)
    assert lines(p)["Absent without leave"] == -31000 and p["total"] == 0
    ok(line(client, hr, w.teacher1, kind="deduct", name="Advance", value=700, last=JAN))
    p = of(client, hr, w.teacher1)
    assert (p["total"], p["carry"]) == (0, -700)


def test_what_is_left_over_goes_to_the_next_month(client, db, w, hr, boss, now):
    ok(amount(client, hr, w.teacher1, 1000))
    ok(line(client, hr, w.teacher1, kind="deduct", name="Advance", value=1700, last=JAN))
    now.set("2027-02-03")
    s = until_paid(client, hr, boss, w.teacher1)
    assert (s["total"], s["carry"]) == (0, -700)
    now.set("2027-03-02")
    p = of(client, hr, w.teacher1, FEB)
    assert lines(p) == {"Monthly salary": 1000, "Left over from an earlier month": -700} and p["total"] == 300
    until_paid(client, hr, boss, w.teacher1, FEB, "2027-03-02")
    now.set("2027-04-02")
    assert lines(of(client, hr, w.teacher1, MAR)) == {"Monthly salary": 1000}  # taken once


def test_a_new_amount_starts_on_the_first_of_a_month(client, w, hr, now):
    ok(amount(client, hr, w.teacher1, 30000))
    out = ok(amount(client, hr, w.teacher1, 35000, FEB))
    assert [(t["from_month"], t["amount"], t["may_delete"]) for t in out["terms"]] == [(FEB, 35000, True), (JAN, 30000, True)]
    now.set("2027-03-02")
    assert (of(client, hr, w.teacher1, JAN)["total"], of(client, hr, w.teacher1, FEB)["total"]) == (30000, 35000)
    refused(amount(client, hr, w.teacher1, 1, "2029-01-01"), 422, "more than a year away")
    assert ok(amount(client, hr, w.teacher1, 31000, "2027-02-17"))["terms"][0]["amount"] == 31000  # the same month, corrected


# ---------- the numbers: part time ----------
def test_7_7_a_part_time_teacher_is_paid_for_each_class(client, db, w, hr, now):
    part_time(client, hr, w.teacher2)
    now.set(WED, "18:00")
    t2 = auth(client, "T002", "teacher")
    for o, student in ((w.py_n, w.student1), (w.py_m, w.student2)):
        ok(mark(client, t2, o, WED, student=student))
    out = ok(amount(client, hr, w.teacher2, 500))
    assert (out["pay_kind"], out["terms"][0]["pay_kind"]) == ("class", "class") and out["subjects"][0]["name"] == w.py.name
    now.set("2027-02-03")
    p = of(client, hr, w.teacher2)
    assert (p["pay_kind"], p["total"], p["lines"][0]["note"]) == ("class", 1000, "2 classes × 500.00")
    assert next(q for q in p["open"] if q["kind"] == "class")["must"] is False  # the other days of January
    # one subject has another amount
    ok(amount(client, hr, w.teacher2, 500, rates=[{"subject_id": w.py.id, "amount": 650}]))
    p = of(client, hr, w.teacher2)
    assert lines(p) == {f"Classes of {w.py.name}": 1300}
    refused(amount(client, hr, w.teacher1, 500, rates=[{"subject_id": w.py.id, "amount": 650}]), 422, "Only a part-time teacher")
    refused(amount(client, hr, w.teacher2, 500, rates=[{"subject_id": w.py.id, "amount": 1}] * 2), 422, "there twice")


def test_8_1_the_substitute_is_paid_and_a_full_time_one_gets_nothing_extra(client, db, w, hr, now):
    for u in (w.teacher1, w.teacher3):
        part_time(client, hr, u)
        ok(amount(client, hr, u, 500))
    ok(decide(client, w, "substitute", w.it_n, day=WED, teacher_id=w.teacher3.id, reason=None, anyway=True))
    now.set(WED, "18:00")
    ok(mark(client, auth(client, "T003", "teacher"), w.it_n, WED, w=w))
    now.set("2027-02-03")
    assert (of(client, hr, w.teacher1)["total"], of(client, hr, w.teacher3)["total"]) == (0, 500)
    ok(client.patch(f"{API}/employees/{w.teacher3.id}", headers=hr, json={"part_time": False}))
    ok(amount(client, hr, w.teacher3, 30000))
    assert lines(of(client, hr, w.teacher3)) == {"Monthly salary": 30000}


def test_7_8_hr_confirms_a_class_without_attendance(client, db, w, hr, now):
    part_time(client, hr, w.teacher1)
    ok(amount(client, hr, w.teacher1, 500))
    now.set("2027-02-03")
    assert of(client, hr, w.teacher1)["total"] == 0
    ok(client.post(f"{API}/classes-taught", headers=hr, json={"offering_id": w.it_n.id, "for_day": TUE, "reason": "The phone was empty"}))
    assert of(client, hr, w.teacher1)["total"] == 500


def test_two_teachers_the_one_who_took_the_attendance_is_paid(client, db, w, hr, now):
    db.add(TeacherAssignment(class_offering_id=w.it_n.id, teacher_id=w.teacher3.id))
    db.commit()
    for u in (w.teacher1, w.teacher3):
        part_time(client, hr, u)
        ok(amount(client, hr, u, 500))
    ok(mark(client, auth(client, "T003", "teacher"), w.it_n, TUE, w=w))
    ok(mark(client, w.h, w.it_n, "2027-01-18", w=w))  # the admin: HR chooses
    now.set("2027-02-03")
    a, b = of(client, hr, w.teacher1), of(client, hr, w.teacher3)
    assert (a["total"], b["total"]) == (0, 500)
    assert [(c["day"], c["teacher_id"], len(c["teachers"])) for c in a["choices"]] == [("2027-01-18", None, 2)] and "choose" in [q["kind"] for q in b["open"]]
    body = {"offering_id": w.it_n.id, "for_day": "2027-01-18", "teacher_id": w.teacher1.id}
    refused(client.post(f"{S}/teacher", headers=hr, json=body | {"teacher_id": w.teacher2.id}), 422, "does not teach")
    refused(client.post(f"{S}/teacher", headers=hr, json=body | {"for_day": TUE}), 409, "Nothing has to be chosen")
    ok(client.post(f"{S}/teacher", headers=hr, json=body))
    assert (of(client, hr, w.teacher1)["total"], of(client, hr, w.teacher3)["total"]) == (500, 500)
    ok(client.post(f"{S}/teacher", headers=hr, json=body | {"teacher_id": w.teacher3.id}))  # chosen again
    assert (of(client, hr, w.teacher1)["total"], of(client, hr, w.teacher3)["total"]) == (0, 1000)


def test_another_teacher_later_does_not_change_what_was_paid(client, db, w, hr, boss, now):
    part_time(client, hr, w.teacher1)
    ok(amount(client, hr, w.teacher1, 500))
    ok(mark(client, w.h, w.it_n, TUE, w=w))  # the admin took it, and there is one teacher
    now.set("2027-02-03")
    ok(send(client, hr, w.teacher1, anyway=True))
    db.execute(TeacherAssignment.__table__.update().where(TeacherAssignment.class_offering_id == w.it_n.id).values(teacher_id=w.teacher3.id))
    db.commit()
    now.set("2027-03-02")
    assert "Correction of January 2027" not in lines(of(client, hr, w.teacher1, FEB))


def test_6_15_another_part_time_person_is_paid_by_the_day(client, db, w, hr, now):
    u = make_user(db, "staff", "E-1", full_name="Gopal Guard")
    part_time(client, hr, u)
    assert ok(amount(client, hr, u, 900))["pay_kind"] == "day"
    came(db, u, "2027-01-11", "2027-01-16", late=90)
    came(db, u, "2027-01-12", absent=True)
    now.set("2027-02-03")
    p = of(client, hr, u)
    assert (p["total"], p["lines"][0]["note"]) == (1800, "2 days × 900.00")


def test_the_kind_must_fit_the_person(client, w, hr, feb):
    ok(amount(client, hr, w.teacher1, 30000))
    part_time(client, hr, w.teacher1)
    p = of(client, hr, w.teacher1)
    assert p["state"] == "open" and "other_kind" in [q["kind"] for q in p["open"]]


# ---------- open questions ----------
def test_no_amount_must_be_written_first(client, w, hr, feb):
    p = of(client, hr, w.teacher1)
    assert (p["state"], p["open"][0]["kind"], p["open"][0]["must"], p["may_send"]) == ("open", "no_amount", True, False)
    refused(send(client, hr, w.teacher1, anyway=True), 409, "No amount is written")
    ok(amount(client, hr, w.teacher1, 0))  # somebody without a salary is not in the list
    assert w.teacher1.id not in [p["employee"]["id"] for p in page(client, hr)["people"]]


def test_8_5_open_questions_wait_or_are_sent_as_they_are(client, db, w, hr, boss, t1, now):
    ok(amount(client, hr, w.teacher1))
    ok(ask(client, t1, FRI))
    start_on(db, w, "2027-01-28")  # from then on a scan can be missing
    now.set("2027-02-03")
    p = of(client, hr, w.teacher1)
    assert {q["kind"]: q["days"] for q in p["open"]} == {"scan": ["2027-01-28", "2027-01-29"], "leave": [FRI, FRI]} and p["may_send"]
    refused(send(client, hr, w.teacher1), 409, "2 days without a scan")
    ok(send(client, hr, w.teacher1, anyway=True))
    special = ok(client.get(f"{API}/salary-approvals", headers=boss))[0]["people"][0]["special"]
    assert "Still open: 2 days without a scan" in special


# ---------- sending, agreeing, paying ----------
def test_the_whole_way(client, db, w, hr, boss, t1, feb):
    ok(amount(client, hr, w.teacher1))
    assert page(client, hr)["month"] == JAN and page(client, hr)["over"] is True
    refused(send(client, hr, w.teacher1, total=39999), 409, "numbers have changed")
    ok(send(client, hr, w.teacher1))
    refused(send(client, hr, w.teacher1, total=40000), 409, "sent already")
    assert bell(db, w.founder) == ["Salaries to agree: January 2027"] and mine(client, t1)["months"] == []
    s = ok(client.get(f"{API}/salary-approvals", headers=boss))[0]["people"][0]
    assert (s["state"], s["may_agree"], s["special"], s["sent_by"]) == ("sent", True, ["First salary in the system"], "Hira Rai")
    refused(paid(client, hr, s), 409, "only a salary that is agreed")
    refused(client.post(f"{API}/salary-approvals/agree", headers=boss, json=ids(s) | {"total": 1}), 409, "numbers have changed")
    ok(agree(client, boss, s))
    refused(agree(client, boss, s), 409, "does not wait")
    assert bell(db, w.hr) == ["Salaries agreed: January 2027"] and mine(client, t1)["months"] == []
    refused(paid(client, hr, s, on="2027-02-04"), 422, "still to come")
    refused(paid(client, hr, s, on="2026-12-31"), 422, "too long ago")
    ok(paid(client, hr, s))
    got = mine(client, t1)["months"]
    assert [(m["total"], m["paid_on"], m["state"], m["sent_by"], m["agreed_by"], m["special"]) for m in got] == [(40000, "2027-02-03", "paid", None, None, [])]
    assert bell(db, w.teacher1)[-1] == "Your salary for January 2027 was paid"
    # no amount in a notification or in the change history
    db.rollback()
    titles = list(db.scalars(select(ChangeLog.title).where(ChangeLog.kind == "salary").order_by(ChangeLog.id)))
    assert titles == ["Wrote the salary of teacher T001 (T001)", "Sent the salary of teacher T001 (T001) for January 2027 to be agreed",
                      "Agreed to the salary of teacher T001 (T001) for January 2027", "Wrote that the salary of teacher T001 (T001) for January 2027 was paid"]


def test_the_numbers_stay_after_sending(client, db, w, hr, feb):
    ok(amount(client, hr, w.teacher1))
    ok(send(client, hr, w.teacher1))
    ok(line(client, hr, w.teacher1))
    ok(amount(client, hr, w.teacher1, 50000))
    setting(db, "salary_day_divisor", 20)
    assert of(client, hr, w.teacher1)["total"] == 40000


def test_a_month_is_sent_only_when_it_is_over(client, db, w, hr):
    ok(amount(client, hr, w.teacher1))
    refused(send(client, hr, w.teacher1), 422, "January 2027 is not over")
    refused(client.get(S, headers=hr, params={"month": FEB}), 422, "still to come")
    db.add(Employee(user_id=w.teacher1.id, last_day=date(2027, 1, 15)))  # who left does not wait
    db.commit()
    assert of(client, hr, w.teacher1, JAN)["may_send"] is True
    ok(send(client, hr, w.teacher1))


def test_taking_back_before_and_after_the_yes(client, db, w, hr, boss, t1, feb):
    ok(amount(client, hr, w.teacher1))
    ok(send(client, hr, w.teacher1))
    s = of(client, hr, w.teacher1)
    assert s["may_take_back"] is True
    ok(client.post(f"{S}/take-back", headers=hr, json=ids(s)))
    assert of(client, hr, w.teacher1)["state"] == "ready"
    ok(amount(client, hr, w.teacher1, 41000))
    ok(send(client, hr, w.teacher1))
    s = of(client, hr, w.teacher1)
    ok(agree(client, boss, s))
    refused(client.post(f"{S}/take-back", headers=hr, json=ids(s)), 409, "waits for an answer")
    ok(client.post(f"{API}/salary-approvals/undo", headers=boss, json=ids(s)))
    assert bell(db, w.hr)[-1] == "Please do not pay yet: January 2027"
    ok(agree(client, boss, s))
    ok(paid(client, hr, s))
    refused(client.post(f"{API}/salary-approvals/undo", headers=boss, json=ids(s)), 409, "paid already")
    refused(client.post(f"{S}/paid/undo", headers=hr, json=ids(s) | {"reason": ""}), 422, "reason")
    ok(client.post(f"{S}/paid/undo", headers=hr, json=ids(s) | {"reason": "The wrong month"}))
    assert mine(client, t1)["months"] == [] and of(client, hr, w.teacher1)["state"] == "agreed"
    assert bell(db, w.founder)[-1] == "A salary is not paid after all" and bell(db, w.teacher1)[-1] == "Your salary for January 2027 is not paid yet"


def test_8_4_the_founder_asks_hr_about_one_person(client, db, w, hr, boss, feb):
    for u in (w.teacher1, w.teacher2):
        ok(amount(client, hr, u))
    ok(send(client, hr, w.teacher1, w.teacher2))
    a, b = of(client, hr, w.teacher1), of(client, hr, w.teacher2)
    ok(client.post(f"{API}/salary-approvals/{a['slip_id']}/ask", headers=boss, json={"question": "Why so much?"}))
    ok(agree(client, boss, b))  # the others go on
    a = of(client, hr, w.teacher1)
    assert (a["state"], a["may_send"], a["questions"][0]["question"]) == ("asked", False, "Why so much?")
    refused(send(client, hr, w.teacher1, anyway=True), 409, "has a question")
    url = f"{S}/questions/{a['questions'][0]['id']}/answer"
    refused(client.post(url, headers=boss, json={"answer": "No"}), 403, "HR answers")
    ok(client.post(url, headers=hr, json={"answer": "He teaches more"}))
    ok(client.post(url, headers=hr, json={"answer": "They teach more"}))  # corrected
    ok(send(client, hr, w.teacher1))
    refused(client.post(url, headers=hr, json={"answer": "Late"}), 409, "sent again")
    s = ok(client.get(f"{API}/salary-approvals", headers=boss))[0]["people"][0]
    assert s["questions"][0]["answer"] == "They teach more"
    ok(agree(client, boss, s))


def test_special_cases_come_first(client, db, w, hr, boss, now):
    for u in (w.teacher1, w.teacher2):
        ok(amount(client, hr, u))
    now.set("2027-02-03")
    for u in (w.teacher1, w.teacher2):
        until_paid(client, hr, boss, u)
    ok(amount(client, hr, w.teacher2, 60000, FEB))
    ok(line(client, hr, w.teacher2, name="Bonus", value=100, first=FEB, last=FEB))
    ok(line(client, hr, w.teacher2, kind="tax", name="Tax", value=50, first=FEB))
    ok(client.put(f"{API}/employees/{w.teacher2.id}/bank-account", headers=hr, json={"bank": "Nabil Bank", "account_name": "T Two", "account_number": "0012"}))
    now.set("2027-03-02")
    ok(send(client, hr, w.teacher1, w.teacher2, month=FEB))
    people = ok(client.get(f"{API}/salary-approvals", headers=boss))[0]["people"]
    assert [p["employee"]["login_id"] for p in people] == ["T002", "T001"] and people[1]["special"] == []
    assert people[0]["special"] == ["New amount: Rs 40,000.00 for a month before, now Rs 60,000.00 for a month", "The bank account is new",
                                    "New or changed every month: Tax, Rs -50.00", "Only this month: Bonus, Rs 100.00",
                                    "50% more than in January: Rs 40,000.00 before"]


# ---------- corrections ----------
def test_6_5_a_later_change_is_corrected_in_the_next_month(client, db, w, hr, boss, now):
    ok(amount(client, hr, w.teacher1, 30000))
    now.set("2027-02-03")
    until_paid(client, hr, boss, w.teacher1)
    came(db, w.teacher1, TUE, absent=True)  # HR writes it later
    assert of(client, hr, w.teacher1)["total"] == 30000
    setting(db, "salary_day_divisor", 20)  # January keeps its settings
    now.set("2027-03-02")
    p = of(client, hr, w.teacher1, FEB)
    c = next(x for x in p["lines"] if x["kind"] == "correction")
    assert (c["name"], c["amount"], p["total"]) == ("Correction of January 2027", -1000, 29000)
    assert c["details"][0]["text"] == "Absent without leave: 0.00 before, -1,000.00 now"
    until_paid(client, hr, boss, w.teacher1, FEB, "2027-03-02")
    now.set("2027-04-02")
    assert lines(of(client, hr, w.teacher1, MAR)) == {"Monthly salary": 30000}  # once
    db.execute(StaffDay.__table__.delete().where(StaffDay.user_id == w.teacher1.id))
    db.commit()
    assert lines(of(client, hr, w.teacher1, MAR))["Correction of January 2027"] == 1000  # and back again
    jan = of(client, hr, w.teacher1, JAN)
    ok(client.post(f"{S}/paid/undo", headers=hr, json=ids(jan) | {"reason": "By mistake"}))
    ok(client.post(f"{API}/salary-approvals/undo", headers=boss, json=ids(jan)))
    refused(client.post(f"{S}/take-back", headers=hr, json=ids(jan)), 409, "Take that one back first")
    assert of(client, hr, w.teacher1, JAN)["may_take_back"] is False


def test_who_left_still_gets_a_correction(client, db, w, hr, boss, now):
    ok(amount(client, hr, w.teacher1, 30000))
    now.set("2027-02-03")
    until_paid(client, hr, boss, w.teacher1)
    db.add(Employee(user_id=w.teacher1.id, last_day=date(2027, 1, 31)))
    db.commit()
    now.set("2027-03-02")
    assert w.teacher1.id not in [p["employee"]["id"] for p in page(client, hr, FEB)["people"]]
    ok(amount(client, hr, w.teacher1, 31000))
    p = of(client, hr, w.teacher1, FEB)
    assert lines(p) == {"Correction of January 2027": 1000} and p["open"] == [] and p["may_send"]


# ---------- amounts, lines, the bank account ----------
def test_a_line_for_many_people_and_its_end(client, db, w, hr, boss, now):
    for u in (w.teacher1, w.teacher2):
        ok(amount(client, hr, u))
    ok(line(client, hr, w.teacher1, w.teacher2, name="Dashain", value=40000, last=JAN))
    assert db.scalar(select(ChangeLog.title).order_by(ChangeLog.id.desc())) == "Added Dashain in the salary of 2 people"
    refused(line(client, hr, w.teacher1, first=FEB, last=JAN), 422, "before the first month")
    assert line(client, hr, w.teacher1, value=0).status_code == 422
    ok(line(client, hr, w.teacher1, name="Transport"))
    now.set("2027-02-03")
    ok(send(client, hr, w.teacher1))
    fixed = {x["name"]: x for x in ok(client.get(f"{API}/employees/{w.teacher1.id}/salary", headers=hr))["fixed"]}
    assert fixed["Transport"]["may_delete"] is False
    url = f"{S}/lines/{fixed['Transport']['id']}"
    refused(client.delete(url, headers=hr), 409, "was sent already")
    refused(client.patch(url, headers=hr, json={"amount": 5}), 409, "was sent already")
    ok(client.patch(url, headers=hr, json={"last_month": JAN}))  # it ends
    now.set("2027-03-02")
    assert lines(of(client, hr, w.teacher1, FEB)) == {"Monthly salary": 40000}
    ok(client.patch(url, headers=hr, json={"last_month": None}))
    assert lines(of(client, hr, w.teacher1, FEB))["Transport"] == 2000


def test_an_amount_that_was_used_stays(client, w, hr, feb):
    t = ok(amount(client, hr, w.teacher1))["terms"][0]
    ok(send(client, hr, w.teacher1))
    url = f"{API}/employees/{w.teacher1.id}/salary"
    refused(client.delete(f"{url}/{t['id']}", headers=hr), 409, "was sent already")
    t = ok(amount(client, hr, w.teacher1, 1, FEB))["terms"][0]
    assert len(ok(client.delete(f"{url}/{t['id']}", headers=hr))["terms"]) == 1
    assert client.delete(f"{API}/employees/{w.teacher2.id}/salary/{t['id']}", headers=hr).status_code == 404


def test_the_bank_account_is_seen_by_three(client, db, w, hr, boss, t1):
    url = f"{API}/employees/{w.teacher1.id}/bank-account"
    account = {"bank": "Nabil Bank", "account_name": "Teacher One", "account_number": "0012-345"}
    assert ok(client.put(url, headers=hr, json=account))["account"] == account
    assert client.put(url, headers=hr, json=account | {"account_number": "=1+1"}).status_code == 422
    assert bell(db, w.teacher1) == ["Your bank account was changed"]
    ok(client.put(url, headers=hr, json=account))
    assert len(bell(db, w.teacher1)) == 1  # nothing changed
    m = manager(client, db, "M1", "see_salaries", "decide_salaries")
    look = ok(client.get(f"{API}/employees/{w.teacher1.id}/salary", headers=m))
    assert (look["account"], look["shows_account"], look["why_not_change"]) == (None, False, "HR writes the salary of this person")
    assert ok(client.get(f"{API}/employees/{w.teacher1.id}/salary", headers=boss))["account"] == account and mine(client, t1)["account"] == account
    assert ok(client.delete(url, headers=hr))["account"] is None


# ---------- who ----------
def test_8_8_hr_never_writes_the_own_salary_and_the_founder_does_it_for_the_only_one(client, db, w, hr, boss):
    refused(amount(client, hr, w.hr), 403, "Nobody changes the own salary")
    refused(line(client, hr, w.hr), 403, "Nobody changes the own salary")
    refused(line(client, hr, w.teacher1, w.hr), 403, "own salary")
    refused(client.put(f"{API}/employees/{w.hr.id}/bank-account", headers=hr, json={"bank": "XX", "account_name": "XX", "account_number": "1234"}), 403, "own salary")
    refused(amount(client, boss, w.teacher1), 403, "HR writes the salary")
    ok(amount(client, boss, w.hr, 45000))
    make_user(db, "staff", "H2", levels=("hr",))
    refused(amount(client, boss, w.hr, 45000), 403, "HR writes the salary")
    ok(amount(client, web_headers(client, "H2"), w.hr, 46000))
    for u in (w.founder, w.student1):
        assert amount(client, hr, u).status_code == 404


def test_8_7_always_two_people(client, db, w, hr, boss, feb):
    both = make_user(db, "staff", "M2", levels=("hr", "management"), full_name="Both")
    ok(amount(client, hr, w.teacher1))
    ok(amount(client, hr, both))
    ok(send(client, hr, w.teacher1, both))
    a, b = of(client, hr, w.teacher1), of(client, hr, both)
    assert client.get(f"{API}/salary-approvals", headers=hr).status_code == 403
    m = manager(client, db, "M1", "see_salaries", "decide_salaries")
    manager_user = db.scalar(select(UserLevel.user_id).where(UserLevel.level == "management", UserLevel.user_id != both.id))
    ok(client.put(f"{API}/employees/{manager_user}/salary", headers=hr, json={"from_month": JAN, "amount": 50000}))
    own = next(p for p in page(client, hr)["people"] if p["employee"]["id"] == manager_user)
    ok(client.post(f"{S}/send", headers=hr, json={"month": JAN, "user_ids": [manager_user], "total": own["total"]}))
    own = next(p for p in page(client, m)["people"] if p["employee"]["id"] == manager_user)
    assert (own["may_agree"], own["why_not_agree"]) == (False, "Nobody agrees to the own salary")
    refused(agree(client, m, own), 403, "own salary")
    ok(agree(client, m, a))  # management agrees to the others
    refused(client.post(f"{API}/salary-approvals/undo", headers=web_headers(client, "M2"), json=ids(a)), 403, "access")
    ok(client.post(f"{API}/salary-approvals/undo", headers=boss, json=ids(a)))  # the founder is above management
    ok(agree(client, boss, a, b, own))
    refused(client.post(f"{API}/salary-approvals/undo", headers=m, json=ids(a)), 403, "Only the person who agreed")


def test_management_sees_only_with_the_tick(client, db, w, hr, boss, feb):
    ok(amount(client, hr, w.teacher1))
    see, leave = manager(client, db, "M1", "see_salaries"), manager(client, db, "M3", "decide_leave")
    p = page(client, see)
    assert (p["may_prepare"], p["may_download"]) == (False, False) and not any(x["may_send"] for x in p["people"])
    assert client.get(f"{API}/salary-approvals", headers=see).status_code == 403
    for h in (leave, w.h, auth(client, "T002", "teacher")):
        assert client.get(S, headers=h).status_code == 403
        assert client.get(f"{API}/employees/{w.teacher1.id}/salary", headers=h).status_code == 403
    assert "salary" in ok(client.get(f"{API}/employees/{w.teacher1.id}", headers=hr))["tabs"]


def test_a_founder_who_only_looks(client, db, w, hr, boss, feb):
    ok(amount(client, hr, w.teacher1))
    ok(send(client, hr, w.teacher1))
    s = of(client, hr, w.teacher1)
    ok(client.put(f"{API}/access/answers", headers=boss, json={"answered_by": "management"}))
    assert of(client, boss, w.teacher1)["may_agree"] is True  # nobody else can
    m = manager(client, db, "M1", "see_salaries", "decide_salaries")
    refused(agree(client, boss, s), 403, "only management answers")
    ok(agree(client, m, s))


# ---------- the own salary ----------
def test_only_the_own_slip(client, db, w, hr, boss, t1, feb):
    ok(amount(client, hr, w.teacher1))
    ok(client.put(f"{API}/employees/{w.teacher1.id}/bank-account", headers=hr, json={"bank": "Nabil Bank", "account_name": "Teacher One", "account_number": "0012"}))
    ok(send(client, hr, w.teacher1))
    s = of(client, hr, w.teacher1)
    assert client.get(f"{API}/me/salary/{s['slip_id']}/pdf", headers=t1).status_code == 404  # not paid yet
    ok(agree(client, boss, s))
    ok(paid(client, hr, s))
    url = f"{API}/me/salary/{s['slip_id']}"
    r = client.get(f"{url}/pdf", headers=t1)
    assert r.status_code == 200 and r.content[:5] == b"%PDF-" and r.headers["cache-control"] == "no-store"
    other = auth(client, "T002", "teacher")
    assert client.get(f"{url}/pdf", headers=other).status_code == 404
    assert client.post(f"{url}/questions", headers=other, json={"question": "Hello?"}).status_code == 404
    for h in (hr, boss):
        assert client.get(f"{S}/{s['slip_id']}/pdf", headers=h).status_code == 200


def test_a_question_about_the_own_salary(client, db, w, hr, boss, t1, feb):
    ok(amount(client, hr, w.teacher1))
    s = until_paid(client, hr, boss, w.teacher1)
    url = f"{API}/me/salary/{s['slip_id']}/questions"
    q = ok(client.post(url, headers=t1, json={"question": "Why no transport?"}))["months"][0]["questions"][0]
    refused(client.post(url, headers=t1, json={"question": "And why?"}), 409, "still waits")
    assert client.delete(f"{API}/me/salary/questions/{q['id']}", headers=auth(client, "T002", "teacher")).status_code == 404
    ok(client.delete(f"{API}/me/salary/questions/{q['id']}", headers=t1))
    q = ok(client.post(url, headers=t1, json={"question": "Why no tax?"}))["months"][0]["questions"][0]
    assert bell(db, w.hr)[-1] == "Question about the salary: teacher T001"
    got = ok(client.get(f"{S}/questions", headers=hr))
    assert [(x["question"]["question"], x["may_answer"]) for x in got] == [("Why no tax?", True)]
    ok(client.post(f"{S}/questions/{q['id']}/answer", headers=hr, json={"answer": "It is below the limit"}))
    assert ok(client.get(f"{S}/questions", headers=hr)) == [] and len(ok(client.get(f"{S}/questions?answered=true", headers=hr))) == 1
    assert mine(client, t1)["months"][0]["questions"][0]["answer"] == "It is below the limit"
    refused(client.delete(f"{API}/me/salary/questions/{q['id']}", headers=t1), 409, "answered already")


# ---------- Excel and the change history ----------
def test_the_excel_list(client, db, w, hr, boss, feb):
    from openpyxl import load_workbook

    w.teacher1.full_name = "=1+1"
    db.commit()
    ok(amount(client, hr, w.teacher1))
    ok(line(client, hr, w.teacher1, kind="tax", name="Tax", value=400))
    ok(client.put(f"{API}/employees/{w.teacher1.id}/bank-account", headers=hr, json={"bank": "Nabil Bank", "account_name": "One", "account_number": "0012"}))
    refused(client.get(f"{S}/excel?month={JAN}", headers=hr), 409, "No salary of January 2027 is agreed")
    ok(send(client, hr, w.teacher1))
    ok(agree(client, boss, of(client, hr, w.teacher1)))
    sheet = load_workbook(io.BytesIO(client.get(f"{S}/excel?month={JAN}", headers=hr).content)).active
    row = sheet[2]
    assert [c.value for c in row] == ["T001", "=1+1", "Nabil Bank", "One", "0012", None, 400, 39600, "Agreed"] and row[1].data_type != "f"
    db.rollback()
    assert db.scalar(select(ChangeLog.title).order_by(ChangeLog.id.desc())) == "Downloaded the salaries of 1 person for January 2027"


def test_an_amount_is_reverted_in_the_change_history(client, db, w, hr, boss, feb):
    ok(amount(client, hr, w.teacher1, 30000))
    ok(amount(client, hr, w.teacher1, 33000))
    rows = [c for c in ok(client.get(f"{API}/changes", headers=hr)) if c["kind"] == "salary"]
    one = ok(client.get(f"{API}/changes/{rows[0]['id']}", headers=hr))
    assert rows[0]["title"] == "Changed the salary of teacher T001 (T001)" and "Rs 33000.00" in str(one) and "January 2027" in str(one)
    ok(client.post(f"{API}/changes/{rows[0]['id']}/revert", headers=hr, json={"reason": "A mistake"}))
    assert of(client, hr, w.teacher1)["total"] == 30000
    ok(client.post(f"{API}/changes/{rows[1]['id']}/revert", headers=hr, json={"reason": "A mistake"}))
    assert of(client, hr, w.teacher1)["open"][0]["kind"] == "no_amount"
    ok(amount(client, hr, w.teacher1, 30000))
    ok(send(client, hr, w.teacher1))
    sent = next(c for c in ok(client.get(f"{API}/changes", headers=hr)) if c["title"].startswith("Sent the salary"))
    refused(client.post(f"{API}/changes/{sent['id']}/revert", headers=hr, json={"reason": "A mistake"}), 403, "its own way back")


def test_hr_can_not_revert_the_own_salary(client, db, w, hr, boss):
    ok(amount(client, boss, w.hr, 45000))
    c = next(c for c in ok(client.get(f"{API}/changes", headers=boss)) if c["kind"] == "salary")
    assert client.post(f"{API}/changes/{c['id']}/revert", headers=hr, json={"reason": "More please"}).status_code in (403, 404, 409)
    db.rollback()
    assert db.scalar(select(func.count()).select_from(SalaryTerm)) == 1


def test_nobody_else_sees_salaries_in_the_change_history(client, db, w, hr, boss, feb):
    ok(amount(client, hr, w.teacher1))
    c = next(c for c in ok(client.get(f"{API}/changes", headers=hr)) if c["kind"] == "salary")
    access = manager(client, db, "M1", "decide_access")
    for h in (w.h, access, manager(client, db, "M3", "decide_leave"), auth(client, "T001", "teacher")):
        assert not [x for x in ok(client.get(f"{API}/changes", headers=h)) if x["kind"] == "salary"]
        assert client.get(f"{API}/changes/{c['id']}", headers=h).status_code in (403, 404)


def test_the_money_of_100_people_stays_quick(client, db, w, hr, feb):
    """The list asks the database for all people together."""
    from sqlalchemy import event

    people = [make_user(db, "staff", f"E-{i}") for i in range(100, 130)]
    db.add_all(SalaryTerm(user_id=u.id, from_month=date(2027, 1, 1), pay_kind="month", amount=20000) for u in people)
    db.commit()
    db.expire_all()
    n = []
    event.listen(db.get_bind(), "before_cursor_execute", count := lambda *a: n.append(a[2][:150]))
    page(client, hr)
    event.remove(db.get_bind(), "before_cursor_execute", count)
    assert len(n) < 45, n
    assert db.scalar(select(func.count()).select_from(SalarySlip)) == 0 and db.scalar(select(func.count()).select_from(AttendanceSheet)) == 0

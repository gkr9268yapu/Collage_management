"""Stage 16 parts 2 and 3: leave of employees, and the classes of a teacher on leave. The numbers are the rules of the
college paper. Today is Wed 20 Jan 2027, 09:00; the classes are those of tests/test_class_control.py:
it_n 10:30-11:30 (T001), py_n 11:35-12:35 (T002), py_m 10:30-11:30 (T002). T003 teaches nothing."""
from datetime import date

import pytest
from sqlalchemy import select

from app.models import ClassChange, EmployeeLeave, EmployeeLeaveDay, ManagementRight, Message, Notification, SessionHoliday, Setting, User, UserLevel
from app.services import employee_leave
from tests.conftest import auth, make_user
from tests.test_class_control import FRI, SAT, THU, WED, decide, now, ok, w  # noqa: F401
from tests.test_permission_table import web_headers

API = "/api/v1"
MON, TUE = "2027-01-25", "2027-01-26"


def refused(r, code: int, text: str):
    assert r.status_code == code and text in r.text, r.text


@pytest.fixture
def hr(client, db, w) -> dict:
    w.hr = make_user(db, "staff", "H1", levels=("hr",), full_name="Hira Rai")
    return web_headers(client, "H1")


@pytest.fixture
def boss(client, db, w) -> dict:
    w.founder = make_user(db, "staff", "F1", levels=("founder",), full_name="First Founder")
    return web_headers(client, "F1")


@pytest.fixture
def t1(client, w) -> dict:
    return auth(client, "T001", "teacher")


def manager(client, db, login="M1", *rights):
    u = make_user(db, "staff", login, levels=("management",), full_name=f"Manager {login}")
    db.add_all(ManagementRight(user_id=u.id, right_key=r) for r in rights or ("decide_leave",))
    db.commit()
    return web_headers(client, login)


def setting(db, key, value):
    db.get(Setting, key).setting_value = str(value)
    db.commit()


def days(first, last=None, part="day"):
    return {"first_day": first, "last_day": last or first, "part": part}


def ask(client, h, first, last=None, kind="paid", part="day", reason="A family event"):
    return client.post(f"{API}/me/leave", headers=h, json={**days(first, last, part), "kind": kind, "reason": reason})


def asked(client, h, *a, **k) -> dict:
    return ok(ask(client, h, *a, **k))["leaves"][0]


def send(client, h, leave, kind="paid", **more):
    return client.post(f"{API}/leave/{leave['id']}/send", headers=h, json={"kind": kind, **more})


def answer(client, h, leave, approve=True, text=None):
    return client.post(f"{API}/leave-approvals/{leave['id']}/decision", headers=h, json={"approve": approve, "answer": text})


def approved(client, who, hr, boss, *a, **k) -> dict:
    leave = asked(client, who, *a, **k)
    ok(send(client, hr, leave, leave["asked_kind"]))
    return ok(answer(client, boss, leave))


def balance(client, h) -> dict:
    return ok(client.get(f"{API}/me/leave", headers=h))["balance"]


def bell(db, user) -> list[str]:
    db.rollback()
    return list(db.scalars(select(Notification.title).where(Notification.user_id == user.id).order_by(Notification.id)))


def gone(db, l) -> list[tuple]:
    db.rollback()
    return [(d.day.isoformat(), d.kind, float(d.amount)) for d in db.scalars(
        select(EmployeeLeaveDay).where(EmployeeLeaveDay.leave_id == l["id"]).order_by(EmployeeLeaveDay.day, EmployeeLeaveDay.kind))]


# ---------- asking, checking, approving ----------
def test_the_whole_way(client, db, w, hr, boss, t1):
    look = ok(client.post(f"{API}/me/leave/preview", headers=t1, json=days(THU, MON)))
    assert (look["days"], look["dates"], look["classes"], look["problem"]) == (3, [THU, FRI, MON], 3, None)  # Sat and Sun are free
    assert [(p["kind"], p["days"]["paid"], p["days"]["unpaid"], p["enough"]) for p in look["plans"]] == [("paid", 3, 0, True), ("unpaid", 0, 3, True)]
    leave = asked(client, t1, MON, "2027-01-27")
    assert (leave["status"], leave["days"], leave["may_take_back"], leave["sent_late"]) == ("waiting", 3, True, False)
    assert bell(db, w.hr) == ["Leave to check: teacher T001"]
    # it is not with the founder yet (6.8)
    assert ok(client.get(f"{API}/leave-approvals", headers=boss)) == [] and answer(client, boss, leave).status_code == 409
    assert client.get(f"{API}/leave-approvals/{leave['id']}", headers=boss).status_code == 404
    page = ok(client.get(f"{API}/leave", headers=hr))
    assert [x["id"] for x in page["check"]] == [leave["id"]] and page["check"][0]["may_check"] is True
    one = ok(client.get(f"{API}/leave/{leave['id']}", headers=hr))
    assert (one["reason"], one["balances"][0]["paid_left"], len(one["classes"])) == ("A family event", 12, 3)
    ok(send(client, hr, leave, note="Please say yes"))
    assert balance(client, t1)["paid_waiting"] == 3 and balance(client, t1)["paid_left"] == 9
    assert bell(db, w.founder) == ["Leave, please answer: teacher T001"]
    assert ok(client.get(f"{API}/leave-approvals", headers=boss))[0]["note"] == "Please say yes"
    out = ok(answer(client, boss, leave))
    assert (out["status"], out["answered_by"], out["split"]) == ("approved", "First Founder", {"paid": 3, "sick": 0, "unpaid": 0})
    b = balance(client, t1)
    assert (b["paid"], b["paid_used"], b["paid_waiting"], b["paid_left"], b["first"]) == (12, 3, 0, 9, "2027-01-01")
    assert bell(db, w.teacher1) == ["Your leave was approved"] and bell(db, w.hr)[-1] == "Leave approved: teacher T001"
    assert ok(client.get(f"{API}/me/leave", headers=t1))["leaves"][0]["note"] is None  # only for who approves
    line = ok(client.get(f"{API}/changes", headers=boss))[0]
    assert (line["title"], line["kind"]) == ("Approved the leave of teacher T001 (T001), 25 Jan 2027 to 27 Jan 2027", "leave")
    assert "own way back" in ok(client.get(f"{API}/changes/{line['id']}", headers=boss))["why_not"]
    assert ok(client.get(f"{API}/leave/answered", headers=hr))[0]["id"] == leave["id"]
    assert [x["id"] for x in ok(client.get(f"{API}/leave", headers=hr))["coming"]] == [leave["id"]]


@pytest.mark.parametrize(("body", "code", "why"), [
    ({**days(FRI, THU), "kind": "paid"}, 422, "before the first day"),
    ({**days(THU, FRI, "first"), "kind": "paid"}, 422, "only possible for one day"),
    ({**days(SAT, "2027-01-24"), "kind": "paid"}, 422, "free days or holidays"),
    ({**days("2029-01-24"), "kind": "paid"}, 422, "more than a year away"),
    ({**days(FRI), "kind": None}, 422, "Choose the kind"),
    ({**days(FRI), "kind": "sick"}, 422, "Choose the kind"),  # sick days are a part of the paid days
    ({**days(FRI), "kind": "paid", "reason": " "}, 422, "reason"),
])
def test_what_can_not_be_asked(client, w, t1, body, code, why):
    refused(client.post(f"{API}/me/leave", headers=t1, json={"reason": "Family", **body}), code, why)


def test_free_days_and_holidays_do_not_count(client, db, w, hr, t1):
    db.add(SessionHoliday(academic_session_id=w.current.id, holiday_date=date(2027, 1, 22), name="Festival"))
    db.commit()
    look = ok(client.post(f"{API}/me/leave/preview", headers=t1, json=days(THU, MON)))
    assert look["dates"] == [THU, MON]
    ok(client.patch(f"{API}/employees/{w.teacher3.id}", headers=hr, json={"weekdays": [7, 1]}))  # the own working days
    look = ok(client.post(f"{API}/me/leave/preview", headers=auth(client, "T003", "teacher"), json=days(THU, MON)))
    assert look["dates"] == ["2027-01-24", MON]


def test_half_days(client, db, w, hr, boss, t1):
    first = asked(client, t1, FRI, part="first")
    assert first["days"] == 0.5
    refused(ask(client, t1, FRI), 409, "There is a leave on these days already: Fri 22 Jan, first half of the day")
    second = asked(client, t1, FRI, part="second", kind="unpaid")
    for x, kind in ((first, "paid"), (second, "unpaid")):
        ok(send(client, hr, x, kind))
        ok(answer(client, boss, x))
    assert (balance(client, t1)["paid_used"], balance(client, t1)["unpaid"]) == (0.5, 0.5)


def test_6_4_hr_changes_the_kind_and_the_employee_is_told(client, db, w, hr, boss, t1):
    leave = asked(client, t1, FRI)
    out = ok(send(client, hr, leave, "unpaid"))
    assert (out["asked_kind"], out["kind"], out["split"]["unpaid"]) == ("paid", "unpaid", 1)
    assert bell(db, w.teacher1) == ["HR changed your leave to leave with deduction"]


def test_6_3_and_6_6_too_few_paid_days(client, db, w, hr, boss, t1):
    setting(db, "paid_leave_days", 2.5)
    leave = asked(client, t1, MON, "2027-01-28")  # 4 days
    out = ok(send(client, hr, leave))
    assert out["split"] == {"paid": 2.5, "sick": 0, "unpaid": 1.5}
    assert gone(db, leave) == [(MON, "paid", 1), (TUE, "paid", 1), ("2027-01-27", "paid", 0.5), ("2027-01-27", "unpaid", 0.5), ("2027-01-28", "unpaid", 1)]
    assert (out["plans"][0]["enough"], out["extra_reason"]) == (False, None)
    ok(client.post(f"{API}/leave/{leave['id']}/undo", headers=hr))
    assert gone(db, leave) == [] and balance(client, t1)["paid_left"] == 2.5
    out = ok(send(client, hr, leave, extra_reason="Worked in the holidays"))
    assert (out["split"]["paid"], out["extra_reason"]) == (4, "Worked in the holidays")
    ok(answer(client, boss, leave))
    assert balance(client, t1)["paid_left"] == 0 and balance(client, t1)["paid_used"] == 4
    # a reason that is not needed is not kept
    setting(db, "paid_leave_days", 30)
    assert ok(send(client, hr, asked(client, t1, "2027-02-01"), extra_reason="no need"))["extra_reason"] is None


def test_the_same_paid_day_is_never_used_twice(client, db, w, hr, boss, t1):
    setting(db, "paid_leave_days", 1)
    a, b = asked(client, t1, MON), asked(client, t1, TUE)
    assert ok(send(client, hr, a))["split"]["paid"] == 1
    assert ok(send(client, hr, b))["split"] == {"paid": 0, "sick": 0, "unpaid": 1}


def test_sick_days_counted_apart(client, db, w, hr, boss, t1):
    setting(db, "sick_leave_days", 1)
    assert ok(client.get(f"{API}/me/leave", headers=t1))["kinds"] == ["paid", "sick", "unpaid"]
    out = approved(client, t1, hr, boss, MON, TUE, "sick")
    assert out["split"] == {"paid": 0, "sick": 1, "unpaid": 1}
    b = balance(client, t1)
    assert (b["sick_left"], b["paid_left"], b["unpaid"]) == (0, 12, 1)


def test_the_leave_year_can_begin_in_april_and_each_year_has_its_own_days(client, db, w, hr, boss, now):
    setting(db, "leave_year_month", 4), setting(db, "leave_year_day", 14), setting(db, "paid_leave_days", 1)
    now.set("2027-04-09")
    t3 = auth(client, "T003", "teacher")
    assert (balance(client, t3)["first"], balance(client, t3)["last"]) == ("2026-04-14", "2027-04-13")
    leave = asked(client, t3, "2027-04-12", "2027-04-15")  # Mon to Thu, two days in each year
    out = ok(send(client, hr, leave))
    assert gone(db, leave) == [("2027-04-12", "paid", 1), ("2027-04-13", "unpaid", 1), ("2027-04-14", "paid", 1), ("2027-04-15", "unpaid", 1)]
    assert [b["first"] for b in out["balances"]] == ["2026-04-14", "2027-04-14"]


def test_an_own_number_of_paid_days(client, w, hr, t1):
    ok(client.patch(f"{API}/employees/{w.teacher1.id}", headers=hr, json={"paid_days": 4.5}))
    assert balance(client, t1)["paid"] == 4.5


def test_part_time_has_no_kind_and_no_paid_days(client, db, w, hr, boss, t1):
    ok(client.patch(f"{API}/employees/{w.teacher1.id}", headers=hr, json={"part_time": True}))
    me = ok(client.get(f"{API}/me/leave", headers=t1))
    assert (me["part_time"], me["kinds"], me["balance"]) == (True, [], None)
    leave = asked(client, t1, FRI, kind=None)
    out = ok(send(client, hr, leave, None))
    assert (out["kind"], out["days"], out["balances"], out["plans"]) == (None, 1, [], [])
    ok(answer(client, boss, leave))
    assert gone(db, leave) == []


# ---------- who may do what ----------
def test_6_7_the_leave_of_hr_goes_directly_to_the_founder(client, db, w, hr, boss):
    leave = asked(client, hr, FRI)
    assert (leave["status"], leave["checked_by"]) == ("sent", None)
    refused(send(client, hr, leave), 403, "Nobody checks the own leave")
    refused(client.post(f"{API}/leave/{leave['id']}/undo", headers=hr), 403, "own leave")
    make_user(db, "staff", "H2", levels=("hr",))
    refused(client.post(f"{API}/leave/{leave['id']}/undo", headers=web_headers(client, "H2")), 409, "HR has sent")
    assert ok(answer(client, boss, leave))["split"]["paid"] == 1


def test_without_hr_nothing_gets_stuck(client, db, w, boss, t1):
    assert asked(client, t1, FRI)["status"] == "sent"
    # HR leaves while something waits there
    h = make_user(db, "staff", "H1", levels=("hr",))
    leave = asked(client, t1, MON)
    assert leave["status"] == "waiting" and answer(client, boss, leave).status_code == 409
    db.delete(db.get(UserLevel, (h.id, "hr")))
    db.commit()
    assert [x["may_answer"] for x in ok(client.get(f"{API}/leave-approvals", headers=boss))] == [True, True]
    assert ok(answer(client, boss, leave))["split"]["paid"] == 1


def test_6_10_who_checked_or_wrote_it_can_not_approve_it(client, db, w, boss, t1):
    both = make_user(db, "staff", "B1", levels=("hr", "management"), full_name="Both")
    db.add(ManagementRight(user_id=both.id, right_key="decide_leave"))
    db.commit()
    h = web_headers(client, "B1")
    leave = asked(client, t1, FRI)
    ok(send(client, h, leave))
    refused(answer(client, h, leave), 403, "You checked this leave yourself")
    own = asked(client, h, FRI)
    refused(answer(client, h, own), 403, "Nobody answers the own leave")
    assert own["id"] not in [x["id"] for x in ok(client.get(f"{API}/leave-approvals", headers=h))]
    ok(answer(client, boss, leave))
    ok(answer(client, boss, own))


def test_management_needs_the_tick_and_one_answer_is_enough(client, db, w, hr, boss, t1):
    yes, no = manager(client, db, "M1"), manager(client, db, "M2", "see_employees")
    leave = asked(client, t1, FRI)
    ok(send(client, hr, leave))
    assert answer(client, no, leave).status_code == 403
    assert client.get(f"{API}/leave", headers=yes).status_code == 403  # the page of HR
    ok(answer(client, yes, leave))
    refused(answer(client, boss, leave), 409, "does not wait")
    assert [c["kind"] for c in ok(client.get(f"{API}/changes", headers=yes))] == ["leave"]
    # the tab Leave of an employee: with the tick "Employees"
    assert len(ok(client.get(f"{API}/employees/{w.teacher1.id}/leave", headers=no))["leaves"]) == 1


def test_1_4_only_management_answers_when_the_founder_chose_so(client, db, w, hr, boss, t1):
    setting(db, "requests_answered_by", "management")
    leave = asked(client, t1, FRI)
    ok(send(client, hr, leave))
    assert bell(db, w.founder) == ["Leave, please answer: teacher T001"]  # nobody in management can, so it is the founder
    m = manager(client, db, "M1")
    refused(answer(client, boss, leave), 403, "only management answers")
    ok(answer(client, m, leave))
    own = asked(client, m, MON)  # the only one in management: the founder again
    ok(send(client, hr, own))
    ok(answer(client, boss, own))


def test_the_founder_does_not_ask_and_a_student_has_no_leave_page(client, w, boss):
    refused(ask(client, boss, FRI), 422, "founder does not ask")
    assert client.get(f"{API}/me/leave", headers=auth(client, "S001", "student")).status_code == 403


def test_hr_writes_a_leave_for_a_guard(client, db, w, hr, boss):
    guard = make_user(db, "staff", "E-1001", full_name="Gita Lama")
    body = {"employee_id": guard.id, **days(WED), "kind": "paid", "reason": "Ill, called at 7", "note": "Third time"}
    look = ok(client.post(f"{API}/employees/{guard.id}/leave/preview", headers=hr, json=days(WED)))
    assert look["days"] == 1
    out = ok(client.post(f"{API}/leave", headers=hr, json=body))
    assert (out["status"], out["asked_by"], out["checked_by"]) == ("sent", "Hira Rai", "Hira Rai")
    assert bell(db, guard) == ["HR wrote a leave for you"]
    refused(client.post(f"{API}/leave", headers=hr, json={**body, "employee_id": w.hr.id}), 403, "My leave")
    assert ok(client.post(f"{API}/leave/{out['id']}/undo", headers=hr))["status"] == "taken_back"  # it goes away completely
    again = ok(client.post(f"{API}/leave", headers=hr, json=body))
    ok(answer(client, boss, again))
    assert [x["employee"]["full_name"] for x in ok(client.get(f"{API}/leave", headers=hr))["now"]] == ["Gita Lama"]


# ---------- ways back ----------
def test_the_employee_takes_it_back_until_the_first_day(client, db, w, hr, boss, t1, now):
    url = f"{API}/me/leave/{{}}/take-back"
    leave = approved(client, t1, hr, boss, FRI, MON)
    assert client.post(url.format(leave["id"]), headers=auth(client, "T002", "teacher")).status_code == 404
    ok(client.post(url.format(leave["id"]), headers=t1))
    assert balance(client, t1)["paid_used"] == 0 and gone(db, leave) == []
    assert bell(db, w.founder)[-1] == bell(db, w.hr)[-1] == "Leave taken back: teacher T001"
    leave = approved(client, t1, hr, boss, FRI, MON)
    now.set(FRI)
    refused(client.post(url.format(leave["id"]), headers=t1), 409, "The leave has begun")


def test_who_answered_takes_the_answer_back(client, db, w, hr, boss, t1):
    m, other = manager(client, db, "M1"), manager(client, db, "M2")
    leave = asked(client, t1, FRI)
    ok(send(client, hr, leave))
    refused(answer(client, m, leave, False), 422, "Write the reason")
    out = ok(answer(client, m, leave, False, "Exams on that day"))
    assert out["split"]["unpaid"] == 0 and balance(client, t1)["paid_left"] == 12
    undo = f"{API}/leave-approvals/{leave['id']}/undo"
    refused(client.post(undo, headers=other), 403, "Only the person who answered")
    assert ok(client.post(undo, headers=m))["status"] == "sent" and balance(client, t1)["paid_waiting"] == 1
    ok(answer(client, m, leave))
    ok(client.post(undo, headers=boss))  # the founder, when there is no other way
    ok(answer(client, boss, leave))
    refused(client.post(undo, headers=m), 403, "Only the person who answered")


def test_a_refused_leave_does_not_come_back_over_a_new_one(client, w, hr, boss, t1):
    leave = asked(client, t1, FRI)
    ok(send(client, hr, leave))
    ok(answer(client, boss, leave, False, "Not possible"))
    asked(client, t1, FRI, kind="unpaid")
    refused(client.post(f"{API}/leave-approvals/{leave['id']}/undo", headers=boss), 409, "There is a leave on these days already")


def test_the_approver_corrects_the_days(client, db, w, hr, boss, t1, now):
    leave = approved(client, t1, hr, boss, THU, TUE)
    now.set(FRI)
    url = f"{API}/leave-approvals/{leave['id']}/days"
    out = ok(client.post(url, headers=boss, json=days(THU, FRI)))
    assert (out["days"], out["last_day"], balance(client, t1)["paid_used"]) == (2, FRI, 2)
    assert bell(db, w.teacher1)[-1] == "The days of your leave were corrected"
    refused(client.post(url, headers=boss, json=days(THU, FRI)), 422, "has already")
    assert client.post(url, headers=hr, json=days(THU)).status_code == 403


# ---------- the classes ----------
def leaves(client, w):
    return ok(client.get(f"{API}/class-control/leaves", headers=w.h))


def test_4_8_an_approved_leave_shows_the_classes_to_the_admin(client, db, w, hr, boss, t1):
    leave = approved(client, t1, hr, boss, MON, TUE, reason="Secret illness")
    assert bell(db, w.admin) == ["On leave: teacher T001"]
    r = client.get(f"{API}/class-control/leaves", headers=w.h)
    assert "Secret illness" not in r.text
    (x,) = r.json()
    assert (x["leave_id"], x["confirmed"], [(c["offering_id"], c["for_day"]) for c in x["classes"]]) == (
        leave["id"], True, [(w.it_n.id, MON), (w.it_n.id, TUE)])
    day = ok(client.get(f"{API}/class-control?day={MON}", headers=w.h))
    assert {c["offering_id"]: c["leave"] for c in day["classes"]} == {w.it_n.id: "approved", w.py_n.id: None, w.py_m.id: None}
    assert client.get(f"{API}/leave", headers=w.h).status_code == 403  # the admin never sees the page of HR
    ok(decide(client, w, "substitute", w.it_n, day=MON, teacher_id=w.teacher3.id, anyway=True))
    db.rollback()
    assert db.scalars(select(ClassChange.leave_id)).all() == [leave["id"]]
    assert [c["for_day"] for c in leaves(client, w)[0]["classes"]] == [TUE]
    assert ok(client.get(f"{API}/leave/{leave['id']}", headers=hr))["classes"][0]["substitute"] == "teacher T003"


def test_a_teacher_on_leave_is_not_offered_as_a_substitute(client, w, hr, boss):
    t3 = auth(client, "T003", "teacher")
    leave = asked(client, t3, FRI)
    free = {"classes": [{"offering_id": w.it_n.id, "for_day": FRI}]}
    found = ok(client.post(f"{API}/class-control/free-teachers", headers=w.h, json=free))
    assert {x["teacher"]["login_id"]: x["busy"] for x in found}["T003"] == "Asked for leave on this day"
    ok(send(client, hr, leave)), ok(answer(client, boss, leave))
    assert "T003" not in {x["teacher"]["login_id"] for x in ok(client.post(f"{API}/class-control/free-teachers", headers=w.h, json=free))}
    refused(decide(client, w, "substitute", w.it_n, teacher_id=w.teacher3.id, anyway=True), 422, "is on leave on Friday")


def test_half_a_day_touches_only_its_classes(client, db, w, hr, boss):
    setting(db, "half_day_hour", 11)
    t2 = auth(client, "T002", "teacher")  # 10:30 and 11:35
    approved(client, t2, hr, boss, MON, part="first")
    assert [c["offering_id"] for c in leaves(client, w)[0]["classes"]] == [w.py_m.id]
    approved(client, t2, hr, boss, TUE, part="second")  # the class from 10:30 to 11:30 reaches into this half
    assert [c["offering_id"] for c in leaves(client, w)[1]["classes"]] == [w.py_m.id, w.py_n.id]


def test_4_11_and_6_11_one_day_before_the_class(client, db, w, hr, boss, t1, now):
    leave = asked(client, t1, FRI)
    ok(send(client, hr, leave))
    assert bell(db, w.admin) == [] and leaves(client, w) == [] and employee_leave.daily(db) == 0
    now.set(THU, "10:29")
    assert employee_leave.daily(db) == 0
    now.set(THU, "10:30")
    assert (employee_leave.daily(db), employee_leave.daily(db)) == (1, 0)
    assert bell(db, w.admin) == ["Leave not confirmed: teacher T001"]
    assert bell(db, w.founder)[-1] == "Leave still waits: teacher T001"
    assert [(x["confirmed"], len(x["classes"])) for x in leaves(client, w)] == [(False, 1)]
    ok(decide(client, w, "substitute", w.it_n, teacher_id=w.teacher3.id, anyway=True))
    ok(answer(client, boss, leave))
    assert bell(db, w.admin) == ["Leave not confirmed: teacher T001"]  # nothing is missing any more


def test_hr_is_reminded_while_it_waits_there(client, db, w, hr, boss, t1, now):
    asked(client, t1, FRI)
    now.set(THU, "12:00")
    assert employee_leave.daily(db) == 1
    assert bell(db, w.hr)[-1] == "Leave still waits: teacher T001" and bell(db, w.founder) == []


def test_4_12_asked_in_the_morning_the_admin_knows_at_once(client, db, w, hr, t1):
    asked(client, t1, WED)  # 09:00, the class is at 10:30
    assert bell(db, w.admin) == ["Leave not confirmed: teacher T001"]
    assert employee_leave.daily(db) == 0  # HR was told a moment ago


def test_4_13_refused_before_the_class_it_goes_back(client, db, w, hr, boss, t1, now):
    leave = asked(client, t1, FRI)
    ok(send(client, hr, leave))
    now.set(THU, "12:00")
    employee_leave.daily(db)
    ok(decide(client, w, "substitute", w.it_n, teacher_id=w.teacher3.id, anyway=True))
    # another substitute, who has nothing to do with the leave, stays
    ok(decide(client, w, "substitute", w.py_m, teacher_id=w.teacher1.id, day=MON, anyway=True))
    ok(answer(client, boss, leave, False, "We need you"))
    db.rollback()
    open_ = [c.class_offering_id for c in db.scalars(select(ClassChange).where(ClassChange.ended_at.is_(None)))]
    assert open_ == [w.py_m.id] and gone(db, leave) == []
    assert "is taken by teacher T001 again" in db.scalars(select(Message.body).order_by(Message.id.desc())).first()
    assert any("IT101" in t for t in bell(db, w.teacher3)[1:]) and bell(db, w.admin)[-1] == "No leave: teacher T001"


@pytest.mark.parametrize("part_time", [False, True])
def test_4_14_refused_after_the_class_the_substitute_keeps_it(client, db, w, hr, boss, t1, now, part_time):
    if part_time:
        ok(client.patch(f"{API}/employees/{w.teacher1.id}", headers=hr, json={"part_time": True}))
    leave = asked(client, t1, WED, THU, kind=None if part_time else "paid")
    for day in (WED, THU):
        ok(decide(client, w, "substitute", w.it_n, day=day, teacher_id=w.teacher3.id, anyway=True))
    now.set(WED, "10:31")
    refused(client.post(f"{API}/me/leave/{leave['id']}/take-back", headers=t1), 409, "A substitute has taught for you")
    ok(send(client, hr, leave, None if part_time else "paid"))
    out = ok(answer(client, boss, leave, False, "Too late"))
    db.rollback()
    assert [c.day.isoformat() for c in db.scalars(select(ClassChange).where(ClassChange.ended_at.is_(None)))] == [WED]
    if part_time:
        assert gone(db, leave) == []
    else:
        assert gone(db, leave) == [(WED, "unpaid", 1)] and out["split"]["unpaid"] == 1
        assert (balance(client, t1)["unpaid"], balance(client, t1)["paid_used"]) == (1, 0)


def test_taken_back_or_corrected_the_classes_go_back_too(client, db, w, hr, boss, t1, now):
    leave = approved(client, t1, hr, boss, FRI, TUE)
    for day in (FRI, MON, TUE):
        ok(decide(client, w, "substitute", w.it_n, day=day, teacher_id=w.teacher3.id, anyway=True))
    now.set(FRI, "12:00")
    url = f"{API}/leave-approvals/{leave['id']}/days"
    refused(client.post(url, headers=boss, json=days(MON, TUE)), 409, "A substitute has taught on a day")
    ok(client.post(url, headers=boss, json=days(FRI, MON)))

    def still():
        db.rollback()
        return sorted(c.day.isoformat() for c in db.scalars(select(ClassChange).where(ClassChange.ended_at.is_(None))))

    assert still() == [FRI, MON]
    other = approved(client, t1, hr, boss, "2027-01-28")
    ok(decide(client, w, "substitute", w.it_n, day="2027-01-28", teacher_id=w.teacher3.id, anyway=True))
    ok(client.post(f"{API}/me/leave/{other['id']}/take-back", headers=t1))
    assert still() == [FRI, MON] and bell(db, w.admin)[-1] == "No leave: teacher T001"


def test_a_substitute_who_asks_for_leave_needs_a_substitute_too(client, w, hr, boss, t1):
    approved(client, t1, hr, boss, MON)
    ok(decide(client, w, "substitute", w.it_n, day=MON, teacher_id=w.teacher3.id, anyway=True))
    assert leaves(client, w) == []
    approved(client, auth(client, "T003", "teacher"), hr, boss, MON)
    assert [(x["teacher"]["login_id"], x["classes"][0]["offering_id"]) for x in leaves(client, w)] == [("T003", w.it_n.id)]


def test_two_teachers_of_a_class_one_is_enough(client, db, w, hr, boss, t1, admin_headers):
    ok(client.post(f"{API}/offerings/{w.it_n.id}/teachers", headers=admin_headers, json={"teacher_id": w.teacher3.id}))
    approved(client, t1, hr, boss, MON)
    assert leaves(client, w) == [] and "On leave: teacher T001" not in bell(db, w.admin)


def test_a_teacher_with_leave_is_never_deleted(client, db, w, hr, t1, admin_headers):
    t3 = auth(client, "T003", "teacher")
    asked(client, t3, FRI)
    assert ok(client.delete(f"{API}/admin/teachers/{w.teacher3.id}", headers=admin_headers))["result"] == "deactivated"
    assert db.scalar(select(EmployeeLeave.id)) is not None and db.get(User, w.teacher3.id) is not None

"""Stage 17: arrival times by QR code. The numbers are the rules of the college paper.
Today is Wed 20 Jan 2027, 09:00; the classes are those of tests/test_class_control.py: it_n 10:30-11:30 (T001),
py_n 11:35-12:35 (T002), py_m 10:30-11:30 (T002). T003 teaches nothing. The work is 10:00-17:00, 10 minutes are allowed."""
from datetime import date, datetime, time, timedelta

import pytest
from sqlalchemy import select

from app.models import (
    AttendanceSheet,
    ChangeLog,
    ChangeRow,
    ClassTaught,
    Employee,
    QrScreen,
    SessionHoliday,
    Setting,
    StaffDay,
    StaffPhone,
    StaffScan,
    User,
)
from app.services import door, time_corrections
from tests.conftest import PASSWORD, auth, make_user
from tests.test_class_control import FRI, THU, WED, decide, mark, now, ok, w  # noqa: F401
from tests.test_leave import approved, bell, boss, hr, manager, refused, setting, t1  # noqa: F401
from tests.test_permission_table import web_headers

API = "/api/v1"
TUE, MON = "2027-01-19", "2027-01-18"
COLLEGE, HOME = "202.51.74.10", "110.44.1.2"


class Clock:
    now = 1_800_000_000.5


@pytest.fixture(autouse=True)
def tick(monkeypatch) -> Clock:
    c = Clock()
    monkeypatch.setattr(door, "seconds", lambda: c.now)
    monkeypatch.setattr(door, "ip_of", lambda request: request.headers.get("x-test-ip", COLLEGE))
    return c


def phone(client, login, role="teacher", key=None) -> dict:
    """The app on the phone of this person."""
    r = ok(client.post(f"{API}/auth/login", json={"login_id": login, "password": PASSWORD, "device_name": "android",
                                                   "device_key": (key or f"phone-of-{login}-").ljust(40, "x")}))
    assert r["user"]["role"] == role
    return {"Authorization": f"Bearer {r['access_token']}"}


@pytest.fixture
def tablet(client, hr) -> dict:
    """The screen at the main door, opened on its tablet."""
    new = ok(client.post(f"{API}/qr-screens", headers=hr, json={"name": "Main door"}))
    key = ok(client.post(f"{API}/door/open", json={"link": new["link"]}))["key"]
    return {"X-Door-Key": key}


def code(client, tablet, ip=COLLEGE) -> str:
    return ok(client.get(f"{API}/door/code", headers=tablet | {"x-test-ip": ip}))["code"]


def scan(client, who, tablet, ip=COLLEGE, text=None):
    return client.post(f"{API}/me/scan", headers=who | {"x-test-ip": ip}, json={"code": text or code(client, tablet)})


def my(client, who, month=None) -> dict:
    return ok(client.get(f"{API}/me/times", headers=who, params={"month": month} if month else {}))


def day_of(client, who, day) -> dict:
    return next(d for d in my(client, who, day)["days"] if d["day"] == day)


def times_of(client, h, u, day=WED) -> dict:
    return next(d for d in ok(client.get(f"{API}/employees/{u.id}/times", headers=h, params={"month": day}))["days"] if d["day"] == day)


def correct(client, h, u, day=TUE, **body):
    return client.put(f"{API}/employees/{u.id}/times/{day}", headers=h, json={"reason": "The phone was empty"} | body)


def missing(client, h, month=WED) -> dict:
    return ok(client.get(f"{API}/times/missing", headers=h, params={"month": month}))


def ask(client, who, day=TUE, arrived="10:05", left=None, reason="I forgot my phone"):
    return client.post(f"{API}/me/times/requests", headers=who, json={"day": day, "arrived": arrived, "left": left, "reason": reason})


def start_on(db, w, day=MON):
    """Somebody scanned on this day, so from then on a scan can be missing."""
    screen = db.scalar(select(QrScreen)) or QrScreen(name="Old door")
    db.add(screen)
    db.flush()
    db.add(StaffScan(user_id=w.teacher3.id, day=date.fromisoformat(day), at=datetime.fromisoformat(f"{day}T09:50"), screen_id=screen.id,
                     phone_hash="0" * 64, phone_name="App on Android"))
    db.add(StaffDay(user_id=w.teacher3.id, day=date.fromisoformat(day), arrived_at=datetime.fromisoformat(f"{day}T09:50"), absent=False,
                    work_start=time(10), work_end=time(17), allowed=10))
    db.commit()


# ---------- the screen ----------
def test_the_link_works_once_and_a_new_one_stops_the_old_tablet(client, db, w, hr, boss):
    new = ok(client.post(f"{API}/qr-screens", headers=hr, json={"name": "Main door"}))
    assert new["screen"]["state"] == "link"
    refused(client.post(f"{API}/qr-screens", headers=hr, json={"name": "main door"}), 409, "already")
    key = ok(client.post(f"{API}/door/open", json={"link": new["link"]}))["key"]
    refused(client.post(f"{API}/door/open", json={"link": new["link"]}), 404, "used already")  # copied to a phone at home
    old = {"X-Door-Key": key}
    out = ok(client.get(f"{API}/door/code", headers=old))
    assert out["name"] == "Main door" and out["now"] == "2027-01-20T09:00:00" and 50 <= out["next_in"] <= 2000
    for page in (hr, boss):
        s = ok(client.get(f"{API}/qr-screens", headers=page))
        assert s["screens"][0]["state"] == "on" and s["may_change"] is (page is hr)
        assert key not in str(s) and new["link"] not in str(s)
    # another tablet: the old one stops, also its codes
    text = out["code"]
    again = ok(client.post(f"{API}/qr-screens/{new['screen']['id']}/link", headers=hr))
    refused(client.get(f"{API}/door/code", headers=old), 401, "new link")
    refused(client.post(f"{API}/me/scan", headers=phone(client, "T001"), json={"code": text}), 422, "not valid")
    ok(client.post(f"{API}/door/open", json={"link": again["link"]}))
    assert client.get(f"{API}/door/code").status_code == 401
    # neither the link nor the key is saved anywhere as it is
    db.rollback()
    saved = str([(s.link_hash, s.key_hash) for s in db.scalars(select(QrScreen))]) + str([(r.old_values, r.new_values) for r in db.scalars(select(ChangeRow))])
    assert key not in saved and new["link"] not in saved and "key_hash" not in saved.split("]", 1)[1]


def test_a_screen_is_switched_off_and_on_again(client, w, hr, boss, tablet):
    s = ok(client.get(f"{API}/qr-screens", headers=hr))["screens"][0]
    text = code(client, tablet)
    out = ok(client.patch(f"{API}/qr-screens/{s['id']}", headers=hr, json={"is_active": False}))
    assert out["screens"][0]["state"] == "off"
    refused(client.get(f"{API}/door/code", headers=tablet), 403, "switched this screen off")
    refused(scan(client, phone(client, "T001"), tablet, text=text), 422, "not valid")
    ok(client.patch(f"{API}/qr-screens/{s['id']}", headers=hr, json={"is_active": True, "name": "Back door"}))
    assert ok(client.get(f"{API}/door/code", headers=tablet))["name"] == "Back door"
    assert client.patch(f"{API}/qr-screens/{s['id']}", headers=boss, json={"is_active": False}).status_code == 403


# ---------- 7.1 the scan ----------
def test_7_1_the_first_scan_is_the_arrival_and_the_last_one_the_leaving_time(client, db, w, tablet, now):
    me = phone(client, "T003")
    now.set(WED, "10:04")
    out = ok(scan(client, me, tablet))
    assert (out["kind"], out["day"], out["arrived"], out["late"], out["other_phone"]) == ("arrived", WED, "2027-01-20T10:04:00", None, False)
    now.set(WED, "10:05")
    assert ok(scan(client, me, tablet))["kind"] == "again"  # the finger was too quick
    now.set(WED, "13:00")
    assert ok(scan(client, me, tablet))["kind"] == "left"
    now.set(WED, "17:02")
    assert ok(scan(client, me, tablet))["kind"] == "left"
    d = my(client, me)["today"]
    assert (d["state"], d["arrived"], d["left"], len(d["scans"])) == ("here", "2027-01-20T10:04:00", "2027-01-20T17:02:00", 3)


@pytest.mark.parametrize(("at", "late"), [("09:40", None), ("10:10", None), ("10:11", 11), ("11:00", 60)])
def test_late_counts_from_the_start_and_some_minutes_are_allowed(client, w, tablet, now, at, late):
    now.set(WED, at)
    assert ok(scan(client, phone(client, "T003"), tablet))["late"] == late


def test_an_old_code_is_refused_and_a_made_up_one_too(client, w, tablet, tick):
    me, text = phone(client, "T001"), code(client, tablet)
    tick.now += 6
    ok(scan(client, me, tablet, text=text))  # slow phone, slow network
    tick.now += 2
    refused(scan(client, me, tablet, text=text), 422, "too old")  # a photo of the screen
    tick.now -= 20
    refused(scan(client, me, tablet, text=text), 422, "too old")  # from the future
    a, b, c, d = text.split(":")
    for wrong in (f"{a}:{b}:{int(c) + 1}:{d}", f"{a}:99:{c}:{d}", f"{a}:{b}:{c}:{'0' * 24}", f"{a}:{b}:{c}:é"):
        refused(scan(client, me, tablet, text=wrong), 422, "not valid")
    for wrong in ("https://example.com", "MITC:x:1:abc", "MITC:²:1:abc", f"MITC:1:{'9' * 40}:abc"):
        refused(scan(client, me, tablet, text=wrong), 422, "not the QR code of the college")


def test_only_from_the_network_of_the_college(client, w, tablet, hr):
    me = phone(client, "T001")
    refused(scan(client, me, tablet, ip=HOME), 403, "not on the network")
    for wrong, why in (("abc", "not a network"), ("110.0.0.0/8", "too large"), ("2400::/32", "too large")):
        refused(client.put(f"{API}/qr-screens/networks", headers=hr, json={"networks": [wrong]}), 422, why)
    out = ok(client.put(f"{API}/qr-screens/networks", headers=hr, json={"networks": ["110.44.1.0/24", "110.44.1.0/24"]}))
    assert out["networks"] == ["110.44.1.0/24"]  # a second internet line of the college
    ok(scan(client, me, tablet, ip=HOME))
    ok(client.put(f"{API}/qr-screens/networks", headers=hr, json={"networks": []}))
    refused(scan(client, me, tablet, ip=HOME), 403, "not on the network")


@pytest.mark.parametrize(("a", "b", "same"), [
    ("202.51.74.10", "202.51.74.10", True), ("202.51.74.11", "202.51.74.10", False), ("192.168.1.5", "192.168.1.76", True),
    ("192.168.1.5", "127.0.0.1", True), ("192.168.1.5", "202.51.74.10", False), ("::ffff:202.51.74.10", "202.51.74.10", True),
    ("2400:1a00:b0:1::5", "2400:1a00:b0:1:9::1", True), ("2400:1a00:b0:2::5", "2400:1a00:b0:1::1", False), (None, None, False), ("x", "x", False)])
def test_when_two_addresses_are_one_network(a, b, same):
    assert door.same_network(a, b) is same


def test_only_the_app_scans_and_not_the_founder_or_a_student(client, db, w, tablet, hr, boss):
    refused(scan(client, hr, tablet), 403, "with the app")
    refused(scan(client, boss, tablet), 403, "founder does not scan")
    assert scan(client, auth(client, "S001", "student"), tablet).status_code == 403
    assert my(client, boss)["today"] is None
    ok(scan(client, phone(client, "H1", "staff"), tablet))
    ok(scan(client, phone(client, "admin1", "admin"), tablet))


def test_one_phone_is_never_for_two_people_and_another_phone_is_seen(client, db, w, tablet, hr, now):
    ok(scan(client, phone(client, "T001"), tablet))
    refused(scan(client, phone(client, "T003", key="phone-of-T001-"), tablet), 409, "somebody else today")
    now.set(THU)
    out = ok(scan(client, phone(client, "T001", key="new phone"), tablet))
    assert out["other_phone"] is True
    page = ok(client.get(f"{API}/times/today", headers=hr))
    assert [p["employee"]["login_id"] for p in page["people"] if p["other_phone"]] == ["T001"]
    assert ok(client.get(f"{API}/employees/{w.teacher1.id}/times", headers=hr))["phone"] == {"name": "App on Android", "since": WED}
    # HR: that is the new phone
    ok(client.delete(f"{API}/employees/{w.teacher1.id}/phone", headers=hr))
    refused(client.delete(f"{API}/employees/{w.hr.id}/phone", headers=hr), 403, "own times")
    now.set(FRI)
    assert ok(scan(client, phone(client, "T001", key="new phone"), tablet))["other_phone"] is False
    assert db.scalar(select(ChangeLog.title).where(ChangeLog.title.contains("usual phone"))) is not None


# ---------- how a day counts ----------
def test_own_hours_and_an_old_day_keeps_the_hours_it_had(client, db, w, tablet, hr, admin_headers, now):
    url = f"{API}/employees/{w.teacher3.id}"
    refused(client.patch(url, headers=hr, json={"work_start": "07:00"}), 422, "")
    refused(client.patch(url, headers=hr, json={"work_start": "07:00", "work_end": "07:00"}), 422, "same time")
    e = ok(client.patch(url, headers=hr, json={"work_start": "07:00", "work_end": "12:00"}))
    assert (e["work_start"], e["work_end"], e["usual_start"]) == ("07:00:00", "12:00:00", "10:00:00")
    assert ok(client.get(f"{API}/me/employee", headers=auth(client, "T003", "teacher")))["work_start"] == "07:00:00"
    now.set(WED, "08:00")
    me = phone(client, "T003")
    assert ok(scan(client, me, tablet))["late"] == 60
    ok(client.patch(url, headers=hr, json={"work_start": None, "work_end": None}))
    ok(client.put(f"{API}/admin/settings", headers=admin_headers, json={"work_start": "06:00", "late_minutes": 0}))
    now.set(THU, "06:01")
    assert ok(scan(client, me, tablet))["late"] == 1
    assert (day_of(client, me, WED)["late"], day_of(client, me, THU)["late"]) == (60, 1)
    refused(client.patch(f"{API}/employees/{w.hr.id}", headers=hr, json={"work_start": "12:00", "work_end": "13:00"}), 403, "work hours")


def test_part_time_free_days_holidays_and_leave_are_never_late(client, db, w, tablet, hr, boss, now):
    db.add(Employee(user_id=w.teacher1.id, part_time=True))
    db.commit()
    now.set(WED, "15:00")
    out = ok(scan(client, phone(client, "T001"), tablet))
    assert out["late"] is None
    approved(client, auth(client, "T003", "teacher"), hr, boss, THU, part="first")
    now.set(THU, "13:40")  # the second half begins at 13:00, so this is 40 minutes late
    assert ok(scan(client, phone(client, "T003"), tablet))["late"] == 40
    now.set("2027-01-23", "15:00")  # Saturday
    assert ok(scan(client, phone(client, "T003"), tablet))["late"] is None
    db.add(SessionHoliday(academic_session_id=w.current.id, holiday_date=date(2027, 1, 25), name="Festival"))
    db.commit()
    now.set("2027-01-25", "15:00")
    assert ok(scan(client, phone(client, "T003"), tablet))["late"] is None


def test_a_night_guard_has_one_work_day(client, db, w, tablet, hr, now):
    guard = make_user(db, "staff", "G1", full_name="Night Guard")
    db.add(Employee(user_id=guard.id, work_start=time(22), work_end=time(6), weekdays="1,2,3,4,5,6,7", first_day=date(2027, 1, 1)))
    db.commit()
    me = phone(client, "G1", "staff")
    now.set(WED, "22:20")
    assert ok(scan(client, me, tablet))["late"] == 20
    now.set(THU, "06:05")
    out = ok(scan(client, me, tablet))
    assert (out["kind"], out["day"]) == ("left", WED)
    now.set(THU, "21:55")
    assert (ok(scan(client, me, tablet))["day"], day_of(client, me, WED)["left"]) == (THU, "2027-01-21T06:05:00")
    # HR writes a night: 6:10 belongs to the next morning
    now.set(FRI, "12:00")
    ok(correct(client, hr, guard, WED, arrived="22:00", left="06:10"))
    d = times_of(client, hr, guard, WED)
    assert (d["arrived"], d["left"], d["late"]) == ("2027-01-20T22:00:00", "2027-01-21T06:10:00", None)


def test_the_month_and_its_numbers(client, db, w, hr, boss, now):
    start_on(db, w, MON)
    approved(client, auth(client, "T002", "teacher"), hr, boss, FRI)
    now.set("2027-01-25", "12:00")
    me = auth(client, "T002", "teacher")
    out = my(client, me)
    assert {d["day"][-2:]: d["state"] for d in out["days"]} == {
        "25": "open", "24": "free", "23": "free", "22": "leave", "21": "missing", "20": "missing", "19": "missing", "18": "missing",
        **{f"{i:02}": "free" for i in range(1, 18)}}  # before the first scan at the college nothing is missing
    assert (out["total"]["missing"], out["total"]["leave"], out["since"], out["starts"]) == (4, 1, MON, "10:00:00")
    assert my(client, me, "2027-03-05")["days"] == []


# ---------- 7.3 corrections ----------
def test_7_3_hr_writes_the_time_and_it_goes_back(client, db, w, tablet, hr, now):
    me = phone(client, "T003")
    now.set(WED, "11:00")
    ok(scan(client, me, tablet))
    ok(correct(client, hr, w.teacher3, WED, arrived="09:55"))
    d = times_of(client, hr, w.teacher3)
    assert (d["arrived"], d["late"], d["typed_by"], d["reason"], d["scans"]) == (
        "2027-01-20T09:55:00", None, "Hira Rai", "The phone was empty", ["2027-01-20T11:00:00"])  # the scan stays visible
    assert day_of(client, me, WED)["reason"] == "The phone was empty"  # the person sees it too
    now.set(WED, "17:00")
    ok(scan(client, me, tablet))
    assert day_of(client, me, WED)["left"] == "2027-01-20T17:00:00"
    ok(client.post(f"{API}/employees/{w.teacher3.id}/times/{WED}/undo", headers=hr))
    d = times_of(client, hr, w.teacher3)
    assert (d["arrived"], d["left"], d["late"], d["typed_by"], d["reason"]) == ("2027-01-20T11:00:00", "2027-01-20T17:00:00", 60, None, None)
    refused(client.post(f"{API}/employees/{w.teacher3.id}/times/{WED}/undo", headers=hr), 409, "Nobody has corrected")
    assert bell(db, w.teacher3) == ["Your times were corrected", "The correction of your times was taken back"]
    titles = list(db.scalars(select(ChangeLog.title).where(ChangeLog.kind == "times", ChangeLog.title.contains("times of")).order_by(ChangeLog.id)))
    assert titles == ["Corrected the times of teacher T003 (T003), 20 Jan 2027", "Took back the correction of the times of teacher T003 (T003), 20 Jan 2027"]


def test_what_can_not_be_written(client, db, w, hr, now):
    now.set(WED, "12:00")
    for body, why in (({"arrived": "13:00"}, "still to come"), ({"arrived": "10:00", "left": "09:00"}, "after the arrival"),
                      ({}, "when the person arrived"), ({"absent": True}, "not over"), ({"arrived": "10:00", "reason": ""}, "")):
        refused(correct(client, hr, w.teacher3, WED, **body), 422, why)
    refused(correct(client, hr, w.teacher3, THU, arrived="10:00"), 422, "still to come")
    refused(correct(client, hr, w.teacher3, "2026-01-01", arrived="10:00"), 422, "more than a year")
    db.add(Employee(user_id=w.teacher3.id, first_day=date(2027, 1, 19)))
    db.commit()
    refused(correct(client, hr, w.teacher3, MON, arrived="10:00"), 422, "did not work")
    assert correct(client, hr, w.student1, TUE, arrived="10:00").status_code == 404


def test_hr_says_the_person_was_not_here(client, db, w, hr):
    start_on(db, w)
    assert times_of(client, hr, w.teacher1, TUE)["state"] == "missing"
    ok(correct(client, hr, w.teacher1, absent=True))
    d = times_of(client, hr, w.teacher1, TUE)
    assert (d["state"], d["arrived"]) == ("absent", None)
    assert TUE not in [x["day"] for x in missing(client, hr)["no_scan"] if x["employee"]["login_id"] == "T001"]
    ok(client.post(f"{API}/employees/{w.teacher1.id}/times/{TUE}/undo", headers=hr))
    assert times_of(client, hr, w.teacher1, TUE)["state"] == "missing"


def test_7_3_i_forgot_to_scan(client, db, w, hr, t1):
    out = ok(ask(client, t1))
    assert out["days"][1]["request"]["status"] == "waiting" and out["days"][1]["may_ask"] is False
    refused(ask(client, t1), 409, "already")
    assert bell(db, w.hr) == ["Forgot to scan: teacher T001"]
    waiting = missing(client, hr)["asked"]
    assert [(x["employee"]["login_id"], x["request"]["arrived"], x["may_correct"]) for x in waiting] == [("T001", "2027-01-19T10:05:00", True)]
    rid = waiting[0]["request"]["id"]
    refused(client.post(f"{API}/time-requests/{rid}/answer", headers=hr, json={"accept": False}), 422, "reason")
    ok(client.post(f"{API}/time-requests/{rid}/answer", headers=hr, json={"accept": True}))
    d = day_of(client, t1, TUE)
    assert (d["arrived"], d["late"], d["reason"], d["request"]["status"]) == ("2027-01-19T10:05:00", None, "I forgot my phone", "done")
    refused(client.post(f"{API}/time-requests/{rid}/answer", headers=hr, json={"accept": True}), 409, "already")
    # taking the correction back opens the question again
    ok(client.post(f"{API}/employees/{w.teacher1.id}/times/{TUE}/undo", headers=hr))
    assert day_of(client, t1, TUE)["request"]["status"] == "waiting"
    ok(client.post(f"{API}/time-requests/{rid}/answer", headers=hr, json={"accept": False, "answer": "You were not here"}))
    d = day_of(client, t1, TUE)
    assert (d["request"]["status"], d["request"]["answer"], d["arrived"], d["may_ask"]) == ("refused", "You were not here", None, True)
    ok(client.post(f"{API}/time-requests/{rid}/reopen", headers=hr))
    ok(client.post(f"{API}/me/times/requests/{rid}/take-back", headers=t1))
    refused(client.post(f"{API}/time-requests/{rid}/reopen", headers=hr), 409, "Only a refused")
    assert missing(client, hr)["asked"] == []
    ok(ask(client, t1))


def test_a_question_is_only_for_the_own_days(client, db, w, hr, t1):
    rid = ok(ask(client, t1))["days"][1]["request"]["id"]
    assert client.post(f"{API}/me/times/requests/{rid}/take-back", headers=auth(client, "T002", "teacher")).status_code == 404
    refused(ask(client, t1, day=THU), 422, "still to come")
    refused(ask(client, t1, day=WED, arrived="10:00"), 422, "still to come")  # it is 9:00


# ---------- 7.10 who corrects whom ----------
def test_7_10_nobody_corrects_the_own_times_and_people_of_hr_go_to_the_founder(client, db, w, hr, boss):
    m = manager(client, db)  # only the tick "Leave"
    sees = manager(client, db, "M2", "see_employees")
    refused(correct(client, hr, w.hr, arrived="10:00"), 403, "Nobody corrects the own times")
    refused(correct(client, boss, w.teacher1, arrived="10:00"), 403, "HR corrects")
    refused(correct(client, sees, w.teacher1, arrived="10:00"), 403, "HR corrects")
    refused(correct(client, sees, w.hr, arrived="10:00"), 403, "founder or management")
    ok(correct(client, boss, w.hr, arrived="10:00"))
    ok(correct(client, m, w.hr, arrived="10:20"))
    assert times_of(client, hr, w.hr, TUE)["late"] == 20
    # management with only this tick sees only the people whose times they correct
    assert client.get(f"{API}/employees/{w.teacher1.id}/times", headers=m).status_code == 404
    assert [p["employee"]["login_id"] for p in ok(client.get(f"{API}/times/today", headers=m))["people"]] == ["H1"]
    assert len(ok(client.get(f"{API}/times/today", headers=sees))["people"]) == 7  # 3 teachers, HR, 2 of management, the admin
    levels = list(db.scalars(select(ChangeLog.level).where(ChangeLog.kind == "times").order_by(ChangeLog.id)))
    assert levels == ["founder", "management"]


def test_while_nobody_works_in_hr_the_founder_corrects(client, db, w, boss, t1):
    ok(ask(client, t1))
    assert bell(db, w.founder) == ["Forgot to scan: teacher T001"]
    ok(correct(client, boss, w.teacher1, arrived="10:00"))
    assert day_of(client, t1, TUE)["request"]["status"] == "done"


@pytest.mark.parametrize("path", ["/times/today", "/times/missing", "/qr-screens"])
def test_admin_teachers_and_students_never_see_these_pages(client, w, admin_headers, path):
    for h in (admin_headers, auth(client, "T001", "teacher"), auth(client, "S001", "student")):
        assert client.get(f"{API}{path}", headers=h).status_code == 403
    assert client.get(f"{API}/employees/{w.teacher1.id}/times", headers=admin_headers).status_code == 403


# ---------- the page Today ----------
def test_the_page_today(client, db, w, tablet, hr, boss, now):
    approved(client, auth(client, "T002", "teacher"), hr, boss, THU)
    db.add(Employee(user_id=w.teacher1.id, part_time=True))
    db.commit()
    now.set(THU, "10:05")
    ok(scan(client, phone(client, "T003"), tablet))

    def states():
        return {p["employee"]["login_id"]: p["state"] for p in ok(client.get(f"{API}/times/today", headers=hr))["people"]}

    assert states() == {"T003": "here", "T002": "leave", "T001": "not_yet", "H1": "not_yet", "admin1": "not_yet"}
    now.set(THU, "10:11")
    assert states()["H1"] == "late" and states()["T001"] == "not_yet"  # the first class of the part-time teacher is at 10:30
    now.set(THU, "10:41")
    assert states()["T001"] == "late"
    now.set(THU, "17:00")
    ok(scan(client, phone(client, "T003"), tablet))
    assert states()["T003"] == "left"
    now.set("2027-01-23", "12:00")
    assert set(states().values()) == {"free"}


# ---------- the page Missing records ----------
def taken_on(db, day):
    """The attendance was saved on that day (the database writes the real clock)."""
    db.rollback()
    for s in db.scalars(select(AttendanceSheet).where(AttendanceSheet.sheet_date == date.fromisoformat(day))):
        s.created_at = datetime.fromisoformat(f"{day}T06:00")
    db.commit()


def test_attendance_taken_but_no_scan(client, db, w, hr, t1, now):
    start_on(db, w)
    now.set(WED, "10:40")
    ok(mark(client, t1, w.it_n, WED, w=w))
    taken_on(db, WED)
    page = missing(client, hr)
    assert [(x["employee"]["login_id"], x["day"], [c["subject"] for c in x["classes"]]) for x in page["taken"]] == [("T001", WED, ["Information Technology"])]
    assert {(x["employee"]["login_id"], x["day"]) for x in page["no_scan"] if x["employee"]["login_id"].startswith("T")} == {
        ("T001", TUE), ("T001", MON), ("T002", TUE), ("T002", MON), ("T003", TUE)}
    # HR is told once, after the class
    assert (time_corrections.daily(db), "no scan" in str(bell(db, w.hr))) == (4, False)  # 10:40: only T001, T002, HR and the admin are reminded
    now.set(WED, "11:31")
    time_corrections.daily(db)
    time_corrections.daily(db)
    assert [t for t in bell(db, w.hr) if "no scan" in t] == ["Attendance taken, but no scan: teacher T001"]
    ok(correct(client, hr, w.teacher1, WED, arrived="10:25"))
    assert missing(client, hr)["taken"] == []


def test_7_9_a_class_without_attendance(client, db, w, hr, t1, now, admin_headers):
    start_on(db, w)
    now.set("2027-01-25", "12:00")

    def tue():
        return next((c for c in missing(client, hr)["classes"] if c["day"] == TUE and c["subject"] == "Information Technology"), None)

    c = tue()
    assert (c["until"], c["may_confirm"], [t["login_id"] for t in c["teachers"]]) == ("2027-01-26", False, ["T001"])
    body = {"offering_id": w.it_n.id, "for_day": TUE, "reason": "The board was wiped, students confirm it"}
    refused(client.post(f"{API}/classes-taught", headers=hr, json=body), 422, "until Tue 26 Jan")
    now.set("2027-01-27", "12:00")
    assert tue()["may_confirm"] is True
    refused(client.post(f"{API}/classes-taught", headers=hr, json=body | {"teacher_id": w.teacher2.id}), 422, "does not teach")
    ok(client.post(f"{API}/classes-taught", headers=hr, json=body))
    refused(client.post(f"{API}/classes-taught", headers=hr, json=body), 409, "already")
    assert "Please add the attendance of a class" in bell(db, w.admin)
    c = tue()
    assert (c["taught"]["teacher"]["login_id"], c["taught"]["by"], c["may_confirm"], c["may_undo"]) == ("T001", "Hira Rai", False, True)
    ok(client.post(f"{API}/classes-taught/undo", headers=hr, json={"offering_id": w.it_n.id, "for_day": TUE}))
    db.rollback()
    assert tue()["taught"] is None and db.scalar(select(ClassTaught)) is None
    ok(client.post(f"{API}/classes-taught", headers=hr, json=body))
    ok(mark(client, admin_headers, w.it_n, TUE, w=w))  # the admin adds the attendance
    assert tue() is None
    refused(client.post(f"{API}/classes-taught", headers=hr, json=body), 409, "was taken by now")


def test_a_cancelled_class_is_not_missing(client, db, w, hr, now):
    start_on(db, w)
    ok(decide(client, w, "cancel", w.it_n, day=THU, anyway=True))
    now.set("2027-01-25", "12:00")
    assert not [c for c in missing(client, hr)["classes"] if c["day"] == THU and c["subject"] == "Information Technology"]


def test_the_month_before_is_counted(client, db, w, hr, now):
    start_on(db, w, "2027-01-28")
    now.set("2027-02-01", "09:00")
    page = missing(client, hr, "2027-02-01")
    assert page["no_scan"] == [] and page["before"] > 0


# ---------- 7.2 and 7.4 reminders ----------
def test_7_2_the_teacher_is_reminded_after_the_first_class_began(client, db, w, tablet, now, hr):
    start_on(db, w)
    now.set(WED, "10:39")
    time_corrections.daily(db)
    assert bell(db, w.teacher1) == [] and bell(db, w.hr) == ["Please scan the QR code at the door"]  # HR works from 10:00
    now.set(WED, "10:40")
    assert (time_corrections.daily(db), time_corrections.daily(db)) == (2, 0)  # T001 and T002, once a day; T003 has no class
    assert bell(db, w.teacher1) == ["Please scan the QR code at the door"]
    now.set(THU, "10:35")
    ok(scan(client, phone(client, "T001"), tablet))
    now.set(THU, "10:45")
    time_corrections.daily(db)
    assert len(bell(db, w.teacher1)) == 1


def test_7_4_no_reminder_for_a_cancelled_class_a_holiday_or_leave(client, db, w, now, hr, boss):
    start_on(db, w)
    ok(decide(client, w, "cancel", w.it_n, day=THU, anyway=True))
    ok(decide(client, w, "substitute", w.py_n, day=THU, teacher_id=w.teacher3.id, anyway=True))
    approved(client, auth(client, "T002", "teacher"), hr, boss, FRI)
    before = {u.id: len(bell(db, u)) for u in (w.teacher1, w.teacher2, w.teacher3)}

    def new(u):
        return [t for t in bell(db, u)[before[u.id]:] if "scan" in t]

    now.set(THU, "11:50")
    time_corrections.daily(db)
    assert (len(new(w.teacher1)), len(new(w.teacher2)), len(new(w.teacher3))) == (0, 1, 1)  # T003 takes py_n
    now.set(FRI, "11:50")
    time_corrections.daily(db)
    assert (len(new(w.teacher1)), len(new(w.teacher2))) == (1, 1)
    db.add(SessionHoliday(academic_session_id=w.current.id, holiday_date=date(2027, 1, 25), name="Festival"))
    db.commit()
    db.expire_all()
    now.set("2027-01-25", "11:50")
    assert time_corrections.daily(db) == 0


def test_no_reminders_before_the_college_uses_the_scan(client, db, w, now, hr):
    now.set(WED, "10:50")
    assert time_corrections.daily(db) == 0 and bell(db, w.teacher1) == []


# ---------- the change history ----------
def test_a_scan_is_not_a_change_and_corrections_have_their_own_way_back(client, db, w, tablet, hr, boss, now):
    now.set(WED, "10:00")
    before = len(list(db.scalars(select(ChangeLog.id))))
    ok(scan(client, phone(client, "T003"), tablet))
    ok(scan(client, phone(client, "H1", "staff"), tablet))
    db.rollback()
    assert len(list(db.scalars(select(ChangeLog.id)))) == before
    ok(correct(client, hr, w.teacher3, WED, arrived="09:00"))
    change = ok(client.get(f"{API}/changes", headers=hr))[0]
    assert change["kind"] == "times"
    r = client.post(f"{API}/changes/{change['id']}/revert", headers=hr, json={"reason": "A mistake"})
    assert r.status_code == 409 and "own way back" in r.text


def test_nothing_personal_of_the_scan_is_given_out(client, w, tablet, hr):
    ok(scan(client, phone(client, "T001"), tablet))
    text = str(ok(client.get(f"{API}/employees/{w.teacher1.id}/times", headers=hr))) + str(ok(client.get(f"{API}/times/today", headers=hr)))
    assert COLLEGE not in text and "hash" not in text

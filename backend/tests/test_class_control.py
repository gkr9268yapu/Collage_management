"""Stage 15 parts 2 and 3: moving and cancelling classes, substitute teachers, and what that does to the attendance.

"Today" is Wed 20 Jan 2027, 09:00, inside the current session of the world (4 Jan - 26 Feb, Mon-Fri = 40 class days).
it_n: Information Technology, BIT-N, 10:30-11:30. py_n: Basic of Python, BIT-N, 11:35-12:35. py_m: BIT-M, 10:30-11:30."""
from datetime import UTC, date, datetime, time

import pytest
from sqlalchemy import select

from app.models import ClassOffering, Enrollment, Message, Notification, TeacherAssignment
from app.services import absent, schedule
from app.services import attendance as attendance_service
from tests.conftest import auth, make_user
from tests.test_class_times import times
from tests.test_permission_table import web_headers

API = "/api/v1"
CONTROL = f"{API}/class-control"
WED, THU, FRI, SAT = "2027-01-20", "2027-01-21", "2027-01-22", "2027-01-23"


class Now:
    day = date(2027, 1, 20)
    at = time(9, 0)

    def set(self, day: str, at: str = "09:00"):
        self.day, self.at = date.fromisoformat(day), time.fromisoformat(at)


@pytest.fixture(autouse=True)
def now(monkeypatch) -> Now:
    n = Now()
    monkeypatch.setattr(attendance_service, "today", lambda: n.day)
    monkeypatch.setattr(schedule, "clock", lambda: n.at)
    return n


def ok(r):
    assert r.status_code < 300, r.text
    return r.json() if r.content else None


@pytest.fixture
def w(db, client, world, admin_headers):
    """The world with a timetable; everybody joined before the session."""
    world.py_n = ClassOffering(subject_id=world.py.id, section_id=world.sec_n.id, academic_session_id=world.current.id)
    world.teacher3 = make_user(db, "teacher", "T003", program=world.bit)
    db.add(world.py_n)
    db.flush()
    db.add_all([TeacherAssignment(class_offering_id=world.py_n.id, teacher_id=world.teacher2.id), Enrollment(class_offering_id=world.py_n.id, student_id=world.student1.id)])
    db.commit()
    for e in db.scalars(select(Enrollment)):
        e.created_at = datetime(2026, 10, 1, tzinfo=UTC).replace(tzinfo=None)
    db.commit()
    for o, start, end, room in ((world.it_n, "10:30", "11:30", "204"), (world.py_n, "11:35", "12:35", "204"), (world.py_m, "10:30", "11:30", "205")):
        ok(times(client, admin_headers, o, start, end, room))
    world.h = admin_headers
    return world


def body(kind, *classes, day=FRI, **more):
    return {"kind": kind, "classes": [{"offering_id": o.id, "for_day": day} for o in classes], "reason": "Festival", **more}


def decide(client, w, kind, *classes, headers=None, **more):
    return client.post(CONTROL, headers=headers or w.h, json=body(kind, *classes, **more))


def preview(client, w, kind, *classes, **more):
    return ok(client.post(f"{CONTROL}/preview", headers=w.h, json=body(kind, *classes, **more)))


def record(client, w):
    return ok(client.get(f"{CONTROL}/record", headers=w.h))


def mark(client, headers, offering, day, status="P", for_day=None, student=None, w=None):
    return client.put(f"{API}/offerings/{offering.id}/attendance/day", headers=headers, json={
        "date": day, "for_day": for_day, "records": [{"student_id": (student or w.student1).id, "status": status}]})


def mine(client, offering, login="S001"):
    return ok(client.get(f"{API}/me/attendance/{offering.id}", headers=auth(client, login, "student")))


# ---------- moving ----------
def test_4_2_a_class_moves_and_the_count_stays_40(client, db, w, now):
    out = ok(decide(client, w, "move", w.it_n, to_day=SAT))
    assert out == {"classes": 1, "told": 2}
    week = ok(client.get(f"{API}/me/timetable", headers=auth(client, "S001", "student")))
    moved = next(c for c in week["classes"] if c["state"] == "moved")
    assert (moved["for_day"], moved["day"], moved["start"], moved["room"], moved["reason"]) == (FRI, SAT, "10:30:00", "204", "Festival")
    t1 = auth(client, "T001", "teacher")
    now.set(SAT)
    page = ok(client.get(f"{API}/offerings/{w.it_n.id}/attendance/day", headers=t1))  # today, a Saturday
    assert (page["date"], page["for_day"], page["can_edit"], page["start"]) == (SAT, FRI, True, "10:30:00")
    ok(mark(client, t1, w.it_n, SAT, w=w))
    d = mine(client, w.it_n)
    assert (d["score"]["class_days"], d["score"]["present"]) == (40, 1)
    assert d["days"] == [{"date": SAT, "for_day": FRI, "status": "P", "on_leave": False}]
    assert d["changes"] == [{"day": FRI, "state": "moved", "to_day": SAT}]
    # the old day has no class any more
    r = mark(client, t1, w.it_n, FRI, w=w)
    assert r.status_code == 422 and "was moved to 2027-01-23" in r.text


def test_4_6_never_after_the_end_and_also_not_before_the_start(client, w):
    for day in ("2027-02-27", "2027-01-03"):
        r = decide(client, w, "move", w.it_n, to_day=day, anyway=True)
        assert r.status_code == 422 and "inside Jan-Feb 2027" in r.text
    ok(decide(client, w, "move", w.it_n, to_day="2027-02-26", anyway=True))


def test_two_classes_of_a_subject_on_one_day_have_two_attendances(client, w, now):
    """The admin can move to any day, also when the subject has a class there already."""
    ok(decide(client, w, "move", w.it_n, day=FRI, to_day=THU, start="14:00"))
    now.set(THU, "15:00")
    t1 = auth(client, "T001", "teacher")
    page = ok(client.get(f"{API}/offerings/{w.it_n.id}/attendance/day", headers=t1))
    assert page["for_day"] == THU and [(c["for_day"], c["start"], c["saved"]) for c in page["classes"]] == [(THU, "10:30:00", False), (FRI, "14:00:00", False)]
    ok(mark(client, t1, w.it_n, THU, "P", w=w))
    ok(mark(client, t1, w.it_n, THU, "A", for_day=FRI, w=w))
    ok(mark(client, t1, w.it_n, THU, "LP", w=w))  # without for_day: always the usual class of the day
    d = mine(client, w.it_n)
    assert [(x["for_day"], x["status"]) for x in d["days"]] == [(THU, "LP"), (FRI, "A")]
    assert (d["score"]["class_days"], d["score"]["days"]) == (40, 2)
    summary = ok(client.get(f"{API}/offerings/{w.it_n.id}/attendance/summary", headers=t1))
    assert (summary["total_days"], summary["session_days"]) == (2, 40)
    csv = client.get(f"{API}/offerings/{w.it_n.id}/attendance/export", headers=t1).text
    assert "2027-01-21,2027-01-21 (class of 2027-01-22)" in csv
    home = ok(client.get(f"{API}/me/home", headers=t1))
    assert [(c["for_day"], c["taken"], c["moved"]) for c in home["classes_today"]] == [(THU, True, False), (FRI, True, True)]


def test_late_three_times_in_a_row_goes_by_the_order_of_the_classes(client, w, now):
    ok(decide(client, w, "move", w.it_n, day=FRI, to_day=THU, start="14:00"))
    now.set(THU, "15:00")
    t1 = auth(client, "T001", "teacher")
    for day, for_day in ((WED, None), (THU, None), (THU, FRI)):
        ok(mark(client, t1, w.it_n, day, "LP", for_day=for_day, w=w))
    assert mine(client, w.it_n)["score"]["late_as_absent"] == 1


def test_a_whole_section_keeps_its_distances(client, w):
    ok(decide(client, w, "move", w.it_n, w.py_n, to_day=SAT, start="14:00", room="Lab 1"))
    week = ok(client.get(f"{API}/timetable/week?section_id={w.sec_n.id}", headers=w.h))
    assert [(c["start"], c["end"], c["room"]) for c in week["classes"] if c["state"] == "moved"] == [("14:00:00", "15:00:00", "Lab 1"), ("15:05:00", "16:05:00", "Lab 1")]


@pytest.mark.parametrize(("more", "why"), [
    ({"to_day": FRI}, "that it has already"), ({"start": "14:00"}, "Choose the new day first"), ({"to_day": SAT, "end": "14:00"}, "Write the start"),
    ({"to_day": SAT, "start": "23:30"}, "after midnight"), ({"to_day": SAT, "reason": " "}, "Write the reason"), ({"to_day": SAT, "day": SAT}, "has no class on Saturday"),
    ({"to_day": SAT, "start": "14:00", "end": "13:00"}, "after the start"),
])
def test_what_does_not_make_sense_is_refused(client, w, more, why):
    r = decide(client, w, "move", w.it_n, anyway=True, **more)
    assert r.status_code == 422 and why in r.text, r.text


def test_only_another_time_on_the_same_day(client, w, now):
    ok(decide(client, w, "move", w.it_n, to_day=FRI, start="15:00", end="16:30"))
    now.set(FRI, "17:00")
    page = ok(client.get(f"{API}/offerings/{w.it_n.id}/attendance/day", headers=auth(client, "T001", "teacher")))
    assert (page["for_day"], page["start"], page["end"], page["can_edit"]) == (FRI, "15:00:00", "16:30:00", True)
    assert mine(client, w.it_n)["score"]["class_days"] == 40


# ---------- the new day later ----------
def test_a_waiting_class_does_not_count_until_its_day_is_chosen(client, w, now):
    p = preview(client, w, "move", w.it_n, w.py_n)
    assert "does not count until its new day is chosen" in " ".join(p["notes"]) and "39 and not 40" in " ".join(p["notes"])
    assert "The new day will be announced." in p["message"]
    ok(decide(client, w, "move", w.it_n, w.py_n))
    assert mine(client, w.it_n)["score"]["class_days"] == 39
    (group,) = record(client, w)["waiting"]
    assert (group["day"], group["reason"], [c["state"] for c in group["classes"]]) == (FRI, "Festival", ["waits", "waits"])
    ok(decide(client, w, "move", w.it_n, to_day=SAT, anyway=True))
    assert mine(client, w.it_n)["score"]["class_days"] == 40
    assert [c["subject"]["code"] for c in record(client, w)["waiting"][0]["classes"]] == ["PY101"]


# ---------- cancelling ----------
def test_4_3_cancelled_warns_and_full_attendance_is_still_68_marks(client, db, w, now):
    r = decide(client, w, "cancel", w.it_n)
    assert r.status_code == 409
    assert r.json()["detail"]["warnings"] == ["Information Technology, BIT-N then has 39 classes and not 40. Full attendance is still 68 marks"]
    assert record(client, w)["decisions"] == [] and not db.scalars(select(Message)).all()  # nothing was saved or sent
    ok(decide(client, w, "cancel", w.it_n, anyway=True))
    db.rollback()  # this connection reads the new state
    now.set("2027-02-26", "18:00")
    present = [{"student_id": w.student1.id, "status": "P"}]
    days = [m.day for m in schedule.Schedule(db, [db.get(ClassOffering, w.it_n.id)]).of(w.it_n) if m.day]
    assert len(days) == 39
    for d in days:
        ok(client.put(f"{API}/offerings/{w.it_n.id}/attendance/day", headers=w.h, json={"date": str(d), "records": present}))
    ok(client.patch(f"{API}/admin/academic-sessions/{w.current.id}/status", headers=w.h, json={"status": "completed"}))
    s = ok(client.get(f"{API}/offerings/{w.it_n.id}/attendance/summary", headers=w.h))["students"][0]
    assert (s["class_days"], s["percent"], s["marks"]) == (39, 100.0, 68.0)
    grades = ok(client.get(f"{API}/students/{w.student1.id}?academic_session={w.current.id}", headers=w.h))["classes"]
    it = next(c for c in grades if c["offering"]["id"] == w.it_n.id)
    assert it["attendance"]["score"]["marks"] == 68.0


def test_attendance_of_a_cancelled_class_stays_but_does_not_count(client, w, now):
    t1 = auth(client, "T001", "teacher")
    ok(mark(client, t1, w.it_n, WED, "A", w=w))
    now.set(WED, "12:00")
    p = preview(client, w, "cancel", w.it_n, day=WED)
    assert "has started already or is over" in p["warnings"][0] and "The attendance of Information Technology, BIT-N is taken already" in p["warnings"][1]
    ok(decide(client, w, "cancel", w.it_n, day=WED, anyway=True))
    d = mine(client, w.it_n)
    assert (d["days"], d["score"]["days"], d["score"]["class_days"]) == ([], 0, 39)
    assert ok(client.get(f"{API}/me/attendance", headers=auth(client, "S001", "student")))[1]["score"]["absent"] == 0
    (day,) = ok(client.get(f"{API}/offerings/{w.it_n.id}/attendance", headers=t1))
    assert (day["date"], day["counted"], day["counts"]["A"]) == (WED, False, 1)
    page = ok(client.get(f"{API}/offerings/{w.it_n.id}/attendance/day?date={WED}", headers=t1))
    assert page["saved"] and not page["can_edit"] and "was cancelled" in page["reason"]
    # taken back: it counts again
    action = record(client, w)["decisions"][0]["id"]
    p = ok(client.post(f"{CONTROL}/{action}/preview-back", headers=w.h, json={"reason": "By mistake"}))
    assert any("counts again" in n for n in p["notes"])
    ok(client.post(f"{CONTROL}/{action}/take-back", headers=w.h, json={"reason": "By mistake", "anyway": True}))
    assert mine(client, w.it_n)["score"]["absent"] == 1


def test_reception_calls_for_moved_classes_and_not_for_cancelled_ones(client, db, w, now):
    ok(decide(client, w, "move", w.it_n, to_day=SAT))
    now.set(SAT, "12:00")
    ok(mark(client, auth(client, "T001", "teacher"), w.it_n, SAT, "A", w=w))
    page = absent.on_day(db, w.admin, now.day)
    assert (page.classes_taken, page.classes_total) == (1, 1) and [s.id for s in page.students] == [w.student1.id]
    db.rollback()
    ok(decide(client, w, "cancel", w.it_n, anyway=True))
    db.rollback()
    page = absent.on_day(db, w.admin, now.day)
    assert (page.classes_taken, page.classes_total, page.students) == (0, 0, [])


# ---------- warnings ----------
def test_4_4_clashes_warn_and_the_admin_decides(client, w):
    ok(decide(client, w, "move", w.py_m, day=THU, to_day=SAT, anyway=True))  # teacher2, 205, 10:30
    p = preview(client, w, "move", w.py_n, to_day=SAT, start="11:00", room="205")
    assert p["warnings"] == [
        "Saturday, 23 January 2027, 10:30 to 11:30: teacher T002 teaches Basic of Python, BIT-M at the same time",
        "Saturday, 23 January 2027, 10:30 to 11:30: Room 205 is used by Basic of Python, BIT-M at the same time"]
    p = preview(client, w, "move", w.it_n, to_day=THU)
    assert "BIT-N has Information Technology at the same time" in " ".join(p["warnings"])
    ok(decide(client, w, "move", w.it_n, to_day=THU, anyway=True))
    assert record(client, w)["decisions"][0]["warned"] is True


def test_two_chosen_classes_can_clash_with_each_other(client, w):
    ok(decide(client, w, "move", w.it_n, day=THU, to_day=SAT))
    p = preview(client, w, "move", w.it_n, day=FRI, to_day=SAT)
    assert "BIT-N has Information Technology at the same time" in " ".join(p["warnings"])
    p = ok(client.post(f"{CONTROL}/preview", headers=w.h, json={"kind": "move", "to_day": "2027-01-24", "reason": "Festival", "classes": [
        {"offering_id": w.it_n.id, "for_day": THU}, {"offering_id": w.it_n.id, "for_day": FRI}]}))
    assert "BIT-N has Information Technology at the same time" in " ".join(p["warnings"]) and p["messages"] == 1


def test_4_5_less_than_one_day_warns(client, w, now):
    assert preview(client, w, "move", w.it_n, day=THU, to_day=SAT)["warnings"] == []
    now.set(WED, "10:31")
    assert preview(client, w, "move", w.it_n, day=THU, to_day=SAT)["warnings"] == ["There is less than one day left: the first class starts in 23 hours"]


def test_a_holiday_or_a_past_day_as_the_new_day_warns(client, w):
    ok(client.put(f"{API}/admin/academic-sessions/{w.current.id}", headers=w.h, json={"holidays": [{"date": "2027-01-25", "name": "Holi"}]}))
    assert "Monday, 25 January 2027 is a holiday (Holi)" in preview(client, w, "move", w.it_n, to_day="2027-01-25")["warnings"]
    assert "Saturday, 16 January 2027 is over already" in preview(client, w, "move", w.it_n, to_day="2027-01-16")["warnings"]


# ---------- the days and teachers that are offered ----------
def test_free_days_and_free_teachers(client, w):
    keys = {"classes": [{"offering_id": w.it_n.id, "for_day": FRI}]}
    days = ok(client.post(f"{CONTROL}/free-days", headers=w.h, json=keys))
    assert (days[0]["date"], days[-1]["date"]) == (WED, "2027-02-26")
    assert [d["clashes"] for d in days[:5]] == [1, 1, 0, 0, 1]  # Wed, Thu, Sat, Sun, Mon (not Friday itself)
    assert [d["clashes"] for d in ok(client.post(f"{CONTROL}/free-days", headers=w.h, json={**keys, "start": "14:00"}))[:3]] == [0, 0, 0]
    teachers = ok(client.post(f"{CONTROL}/free-teachers", headers=w.h, json=keys))
    assert [(t["teacher"]["login_id"], t["busy"]) for t in teachers] == [("T003", None), ("T002", "Basic of Python, BIT-M, 10:30 to 11:30")]


# ---------- holidays ----------
def test_a_holiday_of_the_whole_college_for_all_and_another_day_for_one(client, w):
    ok(decide(client, w, "move", w.it_n, w.py_n, w.py_m, to_day=SAT))
    ok(decide(client, w, "move", w.py_m, to_day="2027-01-24", reason="Room is closed"))
    first, second = record(client, w)["decisions"][::-1]
    assert [c["open"] for c in first["classes"]] == [True, True, False] or sorted(c["open"] for c in first["classes"]) == [False, True, True]
    assert second["classes"][0]["to_day"] == "2027-01-24"
    # taken back for everybody that is left in it
    out = ok(client.post(f"{CONTROL}/{first['id']}/take-back", headers=w.h, json={"reason": "No festival", "anyway": True}))
    assert out["classes"] == 2
    day = ok(client.get(f"{CONTROL}?day={FRI}", headers=w.h))
    assert sorted((c["subject"]["code"] + c["section"]["name"], c["state"]) for c in day["classes"]) == [("IT101N", "usual"), ("PY101M", "moved"), ("PY101N", "usual")]
    assert client.post(f"{CONTROL}/{first['id']}/take-back", headers=w.h, json={"reason": "Again", "anyway": True}).status_code == 409


def test_a_holiday_of_the_session_waits_for_a_decision_and_can_get_a_new_day(client, w):
    url = f"{API}/admin/academic-sessions/{w.current.id}"
    ok(client.put(url, headers=w.h, json={"holidays": [{"date": FRI, "name": "Holi"}]}))
    assert mine(client, w.it_n)["score"]["class_days"] == 39
    (group,) = record(client, w)["waiting"]
    assert group["holiday"] == "Holi" and len(group["classes"]) == 3
    ok(decide(client, w, "move", w.it_n, to_day=SAT))
    ok(decide(client, w, "cancel", w.py_n, w.py_m, anyway=True))
    assert mine(client, w.it_n)["score"]["class_days"] == 40 and record(client, w)["waiting"] == []
    # nobody can write a holiday over a day that has moved classes
    r = client.put(url, headers=w.h, json={"holidays": [{"date": FRI, "name": "Holi"}, {"date": SAT, "name": "More"}]})
    assert r.status_code == 409 and "Classes were moved to 2027-01-23" in r.text
    # and the session can't lose the days that a decision needs
    r = client.put(url, headers=w.h, json={"class_weekdays": [1, 2, 3, 4], "holidays": []})
    assert r.status_code == 409 and "Cancel those changes there first" in r.text
    ok(client.put(url, headers=w.h, json={"name": "Jan 2027"}))


# ---------- 4.7: everybody is told ----------
def test_4_7_a_message_in_the_class_and_one_notification_for_each_person(client, db, w):
    ok(decide(client, w, "move", w.it_n, w.py_n, to_day=SAT))
    texts = {m.class_offering_id: m.body for m in db.scalars(select(Message))}
    assert texts[w.it_n.id] == ("Notice from the college office\n\nThe class Information Technology, BIT-N of Friday, 22 January 2027, 10:30 to 11:30, Room 204 "
                                "moves to Saturday, 23 January 2027, 10:30 to 11:30, Room 204.\n\nReason: Festival")
    assert set(texts) == {w.it_n.id, w.py_n.id}
    bells = {n.user_id: n for n in db.scalars(select(Notification))}
    assert set(bells) == {w.student1.id, w.teacher1.id, w.teacher2.id} and len(db.scalars(select(Notification)).all()) == 3
    assert (bells[w.student1.id].title, bells[w.student1.id].body) == ("2 classes moved", "Fri 22 Jan → Sat 23 Jan: Information Technology, Basic of Python")
    assert bells[w.teacher1.id].title == "IT101 · N: class moved" and bells[w.teacher1.id].kind == "classes"
    s1 = auth(client, "S001", "student")
    ok(client.post(f"{API}/me/notifications/opened", headers=s1, json={"page": "timetable"}))
    assert ok(client.get(f"{API}/me/notifications/unread", headers=s1))["unread"] == 0


def test_a_planned_session_is_changed_quietly(client, db, w):
    ok(times(client, w.h, w.it_n_planned, "10:30", "11:30"))
    p = preview(client, w, "move", w.it_n_planned, day="2027-03-05", to_day="2027-03-06")
    assert (p["message"], p["messages"]) == (None, 0)
    assert ok(decide(client, w, "move", w.it_n_planned, day="2027-03-05", to_day="2027-03-06"))["told"] == 0
    assert not db.scalars(select(Message)).all() and not db.scalars(select(Notification)).all()


def test_a_finished_session_stays(client, w):
    r = decide(client, w, "cancel", w.it_n_old, day="2026-11-03", anyway=True)
    assert r.status_code == 409 and "is completed" in r.text


# ---------- the way back ----------
def test_one_class_is_taken_out_of_a_decision(client, w):
    ok(decide(client, w, "cancel", w.it_n, w.py_n, anyway=True))
    action = record(client, w)["decisions"][0]
    one = next(c for c in action["classes"] if c["offering_id"] == w.py_n.id)["change_id"]
    assert client.post(f"{CONTROL}/{action['id']}/take-back", headers=w.h, json={"changes": [one], "anyway": True}).status_code == 422  # why?
    ok(client.post(f"{CONTROL}/{action['id']}/take-back", headers=w.h, json={"changes": [one], "reason": "The teacher can come", "anyway": True}))
    left = {c["offering_id"]: (c["open"], c["ended_by"], c["end_reason"]) for c in record(client, w)["decisions"][0]["classes"]}
    assert left == {w.it_n.id: (True, None, None), w.py_n.id: (False, "admin admin1", "The teacher can come")}
    ok(decide(client, w, "usual", w.it_n, anyway=True))
    assert decide(client, w, "usual", w.it_n, anyway=True).status_code == 422
    assert record(client, w)["decisions"][0]["can_take_back"] is False


def test_the_change_history_shows_it_and_points_to_the_page(client, w):
    ok(decide(client, w, "move", w.it_n, to_day=SAT))
    change = ok(client.get(f"{API}/changes", headers=w.h, params={"kind": "timetable"}))[0]
    assert change["title"] == "Moved Information Technology, BIT-N, Jan-Feb 2027, 22 Jan 2027 to 23 Jan 2027"
    page = ok(client.get(f"{API}/changes/{change['id']}", headers=w.h))
    assert not page["can_revert"] and "Class control" in page["why_not"]


def test_attendance_of_a_moved_class_can_be_reverted(client, w, now):
    ok(decide(client, w, "move", w.it_n, to_day=SAT))
    now.set(SAT, "12:00")
    ok(mark(client, auth(client, "T001", "teacher"), w.it_n, SAT, w=w))
    change = ok(client.get(f"{API}/changes", headers=w.h, params={"kind": "attendance"}))[0]
    assert "23 Jan 2027 (class of 22 Jan 2027)" in change["title"]
    ok(client.post(f"{API}/changes/{change['id']}/revert", headers=w.h, json={"reason": "Wrong class"}))
    assert mine(client, w.it_n)["days"] == []


# ---------- part 3: the substitute ----------
def day_page(client, headers, offering, day):
    return client.get(f"{API}/offerings/{offering.id}/attendance/day?date={day}", headers=headers)


def test_4_8_to_4_10_the_substitute_gets_the_class_only_on_that_day(client, db, w, now):
    out = ok(decide(client, w, "substitute", w.it_n, day=THU, teacher_id=w.teacher3.id, reason=None))
    assert out["told"] == 3  # the student, the teacher and the substitute
    t3 = auth(client, "T003", "teacher")
    week = ok(client.get(f"{API}/me/timetable", headers=t3))
    assert [(c["day"], c["substitute"]["full_name"]) for c in week["classes"]] == [(THU, "teacher T003")]
    seen = ok(client.get(f"{API}/me/timetable", headers=auth(client, "S001", "student")))["classes"]
    assert [c["substitute"] and c["substitute"]["full_name"] for c in seen if c["subject"]["code"] == "IT101"] == [None, None, None, "teacher T003", None]
    r = day_page(client, t3, w.it_n, THU)
    assert r.status_code == 403 and "You take this class on 2027-01-21" in r.text  # the day before
    now.set(THU, "10:35")
    home = ok(client.get(f"{API}/me/home", headers=t3))["classes_today"]
    assert [(c["offering_id"], c["substitute"], c["teacher"]) for c in home] == [(w.it_n.id, True, "teacher T003")]
    page = ok(day_page(client, t3, w.it_n, THU))
    assert (page["can_edit"], page["substitute"], [s["student_no"] for s in page["students"]]) == (True, "teacher T003", ["S001"])
    ok(mark(client, t3, w.it_n, THU, "A", w=w))
    assert ok(day_page(client, t3, w.it_n, THU))["taken_by"] == "teacher T003"
    # nothing else of this class: no other day, no marks, work, chat, students, summary
    assert day_page(client, t3, w.it_n, WED).status_code == 403
    for path in ("", "/attendance", "/grades/export", "/grade-parts", "/attendance/summary", "/attendance/export", "/assignments", "/grades", "/messages", "/resources"):
        assert client.get(f"{API}/offerings/{w.it_n.id}{path}", headers=t3).status_code == 403, path
    assert client.get(f"{API}/students/{w.student1.id}", headers=t3).status_code == 403
    assert w.it_n.id not in [o["id"] for o in ok(client.get(f"{API}/offerings/mine", headers=t3))]
    # the first teacher sees who took it, and may still correct it
    t1 = auth(client, "T001", "teacher")
    assert ok(day_page(client, t1, w.it_n, THU))["students"][0]["correction"] is None
    ok(mark(client, t1, w.it_n, THU, "P", w=w))
    now.set(FRI)
    assert day_page(client, t3, w.it_n, THU).status_code == 403  # the day is over
    assert mark(client, t3, w.it_n, THU, "A", w=w).status_code == 403
    ok(day_page(client, t1, w.it_n, THU))


def test_a_teacher_with_a_class_at_that_time_only_warns(client, w):
    r = decide(client, w, "substitute", w.it_n, day=FRI, teacher_id=w.teacher2.id)
    assert r.status_code == 409
    assert r.json()["detail"]["warnings"] == ["Friday, 22 January 2027, 10:30 to 11:30: teacher T002 teaches Basic of Python, BIT-M at the same time"]
    ok(decide(client, w, "substitute", w.it_n, day=FRI, teacher_id=w.teacher2.id, anyway=True))


def test_who_can_be_a_substitute(client, db, w):
    off = make_user(db, "teacher", "T004", program=w.bit, is_active=False)
    for person, why in ((w.student1, "Choose a teacher"), (off, "Choose a teacher"), (w.teacher1, "is the teacher of")):
        r = decide(client, w, "substitute", w.it_n, teacher_id=person.id, anyway=True)
        assert r.status_code == 422 and why in r.text


def test_another_substitute_replaces_the_first_and_cancel_gives_the_class_back(client, db, w, now):
    ok(decide(client, w, "substitute", w.it_n, day=FRI, teacher_id=w.teacher3.id))
    ok(decide(client, w, "substitute", w.it_n, day=FRI, teacher_id=w.teacher2.id, anyway=True))
    assert client.get(f"{API}/me/timetable", headers=auth(client, "T003", "teacher")).json()["classes"] == []
    action = record(client, w)["decisions"][0]["id"]
    p = ok(client.post(f"{CONTROL}/{action}/preview-back", headers=w.h, json={"reason": "Well again"}))
    assert "is taken by teacher T001 again." in p["message"]
    ok(client.post(f"{CONTROL}/{action}/take-back", headers=w.h, json={"reason": "Well again"}))
    now.set(FRI, "10:35")
    assert day_page(client, auth(client, "T002", "teacher"), w.it_n, FRI).status_code == 403


def test_a_moved_class_goes_back_to_its_teacher(client, w):
    ok(decide(client, w, "substitute", w.it_n, day=FRI, teacher_id=w.teacher3.id))
    p = preview(client, w, "move", w.it_n, to_day=SAT)
    assert "teacher T003 does not take Information Technology, BIT-N any more" in p["warnings"]
    ok(decide(client, w, "move", w.it_n, to_day=SAT, anyway=True))
    moved = next(c for c in ok(client.get(f"{CONTROL}?day={SAT}", headers=w.h))["classes"])
    assert moved["substitute"] is None
    ok(decide(client, w, "substitute", w.it_n, day=FRI, teacher_id=w.teacher3.id))  # and a new one for the new day
    assert next(c for c in ok(client.get(f"{CONTROL}?day={SAT}", headers=w.h))["classes"])["substitute"]["login_id"] == "T003"


# ---------- who may what ----------
def test_only_the_admin_decides_and_the_founder_looks(client, db, w):
    make_user(db, "staff", "F1", levels=("founder",))
    founder = web_headers(client, "F1")
    ok(client.get(f"{CONTROL}?day={FRI}", headers=founder))
    ok(client.get(f"{CONTROL}/record", headers=founder))
    for headers in (founder, auth(client, "T001", "teacher"), auth(client, "S001", "student")):
        assert decide(client, w, "cancel", w.it_n, headers=headers, anyway=True).status_code == 403


def test_a_student_who_changes_the_section_keeps_the_days_of_moved_classes(client, db, w, now):
    """The same class of the timetable can take place on another day in the new section."""
    from app.services import section_change
    py_m2 = ClassOffering(subject_id=w.it.id, section_id=w.sec_m.id, academic_session_id=w.current.id)
    db.add(py_m2)
    db.commit()
    ok(mark(client, auth(client, "T001", "teacher"), w.it_n, WED, "P", w=w))
    ok(client.post(CONTROL, headers=w.h, json={"kind": "move", "classes": [{"offering_id": py_m2.id, "for_day": WED}], "to_day": THU, "reason": "Festival", "anyway": True}))
    now.set(FRI)
    db.expire_all()
    moves = section_change.plan(db, w.student1, w.sec_m)
    it = next(m for m in moves if m.old.id == w.it_n.id and m.new)
    assert [(str(day), str(s.for_day)) for day, s, _ in it.days] == [(THU, WED)]

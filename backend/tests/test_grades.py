"""Grades: mark parts, the total (this college's example), letters, typed marks,
outside-app marks and who may see what.

The example class IT101-N has the parts Attendance 68 + DQ 10 + Assignments 12 + Class activity 10
(= 100). Student S001:
  attendance all 40 class days: 30 P + 10 A -> 75 % -> 51 of 68
  assignments  W1 8/10, W2 blank after closing (0), W3 still open (left out)
                              -> 8 of 20 -> 8/20 x 12 = 4.8
  DQ  W1 DQ1 9/10 (in the app), W1 DQ2 7/10 (sent on WhatsApp, typed by the teacher)
                              -> 16 of 20 -> 16/20 x 10 = 8
  class activity 9
During the session everyone sees the total so far: 51 + 8 + 4.8 + 9 = 72.8 of 100, no letter.
When the admin completes the session, W3 closes too (blank = 0):
  assignments 8 of 30 -> 3.2;  total 51 + 8 + 3.2 + 9 = 71.2 -> 71.2 % -> C (2.00)
Students see the final grade only after the teacher (or admin) publishes.
Without fixed-size DQ / assignment parts the real marks are added up (see "real marks" below).
"""
from datetime import date, datetime

import pytest

from app.core.config import get_settings
from app.models import AttendanceRecord, AttendanceSheet, GradeScale
from app.services import assignments as assignment_svc
from app.services.calendar import session_class_dates
from app.services.grades import letter_for
from tests.conftest import auth

API = "/api/v1"


class Clock:
    def __init__(self):
        self.now = datetime(2027, 1, 5, 9, 0)


@pytest.fixture(autouse=True)
def clock(monkeypatch, tmp_path):
    c = Clock()
    monkeypatch.setattr(assignment_svc, "now", lambda: c.now)
    monkeypatch.setattr(get_settings(), "upload_dir", tmp_path)
    return c


PARTS = [
    {"name": "DQ", "type": "discussion", "max_marks": 10},
    {"name": "Assignments", "type": "assignment", "max_marks": 12},
    {"name": "Class activity", "type": "other", "max_marks": 10},
]


def end_session(db, world):
    """The admin marks the session completed."""
    world.it_n.academic_session.status = "completed"
    db.commit()


def set_parts(client, admin_headers, world, parts=PARTS):
    return client.put(f"{API}/admin/subjects/{world.it.id}/grade-components", json={"components": parts},
                      headers=admin_headers)


def work(client, headers, world, *, kind="assignment", week=1, due="2027-01-08T10:00:00Z", title="Work"):
    r = client.post(f"{API}/offerings/{world.it_n.id}/assignments", headers=headers, json={
        "kind": kind, "week_no": week, "title": title, "max_marks": 10, "due_at": due, "publish": True})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def attendance(db, world, statuses):
    """One status per class day of the session (Mon-Fri from 4 Jan), in order."""
    days = session_class_dates(world.it_n.academic_session)
    for day, status in zip(days, statuses):
        sheet = AttendanceSheet(class_offering_id=world.it_n.id, sheet_date=day, taken_by=world.teacher1.id)
        db.add(sheet)
        db.flush()
        db.add(AttendanceRecord(sheet_id=sheet.id, student_id=world.student1.id, status=status,
                                marked_by=world.teacher1.id, client_marked_at=datetime(day.year, day.month, day.day, 9)))
    db.commit()


def part_of(grades, name):
    return next(p for p in grades["parts"] if p["name"] == name)


# ---------- mark parts (admin) ----------
def test_admin_sets_the_parts_attendance_is_always_first(client, world, admin_headers):
    r = client.get(f"{API}/admin/subjects/{world.it.id}/grade-components", headers=admin_headers)
    assert r.json()["parts"] == [{"id": None, "name": "Attendance", "type": "attendance", "max_marks": 68.0, "typed": False,
                                  "class_only": False}]

    r = set_parts(client, admin_headers, world)
    assert r.status_code == 200, r.text
    assert [p["name"] for p in r.json()["parts"]] == ["Attendance", "DQ", "Assignments", "Class activity"]
    assert r.json()["total_max"] == 100.0
    assert [p["typed"] for p in r.json()["parts"]] == [False, False, False, True]

    t1 = auth(client, "T001", "teacher")
    assert client.put(f"{API}/admin/subjects/{world.it.id}/grade-components", json={"components": PARTS},
                      headers=t1).status_code == 403
    # teachers and students of the class can read them
    assert client.get(f"{API}/offerings/{world.it_n.id}/grade-parts", headers=t1).json()["total_max"] == 100.0


def test_bad_parts_are_refused(client, world, admin_headers):
    two_dq = PARTS + [{"name": "DQ 2", "type": "discussion", "max_marks": 5}]
    assert set_parts(client, admin_headers, world, two_dq).status_code == 422
    assert set_parts(client, admin_headers, world, [{"name": "Attendance", "type": "other", "max_marks": 5}]).status_code == 422
    assert set_parts(client, admin_headers, world, PARTS + [PARTS[0] | {"type": "exam"}]).status_code == 422  # same name


def test_a_part_with_marks_cannot_be_removed(client, world, admin_headers):
    parts = set_parts(client, admin_headers, world).json()["parts"]
    activity = parts[3]["id"]
    client.put(f"{API}/offerings/{world.it_n.id}/grades", headers=admin_headers,
               json={"component_id": activity, "marks": [{"student_id": world.student1.id, "marks": 9}]})
    r = set_parts(client, admin_headers, world, PARTS[:2])
    assert r.status_code == 409 and "already has marks" in r.json()["detail"]
    keep = [{"id": p["id"], "name": p["name"], "type": p["type"], "max_marks": p["max_marks"]} for p in parts[1:]]
    keep[2]["max_marks"] = 5  # below the 9 already given
    assert set_parts(client, admin_headers, world, keep).status_code == 422


# ---------- the total ----------
def test_this_college_example_total_and_letter(client, db, world, admin_headers, clock):
    parts = set_parts(client, admin_headers, world).json()["parts"]
    t1, s1 = auth(client, "T001", "teacher"), auth(client, "S001", "student")
    attendance(db, world, ["P"] * 30 + ["A"] * 10)

    a1 = work(client, t1, world, week=1)
    work(client, t1, world, week=2, due="2027-01-12T10:00:00Z")  # nothing handed in
    work(client, t1, world, week=3, due="2027-02-20T10:00:00Z")  # still open
    dq1 = work(client, t1, world, kind="discussion", title="DQ one")
    dq2 = work(client, t1, world, kind="discussion", title="DQ two")

    def hand_in(aid, text):
        r = client.post(f"{API}/assignments/{aid}/submission", data={"answer_text": text}, headers=s1)
        assert r.status_code == 200, r.text
        return r.json()["id"]

    sub_a1, sub_dq1 = hand_in(a1, "essay"), hand_in(dq1, "view")
    clock.now = datetime(2027, 1, 20, 10, 0)  # W1 and W2 closed, W3 open
    client.put(f"{API}/submissions/{sub_a1}/grade", json={"marks": 8}, headers=t1)
    client.put(f"{API}/submissions/{sub_dq1}/grade", json={"marks": 9}, headers=t1)
    r = client.put(f"{API}/assignments/{dq2}/students/{world.student1.id}/grade", json={"marks": 7}, headers=t1)
    assert r.status_code == 200 and r.json()["result"]["outside_app"] is True
    client.put(f"{API}/offerings/{world.it_n.id}/grades", headers=t1,
               json={"component_id": parts[3]["id"], "marks": [{"student_id": world.student1.id, "marks": 9}]})

    # ---- during the session: the student sees each mark and the total so far, but no letter ----
    g = client.get(f"{API}/me/grades/{world.it_n.id}", headers=s1).json()
    assert [(d["label"], d["marks"], d["outside_app"]) for d in g["dqs"]] == [("W1 DQ1", 9.0, False), ("W1 DQ2", 7.0, True)]
    assert [(a["label"], a["marks"], a["counted"]) for a in g["assignments"]] == [
        ("Week 1", 8.0, True), ("Week 2", None, True), ("Week 3", None, False)]
    assert [p["earned"] for p in g["parts"]] == [51.0, 8.0, 4.8, 9.0]
    assert g["so_far"] == {"total": 72.8, "max_total": 100.0}
    assert g["attendance"]["marks"] is None and g["attendance"]["percent"] == 75.0
    assert g["attendance"]["class_days"] == 40
    assert (g["grade"], g["session_ended"], g["published"]) == (None, False, False)
    mine = client.get(f"{API}/me/grades", headers=s1).json()[0]
    assert mine["grade"] is None and mine["so_far"]["total"] == 72.8

    # the teacher sees the same, for every student
    book = client.get(f"{API}/offerings/{world.it_n.id}/grades", headers=t1).json()
    assert [p["name"] for p in book["parts"]] == ["Attendance", "DQ", "Assignments", "Class activity"]
    row = book["students"][0]
    assert row["parts"] == [51.0, 8.0, 4.8, 9.0] and row["so_far"]["total"] == 72.8 and row["grade"] is None
    assert (book["session_ended"], book["published"], book["can_publish"]) == (False, False, False)
    r = client.post(f"{API}/offerings/{world.it_n.id}/grades/publish", json={"publish": True}, headers=t1)
    assert r.status_code == 409  # not before the session ends
    lines = client.get(f"{API}/offerings/{world.it_n.id}/grades/export", headers=t1).text.splitlines()
    assert lines[0].endswith("Class activity (10),total so far (100)") and lines[1].endswith(",51,8,4.8,9,72.8")

    # ---- the admin completes the session: attendance and totals appear for staff ----
    end_session(db, world)
    book = client.get(f"{API}/offerings/{world.it_n.id}/grades", headers=t1).json()
    row = book["students"][0]
    assert row["parts"] == [51.0, 8.0, 3.2, 9.0]  # W3 closed with the session: 8 of 30
    assert row["grade"] == {"total": 71.2, "max_total": 100.0, "percent": 71.2, "letter": "C", "points": 2.0,
                            "description": "The student met minimum class requirements satisfactorily."}
    assert (book["session_ended"], book["can_publish"], book["can_edit"]) == (True, True, False)
    csv_text = client.get(f"{API}/offerings/{world.it_n.id}/grades/export", headers=t1).text
    assert csv_text.splitlines()[1].endswith(",51,8,3.2,9,71.2,71.2,C,2.00")
    assert client.get(f"{API}/me/grades/{world.it_n.id}", headers=s1).json()["grade"] is None  # not published yet

    # ---- the teacher publishes: now the student sees everything ----
    r = client.post(f"{API}/offerings/{world.it_n.id}/grades/publish", json={"publish": True}, headers=t1)
    assert r.status_code == 200 and r.json()["published"] is True and r.json()["published_at"]
    g = client.get(f"{API}/me/grades/{world.it_n.id}", headers=s1).json()
    assert [(p["name"], p["earned"]) for p in g["parts"]] == [
        ("Attendance", 51.0), ("DQ", 8.0), ("Assignments", 3.2), ("Class activity", 9.0)]
    assert part_of(g, "Assignments")["note"] == "8 of 30 marks so far"
    assert g["attendance"]["marks"] == 51.0
    assert (g["grade"]["total"], g["grade"]["letter"], g["published"]) == (71.2, "C", True)
    mine = client.get(f"{API}/me/grades", params={"academic_session": world.it_n.academic_session_id}, headers=s1).json()
    assert [(m["offering"]["id"], m["grade"]["letter"]) for m in mine] == [(world.it_n.id, "C")]
    # the Attendance tile still shows days and %, never marks
    assert client.get(f"{API}/me/attendance/{world.it_n.id}", headers=s1).json()["score"]["marks"] is None

    # ---- unpublish to fix a mistake: hidden again ----
    r = client.post(f"{API}/offerings/{world.it_n.id}/grades/publish", json={"publish": False}, headers=admin_headers)
    assert r.status_code == 200 and r.json()["published"] is False
    assert client.get(f"{API}/me/grades/{world.it_n.id}", headers=s1).json()["grade"] is None


def test_who_may_publish(client, db, world, admin_headers):
    end_session(db, world)
    url = f"{API}/offerings/{world.it_n.id}/grades/publish"
    assert client.post(url, json={"publish": True}, headers=auth(client, "S001", "student")).status_code == 403
    assert client.post(url, json={"publish": True}, headers=auth(client, "T002", "teacher")).status_code == 403
    assert client.post(url, json={"publish": True}, headers=admin_headers).status_code == 200


def test_empty_class_has_only_attendance(client, db, world):
    end_session(db, world)
    world.it_n.grades_published_at = datetime(2027, 3, 1)
    db.commit()
    g = client.get(f"{API}/me/grades/{world.it_n.id}", headers=auth(client, "S001", "student")).json()
    assert g["grade"]["total"] == 0 and g["grade"]["max_total"] == 68.0 and g["grade"]["letter"] == "F"
    assert g["dqs"] == [] and g["assignments"] == []


def test_letters_use_the_exact_percent_and_the_admin_can_change_them(client, db, world, admin_headers):
    table = list(db.query(GradeScale).order_by(GradeScale.min_percent.desc()))
    assert [(r.letter, float(r.min_percent), float(r.points)) for r in table] == [
        ("A", 90, 4), ("B", 80, 3), ("C", 70, 2), ("D", 60, 1), ("F", 0, 0)]
    assert letter_for(89.6, table).letter == "B"  # no rounding up
    assert letter_for(90, table).letter == "A"
    assert letter_for(0, table).letter == "F"

    rows = [{"letter": "P", "min_percent": 50, "points": 1}, {"letter": "F", "min_percent": 0, "points": 0}]
    assert client.put(f"{API}/admin/grade-scale", json={"rows": rows}, headers=admin_headers).status_code == 200
    assert [r["letter"] for r in client.get(f"{API}/grade-scale", headers=auth(client, "S001", "student")).json()] == ["P", "F"]
    no_zero = [{"letter": "P", "min_percent": 50, "points": 1}]
    assert client.put(f"{API}/admin/grade-scale", json={"rows": no_zero}, headers=admin_headers).status_code == 422
    assert client.put(f"{API}/admin/grade-scale", json={"rows": rows}, headers=auth(client, "T001", "teacher")).status_code == 403


# ---------- real marks (no fixed-size part for DQs / assignments) ----------
def test_real_marks_are_added_up_and_nothing_marked_is_blank(client, db, world, clock):
    t1, s1 = auth(client, "T001", "teacher"), auth(client, "S001", "student")
    url = f"{API}/me/grades/{world.it_n.id}"

    g = client.get(url, headers=s1).json()
    assert [p["name"] for p in g["parts"]] == ["Attendance"]  # no work yet: nothing to earn yet
    assert g["so_far"] == {"total": None, "max_total": 68.0}

    a1, a2 = work(client, t1, world, week=1), work(client, t1, world, week=2)
    dq = work(client, t1, world, kind="discussion", due="2027-02-20T10:00:00Z")
    draft = client.post(f"{API}/offerings/{world.it_n.id}/assignments", headers=t1, json={
        "kind": "assignment", "week_no": 3, "title": "Draft", "max_marks": 50})
    assert draft.status_code == 201
    g = client.get(url, headers=s1).json()
    assert [(p["name"], p["earned"], p["max_marks"]) for p in g["parts"]] == [
        ("Attendance", None, 68.0), ("DQs", None, 10.0), ("Assignments", None, 20.0)]  # the draft is not counted
    assert g["so_far"] == {"total": None, "max_total": 98.0}

    client.post(f"{API}/assignments/{a2}/submission", data={"answer_text": "essay"}, headers=s1)
    attendance(db, world, ["P"])
    client.put(f"{API}/assignments/{a1}/students/{world.student1.id}/grade", json={"marks": 8}, headers=t1)
    g = client.get(url, headers=s1).json()
    # 1 present of 40 class days = 1.7 of 68, never 68 of 68
    assert part_of(g, "Attendance")["earned"] == 1.7
    assert part_of(g, "Assignments")["earned"] == 8.0 and part_of(g, "Assignments")["note"] == "1 of 2 marked"
    assert g["so_far"] == {"total": 9.7, "max_total": 98.0}

    # closed: the DQ was never answered -> 0. An answer that waits for its mark is not a 0
    clock.now = datetime(2027, 3, 10, 9, 0)
    assert part_of(client.get(url, headers=s1).json(), "DQs")["earned"] == 0
    client.delete(f"{API}/assignments/{a1}/students/{world.student1.id}/grade", headers=t1)
    client.delete(f"{API}/assignments/{a1}", headers=t1)
    assert part_of(client.get(url, headers=s1).json(), "Assignments")["earned"] is None
    assert dq

    end_session(db, world)
    row = client.get(f"{API}/offerings/{world.it_n.id}/grades", headers=t1).json()["students"][0]
    assert (row["grade"]["total"], row["grade"]["max_total"]) == (1.7, 88.0)


# ---------- extra parts of one class ----------
def class_parts(client, headers, offering, parts, **more):
    return client.put(f"{API}/offerings/{offering.id}/grade-parts", json={"parts": parts, **more}, headers=headers)


def test_the_teacher_adds_a_part_to_one_class_only(client, db, world, admin_headers):
    t1, s1 = auth(client, "T001", "teacher"), auth(client, "S001", "student")
    n = world.it_n
    r = class_parts(client, t1, n, [{"name": "Class participation", "max_marks": 10}])
    assert r.status_code == 200, r.text
    part = r.json()["parts"][-1]
    assert (part["name"], part["typed"], part["class_only"], r.json()["total_max"]) == ("Class participation", True, True, 78.0)

    # another class of the same subject has nothing new, and may use the same name
    other = world.it_n_old
    names = lambda o: [p["name"] for p in client.get(f"{API}/offerings/{o.id}/grade-parts", headers=admin_headers).json()["parts"]]
    assert names(other) == ["Attendance"]
    assert class_parts(client, admin_headers, other, [{"name": "Class participation", "max_marks": 5}]).status_code == 200
    assert client.get(f"{API}/admin/subjects/{world.it.id}/grade-components", headers=admin_headers).json()["total_max"] == 68.0

    # marks: typed as for any other part; not in the other class
    def mark(offering, marks, headers=t1):
        return client.put(f"{API}/offerings/{offering.id}/grades", headers=headers, json={
            "component_id": part["id"], "marks": [{"student_id": world.student1.id, "marks": marks}]})
    assert mark(n, 8).status_code == 200
    assert mark(other, 8, admin_headers).status_code == 404
    assert client.get(f"{API}/me/grades/{n.id}", headers=s1).json()["so_far"] == {"total": 8.0, "max_total": 78.0}

    # rename and add another: the mark stays
    keep = {"id": part["id"], "name": "Participation", "max_marks": 12}
    assert class_parts(client, t1, n, [{"name": "Project", "max_marks": 20}, keep]).status_code == 200
    assert client.get(f"{API}/me/grades/{n.id}", headers=s1).json()["so_far"] == {"total": 8.0, "max_total": 100.0}
    assert class_parts(client, t1, n, [keep | {"max_marks": 5}]).status_code == 422  # below the 8 already given

    # removing a part with marks needs a clear yes
    r = class_parts(client, t1, n, [])
    assert r.status_code == 409 and "already has marks for 1 student" in r.json()["detail"]
    assert class_parts(client, t1, n, [], remove_marks=True).status_code == 200
    assert client.get(f"{API}/me/grades/{n.id}", headers=s1).json()["so_far"] == {"total": None, "max_total": 68.0}


def test_two_parts_can_swap_names(client, world, admin_headers):
    parts = class_parts(client, admin_headers, world.it_n, [{"name": "A", "max_marks": 1}, {"name": "B", "max_marks": 2}]).json()["parts"][1:]
    r = class_parts(client, admin_headers, world.it_n, [{"id": parts[0]["id"], "name": "B", "max_marks": 1}, {"id": parts[1]["id"], "name": "A", "max_marks": 2}])
    assert r.status_code == 200, r.text
    assert [p["name"] for p in r.json()["parts"]] == ["Attendance", "B", "A"]


def test_who_may_change_class_parts_and_bad_names(client, db, world, admin_headers):
    new = [{"name": "Project", "max_marks": 10}]
    assert class_parts(client, auth(client, "T002", "teacher"), world.it_n, new).status_code == 403  # not their class
    assert class_parts(client, auth(client, "S001", "student"), world.it_n, new).status_code == 403
    t1 = auth(client, "T001", "teacher")
    assert class_parts(client, t1, world.it_n_old, new).status_code == 403  # finished session: admin only
    set_parts(client, admin_headers, world)
    for name in ("attendance", "DQs", "class activity"):  # already in the total
        assert class_parts(client, t1, world.it_n, [{"name": name, "max_marks": 10}]).status_code == 422
    assert class_parts(client, t1, world.it_n, new + new).status_code == 422
    subject_part = client.get(f"{API}/offerings/{world.it_n.id}/grade-parts", headers=t1).json()["parts"][-1]
    assert class_parts(client, t1, world.it_n, [{"id": subject_part["id"], "name": "Mine", "max_marks": 1}]).status_code == 422
    assert class_parts(client, t1, world.it_n, new).status_code == 200
    r = set_parts(client, admin_headers, world, [{"name": "Project", "type": "exam", "max_marks": 5}])
    assert r.status_code == 409 and "already has its own part" in r.json()["detail"]


def test_an_extra_part_does_not_stop_the_admin_from_deleting_an_empty_class(client, world, admin_headers):
    new = client.post(f"{API}/admin/offerings", headers=admin_headers, json={
        "subject_id": world.it.id, "section_id": world.sec_m.id, "academic_session_id": world.current.id})
    assert new.status_code == 201, new.text
    url = f"{API}/offerings/{new.json()['id']}/grade-parts"
    assert client.put(url, headers=admin_headers, json={"parts": [{"name": "Project", "max_marks": 10}]}).status_code == 200
    assert client.delete(f"{API}/admin/offerings/{new.json()['id']}", headers=admin_headers).status_code == 204


# ---------- typed marks ----------
def test_typed_marks_rules(client, world, admin_headers):
    parts = set_parts(client, admin_headers, world).json()["parts"]
    activity, dq_part = parts[3]["id"], parts[1]["id"]
    t1 = auth(client, "T001", "teacher")
    url = f"{API}/offerings/{world.it_n.id}/grades"

    def send(headers, component, marks, student=None, offering=world.it_n):
        return client.put(f"{API}/offerings/{offering.id}/grades", headers=headers, json={
            "component_id": component, "marks": [{"student_id": student or world.student1.id, "marks": marks}]})

    assert send(t1, activity, 11).status_code == 422  # more than 10
    assert send(t1, activity, 5, student=world.student3.id).status_code == 422  # not in the class
    assert send(t1, dq_part, 5).status_code == 422  # filled from DQ marks
    assert send(auth(client, "T002", "teacher"), activity, 5).status_code == 403
    assert send(auth(client, "S001", "student"), activity, 5).status_code == 403
    assert send(t1, activity, 5, offering=world.it_n_old).status_code == 403  # completed session: admin only
    assert send(admin_headers, activity, 5, offering=world.it_n_old).status_code == 200

    assert send(t1, activity, 9.5).json()["students"][0]["parts"][3] == 9.5
    assert send(t1, activity, None).json()["students"][0]["parts"][3] is None  # cleared
    assert client.get(url, headers=t1).status_code == 200


# ---------- work sent outside the app ----------
def test_outside_mark_has_no_late_cut_and_does_not_open_the_dq(client, world, clock):
    t1, s1 = auth(client, "T001", "teacher"), auth(client, "S001", "student")
    dq = work(client, t1, world, kind="discussion")
    clock.now = datetime(2027, 1, 20, 10, 0)  # 12 days after the due date, closed
    r = client.put(f"{API}/assignments/{dq}/students/{world.student1.id}/grade", json={"marks": 7}, headers=t1)
    res = r.json()["result"]
    assert (res["final_marks"], res["late_days"], res["penalty_percent"], res["outside_app"]) == (7.0, 0, 0, True)
    # it is not a post: the forum stays closed for this student
    assert client.get(f"{API}/assignments/{dq}/discussion", headers=s1).status_code == 403
    assert client.get(f"{API}/assignments/{dq}/discussion", headers=t1).json() == []
    # the student sees the mark
    assert client.get(f"{API}/assignments/{dq}", headers=s1).json()["mine"]["final_marks"] == 7.0

    assert client.put(f"{API}/assignments/{dq}/students/{world.student3.id}/grade", json={"marks": 7},
                      headers=t1).status_code == 404  # not in the class
    assert client.delete(f"{API}/assignments/{dq}/students/{world.student1.id}/grade", headers=t1).status_code == 204
    assert client.get(f"{API}/assignments/{dq}", headers=s1).json()["mine"]["status"] == "missing"


def test_marking_from_the_list_uses_the_real_answer_when_there_is_one(client, world, clock):
    t1, s1 = auth(client, "T001", "teacher"), auth(client, "S001", "student")
    a = work(client, t1, world)
    clock.now = datetime(2027, 1, 9, 9, 0)  # 23 hours after the due time = 1 day late
    client.post(f"{API}/assignments/{a}/submission", data={"answer_text": "late essay"}, headers=s1)
    r = client.put(f"{API}/assignments/{a}/students/{world.student1.id}/grade", json={"marks": 10}, headers=t1)
    res = r.json()["result"]
    assert (res["outside_app"], res["final_marks"]) == (False, 9.0)  # the normal late cut applies
    assert client.delete(f"{API}/assignments/{a}/students/{world.student1.id}/grade", headers=t1).status_code == 404


# ---------- who sees what ----------
def test_grades_permissions(client, world, admin_headers):
    s1, s2 = auth(client, "S001", "student"), auth(client, "S002", "student")
    t2 = auth(client, "T002", "teacher")
    it_n = world.it_n.id
    assert client.get(f"{API}/offerings/{it_n}/grades", headers=s1).status_code == 403
    assert client.get(f"{API}/offerings/{it_n}/grades", headers=t2).status_code == 403
    assert client.get(f"{API}/offerings/{it_n}/grades/students/{world.student1.id}", headers=t2).status_code == 403
    assert client.get(f"{API}/offerings/{it_n}/grades/students/{world.student3.id}", headers=admin_headers).status_code == 404
    assert client.get(f"{API}/offerings/{it_n}/grades/students/{world.student1.id}", headers=admin_headers).status_code == 200
    assert client.get(f"{API}/me/grades/{it_n}", headers=s2).status_code == 403  # not their class
    assert client.get(f"{API}/me/grades/{it_n}", headers=auth(client, "T001", "teacher")).status_code == 403
    assert client.get(f"{API}/offerings/{world.it_n_planned.id}/grades", headers=auth(client, "T001", "teacher")).status_code == 403


def test_the_admin_can_reopen_a_session_and_its_grades_are_unpublished(client, db, world, admin_headers):
    sid = world.it_n.academic_session_id
    url = f"{API}/admin/academic-sessions/{sid}/status"
    assert client.patch(url, json={"status": "completed"}, headers=admin_headers).status_code == 200
    t1 = auth(client, "T001", "teacher")
    assert client.post(f"{API}/offerings/{world.it_n.id}/grades/publish", json={"publish": True},
                       headers=t1).status_code == 200

    r = client.patch(url, json={"status": "current"}, headers=admin_headers)  # reopen
    assert r.status_code == 200 and r.json()["status"] == "current"
    book = client.get(f"{API}/offerings/{world.it_n.id}/grades", headers=t1).json()
    assert (book["session_ended"], book["published"], book["can_edit"]) == (False, False, True)

    # completed again: still not published until the teacher checks and publishes
    client.patch(url, json={"status": "completed"}, headers=admin_headers)
    g = client.get(f"{API}/me/grades/{world.it_n.id}", headers=auth(client, "S001", "student")).json()
    assert g["grade"] is None and g["published"] is False
    # and back to planned is allowed too; teachers can't change status
    assert client.patch(url, json={"status": "planned"}, headers=admin_headers).json()["status"] == "planned"
    assert client.patch(url, json={"status": "current"}, headers=t1).status_code == 403

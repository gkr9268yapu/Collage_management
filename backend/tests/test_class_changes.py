"""The work of teachers in the change history (Stage 11c, part 1): attendance and marks. The number in each test's
name is the number of the rule on the college paper.

"Today" is Wed 20 Jan 2027, inside the world's current session (4 Jan - 26 Feb, Mon-Fri).
"""
from datetime import date, datetime

import pytest
from sqlalchemy import select, text

from app.core.config import get_settings
from app.models import (
    AttendanceAudit,
    AttendanceRecord,
    ChangeLog,
    ComponentMark,
    Enrollment,
    Notification,
    ProgramHead,
    Submission,
    TeacherAssignment,
    UserLevel,
)
from app.services import assignments as work_rules
from app.services import attendance as attendance_rules
from tests.conftest import auth, make_user
from tests.test_access_levels import boss, founder, manager, web  # noqa: F401  (fixtures)
from tests.test_changes import ADMIN, API, detail, last, ok, picture, revert

TODAY = date(2027, 1, 20)
OLD = date(2027, 1, 5)  # more than 7 days ago


@pytest.fixture(autouse=True)
def fixed(monkeypatch, tmp_path):
    monkeypatch.setattr(attendance_rules, "today", lambda: TODAY)
    monkeypatch.setattr(work_rules, "now", lambda: datetime(2027, 1, 20, 10, 0))
    monkeypatch.setattr(get_settings(), "upload_dir", tmp_path)


@pytest.fixture
def w(db, world):
    """Class it_n with student1 and student3."""
    db.add(Enrollment(class_offering_id=world.it_n.id, student_id=world.student3.id))
    db.commit()
    return world


@pytest.fixture
def t1(client, w):
    return auth(client, "T001", "teacher")


def head(db, user, program, **ticks):
    user.level_rows.append(UserLevel(level="head"))
    user.head_row = ProgramHead(program_id=program.id, **({"may_see": True, "may_correct": True, "may_teachers": False, "may_move": False} | ticks))
    db.commit()


def take(client, h, w, marks: dict, day=TODAY):
    return client.put(f"{API}/offerings/{w.it_n.id}/attendance/day", headers=h, json={
        "date": str(day), "records": [{"student_id": getattr(w, k).id, "status": v} for k, v in marks.items()]})


def day_of(client, h, w, day=TODAY) -> dict:
    r = ok(client.get(f"{API}/offerings/{w.it_n.id}/attendance/day", headers=h, params={"date": str(day)})).json()
    return {s["student_no"]: (s["status"], s["correction"]) for s in r["students"]}


def parts(client, h, w, *items, remove=False):
    return client.put(f"{API}/offerings/{w.it_n.id}/grade-parts", headers=h, json={
        "parts": [dict(zip(("name", "max_marks", "id"), i, strict=False)) for i in items], "remove_marks": remove})


def part_id(client, h, w) -> int:
    book = ok(client.get(f"{API}/offerings/{w.it_n.id}/grades", headers=h)).json()
    return next(p["id"] for p in book["parts"] if p["class_only"])


def give_marks(client, h, w, part: int, **marks):
    return client.put(f"{API}/offerings/{w.it_n.id}/grades", headers=h, json={
        "component_id": part, "marks": [{"student_id": getattr(w, k).id, "marks": v} for k, v in marks.items()]})


def new_work(client, h, w) -> int:
    return ok(client.post(f"{API}/offerings/{w.it_n.id}/assignments", headers=h, json={
        "kind": "assignment", "week_no": 3, "title": "Essay", "max_marks": 20, "due_at": "2027-01-25T10:00:00Z",
        "publish": True})).json()["id"]


def hand_in(client, w, work: int) -> int:
    return ok(client.post(f"{API}/assignments/{work}/submission", headers=auth(client, "S001", "student"),
                          data={"answer_text": "My answer"})).json()["id"]


def grade(client, h, sub: int, marks, **more):
    return client.put(f"{API}/submissions/{sub}/grade", headers=h, json={"marks": marks} | more)


def outside(client, h, w, work: int, marks):
    return client.put(f"{API}/assignments/{work}/students/{w.student3.id}/grade", headers=h, json={"marks": marks})


# ---------- 1.10: every kind of work with attendance and marks can be reverted ----------
def _prepare(client, h, w):
    ok(parts(client, h, w, ("Activity", 20)))
    part = part_id(client, h, w)
    work = new_work(client, h, w)
    return part, work, hand_in(client, w, work)


CLASS = "Information Technology (IT101), BIT-N, Jan-Feb 2027".replace(" (IT101)", "")
# name: (kind, title, first steps, the action)
WORK = {
    "take attendance": ("attendance", "Took the attendance of 20 Jan 2027", None,
                        lambda c, h, w, p, a, s: take(c, h, w, {"student1": "P", "student3": "A"})),
    "change attendance": ("attendance", "Changed the attendance of student S001 (S001) on 20 Jan 2027",
                          lambda c, h, w, p, a, s: take(c, h, w, {"student1": "P", "student3": "A"}),
                          lambda c, h, w, p, a, s: take(c, h, w, {"student1": "LP", "student3": "A"})),
    "mark one more student": ("attendance", "Changed the attendance of student S003 (S003) on",
                              lambda c, h, w, p, a, s: take(c, h, w, {"student1": "P"}),
                              lambda c, h, w, p, a, s: take(c, h, w, {"student3": "P"})),
    "give marks": ("marks", "Gave marks to 2 students for Activity", None,
                   lambda c, h, w, p, a, s: give_marks(c, h, w, p, student1=15, student3=9.5)),
    "change a mark": ("marks", "Changed the marks of student S001 (S001) for Activity",
                      lambda c, h, w, p, a, s: give_marks(c, h, w, p, student1=15, student3=9.5),
                      lambda c, h, w, p, a, s: give_marks(c, h, w, p, student1=16, student3=9.5)),
    "clear a mark": ("marks", "Removed the marks of student S001 (S001) for Activity",
                     lambda c, h, w, p, a, s: give_marks(c, h, w, p, student1=15),
                     lambda c, h, w, p, a, s: give_marks(c, h, w, p, student1=None)),
    "mark handed-in work": ("marks", "Gave marks to student S001 (S001) for Essay", None,
                            lambda c, h, w, p, a, s: grade(c, h, s, 18, feedback="Good")),
    "mark it again": ("marks", "Changed the marks of student S001 (S001) for Essay",
                      lambda c, h, w, p, a, s: grade(c, h, s, 18, feedback="Good"),
                      lambda c, h, w, p, a, s: grade(c, h, s, 12, feedback="Check again")),
    "mark work from outside": ("marks", "Gave marks to student S003 (S003) for Essay", None,
                               lambda c, h, w, p, a, s: outside(c, h, w, a, 11)),
    "remove a mark from outside": ("marks", "Removed the marks of student S003 (S003) for Essay",
                                   lambda c, h, w, p, a, s: outside(c, h, w, a, 11),
                                   lambda c, h, w, p, a, s: c.delete(
                                       f"{API}/assignments/{a}/students/{w.student3.id}/grade", headers=h)),
    "add a mark part": ("marks", "Changed the extra mark parts of", None,
                        lambda c, h, w, p, a, s: parts(c, h, w, ("Activity", 20, p), ("Project", 10))),
    "change a mark part": ("marks", "Changed the extra mark parts of", None,
                           lambda c, h, w, p, a, s: parts(c, h, w, ("Class work", 30, p))),
    "remove a part with its marks": ("marks", "Changed the extra mark parts of",
                                     lambda c, h, w, p, a, s: give_marks(c, h, w, p, student1=15, student3=9.5),
                                     lambda c, h, w, p, a, s: parts(c, h, w, remove=True)),
}


@pytest.mark.parametrize("case", WORK)
@pytest.mark.parametrize("who", ["teacher", "admin"])
def test_1_10_the_work_of_a_teacher_can_be_reverted(client, db, w, t1, admin_headers, case, who):
    kind, title, first, act = WORK[case]
    h = t1 if who == "teacher" else admin_headers
    ids = _prepare(client, h, w)
    if first:
        ok(first(client, h, w, *ids))
    before = picture(db)
    ok(act(client, h, w, *ids))
    after = picture(db)
    assert after != before
    change = last(client, h)
    assert change["kind"] == kind and change["title"].startswith(title) and change["title"].endswith(CLASS), change["title"]
    assert change["offering_id"] == w.it_n.id and change["level"] == who.capitalize()
    page = detail(client, h, change["id"])
    assert page["can_revert"], page["why_not"]
    assert page["items"] and page["also"] == [] and picture(db) == after
    ok(revert(client, h, change["id"]))
    assert picture(db) == before
    ok(revert(client, h, last(client, h)["id"]))  # 1.14: a revert can be reverted
    assert picture(db) == after


def test_1_10_publishing_grades_can_be_reverted(client, db, w, t1):
    url = f"{API}/offerings/{w.it_n_old.id}/grades/publish"
    before = picture(db)
    ok(client.post(url, headers=t1, json={"publish": True}))
    change = last(client, t1)
    assert change["title"].startswith("Published the grades of Information Technology")
    ok(revert(client, t1, change["id"]))
    assert picture(db) == before
    ok(client.post(url, headers=t1, json={"publish": True}))
    ok(client.post(url, headers=t1, json={"publish": False}))
    back = last(client, t1)
    assert back["title"].startswith("Took back the grades of")
    # the admin opens the session again: now the grades can't be published with a revert
    db.execute(text("UPDATE academic_sessions SET status = 'current' WHERE id = :i"), {"i": w.completed.id})
    db.commit()
    assert "open again" in detail(client, t1, back["id"])["why_not"]


def test_1_14_the_details_are_in_plain_words(client, db, w, t1):
    ok(take(client, t1, w, {"student1": "P", "student3": "A"}))
    ok(take(client, t1, w, {"student1": "LP"}))
    page = detail(client, t1, last(client, t1)["id"])
    assert page["items"] == [{"what": "Attendance", "label": "student S001 (S001)", "action": "changed",
                              "fields": [{"name": "Status", "old": "Present", "new": "Late"}]}]
    sub = hand_in(client, w, new_work(client, t1, w))
    ok(grade(client, t1, sub, 18, feedback="Good"))
    page = detail(client, t1, last(client, t1)["id"])
    assert page["items"] == [{"what": "Handed-in work", "label": "student S001 (S001), Essay", "action": "changed", "fields": [
        {"name": "Mark", "old": "–", "new": "18"}, {"name": "Feedback", "old": "–", "new": "Good"}]}]


def test_1_14_saving_the_same_again_is_no_change(client, db, w, t1):
    part, _, sub = _prepare(client, t1, w)
    ok(take(client, t1, w, {"student1": "P"}))
    ok(give_marks(client, t1, w, part, student1=15))
    ok(grade(client, t1, sub, 18))
    n = len(db.scalars(select(ChangeLog.id)).all())
    ok(take(client, t1, w, {"student1": "P"}))
    ok(give_marks(client, t1, w, part, student1=15))
    ok(grade(client, t1, sub, 18))
    db.rollback()
    assert len(db.scalars(select(ChangeLog.id)).all()) == n


# ---------- who sees what ----------
def test_1_18_a_teacher_sees_only_their_own_classes(client, db, w, t1, admin_headers, boss):
    ok(take(client, t1, w, {"student1": "P"}))
    first = last(client, t1)["id"]
    ok(take(client, admin_headers, w, {"student1": "A"}))
    ok(client.post(f"{ADMIN}/programs", headers=admin_headers, json={"code": "BBA", "name": "Business"}))
    seen = ok(client.get(f"{API}/changes", headers=t1)).json()
    assert [(c["actor_name"], c["level"]) for c in seen] == [("admin admin1", "Admin"), ("teacher T001", "Teacher")]
    t2 = auth(client, "T002", "teacher")
    assert ok(client.get(f"{API}/changes", headers=t2)).json() == []
    assert client.get(f"{API}/changes/{first}", headers=t2).status_code == 404
    assert revert(client, t2, first).status_code == 404
    assert client.get(f"{API}/changes", headers=auth(client, "S001", "student")).status_code == 403
    manager(db, "M1", "decide_access")
    assert ok(client.get(f"{API}/changes", headers=web(client, "M1"))).json() == []
    # the admin and the founder see everything, and can look at the office and the classes alone
    for h in (admin_headers, boss):
        def titles(h=h, **params):
            return [c["title"].split()[0] for c in ok(client.get(f"{API}/changes", headers=h, params=params)).json()]
        assert titles() == ["Added", "Changed", "Took"]
        assert titles(area="office") == ["Added"] and titles(area="classes") == ["Changed", "Took"]
        assert titles(offering_id=w.it_n.id) == ["Changed", "Took"] and titles(offering_id=w.py_m.id) == []
        assert titles(kind="attendance", search="S001") == ["Changed", "Took"]
        full, short = (ok(client.get(f"{API}/changes", headers=h, params=p)).json()[-1]["title"]
                       for p in ({"area": "classes"}, {"offering_id": w.it_n.id}))
        assert (short, full) == ("Took the attendance of 20 Jan 2027", f"{short}: {CLASS}")
    # who does not teach the class any more sees nothing of it
    db.delete(db.scalar(select(TeacherAssignment).where(
        TeacherAssignment.class_offering_id == w.it_n.id, TeacherAssignment.teacher_id == w.teacher1.id)))
    db.commit()
    assert ok(client.get(f"{API}/changes", headers=t1)).json() == []


def test_1_26_a_head_sees_the_classes_of_the_program_only_with_the_tick(client, db, w, t1):
    ok(take(client, t1, w, {"student1": "P"}))
    head(db, w.teacher2, w.bit)
    t2 = auth(client, "T002", "teacher")
    assert len(ok(client.get(f"{API}/changes", headers=t2)).json()) == 1
    w.teacher2.head_row.may_correct = False
    db.commit()
    assert ok(client.get(f"{API}/changes", headers=t2)).json() == []
    w.teacher2.head_row.may_correct, w.teacher2.head_row.program_id = True, w.mba.id
    db.commit()
    assert ok(client.get(f"{API}/changes", headers=t2)).json() == []


# ---------- 1.18, 1.27: what a higher level corrected stays ----------
def test_1_18_the_teacher_sees_who_corrected(client, db, w, t1, admin_headers):
    ok(take(client, t1, w, {"student1": "P", "student3": "P"}))
    ok(take(client, admin_headers, w, {"student1": "A"}))
    assert day_of(client, t1, w) == {"S001": ("A", {"by": "admin admin1", "locked": True}), "S003": ("P", None)}
    assert day_of(client, admin_headers, w)["S001"] == ("A", {"by": "admin admin1", "locked": False})


def test_1_27_a_corrected_attendance_stays(client, db, w, t1, admin_headers):
    ok(take(client, t1, w, {"student1": "P", "student3": "P"}))
    ok(take(client, admin_headers, w, {"student1": "A"}))
    r = take(client, t1, w, {"student1": "P", "student3": "LP"})
    assert r.status_code == 403 and "admin admin1 set the attendance of student S001" in r.json()["detail"]
    assert day_of(client, t1, w)["S003"][0] == "P"  # nothing of it was saved
    ok(take(client, t1, w, {"student1": "A", "student3": "LP"}))  # the others stay open
    ok(take(client, admin_headers, w, {"student1": "LP"}))  # the admin can


def test_1_27_a_corrected_mark_stays(client, db, w, t1, admin_headers):
    part, work, sub = _prepare(client, t1, w)
    ok(give_marks(client, t1, w, part, student1=15, student3=10))
    ok(grade(client, t1, sub, 18))
    ok(outside(client, t1, w, work, 11))
    ok(give_marks(client, admin_headers, w, part, student1=5))
    ok(grade(client, admin_headers, sub, 9))
    ok(outside(client, admin_headers, w, work, 8))
    tries = [give_marks(client, t1, w, part, student1=15), give_marks(client, t1, w, part, student1=None),
             grade(client, t1, sub, 18), grade(client, t1, sub, 9, feedback="x"), outside(client, t1, w, work, 11),
             client.delete(f"{API}/assignments/{work}/students/{w.student3.id}/grade", headers=t1),
             parts(client, t1, w, remove=True)]
    assert [r.status_code for r in tries] == [403] * 7, [r.text for r in tries]
    assert all("admin admin1 set" in r.text for r in tries)
    ok(give_marks(client, t1, w, part, student1=5, student3=12))
    book = ok(client.get(f"{API}/offerings/{w.it_n.id}/grades", headers=t1)).json()
    i = [p["name"] for p in book["parts"]].index("Activity")
    assert [r["corrections"][i] for r in book["students"]] == [{"by": "admin admin1", "locked": True}, None]
    assert ok(client.get(f"{API}/submissions/{sub}", headers=t1)).json()["result"]["correction"]["locked"] is True
    rows = ok(client.get(f"{API}/assignments/{work}/submissions", headers=t1)).json()
    assert [r["result"]["correction"]["by"] for r in rows] == ["admin admin1", "admin admin1"]
    # the student sees the mark, not the story behind it
    s1 = auth(client, "S001", "student")
    assert ok(client.get(f"{API}/submissions/{sub}", headers=s1)).json()["result"]["correction"] is None


def test_1_27_a_teacher_can_not_revert_the_admin(client, db, w, t1, admin_headers, boss):
    ok(take(client, t1, w, {"student1": "P", "student3": "P"}))
    ok(take(client, admin_headers, w, {"student1": "A"}))
    fixed = last(client, t1)["id"]
    page = detail(client, t1, fixed)
    assert not page["can_revert"] and "did this as Admin" in page["why_not"]
    assert revert(client, t1, fixed).status_code == 403
    # the admin takes the correction back: the teacher is free again
    ok(revert(client, admin_headers, fixed))
    assert day_of(client, t1, w)["S001"] == ("P", None)
    ok(take(client, t1, w, {"student1": "LP"}))


def test_1_27_a_revert_by_the_admin_is_a_correction_too(client, db, w, t1, admin_headers):
    ok(take(client, t1, w, {"student1": "P", "student3": "P"}))
    ok(take(client, t1, w, {"student1": "A"}))
    ok(revert(client, admin_headers, last(client, admin_headers)["id"]))
    assert day_of(client, t1, w)["S001"] == ("P", {"by": "admin admin1", "locked": True})
    assert last(client, t1)["level"] == "Admin"
    assert not detail(client, t1, last(client, t1)["id"])["can_revert"]
    db.rollback()
    audit = db.scalars(select(AttendanceAudit).order_by(AttendanceAudit.id.desc())).first()
    assert (audit.old_status, audit.new_status, audit.source) == ("A", "P", "admin")


def test_1_27_reverting_a_day_leaves_what_the_admin_corrected(client, db, w, t1, admin_headers):
    ok(take(client, t1, w, {"student1": "P", "student3": "P"}))
    took = last(client, t1)["id"]
    ok(take(client, t1, w, {"student1": "A", "student3": "A"}))
    both = last(client, t1)["id"]
    ok(take(client, admin_headers, w, {"student1": "LP"}))
    page = detail(client, t1, both)
    assert page["can_revert"] and page["warnings"] == [
        "student S001 (S001) stays as it is now, because admin admin1 set it"]
    ok(revert(client, t1, both))
    assert {k: v[0] for k, v in day_of(client, t1, w).items()} == {"S001": "LP", "S003": "P"}
    assert "admin admin1 set it" in detail(client, t1, took)["why_not"]  # the whole day can't go away


def test_1_27_an_admin_who_teaches_the_class_is_its_teacher(client, db, w, admin_headers):
    teacher = make_user(db, "teacher", "T9", levels=("admin",))
    for person in (teacher, w.teacher2):
        db.add(TeacherAssignment(class_offering_id=w.it_n.id, teacher_id=person.id))
    db.commit()
    ok(take(client, auth(client, "T9", "teacher"), w, {"student1": "P"}))
    t2 = auth(client, "T002", "teacher")
    assert last(client, t2)["level"] == "Teacher" and day_of(client, t2, w)["S001"] == ("P", None)
    ok(take(client, t2, w, {"student1": "A"}))
    ok(revert(client, t2, last(client, t2)["id"]))  # teachers of one class revert each other


# ---------- 1.19, 1.26: 7 days ----------
def test_1_19_after_7_days_only_the_admin(client, db, w, t1, admin_headers, monkeypatch):
    ok(take(client, t1, w, {"student1": "P"}))
    ok(take(client, t1, w, {"student1": "A"}))
    change = last(client, t1)["id"]
    monkeypatch.setattr(attendance_rules, "today", lambda: date(2027, 1, 27))
    assert detail(client, t1, change)["can_revert"]
    monkeypatch.setattr(attendance_rules, "today", lambda: date(2027, 1, 28))
    page = detail(client, t1, change)
    assert not page["can_revert"] and "only the last 7 days" in page["why_not"]
    assert revert(client, t1, change).status_code == 403
    ok(revert(client, admin_headers, change))


def test_1_19_marks_have_no_7_days_but_end_with_the_session(client, db, w, t1, admin_headers):
    part, _, _ = _prepare(client, t1, w)
    ok(give_marks(client, t1, w, part, student1=15))
    change = last(client, t1)["id"]
    db.execute(text("UPDATE change_log SET made_at = '2027-01-04 08:00:00'"))
    db.commit()
    assert detail(client, t1, change)["can_revert"]
    db.execute(text("UPDATE academic_sessions SET status = 'completed' WHERE id = :i"), {"i": w.current.id})
    db.commit()
    assert "only the admin can change it" in detail(client, t1, change)["why_not"]
    assert revert(client, t1, change).status_code == 403
    ok(revert(client, admin_headers, change))


def test_1_26_a_head_with_the_tick_corrects_after_7_days(client, db, w, t1, admin_headers):
    t2 = auth(client, "T002", "teacher")
    assert take(client, t1, w, {"student1": "P"}, OLD).status_code == 403
    head(db, w.teacher2, w.bit)
    ok(take(client, t2, w, {"student1": "P"}, OLD))
    ok(take(client, t2, w, {"student1": "A"}, OLD))
    change = last(client, t2)
    assert change["level"] == "Head of program"
    ok(revert(client, t2, change["id"]))
    # the teacher sees it and can't change it; the admin still can
    ok(take(client, t2, w, {"student1": "A"}))
    assert day_of(client, t1, w)["S001"] == ("A", {"by": "teacher T002", "locked": True})
    assert take(client, t1, w, {"student1": "P"}).status_code == 403
    assert "did this as Head of program" in detail(client, t1, last(client, t1)["id"])["why_not"]
    ok(take(client, admin_headers, w, {"student1": "LP"}))
    assert take(client, t2, w, {"student1": "P"}).status_code == 403  # the admin stands above the head
    # without the tick, in another program, or after the session: closed
    w.teacher2.head_row.may_correct = False
    db.commit()
    assert take(client, t2, w, {"student3": "P"}, OLD).status_code == 403
    w.teacher2.head_row.may_correct, w.teacher2.head_row.program_id = True, w.mba.id
    db.commit()
    assert take(client, t2, w, {"student3": "P"}, OLD).status_code == 403
    w.teacher2.head_row.program_id, w.current.status = w.bit.id, "completed"
    db.commit()
    assert take(client, t2, w, {"student3": "P"}, OLD).status_code == 403


def test_1_26_a_head_corrects_their_own_class_after_7_days(client, db, w, t1):
    head(db, w.teacher1, w.bit)
    ok(take(client, t1, w, {"student1": "P"}, OLD))
    assert day_of(client, t1, w, OLD)["S001"] == ("P", None)  # as the teacher of the class: no correction
    head(db, w.teacher2, w.mba)
    db.add(TeacherAssignment(class_offering_id=w.it_n.id, teacher_id=w.teacher2.id))
    db.commit()
    assert take(client, auth(client, "T002", "teacher"), w, {"student1": "A"}, OLD).status_code == 403


# ---------- 1.11, 1.12: the founder ----------
def test_1_12_the_founder_reverts_a_teacher_and_that_stays(client, db, w, t1, admin_headers, boss):
    ok(take(client, t1, w, {"student1": "P"}))
    ok(take(client, t1, w, {"student1": "A"}))
    change = last(client, boss)["id"]
    page = detail(client, boss, change)
    assert page["can_revert"] and "work of the level Teacher" in page["warnings"][0]
    ok(revert(client, boss, change))
    assert day_of(client, admin_headers, w)["S001"] == ("P", {"by": "First Founder", "locked": True})
    for h in (t1, admin_headers):  # 1.11
        assert take(client, h, w, {"student1": "A"}).status_code == 403
        assert revert(client, h, last(client, h)["id"]).status_code == 403


# ---------- 1.16: before a revert ----------
def test_1_16_the_student_was_marked_again_later(client, db, w, t1):
    part, work, _ = _prepare(client, t1, w)
    ok(give_marks(client, t1, w, part, student1=15))
    ok(give_marks(client, t1, w, part, student1=None))
    cleared = last(client, t1)["id"]
    ok(give_marks(client, t1, w, part, student1=8))
    assert "has a new mark by now" in detail(client, t1, cleared)["why_not"]
    ok(take(client, t1, w, {"student1": "P"}))
    took = last(client, t1)["id"]
    ok(take(client, t1, w, {"student3": "P"}))
    assert "Later 1 more student was marked on this day" in detail(client, t1, took)["why_not"]
    ok(outside(client, t1, w, work, 11))
    ok(client.delete(f"{API}/assignments/{work}/students/{w.student3.id}/grade", headers=t1))
    removed = last(client, t1)["id"]
    ok(client.post(f"{API}/assignments/{work}/submission", headers=auth(client, "S003", "student"), data={"answer_text": "Mine"}))
    assert "handed in or was marked again" in detail(client, t1, removed)["why_not"]


def test_1_16_the_full_marks_are_lower_now(client, db, w, t1):
    part, _, _ = _prepare(client, t1, w)
    ok(give_marks(client, t1, w, part, student1=18))
    ok(give_marks(client, t1, w, part, student1=5))
    lower = last(client, t1)["id"]
    ok(parts(client, t1, w, ("Activity", 10, part)))
    assert "the old mark was 18, but the full marks are only 10 now" in detail(client, t1, lower)["why_not"]


def test_1_16_the_day_is_a_holiday_now(client, db, w, t1, admin_headers):
    ok(take(client, t1, w, {"student1": "P"}))
    ok(revert(client, t1, last(client, t1)["id"]))
    gone = last(client, t1)["id"]
    ok(client.put(f"{ADMIN}/academic-sessions/{w.current.id}", headers=admin_headers, json={
        "holidays": [{"date": str(TODAY), "name": "Snow"}]}))
    for h in (t1, admin_headers):
        page = detail(client, h, gone)
        assert not page["can_revert"] and "Snow" in page["why_not"], page


def test_1_16_somebody_changed_it_again(client, db, w, t1):
    ok(take(client, t1, w, {"student1": "P"}))
    ok(take(client, t1, w, {"student1": "A"}))
    second = last(client, t1)["id"]
    ok(take(client, t1, w, {"student1": "LP"}))
    page = detail(client, t1, second)
    assert page["can_revert"] and "was changed again by teacher T001" in page["warnings"][0]
    ok(revert(client, t1, second))
    assert day_of(client, t1, w)["S001"][0] == "P"


# ---------- the student ----------
def test_the_student_is_told_when_a_revert_changes_the_mark(client, db, w, t1):
    sub = hand_in(client, w, new_work(client, t1, w))
    ok(grade(client, t1, sub, 18))
    ok(grade(client, t1, sub, 12))
    db.execute(text("DELETE FROM notifications"))
    db.commit()
    ok(revert(client, t1, last(client, t1)["id"]))
    assert db.scalar(select(Notification.title).where(Notification.user_id == w.student1.id)) == "Your work was marked: Essay"
    ok(revert(client, t1, client.get(f"{API}/changes", headers=t1).json()[2]["id"]))  # the first mark: blank again
    db.rollback()
    row = db.get(Submission, sub, populate_existing=True)
    assert (row.marks, row.status, row.graded_by, row.graded_at) == (None, "submitted", None, None)
    # so the student can change the answer again
    ok(client.post(f"{API}/assignments/{row.assignment_id}/submission", headers=auth(client, "S001", "student"),
                   data={"answer_text": "Better"}))


def test_a_class_of_100_asks_the_database_only_a_few_times(client, db, engine, w, t1):
    from sqlalchemy import event

    people = [make_user(db, "student", f"Z{i:03}", program=w.bit, section=w.sec_n) for i in range(100)]
    db.add_all(Enrollment(class_offering_id=w.it_n.id, student_id=p.id) for p in people)
    db.commit()

    def save(status):
        return client.put(f"{API}/offerings/{w.it_n.id}/attendance/day", headers=t1, json={
            "date": str(TODAY), "records": [{"student_id": p.id, "status": status} for p in people]})

    ok(save("P"))
    seen = []
    event.listen(engine, "before_cursor_execute", lambda _c, _cur, s, *_: seen.append(s) if s.lstrip().upper().startswith("SELECT") else None)
    ok(save("A"))
    assert len(seen) < 60, len(seen)
    seen.clear()
    page = detail(client, t1, last(client, t1)["id"])
    assert page["items_total"] == 100 and len(seen) < 250, len(seen)
    ok(revert(client, t1, page["change"]["id"]))
    assert set(db.scalars(select(AttendanceRecord.status))) == {"P"} and db.scalar(select(ComponentMark.id)) is None

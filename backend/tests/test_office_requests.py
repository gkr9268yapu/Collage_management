"""Section change, study break and coming back (Stage 12b part 2). The number in a test's name is the rule of the paper.

"Today" is Wed 20 Jan 2027 (see test_class_changes). student1 (S001, BIT-N) is in it_n and wb_n (running) and
it_n_planned; teacher1 teaches them. BIT-M has the same subjects: it_m (running, with student2) and it_m_planned.
"""
from datetime import date, datetime

import pytest
from sqlalchemy import delete, select

from app.models import (
    AttendanceAudit,
    AttendanceRecord,
    AttendanceSheet,
    ClassOffering,
    ComponentMark,
    Enrollment,
    GradeComponent,
    Notification,
    Section,
    StudentProfile,
    StudentRequest,
    Subject,
    Submission,
    TeacherAssignment,
)
from app.services import attendance as attendance_rules
from app.services import office_requests
from tests.conftest import auth, make_user
from tests.test_access_levels import boss, founder, give, manager, web  # noqa: F401  (fixtures)
from tests.test_changes import ADMIN, API, detail, last, ok, picture, revert, upload
from tests.test_class_changes import fixed, t1, take, w  # noqa: F401  (fixtures)
from tests.test_push import phones, sender  # noqa: F401  (fixtures)
from tests.test_requests import ask, asked, decide, mine, s1, s3, waiting  # noqa: F401  (fixtures)
from tests.test_study_status import back, history, in_class, page, sheet, shown

TODAY = "2027-01-20"


@pytest.fixture
def b(db, w):
    """Both sections have the subject IT, in this and in the next session. Only N has WB."""
    w.wb = Subject(program_id=w.bit.id, code="WB101", name="Web Design", credits=3)
    db.add(w.wb)
    db.flush()
    w.it_m = ClassOffering(subject_id=w.it.id, section_id=w.sec_m.id, academic_session_id=w.current.id)
    w.it_m_planned = ClassOffering(subject_id=w.it.id, section_id=w.sec_m.id, academic_session_id=w.planned.id)
    w.wb_n = ClassOffering(subject_id=w.wb.id, section_id=w.sec_n.id, academic_session_id=w.current.id)
    db.add_all([w.it_m, w.it_m_planned, w.wb_n])
    db.flush()
    db.add_all([Enrollment(class_offering_id=w.it_m.id, student_id=w.student2.id),
                Enrollment(class_offering_id=w.wb_n.id, student_id=w.student1.id),
                TeacherAssignment(class_offering_id=w.it_m.id, teacher_id=w.teacher2.id)])
    db.commit()
    return w


@pytest.fixture
def m(client, db, w):
    """Somebody in management who may decide section changes and study breaks, and nothing else."""
    manager(db, "M1", "decide_section")
    return web(client, "M1")


def want_section(client, h, section=None, reason="The bus comes too late"):
    return client.post(f"{API}/me/requests/section-change", headers=h, json={"section_id": section and section.id, "reason": reason})


def want_break(client, h, first=TODAY, back_on="2027-04-01", reason="I work in Qatar for some months"):
    return client.post(f"{API}/me/requests/study-break", headers=h, json={"first_day": first, "back_on": back_on, "reason": reason})


def newest(r) -> int:
    return ok(r).json()["requests"][0]["id"]


def send_on(client, h, request_id, section=None, when=None, marks=None, advice=None):
    return client.post(f"{ADMIN}/requests/{request_id}/send-on", headers=h, json={
        "section_id": section and section.id, "takes_effect": when, "marks_rule": marks, "advice": advice})


def agree(client, h, request_id, approve=True, answer=None):
    return client.post(f"{API}/approvals/{request_id}/decision", headers=h, json={"approve": approve, "answer": answer})


def approvals(client, h, **params) -> list[dict]:
    r = ok(client.get(f"{API}/approvals", headers=h, params=params))
    assert r.headers["X-Total-Count"] == str(len(r.json()))
    return r.json()


def shift(client, h, admin, m, w, when="next_session", marks=None) -> int:
    """student asks, the admin sends it on, management agrees."""
    one = newest(want_section(client, h, w.sec_m))
    ok(send_on(client, admin, one, w.sec_m, when, marks))
    ok(agree(client, m, one))
    return one


def start_break(client, h, admin, m, first=TODAY, back_on="2027-04-01") -> int:
    one = newest(want_break(client, h, first, back_on))
    ok(send_on(client, admin, one))
    ok(agree(client, m, one))
    return one


def section_of(db, student) -> int | None:
    db.rollback()
    return db.scalar(select(StudentProfile.section_id).where(StudentProfile.user_id == student.id))


def days(db, offering, student) -> dict[str, str]:
    db.rollback()
    return {str(d): s for d, s in db.execute(select(AttendanceSheet.sheet_date, AttendanceRecord.status).join(
        AttendanceRecord, AttendanceRecord.sheet_id == AttendanceSheet.id).where(
        AttendanceSheet.class_offering_id == offering.id, AttendanceRecord.student_id == student.id))}


# ---------- 9.1: the student asks ----------
def test_9_1_all_requests_in_one_place(client, db, b, s1, s3, m):
    r = ok(client.get(f"{API}/me/requests", headers=s1)).json()
    assert r["may_ask"] == ["leave", "section_change", "study_break"] and r["max_break_days"] is None
    assert [s["name"] for s in r["sections"]] == ["M"]  # not the own section, not another program
    ok(want_section(client, s1, b.sec_m))
    [one, two] = ok(want_break(client, s1, "2027-02-01")).json()["requests"]
    assert (two["kind"], two["status"], two["from_section"], two["to_section"], two["takes_effect"]) == (
        "section_change", "waiting", "BIT-N", "BIT-M", None)
    assert (one["kind"], one["first_day"], one["last_day"]) == ("study_break", "2027-02-01", "2027-04-01")
    assert mine(client, s3) == []
    assert approvals(client, m) == []  # first the admin


def test_who_has_no_section_yet_goes_to_the_admin(client, db, w, admin_headers):
    make_user(db, "student", "S009", program=w.bit)
    h = auth(client, "S009", "student")
    r = ok(client.get(f"{API}/me/requests", headers=h)).json()
    assert r["may_ask"] == ["leave", "study_break"] and r["sections"] == []
    assert want_section(client, h, w.sec_m).status_code == 409


@pytest.mark.parametrize(("body", "words"), [
    ({"first": "2027-01-19"}, "can’t be before 20 Jan 2027"), ({"back_on": TODAY}, "after the first day"),
    ({"first": "2028-02-01", "back_on": "2028-03-01"}, "more than a year"), ({"back_on": "2027-05-01"}, "at most 90 days"),
    ({"reason": "  "}, None)])
def test_3_5_what_is_refused(client, w, s1, admin_headers, body, words):
    ok(client.put(f"{ADMIN}/settings", headers=admin_headers, json={"study_break_max_days": 90}))
    assert client.get(f"{API}/me/requests", headers=s1).json()["max_break_days"] == 90
    r = want_break(client, s1, **body)
    assert r.status_code == 422 and (words is None or words in r.json()["detail"])


def test_a_section_must_fit(client, b, s1, admin_headers):
    for wrong in (b.sec_n, b.sec_x):  # the own one, one of another program
        assert want_section(client, s1, wrong).status_code == 422
    one = newest(want_section(client, s1))  # the college chooses
    assert "Choose the new section" in send_on(client, admin_headers, one).json()["detail"]
    assert "Choose the new section" in send_on(client, admin_headers, one, b.sec_m).json()["detail"]
    assert "happens with the marks" in send_on(client, admin_headers, one, b.sec_m, "now").json()["detail"]
    assert send_on(client, admin_headers, one, b.sec_x, "next_session").status_code == 422
    assert ok(send_on(client, admin_headers, one, b.sec_m, "next_session")).json()["to_section"] == "BIT-M"


def test_only_one_open_request_of_a_kind(client, b, s1, m, admin_headers):
    one = newest(want_break(client, s1, "2027-02-01"))
    may = lambda: ok(client.get(f"{API}/me/requests", headers=s1)).json()["may_ask"]  # noqa: E731
    assert may() == ["leave", "section_change"]
    assert "must be answered or taken back first" in want_break(client, s1).json()["detail"]
    ok(want_section(client, s1))  # another kind may
    assert may() == ["leave"]
    ok(send_on(client, admin_headers, one))
    assert want_break(client, s1).status_code == 409
    ok(agree(client, m, one))
    assert "and it was approved" in want_break(client, s1).json()["detail"]  # it has not begun yet


def test_the_student_takes_it_back_until_the_answer(client, b, s1, m, admin_headers):
    one = newest(want_section(client, s1, b.sec_m))
    ok(send_on(client, admin_headers, one, b.sec_m, "next_session"))
    ok(client.post(f"{API}/me/requests/{one}/take-back", headers=s1))
    assert approvals(client, m) == []
    r = agree(client, m, one)
    assert (r.status_code, r.json()["detail"]) == (409, "The student has taken this request back")


# ---------- 9.6: the admin checks, the founder or management answers ----------
def test_9_6_first_the_admin_then_the_office(client, db, b, s1, m, admin_headers):
    one = newest(want_section(client, s1))
    r = decide(client, admin_headers, one)  # the admin alone can't agree
    assert (r.status_code, r.json()["detail"]) == (409, "The founder or management must agree to this. Send it on")
    assert client.get(f"{API}/approvals/{one}", headers=m).status_code == 404 == agree(client, m, one).status_code
    r = ok(send_on(client, admin_headers, one, b.sec_m, "next_session", advice="Bring the paper of your parents")).json()
    assert (r["status"], r["checked_by"], r["advice"]) == ("with_office", "admin admin1", "Bring the paper of your parents")
    assert section_of(db, b.student1) == b.sec_n.id  # nothing changes before the answer
    assert waiting(client, admin_headers) == []
    assert [x["id"] for x in waiting(client, admin_headers, state="with_office")] == [one]
    assert "sent this request on already" in send_on(client, admin_headers, one, b.sec_m, "next_session").json()["detail"]
    assert mine(client, s1)[0]["advice"] == "Bring the paper of your parents"
    [x] = approvals(client, m)
    assert (x["id"], x["reason"], x["checked_by"], x["why_not"]) == (one, "The bus comes too late", "admin admin1", None)
    ok(agree(client, m, one, answer="Good luck"))
    assert section_of(db, b.student1) == b.sec_m.id
    [x] = mine(client, s1)
    assert (x["status"], x["answer"], x["started"]) == ("approved", "Good luck", True)
    assert [x["answered_by"] for x in waiting(client, admin_headers, state="answered")] == ["staff M1"]


def test_the_admin_can_refuse_without_the_office(client, b, s1, m, admin_headers):
    one = newest(want_break(client, s1))
    assert decide(client, admin_headers, one, approve=False).status_code == 422  # not without a reason
    ok(decide(client, admin_headers, one, approve=False, answer="Please finish this session first"))
    assert mine(client, s1)[0]["status"] == "refused"
    assert approvals(client, m) == approvals(client, m, answered=True) == []


def test_1_7_one_answer_is_enough_and_everybody_sees_whose(client, db, b, s1, m, boss, admin_headers):
    one = newest(want_break(client, s1))
    ok(send_on(client, admin_headers, one))
    assert agree(client, m, one, approve=False).status_code == 422
    ok(agree(client, m, one, approve=False, answer="Talk to me first"))
    r = agree(client, boss, one)
    assert (r.status_code, r.json()["detail"]) == (409, "staff M1 has refused this request already")
    assert [(x["answered_by"], x["answer"]) for x in approvals(client, boss, answered=True)] == [("staff M1", "Talk to me first")]
    assert page(client, admin_headers, b.student1)["study_status"] == "studying"


def test_3_1_the_admin_asks_for_a_student(client, db, b, s1, m, admin_headers):
    body = {"student_id": b.student1.id, "kind": "section_change", "reason": "Too many students in N",
            "section_id": b.sec_m.id, "takes_effect": "next_session"}
    r = ok(client.post(f"{ADMIN}/requests", headers=admin_headers, json=body)).json()
    assert (r["status"], r["asked_by"], r["by_office"]) == ("with_office", "admin admin1", True)
    assert client.post(f"{ADMIN}/requests", headers=admin_headers, json=body).status_code == 409
    r2 = client.post(f"{API}/me/requests/{r['id']}/take-back", headers=s1)
    assert r2.status_code == 409 and "college office" in r2.json()["detail"]
    ok(agree(client, m, r["id"]))
    assert section_of(db, b.student1) == b.sec_m.id
    r = client.post(f"{ADMIN}/requests", headers=admin_headers, json={"student_id": b.student3.id, "kind": "study_break", "reason": "Sick"})
    assert "Choose the first day" in r.json()["detail"]
    r = client.post(f"{ADMIN}/requests", headers=admin_headers, json={
        "student_id": b.student3.id, "kind": "study_break", "reason": "Sick", "first_day": "2027-01-15", "back_on": "2027-03-01"})
    assert ok(r).json()["status"] == "with_office"  # the admin may name a day that has passed
    assert client.post(f"{ADMIN}/requests", headers=admin_headers, json={**body, "student_id": b.teacher1.id}).status_code == 404


def test_1_8_and_8_7_nobody_answers_what_they_checked(client, db, b, s1, s3, m, founder, boss, admin_headers):
    ok(give(client, boss, founder, ["founder", "admin"]))
    both = web(client, "F1")
    one = newest(want_break(client, s1))
    ok(send_on(client, both, one))
    [x] = approvals(client, both)
    assert "You checked this request yourself" in x["why_not"]
    r = agree(client, both, one)
    assert r.status_code == 403 and "somebody else must answer" in r.json()["detail"]
    ok(agree(client, m, one))
    two = newest(want_break(client, s3))  # checked by another admin: the founder may
    ok(send_on(client, admin_headers, two))
    ok(agree(client, both, two))


def test_8_7_an_admin_in_management_never_answers(client, db, b, s1, boss):
    person = manager(db, "M2", levels=("admin",))
    r = give(client, boss, person, ["management", "admin"], ["decide_section"])
    assert r.status_code == 422
    assert client.get(f"{API}/approvals", headers=web(client, "M2")).status_code == 403


def test_1_4_the_founder_can_leave_the_answers_to_management(client, db, b, s1, m, boss, admin_headers):
    ok(client.put(f"{API}/access/answers", headers=boss, json={"answered_by": "management"}))
    one = newest(want_break(client, s1))
    ok(send_on(client, admin_headers, one))
    [x] = approvals(client, boss)  # they still see it
    assert "only management answers" in x["why_not"]
    assert agree(client, boss, one).status_code == 403
    ok(agree(client, m, one))


def test_1_3_only_with_this_right(client, db, b, s1, t1, admin_headers):
    manager(db, "M3", "decide_leave", "decide_access", "see_students")
    one = newest(want_break(client, s1))
    ok(send_on(client, admin_headers, one))
    for h in (s1, t1, admin_headers, web(client, "M3")):
        assert client.get(f"{API}/approvals", headers=h).status_code == 403
        assert client.get(f"{API}/approvals/{one}", headers=h).status_code == 403
        assert agree(client, h, one).status_code == 403


# ---------- 3.1: the section change, from the next session on ----------
def test_3_1_the_section_is_closed_everywhere_else(client, db, b, admin_headers):
    url = f"{ADMIN}/students/{b.student1.id}"
    for wrong in (b.sec_m.id, None):
        r = client.put(url, headers=admin_headers, json={"section_id": wrong, "phone": "9800000000"})
        assert r.status_code == 409 and "only with a request" in r.json()["detail"]
    ok(client.put(url, headers=admin_headers, json={"section_id": b.sec_n.id, "phone": "9800000000"}))  # it stays the same
    new = make_user(db, "student", "S009", program=b.bit)  # the first section comes from the admin
    ok(client.put(f"{ADMIN}/students/{new.id}", headers=admin_headers, json={"section_id": b.sec_m.id}))
    r = client.post(f"{ADMIN}/students/import", headers=admin_headers, files={
        "file": ("s.csv", b"student_no,full_name,program_code,section_name\nS001,Asha,BIT,M\n", "text/csv")})
    assert r.status_code == 422 and section_of(db, b.student1) == b.sec_n.id


def test_3_1_the_running_session_is_finished_in_the_old_section(client, db, b, s1, m, t1, admin_headers):
    ok(take(client, t1, b, {"student1": "P", "student3": "P"}))
    shift(client, s1, admin_headers, m, b)
    assert section_of(db, b.student1) == b.sec_m.id
    assert in_class(db, b.it_n)[b.student1.id] == "active" and b.student1.id not in in_class(db, b.it_m)
    # a class that has not started changes at once
    assert b.student1.id not in in_class(db, b.it_n_planned) and in_class(db, b.it_m_planned) == {b.student1.id: "active"}
    ok(take(client, t1, b, {"student1": "A", "student3": "P"}, date(2027, 1, 19)))


def test_whole_section_knows_who_stays_until_the_end(client, db, b, s1, m, admin_headers):
    shift(client, s1, admin_headers, m, b)
    late_n = ClassOffering(subject_id=b.mb.id, section_id=b.sec_n.id, academic_session_id=b.current.id)
    late_m = ClassOffering(subject_id=b.mb.id, section_id=b.sec_m.id, academic_session_id=b.current.id)
    next_m = ClassOffering(subject_id=b.py.id, section_id=b.sec_m.id, academic_session_id=b.planned.id)
    next_n = ClassOffering(subject_id=b.py.id, section_id=b.sec_n.id, academic_session_id=b.planned.id)
    db.add_all([late_n, late_m, next_m, next_n])
    db.commit()
    for o in (late_n, late_m, next_m, next_n):
        ok(client.post(f"{ADMIN}/offerings/{o.id}/enrollments/whole-section", headers=admin_headers))
    one, two, three = b.student1.id, b.student2.id, b.student3.id
    assert set(in_class(db, late_n)) == {one, three} and set(in_class(db, late_m)) == {two}
    assert set(in_class(db, next_n)) == {three} and set(in_class(db, next_m)) == {one, two}


def test_the_timetable_import_knows_it_too(client, db, b, s1, m, admin_headers):
    shift(client, s1, admin_headers, m, b)
    upload(client, admin_headers, "timetable/import",
           "session,subject_code,section_name\nMar-Apr 2027,PY101,M\nMar-Apr 2027,PY101,N\nJan-Feb 2027,PY101,M\n")
    db.rollback()
    by = {(o.section_id, o.academic_session_id): o for o in db.scalars(select(ClassOffering).where(ClassOffering.subject_id == b.py.id)).unique()}
    assert b.student1.id in in_class(db, by[(b.sec_m.id, b.planned.id)])
    assert b.student1.id not in in_class(db, by[(b.sec_n.id, b.planned.id)])
    assert b.student1.id not in in_class(db, by[(b.sec_m.id, b.current.id)])


# ---------- 3.2: now, with attendance and marks ----------
def work(db, offering, kind, week, title, full, **more) -> int:
    from app.models import Assignment
    a = Assignment(class_offering_id=offering.id, kind=kind, week_no=week, title=title, max_marks=full, created_by=offering.teachers[0].id,
                   published_at=datetime(2027, 1, 4), due_at=datetime(2027, 1, 10), end_at=more.get("end", datetime(2027, 1, 12)))
    db.add(a)
    db.commit()
    return a.id


@pytest.fixture
def marked(client, db, b, t1):
    """student1 has 3 days, two marks for work, one work that waits, and one typed mark in it_n."""
    db.refresh(b.it_n)
    db.refresh(b.it_m)
    b.a1 = work(db, b.it_n, "assignment", 1, "Essay", 20)
    b.a2 = work(db, b.it_n, "assignment", 2, "Report", 20)
    b.a3 = work(db, b.it_n, "discussion", 1, "DQ one", 5)
    b.a4 = work(db, b.it_n, "assignment", 3, "Only in N", 20)
    b.m1 = work(db, b.it_m, "assignment", 1, "Essay M", 10)
    b.m2 = work(db, b.it_m, "assignment", 2, "Report M", 10)
    b.m3 = work(db, b.it_m, "discussion", 1, "DQ M", 5)
    part = GradeComponent(subject_id=b.it.id, name="Class activity", type="other", max_marks=10)
    db.add(part)
    db.commit()
    b.part = part.id
    for a, marks in ((b.a1, 15), (b.a3, 4), (b.a4, 18)):
        ok(client.put(f"{API}/assignments/{a}/students/{b.student1.id}/grade", headers=t1, json={"marks": marks, "feedback": "Good"}))
    db.add(Submission(assignment_id=b.a2, student_id=b.student1.id, answer_text="x", submitted_at=datetime(2027, 1, 9), status="submitted"))
    db.commit()
    ok(client.put(f"{API}/offerings/{b.it_n.id}/grades", headers=t1, json={"component_id": b.part, "marks": [{"student_id": b.student1.id, "marks": 7}]}))
    for day, status in ((18, "P"), (19, "A"), (20, "LP")):
        ok(take(client, t1, b, {"student1": status, "student3": "P"}, date(2027, 1, day)))
    t2 = auth(client, "T002", "teacher")
    ok(client.put(f"{API}/offerings/{b.it_m.id}/attendance/day", headers=t2, json={
        "date": "2027-01-18", "records": [{"student_id": b.student2.id, "status": "P"}]}))
    b.t2 = t2
    return b


def marks_in(db, w, student) -> dict:
    db.rollback()
    return {a: float(x) for a, x in db.execute(select(Submission.assignment_id, Submission.marks).where(
        Submission.student_id == student.id, Submission.marks.is_not(None), Submission.assignment_id.in_([w.m1, w.m2, w.m3])))}


def test_1_16_the_admin_sees_all_subjects_first(client, db, marked, s1, m, admin_headers):
    b, before = marked, picture(db)
    r = ok(client.get(f"{ADMIN}/students/{b.student1.id}/section-moves", headers=admin_headers, params={"section_id": b.sec_m.id})).json()
    assert r["to_section"] == "BIT-M" and r["also"] == ["Basic of Python, Jan-Feb 2027"]
    it, wb, planned = sorted(r["classes"], key=lambda c: (c["planned"], not c["moves"]))
    assert (it["subject"], it["from_section"], it["attendance_days"]) == ("Information Technology", "BIT-N", 2)  # today stays: M has not taken it
    assert {(x["what"], x["old"], x["old_max"], x["new"], x["new_max"]) for x in it["marks"]} == {
        ("Week 1", 15, 20, 7.5, 10), ("W1 DQ1", 4, 5, 4, 5), ("Class activity", 7, 10, 7, 10)}
    assert it["left"] == ["Week 2: handed in, but not marked yet", "Week 3: the new class has no such work in week 3"]
    assert it["to_type"] == ["Week 2"]
    assert (wb["subject"], wb["moves"]) == ("Web Design", False)
    assert (planned["planned"], planned["moves"]) == (True, True)
    assert picture(db) == before
    one = newest(want_section(client, s1))
    ok(send_on(client, admin_headers, one, b.sec_m, "now", "by_week"))
    assert ok(client.get(f"{API}/approvals/{one}/section-moves", headers=m)).json() == r  # the same for who decides


def test_3_2_now_with_attendance_and_marks(client, db, marked, s1, m, t1, admin_headers):
    b = marked
    shift(client, s1, admin_headers, m, b, "now", "by_week")
    assert section_of(db, b.student1) == b.sec_m.id
    assert in_class(db, b.it_n)[b.student1.id] == "moved" and in_class(db, b.it_m)[b.student1.id] == "active"
    assert in_class(db, b.wb_n)[b.student1.id] == "active"  # M does not have this subject
    assert days(db, b.it_m, b.student1) == {"2027-01-18": "P", "2027-01-19": "A"}
    assert days(db, b.it_n, b.student1) == {"2027-01-18": "P", "2027-01-19": "A", TODAY: "LP"}  # nothing is lost
    assert marks_in(db, b, b.student1) == {b.m1: 7.5, b.m3: 4}
    assert float(db.scalar(select(ComponentMark.marks).where(ComponentMark.class_offering_id == b.it_m.id))) == 7
    # the new teacher has the student, the old one can still look but not mark
    assert sheet(client, b.t2, b.it_m)["S001"] == (None, True, "studying")
    assert sheet(client, t1, b.it_n)["S001"] == ("LP", False, "studying")
    assert take(client, t1, b, {"student1": "P"}).status_code == 422
    ok(client.put(f"{API}/offerings/{b.it_m.id}/attendance/day", headers=b.t2, json={
        "date": TODAY, "records": [{"student_id": b.student1.id, "status": "P"}]}))
    # the student has only the new class, also on the page of the admin and in the history
    mine_now = {o["id"] for o in ok(client.get(f"{API}/offerings/mine", headers=s1)).json()}
    assert mine_now == {b.it_m.id, b.wb_n.id}
    classes = ok(client.get(f"{API}/students/{b.student1.id}", headers=admin_headers)).json()["classes"]
    assert {c["offering"]["id"] for c in classes} == {b.it_m.id, b.wb_n.id}
    assert [c["code"] for c in history(client, admin_headers, b.student1)["sessions"][-1]["courses"]] == ["IT101", "WB101"]


def test_3_2_the_class_days_stay_the_same(client, db, marked, s1, m, admin_headers):
    def percent(offering):
        return next(c["attendance"]["score"] for c in ok(client.get(
            f"{API}/students/{marked.student1.id}", headers=admin_headers)).json()["classes"] if c["offering"]["id"] == offering.id)
    before = percent(marked.it_n)
    shift(client, s1, admin_headers, m, marked, "now", "attendance_only")
    after = percent(marked.it_m)
    assert after["class_days"] == before["class_days"] and (after["present"], after["absent"]) == (1, 1)


def test_3_2_only_the_attendance(client, db, marked, s1, m, admin_headers):
    shift(client, s1, admin_headers, m, marked, "now", "attendance_only")
    assert days(db, marked.it_m, marked.student1) == {"2027-01-18": "P", "2027-01-19": "A"}
    assert marks_in(db, marked, marked.student1) == {}
    ok(client.put(f"{API}/assignments/{marked.m1}/students/{marked.student1.id}/grade", headers=marked.t2, json={"marks": 6}))


def test_a_repeated_subject_in_another_section_stays(client, db, b, s1, m, admin_headers):
    sec_j = Section(program_id=b.bit.id, name="J")
    db.add(sec_j)
    db.flush()
    it_j = ClassOffering(subject_id=b.py.id, section_id=sec_j.id, academic_session_id=b.current.id)
    py_m = b.py_m
    db.add(it_j)
    db.flush()
    db.add(Enrollment(class_offering_id=it_j.id, student_id=b.student3.id))
    db.commit()
    shift(client, auth(client, "S003", "student"), admin_headers, m, b, "now", "attendance_only")
    assert in_class(db, it_j) == {b.student3.id: "active"} and b.student3.id not in in_class(db, py_m)
    assert in_class(db, b.it_m)[b.student3.id] == "active"


def test_there_and_back_again(client, db, marked, s1, m, admin_headers):
    """The way back when the student already has new days: another section change. Nothing is counted twice."""
    b = marked
    shift(client, s1, admin_headers, m, b, "now", "by_week")
    ok(client.put(f"{API}/offerings/{b.it_m.id}/attendance/day", headers=b.t2, json={
        "date": "2027-01-19", "records": [{"student_id": b.student1.id, "status": "P"}]}))  # corrected in M
    one = newest(want_section(client, s1, b.sec_n))
    ok(send_on(client, admin_headers, one, b.sec_n, "now", "by_week"))
    ok(agree(client, m, one))
    assert in_class(db, b.it_n)[b.student1.id] == "active" and in_class(db, b.it_m)[b.student1.id] == "moved"
    assert days(db, b.it_n, b.student1) == {"2027-01-18": "P", "2027-01-19": "P", TODAY: "LP"}  # the newer value counts
    assert len({o["id"] for o in ok(client.get(f"{API}/offerings/mine", headers=s1)).json()} & {b.it_n.id, b.it_m.id}) == 1


def test_1_13_going_back_is_not_reverted_over_new_days(client, db, b, s1, m, t1, admin_headers):
    """The student went to M and back to N, where the teacher marked a new day: a revert would hide that day."""
    ok(take(client, t1, b, {"student1": "P", "student3": "P"}, date(2027, 1, 19)))
    shift(client, s1, admin_headers, m, b, "now", "attendance_only")
    one = newest(want_section(client, s1, b.sec_n))
    ok(send_on(client, admin_headers, one, b.sec_n, "now", "attendance_only"))
    ok(agree(client, m, one))
    change = last(client, m)["id"]
    assert detail(client, m, change)["can_revert"], detail(client, m, change)["why_not"]
    ok(take(client, t1, b, {"student1": "A", "student3": "P"}))
    assert "has 1 day in Information Technology, BIT-N" in detail(client, m, change)["why_not"]


# ---------- 3.5: the study break ----------
def test_3_5_a_break_that_begins_today(client, db, b, s1, t1, m, admin_headers):
    ok(take(client, t1, b, {"student1": "P", "student3": "P"}))
    start_break(client, s1, admin_headers, m)
    p = page(client, admin_headers, b.student1)
    assert (p["study_status"], p["status_on"]) == ("on_break", TODAY)
    [s] = p["private"]["statuses"]
    assert (s["status"], s["on_date"], s["back_on"], s["made_by"], s["reason"]) == (
        "on_break", TODAY, "2027-04-01", "staff M1", "I work in Qatar for some months")
    assert in_class(db, b.it_n)[b.student1.id] == "on_break" and b.student1.id not in in_class(db, b.it_n_planned)
    assert in_class(db, b.it_n_old)[b.student1.id] == "active"
    assert sheet(client, t1, b.it_n)["S001"] == ("P", False, "on_break")
    h = history(client, admin_headers, b.student1)
    assert (h["program"]["status"], h["program"]["status_on"]) == ("on_break", TODAY)
    assert {c["status"] for c in h["sessions"][-1]["courses"]} == {"study_break"} and h["gpa"] is None
    assert shown(client, admin_headers, show="on_break") == {"S001"} and "S001" not in shown(client, admin_headers)
    assert "S001" in shown(client, admin_headers, show="all")


def test_9_7_during_a_break_only_read_and_ask_to_come_back(client, db, b, s1, m, admin_headers):
    start_break(client, s1, admin_headers, m)
    r = ok(client.get(f"{API}/me/requests", headers=s1)).json()
    assert r["may_ask"] == ["come_back"] and ok(client.get(f"{API}/me/history", headers=s1))
    for r in (ask(client, s1), want_section(client, s1, b.sec_m), want_break(client, s1)):
        assert (r.status_code, r.json()["detail"]) == (403, "You are on a study break, so you can only read here")
    url = f"{API}/me/requests/come-back"
    assert client.post(url, headers=s1, json={"back_on": "2027-01-19", "reason": "Ready"}).status_code == 422
    one = newest(client.post(url, headers=s1, json={"back_on": "2027-02-01", "reason": "I am ready"}))
    assert client.post(url, headers=s1, json={"back_on": "2027-02-01", "reason": "I am ready"}).status_code == 409
    [x] = waiting(client, admin_headers)
    assert (x["kind"], x["first_day"]) == ("come_back", "2027-02-01")
    assert send_on(client, admin_headers, one).status_code == 409  # the admin answers this one
    assert "Choose the section" in decide(client, admin_headers, one).json()["detail"]
    ok(client.post(f"{ADMIN}/requests/{one}/decision", headers=admin_headers, json={
        "approve": True, "section_id": b.sec_m.id, "answer": "Welcome back"}))
    p = page(client, admin_headers, b.student1)
    assert (p["study_status"], p["section"]["name"]) == ("studying", "M")
    assert (mine(client, s1)[0]["status"], mine(client, s1)[0]["answer"]) == ("approved", "Welcome back")
    ok(ask(client, s1))


def test_who_studies_does_not_ask_to_come_back(client, b, s1):
    r = client.post(f"{API}/me/requests/come-back", headers=s1, json={"back_on": "2027-02-01", "reason": "Hi"})
    assert r.status_code == 409


def test_bring_back_also_answers_the_request(client, db, b, s1, m, admin_headers):
    start_break(client, s1, admin_headers, m)
    ok(client.post(f"{API}/me/requests/come-back", headers=s1, json={"back_on": "2027-02-01", "reason": "Ready"}))
    ok(back(client, admin_headers, b.student1, b.sec_n))
    assert waiting(client, admin_headers) == [] and mine(client, s1)[0]["status"] == "approved"
    before = picture(db)
    change = last(client, admin_headers)
    assert change["title"] == "Brought student S001 (S001) back to study"
    ok(revert(client, admin_headers, change["id"]))
    assert waiting(client, admin_headers)[0]["kind"] == "come_back"
    assert page(client, admin_headers, b.student1)["study_status"] == "on_break"
    assert picture(db) != before


def test_3_5_the_record(client, db, b, s1, m, monkeypatch, admin_headers):
    start_break(client, s1, admin_headers, m)
    monkeypatch.setattr(attendance_rules, "today", lambda: date(2027, 2, 9))
    ok(back(client, admin_headers, b.student1, b.sec_n))
    one = newest(want_break(client, s1, "2027-02-09", "2027-06-01"))
    ok(send_on(client, admin_headers, one))
    record = approvals(client, m)[0]["breaks"]  # who decides sees it beside the request
    assert record == {"days": 20, "breaks": [{"first_day": TODAY, "back_on": "2027-04-01", "ended_on": "2027-02-09",
                                              "came_back": True, "days": 20}]}
    ok(agree(client, m, one))
    monkeypatch.setattr(attendance_rules, "today", lambda: date(2027, 2, 14))
    now = page(client, admin_headers, b.student1)["private"]["breaks"]
    assert now["days"] == 25 and [(x["ended_on"], x["days"]) for x in now["breaks"]] == [(None, 5), ("2027-02-09", 20)]


def test_the_record_is_not_for_teachers(client, b, s1, t1, m, admin_headers):
    start_break(client, s1, admin_headers, m)
    r = client.get(f"{API}/students/{b.student1.id}", headers=t1)
    assert ok(r).json()["student"]["private"] is None and "Qatar" not in r.text


def test_a_break_can_end_in_dropping_out_but_not_in_passing_out(client, db, b, s1, m, admin_headers):
    start_break(client, s1, admin_headers, m)
    body = {"student_ids": [b.student1.id], "on_date": TODAY, "reason": "Stays in Qatar"}
    r = client.post(f"{ADMIN}/students/status", headers=admin_headers, json={**body, "status": "passed_out"})
    assert r.status_code == 422 and "is on a study break" in r.json()["detail"]
    ok(client.post(f"{ADMIN}/students/status", headers=admin_headers, json={**body, "status": "dropped_out"}))
    [x] = page(client, admin_headers, b.student1)["private"]["breaks"]["breaks"]
    assert (x["came_back"], x["ended_on"]) == (False, TODAY)


def test_who_drops_out_has_no_open_requests(client, db, b, s1, m, admin_headers):
    one = newest(want_break(client, s1, "2027-02-01"))
    ok(send_on(client, admin_headers, one))
    ok(agree(client, m, one))
    two = newest(want_section(client, s1))
    before = picture(db)
    ok(client.post(f"{ADMIN}/students/status", headers=admin_headers, json={
        "student_ids": [b.student1.id], "status": "dropped_out", "on_date": TODAY, "reason": "Moved"}))
    db.rollback()
    assert {(r.id, r.status, r.answer) for r in db.scalars(select(StudentRequest)).unique()} == {
        (one, "refused", "You dropped out"), (two, "refused", "You dropped out")}
    assert last(client, admin_headers)["title"] == "Marked student S001 (S001) as dropped out"
    ok(revert(client, admin_headers, last(client, admin_headers)["id"]))
    assert picture(db) == before


# ---------- a break that begins later, and the reminder ----------
def later(monkeypatch, db, day: date) -> int:
    monkeypatch.setattr(attendance_rules, "today", lambda: day)
    db.rollback()
    n = office_requests.daily(db)
    db.rollback()
    return n


def test_3_5_a_break_begins_on_its_first_day(client, db, b, s1, m, monkeypatch, admin_headers):
    start_break(client, s1, admin_headers, m, "2027-02-01")
    assert page(client, admin_headers, b.student1)["study_status"] == "studying" and mine(client, s1)[0]["started"] is False
    assert later(monkeypatch, db, date(2027, 1, 31)) == 0
    assert later(monkeypatch, db, date(2027, 2, 2)) == 1 and later(monkeypatch, db, date(2027, 2, 2)) == 0
    p = page(client, admin_headers, b.student1)
    assert (p["study_status"], p["status_on"]) == ("on_break", "2027-02-01") and mine(client, s1)[0]["started"] is True
    assert in_class(db, b.it_n)[b.student1.id] == "on_break"
    change = last(client, m)
    assert (change["actor_name"], change["level"], change["kind"]) == ("staff M1", "Management", "requests")
    assert change["title"].startswith("Started the study break of student S001 (S001)")


def test_1_13_a_break_that_began_later_is_reverted(client, db, b, s1, m, monkeypatch, admin_headers):
    one = start_break(client, s1, admin_headers, m, "2027-02-01")
    approved = last(client, m)["id"]
    later(monkeypatch, db, date(2027, 2, 2))
    page_ = detail(client, m, approved)
    assert not page_["can_revert"] and "has begun by now" in page_["why_not"]
    ok(revert(client, m, last(client, m)["id"]))
    p = page(client, admin_headers, b.student1)
    assert p["study_status"] == "studying" and in_class(db, b.it_n)[b.student1.id] == "active"
    assert [(x["id"], x["status"]) for x in approvals(client, m)] == [(one, "with_office")]  # it waits again
    assert later(monkeypatch, db, date(2027, 2, 3)) == 0  # and does not begin again by itself


def test_an_old_break_never_begins(client, db, b, s1, m, monkeypatch, admin_headers):
    start_break(client, s1, admin_headers, m, "2027-02-01", "2027-03-01")
    assert later(monkeypatch, db, date(2027, 3, 5)) == 0


def test_the_admins_are_reminded_once_7_days_before(client, db, b, s1, m, monkeypatch, admin_headers):
    start_break(client, s1, admin_headers, m)

    def told():
        return db.scalars(select(Notification).where(Notification.title.startswith("Study break ends soon"))).all()
    later(monkeypatch, db, date(2027, 3, 24))
    assert told() == []
    later(monkeypatch, db, date(2027, 3, 25))
    later(monkeypatch, db, date(2027, 3, 26))
    [n] = told()
    assert (n.user_id, n.title, n.body) == (b.admin.id, "Study break ends soon: student S001", "wants to come back on 1 Apr 2027")
    assert page(client, admin_headers, b.student1)["study_status"] == "on_break"  # nobody comes back by themselves


# ---------- 1.13: the way back ----------
@pytest.mark.parametrize("when", ["next_session", "now"])
def test_1_13_a_section_change_is_reverted_completely(client, db, marked, s1, m, admin_headers, when):
    b = marked
    one = newest(want_section(client, s1, b.sec_m))
    ok(send_on(client, admin_headers, one, b.sec_m, when, "by_week" if when == "now" else None))
    before = picture(db)
    ok(agree(client, m, one, answer="Fine"))
    change = last(client, m)
    assert (change["title"], change["level"]) == ("Approved the section change of student S001 (S001), BIT-N to BIT-M", "Management")
    assert detail(client, m, change["id"])["can_revert"]
    ok(revert(client, m, change["id"]))
    assert picture(db) == before  # every class, day and mark
    again = detail(client, m, last(client, m)["id"])
    assert not again["can_revert"] and "answer it again on its page" in again["why_not"]
    ok(agree(client, m, one))  # the request waits again


def test_1_13_what_is_in_the_way_of_a_revert(client, db, marked, s1, m, admin_headers):
    b = marked
    shift(client, s1, admin_headers, m, b, "now", "attendance_only")
    change = last(client, m)["id"]
    url = f"{API}/offerings/{b.it_m.id}/attendance/day"
    ok(client.put(url, headers=b.t2, json={"date": TODAY, "records": [{"student_id": b.student1.id, "status": "P"}]}))
    why = detail(client, m, change)["why_not"]
    assert "has 1 day in Information Technology, BIT-M, Jan-Feb 2027 since the change" in why
    assert revert(client, m, change).status_code == 409
    db.rollback()
    mistake = db.scalar(select(AttendanceRecord).join(AttendanceSheet).where(
        AttendanceSheet.class_offering_id == b.it_m.id, AttendanceSheet.sheet_date == date(2027, 1, 20)))
    db.execute(delete(AttendanceAudit).where(AttendanceAudit.record_id == mistake.id))
    db.delete(mistake)
    # the new teacher marks the others on a day that only came with the student: that sheet stays
    db.commit()
    ok(client.put(url, headers=b.t2, json={"date": "2027-01-19", "records": [{"student_id": b.student2.id, "status": "P"}]}))
    ok(revert(client, m, change))
    assert days(db, b.it_m, b.student1) == {} and days(db, b.it_m, b.student2) == {"2027-01-18": "P", "2027-01-19": "P"}


def test_1_13_a_new_class_is_in_the_way(client, db, b, s1, m, admin_headers):
    shift(client, s1, admin_headers, m, b)
    change = last(client, m)["id"]
    o = ClassOffering(subject_id=b.py.id, section_id=b.sec_m.id, academic_session_id=b.planned.id)
    db.add(o)
    db.commit()
    ok(client.post(f"{ADMIN}/offerings/{o.id}/enrollments/whole-section", headers=admin_headers))
    assert "is in a class of the new section by now: Basic of Python, BIT-M, Mar-Apr 2027" in detail(client, m, change)["why_not"]
    ok(client.delete(f"{ADMIN}/offerings/{o.id}/enrollments/{b.student1.id}", headers=admin_headers))
    ok(revert(client, m, change))


def test_1_13_only_the_level_that_agreed_or_the_founder(client, db, b, s1, m, boss, admin_headers):
    start_break(client, s1, admin_headers, m)
    change = last(client, m)["id"]
    assert client.get(f"{API}/changes/{change}", headers=admin_headers).status_code == 404  # the admin did not agree to it
    manager(db, "M3", "decide_access")  # sees the work of management, but may not answer requests
    other = web(client, "M3")
    assert "Only who may answer" in detail(client, other, change)["why_not"]
    assert revert(client, other, change).status_code == 403
    assert {c["kind"] for c in ok(client.get(f"{API}/changes", headers=m)).json()} == {"requests"}
    before = page(client, admin_headers, b.student1)["study_status"]
    ok(revert(client, boss, change))
    assert (before, page(client, admin_headers, b.student1)["study_status"]) == ("on_break", "studying")


def test_who_answers_requests_sees_nothing_else_of_management(client, db, b, m, boss):
    person = make_user(db, "staff", "X9")
    manager(db, "M4", "decide_access", "see_students")
    ok(give(client, web(client, "M4"), person, ["reception"]))
    assert client.get(f"{API}/changes", headers=m).json() == []


def test_1_13_the_admin_reverts_sending_on_until_the_answer(client, db, b, s1, m, admin_headers):
    one = newest(want_section(client, s1, b.sec_m))
    ok(send_on(client, admin_headers, one, b.sec_m, "next_session"))
    change = last(client, admin_headers)
    assert change["title"] == "Sent on the section change of student S001 (S001), BIT-N to BIT-M"
    ok(revert(client, admin_headers, change["id"]))
    assert [x["id"] for x in waiting(client, admin_headers)] == [one] and approvals(client, m) == []
    ok(send_on(client, admin_headers, one, b.sec_m, "next_session"))
    change = last(client, admin_headers)["id"]
    ok(agree(client, m, one))
    assert "answered again later" in detail(client, admin_headers, change)["why_not"]


def test_1_13_what_the_admin_asked_by_mistake(client, db, b, m, admin_headers):
    body = {"student_id": b.student1.id, "kind": "study_break", "reason": "Sick", "first_day": TODAY, "back_on": "2027-03-01"}
    ok(client.post(f"{ADMIN}/requests", headers=admin_headers, json=body))
    change = last(client, admin_headers)
    assert change["title"].startswith("Asked for the study break of student S001")
    ok(revert(client, admin_headers, change["id"]))
    assert approvals(client, m) == []
    one = ok(client.post(f"{ADMIN}/requests", headers=admin_headers, json=body)).json()["id"]
    change = last(client, admin_headers)["id"]
    ok(agree(client, m, one))
    assert "was answered by now" in detail(client, admin_headers, change)["why_not"]


def test_a_later_section_change_must_go_first(client, db, b, s1, m, admin_headers):
    shift(client, s1, admin_headers, m, b)
    first = last(client, m)["id"]
    one = newest(want_section(client, s1, b.sec_n))
    ok(send_on(client, admin_headers, one, b.sec_n, "next_session"))
    ok(agree(client, m, one))
    second = last(client, m)["id"]
    ok(revert(client, m, second))
    assert "newer request of the same kind" in detail(client, m, first)["why_not"]


# ---------- the dashboard on Home ----------
def board(client, h) -> dict:
    return ok(client.get(f"{API}/approvals/board", headers=h)).json()


def ids(rows) -> list[int]:
    return [r["id"] for r in rows]


def test_the_board_follows_a_request(client, db, b, s1, m, boss, admin_headers):
    ok(ask(client, s1))  # a leave is only for the admin
    one = newest(want_section(client, s1, b.sec_m, "A private reason"))
    for h in (m, boss):
        r = board(client, h)
        assert (r["waiting"], r["waiting_total"], ids(r["with_admin"]), r["with_admin_total"], r["answered"]) == ([], 0, [one], 1, [])
        [x] = r["with_admin"]
        assert (x["student"]["login_id"], x["from_section"], x["to_section"]) == ("S001", "BIT-N", "BIT-M")
        assert "reason" not in x and "private" not in str(r)  # only that it came
    ok(send_on(client, admin_headers, one, b.sec_m, "next_session"))
    for h in (m, boss):
        r = board(client, h)
        assert (ids(r["waiting"]), r["waiting_total"], r["for_others"], r["with_admin"]) == ([one], 1, 0, [])
    ok(agree(client, m, one))
    r = board(client, boss)
    assert (r["waiting_total"], ids(r["answered"]), r["answered"][0]["status"]) == (0, [one], "approved")


def test_the_board_knows_who_can_answer(client, db, b, s1, s3, m, founder, boss, admin_headers):
    ok(give(client, boss, founder, ["founder", "admin"]))
    both = web(client, "F1")
    one, two = newest(want_break(client, s1)), newest(want_break(client, s3))
    ok(send_on(client, both, one))
    ok(send_on(client, admin_headers, two))
    r = board(client, both)
    assert (ids(r["waiting"]), r["waiting_total"], r["for_others"]) == ([two], 1, 1)  # one: they checked it themselves
    assert board(client, m)["waiting_total"] == 2
    ok(client.put(f"{API}/access/answers", headers=both, json={"answered_by": "management"}))
    r = board(client, both)
    assert (r["waiting"], r["waiting_total"], r["for_others"]) == ([], 0, 2)
    assert board(client, m)["waiting_total"] == 2


def test_what_the_admin_refuses_leaves_the_board(client, b, s1, m, admin_headers):
    one = newest(want_break(client, s1))
    ok(decide(client, admin_headers, one, False, answer="Come to the office"))
    r = board(client, m)
    assert (r["waiting"], r["with_admin"], r["answered"]) == ([], [], [])


# ---------- who hears what ----------
def test_who_hears_about_a_study_break(client, db, b, s1, m, boss, sender, admin_headers):
    def bell(h):
        return [(n["title"], n["body"], n["data"]["type"]) for n in client.get(f"{API}/me/notifications", headers=h).json()["items"]]
    one = newest(want_break(client, s1))
    assert bell(admin_headers) == [("Study break request: student S001", "20 Jan 2027 to 1 Apr 2027", "request")]
    ok(send_on(client, admin_headers, one, advice="Come to the office"))
    for h in (m, boss):
        assert bell(h) == [("Study break, please answer: student S001", "20 Jan 2027 to 1 Apr 2027", "approval")]
    assert bell(s1)[0][:2] == ("Study break: the college office looks at it", "20 Jan 2027 to 1 Apr 2027 · open it to read what to do")
    ok(agree(client, m, one))
    assert bell(s1)[0][0] == "Study break approved" and bell(admin_headers)[0][0] == "Study break approved: student S001"
    ok(client.put(f"{API}/access/answers", headers=boss, json={"answered_by": "management"}))
    two = newest(want_break(client, auth(client, "S003", "student")))
    ok(send_on(client, admin_headers, two))
    assert len(bell(boss)) == 1 and len(bell(m)) == 2

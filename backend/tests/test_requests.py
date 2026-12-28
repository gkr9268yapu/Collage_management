"""Requests of students, part 1: leave (Stage 12b). The number in a test's name is the rule of the college paper.

"Today" is Wed 20 Jan 2027 (see test_class_changes). student1 (S001) and student3 (S003) are in it_n; w.py_n is a second
class of student1 in the same session.
"""
from datetime import date

import pytest
from sqlalchemy import select

from app.models import ClassOffering, Enrollment, Notification, StoredFile, StudentRequest
from tests.conftest import auth, make_user
from tests.test_access_levels import boss, founder, web  # noqa: F401  (fixtures)
from tests.test_changes import ADMIN, API, detail, last, ok, revert
from tests.test_class_changes import fixed, t1, take, w  # noqa: F401  (fixtures)
from tests.test_push import phones, sender  # noqa: F401  (fixtures)

TODAY, TOMORROW = "2027-01-20", "2027-01-21"
PDF = ("note.pdf", b"%PDF-1.4 hello", "application/pdf")


@pytest.fixture
def s1(client, w):
    return auth(client, "S001", "student")


@pytest.fixture
def s3(client, w):
    return auth(client, "S003", "student")


@pytest.fixture
def two(db, w):
    """student1 has a second class on the same days."""
    w.py_n = ClassOffering(subject_id=w.py.id, section_id=w.sec_n.id, academic_session_id=w.current.id)
    db.add(w.py_n)
    db.flush()
    db.add(Enrollment(class_offering_id=w.py_n.id, student_id=w.student1.id))
    db.commit()
    return w


def ask(client, h, first=TOMORROW, last=None, reason="I have a fever", classes=(), file=None):
    return client.post(f"{API}/me/requests/leave", headers=h, files={"file": file} if file else None, data={
        "first_day": first, "last_day": last or first, "reason": reason, "classes": ",".join(str(c.id) for c in classes)})


def mine(client, h) -> list[dict]:
    return ok(client.get(f"{API}/me/requests", headers=h)).json()["requests"]


def asked(client, h, *a, **k) -> int:
    return ok(ask(client, h, *a, **k)).json()["requests"][0]["id"]


def decide(client, h, request_id, approve=True, answer=None):
    return client.post(f"{ADMIN}/requests/{request_id}/decision", headers=h, json={"approve": approve, "answer": answer})


def waiting(client, h, **params) -> list[dict]:
    r = ok(client.get(f"{ADMIN}/requests", headers=h, params=params))
    assert r.headers["X-Total-Count"] == str(len(r.json()))
    return r.json()


def on_sheet(client, h, offering, day=TOMORROW) -> dict:
    r = ok(client.get(f"{API}/offerings/{offering.id}/attendance/day", headers=h, params={"date": day})).json()
    return {s["student_no"]: (s["status"], s["on_leave"]) for s in r["students"]}


# ---------- 9.1: the student asks ----------
def test_9_1_the_student_asks_and_sees_the_answer(client, db, w, s1, s3, admin_headers):
    r = ok(ask(client, s1, TOMORROW, "2027-01-22", file=PDF)).json()
    assert (r["today"], r["earliest"]) == (TODAY, "2027-01-13")
    [one] = r["requests"]
    assert (one["kind"], one["status"], one["reason"], one["first_day"], one["last_day"], one["whole_days"], one["classes"],
            one["sent_late"], one["file"]["name"], one["answer"]) == (
        "leave", "waiting", "I have a fever", TOMORROW, "2027-01-22", True, [], False, "note.pdf", None)
    assert mine(client, s3) == []  # a student only sees their own
    ok(decide(client, admin_headers, one["id"], answer="Get well soon"))
    [one] = mine(client, s1)
    assert (one["status"], one["answer"]) == ("approved", "Get well soon")
    assert "answered_by" not in one


@pytest.mark.parametrize(("body", "words"), [
    ({"first": "2027-01-22", "last": TOMORROW}, "before the first day"), ({"first": "2027-01-12"}, "only from 13 Jan 2027"),
    ({"first": TODAY, "last": "2028-02-01"}, "more than a year"), ({"reason": "   "}, "Write the reason"),
    ({"reason": "x" * 1001}, "at most 1000"), ({"file": ("notes.txt", b"hello", "text/plain")}, "photo or a PDF"),
    ({"file": ("note.pdf", b"not a pdf", "application/pdf")}, "real PDF")])
def test_what_is_refused(client, db, w, s1, body, words):
    r = ask(client, s1, **body)
    assert r.status_code == 422 and words in r.json()["detail"]
    assert db.scalar(select(StudentRequest.id)) is None


def test_the_days_back_follow_the_setting(client, w, s1, admin_headers):
    ok(client.put(f"{ADMIN}/settings", headers=admin_headers, json={"past_edit_days": 10}))
    ok(ask(client, s1, "2027-01-11"))


def test_leave_for_some_classes_of_one_day(client, db, two, s1, s3, admin_headers):
    r = ok(client.get(f"{API}/me/requests/classes", headers=s1, params={"day": TOMORROW})).json()
    assert [c["subject_name"] for c in r] == ["Information Technology", "Basic of Python"]
    assert ok(client.get(f"{API}/me/requests/classes", headers=s1, params={"day": "2027-01-23"})).json() == []  # Saturday
    assert "only for a leave of one day" in ask(client, s1, TOMORROW, "2027-01-22", classes=[two.it_n]).json()["detail"]
    for wrong in (two.py_m, two.it_n_planned):  # somebody else's class, a session that has not started
        assert "all of these classes" in ask(client, s1, classes=[wrong]).json()["detail"]
    assert "all of these classes" in ask(client, s1, "2027-01-23", classes=[two.it_n]).json()["detail"]
    [one] = ok(ask(client, s1, classes=[two.py_n])).json()["requests"]
    assert (one["whole_days"], one["classes"]) == (False, [{"offering_id": two.py_n.id, "subject": "Basic of Python", "section": "N"}])


def test_two_requests_never_for_the_same_time(client, db, two, s1, s3, admin_headers):
    first = asked(client, s1, TOMORROW, "2027-01-25")
    r = ask(client, s1, "2027-01-25", "2027-01-27")
    assert (r.status_code, r.json()["detail"]) == (
        409, "You already have a leave request for 21 Jan 2027 to 25 Jan 2027. Take it back first")
    ok(ask(client, s3, TOMORROW))  # another student may
    ok(ask(client, s1, "2027-01-26"))
    ok(decide(client, admin_headers, first))
    assert "and it was approved" in ask(client, s1, "2027-01-22").json()["detail"]


def test_different_classes_of_one_day_are_two_requests(client, db, two, s1):
    ok(ask(client, s1, classes=[two.it_n]))
    assert ask(client, s1, classes=[two.it_n]).status_code == 409
    assert ask(client, s1).status_code == 409
    ok(ask(client, s1, classes=[two.py_n]))


def test_a_refused_or_taken_back_request_blocks_nothing(client, db, w, s1, admin_headers):
    ok(decide(client, admin_headers, asked(client, s1), approve=False, answer="There is an exam"))
    second = asked(client, s1)
    ok(client.post(f"{API}/me/requests/{second}/take-back", headers=s1))
    ok(ask(client, s1))


# ---------- 9.11: sent late ----------
def test_9_11_sent_late(client, db, two, s1, s3, t1, admin_headers):
    ok(ask(client, s1, "2027-01-19"))
    assert mine(client, s1)[0]["sent_late"] is True
    ok(ask(client, s1, TODAY, classes=[two.it_n]))
    assert mine(client, s1)[0]["sent_late"] is False  # nobody has taken the attendance yet
    ok(take(client, t1, two, {"student1": "A", "student3": "A"}))
    ok(ask(client, s1, TODAY, classes=[two.py_n]))
    assert mine(client, s1)[0]["sent_late"] is False  # the attendance of another class was taken
    ok(ask(client, s3, TODAY))
    assert mine(client, s3)[0]["sent_late"] is True
    ok(decide(client, admin_headers, mine(client, s3)[0]["id"]))  # the admin decides all the same


# ---------- taking back ----------
def test_taking_back_while_it_waits(client, db, w, s1, s3, admin_headers):
    one = asked(client, s1)
    assert client.post(f"{API}/me/requests/{one}/take-back", headers=s3).status_code == 404
    [r] = ok(client.post(f"{API}/me/requests/{one}/take-back", headers=s1)).json()["requests"]
    assert r["status"] == "taken_back"
    assert client.post(f"{API}/me/requests/{one}/take-back", headers=s1).status_code == 409
    assert waiting(client, admin_headers) == [] == waiting(client, admin_headers, answered=True)
    r = decide(client, admin_headers, one)
    assert (r.status_code, r.json()["detail"]) == (409, "The student has taken this request back")


def test_not_after_the_answer(client, db, w, s1, admin_headers):
    one = asked(client, s1)
    ok(decide(client, admin_headers, one))
    r = client.post(f"{API}/me/requests/{one}/take-back", headers=s1)
    assert r.status_code == 409 and "answered this request already" in r.json()["detail"]


# ---------- 9.2: the admin decides ----------
def test_9_2_the_list_of_the_admin(client, db, w, s1, s3, admin_headers):
    late = asked(client, s1, "2027-02-01")
    soon = asked(client, s3, TOMORROW)
    rows = waiting(client, admin_headers)
    assert [r["id"] for r in rows] == [soon, late]  # the earliest day first
    assert rows[1]["student"] == {"id": w.student1.id, "login_id": "S001", "full_name": "student S001", "photo_id": None,
                                  "program": "BIT", "section": "N", "study_status": "studying"}
    assert [r["id"] for r in waiting(client, admin_headers, search="S001")] == [late]
    r = ok(decide(client, admin_headers, late)).json()
    assert (r["status"], r["answered_by"]) == ("approved", "admin admin1")
    assert [r["id"] for r in waiting(client, admin_headers)] == [soon]
    [done] = waiting(client, admin_headers, answered=True)
    assert done["id"] == late and done["change_id"] == last(client, admin_headers)["id"]
    # a notification opens one request, in whatever list it is by now
    assert ok(client.get(f"{ADMIN}/requests/{late}", headers=admin_headers)).json() == done
    assert client.get(f"{ADMIN}/requests/999999", headers=admin_headers).status_code == 404


def test_a_refusal_needs_a_reason_and_one_answer_is_enough(client, db, w, s1, admin_headers):
    one = asked(client, s1)
    for answer in (None, "", "  "):
        r = decide(client, admin_headers, one, approve=False, answer=answer)
        assert r.status_code == 422 and "why it is refused" in r.json()["detail"]
    ok(decide(client, admin_headers, one, approve=False, answer="There is an exam"))
    r = decide(client, admin_headers, one)
    assert (r.status_code, r.json()["detail"]) == (409, "admin admin1 has refused this request already")
    assert decide(client, admin_headers, 999_999).status_code == 404


def test_only_the_admin_decides_and_only_students_ask(client, db, w, s1, s3, boss, t1, admin_headers):
    one = asked(client, s1)
    for h in (s1, s3, t1, boss):  # the founder does it with the level Admin (1.23)
        assert client.get(f"{ADMIN}/requests", headers=h).status_code == 403
        assert decide(client, h, one).status_code == 403
    for h in (t1, admin_headers, boss):
        assert client.get(f"{API}/me/requests", headers=h).status_code == 403
        assert ask(client, h).status_code == 403


def test_who_passed_out_only_reads(client, db, w, s1, admin_headers):
    ok(ask(client, s1))
    ok(client.post(f"{ADMIN}/students/status", headers=admin_headers, json={
        "student_ids": [w.student1.id], "status": "passed_out", "on_date": TODAY, "reason": None}))
    assert len(mine(client, s1)) == 1
    assert ask(client, s1, "2027-02-01").status_code == 403
    assert waiting(client, admin_headers)[0]["student"]["study_status"] == "passed_out"


# ---------- the paper of the doctor ----------
def test_only_the_student_and_the_admin_open_the_file(client, db, w, s1, s3, t1, admin_headers):
    ok(ask(client, s1, file=PDF))
    file = mine(client, s1)[0]["file"]["id"]
    for h in (s1, admin_headers):
        assert ok(client.get(f"{API}/files/{file}", headers=h)).content == PDF[1]
    for h in (s3, t1):
        assert client.get(f"{API}/files/{file}", headers=h).status_code == 403


def test_the_file_is_not_cleaned_away(client, db, w, s1):
    from app.services import files
    ok(ask(client, s1, file=PDF))
    files.note_use(db, [db.scalar(select(StoredFile.id))])
    db.commit()
    assert db.scalar(select(StoredFile.unused_since)) is None


# ---------- 9.3: attendance ----------
def test_9_3_the_sheet_says_approved_leave(client, db, two, s1, s3, t1, admin_headers):
    one = asked(client, s1, TODAY, TOMORROW)
    assert on_sheet(client, t1, two.it_n) == {"S001": (None, False), "S003": (None, False)}  # it still waits
    ok(decide(client, admin_headers, one))
    for day in (TODAY, TOMORROW):
        assert on_sheet(client, t1, two.it_n, day) == {"S001": (None, True), "S003": (None, False)}
    assert on_sheet(client, t1, two.it_n, "2027-01-22")["S001"] == (None, False)
    sheet = client.get(f"{API}/offerings/{two.it_n.id}/attendance/day", headers=t1, params={"date": TODAY}).text
    assert "fever" not in sheet  # the reason is private


def test_9_3_only_for_the_classes_of_the_request(client, db, two, s1, t1, admin_headers):
    ok(decide(client, admin_headers, asked(client, s1, TODAY, classes=[two.py_n])))
    assert on_sheet(client, t1, two.it_n, TODAY)["S001"] == (None, False)
    assert on_sheet(client, admin_headers, two.py_n, TODAY)["S001"] == (None, True)


def test_9_3_it_counts_as_absent_and_whoever_comes_is_present(client, db, w, s1, t1, admin_headers):
    ok(decide(client, admin_headers, asked(client, s1, "2027-01-19", TODAY)))
    ok(take(client, t1, w, {"student1": "A", "student3": "A"}, date(2027, 1, 19)))
    ok(take(client, t1, w, {"student1": "P", "student3": "A"}))
    me = ok(client.get(f"{API}/me/attendance/{w.it_n.id}", headers=s1)).json()
    assert [(d["status"], d["on_leave"]) for d in me["days"]] == [("A", True), ("P", False)]
    rows = {s["student_no"]: s for s in ok(client.get(f"{API}/offerings/{w.it_n.id}/attendance/summary", headers=t1)).json()["students"]}
    assert (rows["S001"]["absent"], rows["S001"]["points"], rows["S003"]["absent"]) == (1, 1, 2)
    page = ok(client.get(f"{API}/students/{w.student1.id}", headers=t1)).json()["classes"][0]["attendance"]["days"]
    assert [d["on_leave"] for d in page] == [True, False]


def test_9_3_an_approval_changes_no_mark(client, db, w, s1, t1, admin_headers):
    ok(take(client, t1, w, {"student1": "P", "student3": "P"}))
    ok(decide(client, admin_headers, asked(client, s1, TODAY)))
    assert on_sheet(client, t1, w.it_n, TODAY)["S001"] == ("P", True)


# ---------- the way back ----------
def test_1_13_the_admin_reverts_an_approval(client, db, w, s1, t1, admin_headers):
    one = asked(client, s1, TODAY)
    ok(decide(client, admin_headers, one, answer="Fine"))
    change = last(client, admin_headers)
    assert (change["kind"], change["title"]) == ("requests", "Approved the leave of student S001 (S001), 20 Jan 2027")
    page = detail(client, admin_headers, change["id"])
    assert page["can_revert"] and [(f["name"], f["old"], f["new"]) for f in page["items"][0]["fields"]] == [
        ("Status", "Waiting", "Approved"), ("Answer to the student", "–", "Fine")]
    ok(revert(client, admin_headers, change["id"]))
    [r] = waiting(client, admin_headers)
    assert (r["id"], r["answer"], r["answered_by"], r["change_id"]) == (one, None, None, None)
    assert on_sheet(client, t1, w.it_n, TODAY)["S001"] == (None, False)
    ok(decide(client, admin_headers, one, approve=False, answer="No"))  # and now the right answer
    assert mine(client, s1)[0]["status"] == "refused"


def test_what_the_student_does_is_not_in_the_history(client, db, w, s1, admin_headers):
    one = asked(client, s1)
    ok(client.post(f"{API}/me/requests/{one}/take-back", headers=s1))
    assert client.get(f"{API}/changes", headers=admin_headers).json() == []


def test_a_revert_never_makes_two_leaves_for_one_day(client, db, w, s1, admin_headers):
    ok(decide(client, admin_headers, asked(client, s1), approve=False, answer="No"))
    change = last(client, admin_headers)["id"]
    ok(ask(client, s1))
    page = detail(client, admin_headers, change)
    assert not page["can_revert"] and "has another leave request by now, for 21 Jan 2027" in page["why_not"]
    assert revert(client, admin_headers, change).status_code == 409


def test_a_request_that_was_taken_back_stays_so(client, db, w, s1, admin_headers):
    one = asked(client, s1)
    ok(decide(client, admin_headers, one))
    ok(revert(client, admin_headers, last(client, admin_headers)["id"]))
    again = last(client, admin_headers)["id"]
    ok(client.post(f"{API}/me/requests/{one}/take-back", headers=s1))
    page = detail(client, admin_headers, again)
    assert not page["can_revert"] and "has taken this request back" in page["why_not"]


# ---------- notifications ----------
def test_who_hears_what(client, db, w, phones, sender, admin_headers):
    make_user(db, "admin", "admin2")
    s1 = phones["S001"]
    one = asked(client, s1, TOMORROW, "2027-01-22")
    rows = db.scalars(select(Notification)).all()
    assert len(rows) == 2 and {(n.kind, n.title, n.body) for n in rows} == {
        ("requests", "Leave request: student S001", "21 Jan 2027 to 22 Jan 2027")}
    assert sender.to() == []  # the admins find it in the bell and on the page

    ok(client.put(f"{API}/me/notification-settings", headers=s1, json={"work": False, "messages": False, "grades": False}))
    ok(decide(client, admin_headers, one, answer="Get well soon"))
    got = client.get(f"{API}/me/notifications", headers=s1).json()["items"]
    assert [(n["kind"], n["title"], n["body"], n["data"]) for n in got] == [(
        "requests", "Leave approved", "21 Jan 2027 to 22 Jan 2027 · open it to read the answer",
        {"type": "my_request", "request_id": str(one)})]
    assert len(sender.to()) == 1  # an answer always comes as a pop-up
    ok(revert(client, admin_headers, last(client, admin_headers)["id"]))
    assert client.get(f"{API}/me/notifications", headers=s1).json()["items"][0]["title"] == "Your leave request waits again"

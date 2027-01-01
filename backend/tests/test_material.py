"""Who opened a document, emojis, questions and the tab Study material (Stage 19).
Rules: app/services/resource_people.py and app/services/resource_questions.py.

Class it_n: teacher1, student1 and student3. it_m: the same subject in section M, also teacher1, with student2.
"""
from datetime import datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import utcnow
from app.models import ClassOffering, Enrollment, Notification, Resource, ResourceQuestion, ResourceReaction, ResourceView, TeacherAssignment
from app.services import files
from app.services import resource_people as people_svc
from tests.conftest import auth, make_user
from tests.test_access_levels import manager, web
from tests.test_changes import API, detail, last, ok, revert
from tests.test_class_changes import head

PDF = ("Chapter 1.pdf", b"%PDF-1.7 hello", "application/pdf")


@pytest.fixture(autouse=True)
def uploads(monkeypatch, tmp_path):
    monkeypatch.setattr(get_settings(), "upload_dir", tmp_path)


@pytest.fixture
def who(client, db, world):
    it_m = ClassOffering(subject_id=world.it.id, section_id=world.sec_m.id, academic_session_id=world.current.id)
    db.add(it_m)
    db.flush()
    db.add_all([TeacherAssignment(class_offering_id=it_m.id, teacher_id=world.teacher1.id),
                Enrollment(class_offering_id=it_m.id, student_id=world.student2.id),
                Enrollment(class_offering_id=world.it_n.id, student_id=world.student3.id)])
    db.commit()
    world.it_m = it_m
    make_user(db, "staff", "F1", levels=("founder",))
    return {"admin": auth(client, "admin1", "admin"), "t1": auth(client, "T001", "teacher"), "t2": auth(client, "T002", "teacher"),
            "s1": auth(client, "S001", "student"), "s2": auth(client, "S002", "student"), "s3": auth(client, "S003", "student"),
            "founder": web(client, "F1")}


def add(client, h, offering, title="Chapter 1", file=None, **data) -> dict:
    return ok(client.post(f"{API}/offerings/{offering.id}/resources", headers=h, data={"title": title, **data},
                          files={"file": file} if file else None)).json()


def link(client, h, offering, title="A link") -> dict:
    return add(client, h, offering, title, url="https://example.com")


def one(client, h, offering) -> dict:
    p = ok(client.get(f"{API}/offerings/{offering.id}/resources", headers=h)).json()
    return (p["documents"] + p["links"])[0]


def opened(client, h, r) -> dict:
    return ok(client.get(f"{API}/resources/{r['id']}/opened", headers=h)).json()


def names(rows) -> list[str]:
    return [r["student"]["login_id"] for r in rows]


def get_file(client, h, r):
    return client.get(f"{API}/files/{r['file']['id']}", headers=h)


def questions(client, h, r) -> dict:
    return ok(client.get(f"{API}/resources/{r['id']}/questions", headers=h)).json()


def ask(client, h, r, words="What is a router?") -> int:
    return ok(client.post(f"{API}/resources/{r['id']}/questions", headers=h, json={"body": words})).json()["questions"][0]["question"]["id"]


def answer(client, h, q: int, words="A box"):
    return client.post(f"{API}/questions/{q}/answers", headers=h, json={"body": words})


# ---------- who opened it ----------
def test_opening_a_document_is_counted_with_the_first_and_the_last_time(client, db, world, who, monkeypatch):
    r = add(client, who["t1"], world.it_n, file=PDF)
    assert (one(client, who["t1"], world.it_n)["opened"], one(client, who["t1"], world.it_n)["students"]) == (0, 2)
    for hour in (9, 11):
        monkeypatch.setattr(people_svc, "now", lambda h=hour: datetime(2027, 1, 20, h))
        ok(get_file(client, who["s1"], r))
    for name in ("t1", "admin"):  # only students count
        ok(get_file(client, who[name], r))
    o = opened(client, who["t1"], r)
    assert (names(o["opened"]), names(o["not_opened"])) == (["S001"], ["S003"])
    assert (o["opened"][0]["first_at"], o["opened"][0]["last_at"]) == ("2027-01-20T09:00:00", "2027-01-20T11:00:00")
    assert one(client, who["t1"], world.it_n)["opened"] == 1


def test_a_link_counts_when_it_is_tapped(client, world, who):
    r, doc = link(client, who["t1"], world.it_n), add(client, who["t1"], world.it_n, file=PDF)
    for name in ("s1", "t1"):
        ok(client.post(f"{API}/resources/{r['id']}/opened", headers=who[name]))
    ok(client.post(f"{API}/resources/{doc['id']}/opened", headers=who["s1"]))  # a file is not opened by saying so
    assert client.post(f"{API}/resources/{r['id']}/opened", headers=who["s2"]).status_code == 403
    assert names(opened(client, who["t1"], r)["opened"]) == ["S001"]
    assert names(opened(client, who["t1"], doc)["opened"]) == []


def test_the_same_file_in_two_sections_counts_in_the_own_class(client, world, who):
    r = add(client, who["t1"], world.it_n, file=PDF, also_in=str(world.it_m.id))
    m = one(client, who["t1"], world.it_m)
    ok(get_file(client, who["s2"], r))
    assert names(opened(client, who["t1"], m)["opened"]) == ["S002"]
    assert names(opened(client, who["t1"], r)["opened"]) == []


def test_a_student_sees_only_the_own_tick(client, world, who):
    r = add(client, who["t1"], world.it_n, file=PDF)
    ok(get_file(client, who["s1"], r))
    mine, other = one(client, who["s1"], world.it_n), one(client, who["s3"], world.it_n)
    assert (mine["i_opened"], other["i_opened"]) == (True, False)
    assert (mine["opened"], mine["students"], one(client, who["t1"], world.it_n)["i_opened"]) == (None, None, None)
    assert client.get(f"{API}/resources/{r['id']}/opened", headers=who["s1"]).status_code == 403


def test_who_sees_the_names(client, db, world, who):
    """The teachers of the class, the admin and the founder. Not a head of program, and not management."""
    r = add(client, who["t1"], world.it_n, file=PDF)
    for name in ("t1", "admin", "founder"):
        assert names(opened(client, who[name], r)["not_opened"]) == ["S001", "S003"], name
    head(db, world.teacher2, world.bit, may_see=True)
    manager(db, "G1", "see_reports", "see_students")
    for h in (who["t2"], web(client, "G1")):
        assert client.get(f"{API}/resources/{r['id']}/opened", headers=h).status_code == 403
    assert one(client, who["t2"], world.it_n)["opened"] is None


def test_who_left_the_class_is_not_in_the_numbers(client, db, world, who):
    r = add(client, who["t1"], world.it_n, file=PDF)
    ok(get_file(client, who["s1"], r))
    db.scalar(select(Enrollment).where(Enrollment.student_id == world.student1.id, Enrollment.class_offering_id == world.it_n.id)).status = "dropped"
    db.commit()
    assert (one(client, who["t1"], world.it_n)["opened"], one(client, who["t1"], world.it_n)["students"]) == (0, 1)


# ---------- remind ----------
def test_remind_only_those_who_have_not_opened_it_once_a_day(client, db, world, who, monkeypatch):
    r = add(client, who["t1"], world.it_n, file=PDF)
    ok(get_file(client, who["s1"], r))
    db.query(Notification).delete()
    db.commit()
    url = f"{API}/resources/{r['id']}/remind"
    assert opened(client, who["t1"], r)["can_remind"] is True
    assert opened(client, who["founder"], r)["can_remind"] is False
    assert client.post(url, headers=who["t2"]).status_code == 403
    o = ok(client.post(url, headers=who["t1"])).json()
    assert o["can_remind"] is False and o["reminded_at"]
    note = db.scalars(select(Notification)).one()
    assert (note.user_id, note.title, note.body) == (world.student3.id, "Please open this for IT101", "Chapter 1")
    assert client.post(url, headers=who["admin"]).status_code == 409
    later = utcnow() + timedelta(hours=25)
    monkeypatch.setattr(people_svc, "now", lambda: later)
    ok(client.post(url, headers=who["t1"]))
    ok(get_file(client, who["s3"], r))
    monkeypatch.setattr(people_svc, "now", lambda: later + timedelta(hours=25))
    assert "Everybody has opened it" in client.post(url, headers=who["t1"]).text


def test_nobody_is_reminded_in_an_old_session(client, world, who):
    r = add(client, who["admin"], world.it_n_old, file=PDF)
    assert client.post(f"{API}/resources/{r['id']}/remind", headers=who["t1"]).status_code == 409
    assert opened(client, who["t1"], r)["can_remind"] is False


# ---------- emojis ----------
def test_one_emoji_for_each_student(client, db, world, who):
    r = link(client, who["t1"], world.it_n)
    url = f"{API}/resources/{r['id']}/reaction"

    def react(name, emoji):
        return client.put(url, headers=who[name], json={"emoji": emoji})

    assert ok(react("s1", "like")).json() == {"counts": {"like": 1}, "mine": "like"}
    assert ok(react("s1", "heart")).json() == {"counts": {"heart": 1}, "mine": "heart"}
    assert ok(react("s3", "heart")).json() == {"counts": {"heart": 2}, "mine": "heart"}
    assert one(client, who["t1"], world.it_n)["reactions"] == {"counts": {"heart": 2}, "mine": None}
    assert {x["student"]["login_id"]: x["emoji"] for x in opened(client, who["t1"], r)["not_opened"]} == {"S001": "heart", "S003": "heart"}
    assert ok(react("s1", None)).json() == {"counts": {"heart": 1}, "mine": None}
    assert react("s1", "angry").status_code == 422
    for name in ("s2", "t1", "admin"):
        assert react(name, "like").status_code == 403, name


# ---------- questions ----------
def test_a_question_with_the_answers_of_a_classmate_and_the_teacher(client, db, world, who):
    r = link(client, who["t1"], world.it_n)
    db.query(Notification).delete()
    db.commit()
    q = ask(client, who["s1"], r)
    assert one(client, who["t1"], world.it_n)["open_questions"] == 1
    ok(answer(client, who["s3"], q, "I think a box"))
    assert questions(client, who["s1"], r)["questions"][0]["answered"] is False  # a classmate alone is not enough
    got = ok(answer(client, who["t1"], q, "It sends packets on")).json()["questions"][0]
    assert got["answered"] is True
    assert (got["question"]["author"]["full_name"], got["question"]["body"]) == ("student S001", "What is a router?")
    assert [(a["body"], a["from_teacher"]) for a in got["answers"]] == [("It sends packets on", True), ("I think a box", False)]
    x = one(client, who["s3"], world.it_n)
    assert (x["questions"], x["open_questions"]) == (1, 0)
    bells = [(n.user_id, n.title) for n in db.scalars(select(Notification).order_by(Notification.id))]
    assert bells == [(world.teacher1.id, "Question in IT101 · N"), (world.student1.id, "Answer to your question in IT101"),
                     (world.student1.id, "Answer to your question in IT101")]
    ok(client.post(f"{API}/me/notifications/opened", headers=who["s1"], json={"page": "questions", "ids": [r["id"]]}))
    assert ok(client.get(f"{API}/me/notifications/unread", headers=who["s1"])).json() == {"unread": 0}


def test_an_own_answer_tells_nobody(client, db, world, who):
    q = ask(client, who["s1"], link(client, who["t1"], world.it_n))
    db.query(Notification).delete()
    db.commit()
    ok(answer(client, who["s1"], q, "I found it myself"))
    assert db.scalars(select(Notification)).all() == []


def test_only_the_class_asks_and_answers(client, db, world, who):
    r = link(client, who["t1"], world.it_n)
    q = ask(client, who["s1"], r)
    for name in ("s2", "t2", "founder"):
        assert client.get(f"{API}/resources/{r['id']}/questions", headers=who[name]).status_code == 403, name
        assert answer(client, who[name], q).status_code == 403, name
    assert client.post(f"{API}/resources/{r['id']}/questions", headers=who["t1"], json={"body": "x"}).status_code == 403
    head(db, world.teacher2, world.bit, may_see=True)  # a head of program looks, and writes nothing
    seen = questions(client, who["t2"], r)
    assert (len(seen["questions"]), seen["can_ask"], seen["can_answer"], seen["can_mark"]) == (1, False, False, False)
    assert seen["questions"][0]["question"]["can_remove"] is False
    assert answer(client, who["t2"], q).status_code == 403


def test_the_right_answer(client, world, who):
    r = link(client, who["t1"], world.it_n)
    q = ask(client, who["s1"], r)
    for words in ("First", "Second"):
        ok(answer(client, who["s3"], q, words))
    first, second = (a["id"] for a in questions(client, who["t1"], r)["questions"][0]["answers"])

    def mark(name, post, right=True):
        return client.put(f"{API}/questions/{post}/right", headers=who[name], json={"right": right})

    assert mark("s1", first).status_code == 403
    assert mark("t1", q).status_code == 422
    ok(mark("t1", first))
    ok(mark("t1", second))  # only one is right
    got = questions(client, who["s1"], r)["questions"][0]
    assert got["answered"] and [(a["id"], a["is_right"]) for a in got["answers"]] == [(second, True), (first, False)]
    ok(mark("t1", second, False))
    assert questions(client, who["s1"], r)["questions"][0]["answered"] is False


def test_the_own_text_can_be_changed_and_removed(client, db, world, who):
    r = link(client, who["t1"], world.it_n)
    q = ask(client, who["s1"], r)
    for name in ("s3", "t1", "admin"):  # nobody changes the words of somebody else
        assert client.put(f"{API}/questions/{q}", headers=who[name], json={"body": "x"}).status_code == 403, name
    assert client.delete(f"{API}/questions/{q}", headers=who["s3"]).status_code == 403
    ok(client.put(f"{API}/questions/{q}", headers=who["s1"], json={"body": "What is a switch?"}))
    got = questions(client, who["s3"], r)["questions"][0]["question"]
    assert got["body"] == "What is a switch?" and got["changed_at"] and not got["can_change"]
    for words in ("", "   ", "x" * 1001):
        assert client.put(f"{API}/questions/{q}", headers=who["s1"], json={"body": words}).status_code == 422
    ok(client.delete(f"{API}/questions/{q}", headers=who["s1"]))
    assert questions(client, who["s1"], r)["questions"] == []
    assert answer(client, who["s3"], q).status_code == 404
    assert ok(client.get(f"{API}/changes", headers=who["admin"])).json()[0]["kind"] == "resources"  # only the link itself
    assert "question" not in last(client, who["admin"])["title"]


def test_answers_stay_when_the_student_removes_the_question(client, world, who):
    r = link(client, who["t1"], world.it_n)
    q = ask(client, who["s1"], r)
    ok(answer(client, who["t1"], q, "It sends packets on"))
    ok(client.delete(f"{API}/questions/{q}", headers=who["s1"]))
    got = questions(client, who["s3"], r)["questions"][0]
    assert (got["question"]["body"], got["question"]["removed"], got["answers"][0]["body"]) == (None, True, "It sends packets on")


def test_the_teacher_removes_a_rude_question_and_can_bring_it_back(client, world, who):
    r = link(client, who["t1"], world.it_n)
    q = ask(client, who["s1"], r, "Something rude")
    ok(answer(client, who["s3"], q))
    ok(client.delete(f"{API}/questions/{q}", headers=who["t1"]))
    assert questions(client, who["s1"], r)["questions"] == []  # with its answers
    c = last(client, who["t1"])
    assert c["kind"] == "resources" and c["title"].startswith("Removed a question of student S001 (S001) under A link: ")
    assert revert(client, who["t2"], c["id"]).status_code == 404
    ok(revert(client, who["t1"], c["id"]))
    got = questions(client, who["s1"], r)["questions"][0]
    assert (got["question"]["body"], len(got["answers"])) == ("Something rude", 1)


def test_an_old_session_and_a_break_are_only_to_read(client, db, world, who):
    r = link(client, who["t1"], world.it_n)
    q = ask(client, who["s1"], r)
    world.student3.student_profile.study_status = "on_break"
    db.commit()
    assert answer(client, who["s3"], q).status_code == 403
    assert client.put(f"{API}/resources/{r['id']}/reaction", headers=who["s3"], json={"emoji": "like"}).status_code == 403
    ok(client.post(f"{API}/resources/{r['id']}/opened", headers=who["s3"]))
    world.current.status = "completed"
    db.commit()
    for name in ("s1", "t1", "admin"):
        assert answer(client, who[name], q).status_code == 409, name
        seen = questions(client, who[name], r)
        assert (len(seen["questions"]), seen["can_ask"], seen["can_answer"], seen["can_mark"]) == (1, False, False, False)
    assert client.put(f"{API}/resources/{r['id']}/reaction", headers=who["s1"], json={"emoji": "like"}).status_code == 409
    assert client.delete(f"{API}/questions/{q}", headers=who["s1"]).status_code == 409


def test_open_questions_stand_on_home_of_the_teacher(client, world, who):
    r, m = link(client, who["t1"], world.it_n), link(client, who["t1"], world.it_m, "For M")
    first, second = ask(client, who["s1"], r), ask(client, who["s2"], m)

    def home(name):
        return [(q["id"], q["title"], q["section_name"]) for q in ok(client.get(f"{API}/me/home", headers=who[name])).json()["questions"]]

    assert home("t1") == [(first, "A link", "N"), (second, "For M", "M")]
    assert home("t2") == home("s1") == home("admin") == []
    ok(answer(client, who["t1"], first))
    assert [q[0] for q in home("t1")] == [second]
    ok(client.delete(f"{API}/resources/{m['id']}", headers=who["t1"]))
    assert home("t1") == []


# ---------- removing the document ----------
def test_a_removed_document_comes_back_with_everything(client, db, world, who):
    r = add(client, who["t1"], world.it_n, file=PDF)
    ok(get_file(client, who["s1"], r))
    q = ask(client, who["s1"], r)
    ok(client.put(f"{API}/resources/{r['id']}/reaction", headers=who["s1"], json={"emoji": "like"}))
    ok(client.delete(f"{API}/resources/{r['id']}", headers=who["t1"]))
    for path in (f"resources/{r['id']}/opened", f"resources/{r['id']}/questions"):
        assert client.get(f"{API}/{path}", headers=who["t1"]).status_code == 404
    assert answer(client, who["s3"], q).status_code == 404
    assert get_file(client, who["s1"], r).status_code == 403
    c = last(client, who["t1"])
    assert c["title"].startswith("Deleted the resource Chapter 1")
    ok(revert(client, who["t1"], c["id"]))
    back = one(client, who["t1"], world.it_n)
    assert (back["opened"], back["questions"], back["reactions"]["counts"]) == (1, 1, {"like": 1})
    ok(get_file(client, who["s1"], r))


def test_adding_a_document_is_not_reverted_once_students_opened_it(client, world, who):
    r = link(client, who["t1"], world.it_n)
    c = last(client, who["t1"])
    assert detail(client, who["t1"], c["id"])["can_revert"] is True
    ok(client.post(f"{API}/resources/{r['id']}/opened", headers=who["s1"]))
    assert "Remove it on the page Resources" in detail(client, who["t1"], c["id"])["why_not"]


def test_after_365_days_it_is_gone_for_good(client, db, world, who):
    r, kept = link(client, who["t1"], world.it_n), link(client, who["t1"], world.it_n, "Stays")
    for x in (r, kept):
        ok(answer(client, who["s3"], ask(client, who["s1"], x)))
        ok(client.post(f"{API}/resources/{x['id']}/opened", headers=who["s1"]))
        ok(client.put(f"{API}/resources/{x['id']}/reaction", headers=who["s1"], json={"emoji": "like"}))
    ok(client.delete(f"{API}/resources/{r['id']}", headers=who["t1"]))
    c = last(client, who["t1"])
    q = questions(client, who["t1"], kept)["questions"][0]["question"]["id"]
    ok(client.delete(f"{API}/questions/{q}", headers=who["t1"]))
    rude = last(client, who["t1"])
    old = utcnow() - timedelta(days=366)
    db.get(Resource, r["id"]).removed_at = old
    db.get(ResourceQuestion, q).removed_at = old
    db.commit()
    files.forget_old(db)
    db.expire_all()
    assert db.scalars(select(Resource.id)).all() == [kept["id"]]
    for model in (ResourceView, ResourceReaction, ResourceQuestion):
        assert {x.resource_id for x in db.scalars(select(model)).unique()} == {kept["id"]}, model
    assert db.get(ResourceQuestion, q).body == ""
    for change in (c, rude):
        answer_ = revert(client, who["t1"], change["id"])
        assert answer_.status_code == 409 and "kept for 365 days" in answer_.text


def test_a_class_with_only_removed_documents_can_be_deleted(client, db, world, who):
    o = ClassOffering(subject_id=world.py.id, section_id=world.sec_n.id, academic_session_id=world.current.id)
    db.add(o)
    db.commit()
    r = link(client, who["admin"], o)
    url = f"{API}/admin/offerings/{o.id}"
    assert client.delete(url, headers=who["admin"]).status_code == 409
    ok(client.delete(f"{API}/resources/{r['id']}", headers=who["admin"]))
    ok(client.delete(url, headers=who["admin"]))
    ok(revert(client, who["admin"], last(client, who["admin"])["id"]))
    assert ok(client.get(f"{API}/offerings/{o.id}/resources", headers=who["admin"])).json()["links"] == []
    removal = next(c for c in ok(client.get(f"{API}/changes", headers=who["admin"])).json() if c["title"].startswith("Deleted the resource"))
    ok(revert(client, who["admin"], removal["id"]))
    assert len(ok(client.get(f"{API}/offerings/{o.id}/resources", headers=who["admin"])).json()["links"]) == 1


# ---------- Reports: the tab Study material ----------
def test_study_material_by_teacher_and_by_course(client, db, world, who):
    doc = add(client, who["t1"], world.it_n, file=PDF)
    link(client, who["t1"], world.it_n)
    m = link(client, who["t1"], world.it_m)
    ok(get_file(client, who["s1"], doc))
    ok(client.post(f"{API}/resources/{m['id']}/opened", headers=who["s2"]))
    ask(client, who["s1"], doc)
    for name in ("admin", "founder"):
        rep = ok(client.get(f"{API}/reports/material", headers=who[name])).json()
        t = {g["name"]: g for g in rep["teachers"]}["teacher T001"]
        assert (t["documents"], t["links"], t["questions"], t["open_questions"]) == (1, 2, 1, 1)
        assert t["opened_percent"] == 40  # 2 of 5: two things x two students, one thing x one student
        assert [(c["offering"]["section"]["name"], c["opened_percent"]) for c in t["classes"]] == [("M", 100), ("N", 25)]
        subjects = {g["name"]: g for g in rep["subjects"]}
        assert subjects["Information Technology (IT101)"]["opened_percent"] == 40
        assert subjects["Basic of Python (PY101)"]["opened_percent"] is None  # nothing to open
        rows = ok(client.get(f"{API}/reports/material/{world.it_n.id}", headers=who[name])).json()
        assert [(r["title"], r["is_link"], r["opened"], r["students"], r["open_questions"]) for r in rows] == [
            ("A link", True, 0, 2, 0), ("Chapter 1", False, 1, 2, 1)]
    old = ok(client.get(f"{API}/reports/material", headers=who["admin"], params={"session_id": world.completed.id})).json()
    assert (old["session"], [g["links"] for g in old["teachers"]]) == ("Nov-Dec 2026", [0])


def test_study_material_is_only_for_the_admin_and_the_founder(client, db, world, who):
    """Level 1 and management read Reports, but there are no names of teachers in their numbers."""
    manager(db, "G1", "see_reports")
    make_user(db, "staff", "L1", levels=("numbers",))
    for h in (who["t1"], who["s1"], web(client, "G1"), web(client, "L1")):
        assert client.get(f"{API}/reports/material", headers=h).status_code == 403
        assert client.get(f"{API}/reports/material/{world.it_n.id}", headers=h).status_code == 403

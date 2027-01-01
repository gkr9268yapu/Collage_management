"""Notices (Stage 19). The rules are in app/services/notices.py.

World: teacher1 and student1 in it_n (BIT, section N); teacher2 and student2 in py_m (BIT, section M); student3 in
section N without a class; mba1 in MBA. "Today" is Wed 20 Jan 2027.
"""
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import utcnow
from app.models import ClassOffering, Enrollment, Notice, NoticePerson, Notification, NotificationSettings, StoredFile, TeacherAssignment
from app.services import attendance as attendance_svc
from app.services import files
from app.services import notices as svc
from tests.conftest import auth, make_user
from tests.test_access_levels import web
from tests.test_changes import API, detail, last, ok, revert
from tests.test_push import phones, sender  # noqa: F401  (fixtures)

PDF = ("Plan.pdf", b"%PDF-1.7 hello", "application/pdf")


@pytest.fixture(autouse=True)
def today(monkeypatch, tmp_path):
    monkeypatch.setattr(get_settings(), "upload_dir", tmp_path)
    monkeypatch.setattr(attendance_svc, "today", lambda: date(2027, 1, 20))


@pytest.fixture
def who(client, db, world):
    make_user(db, "staff", "F1", levels=("founder",), full_name="Founder F1")
    make_user(db, "staff", "H1", levels=("hr",))
    return {"admin": auth(client, "admin1", "admin"), "t1": auth(client, "T001", "teacher"), "t2": auth(client, "T002", "teacher"),
            "s1": auth(client, "S001", "student"), "s2": auth(client, "S002", "student"), "s3": auth(client, "S003", "student"),
            "m1": auth(client, "M001", "student"), "founder": web(client, "F1"), "hr": web(client, "H1")}


def send(client, h, audience="all", *ids, body="No class on Friday", file=None, **data):
    return client.post(f"{API}/notices", headers=h, data={"audience": audience, "ids": ",".join(map(str, ids)), "body": body, **data},
                       files={"file": file} if file else None)


def sent(client, h, *a, **k) -> dict:
    r = send(client, h, *a, **k)
    assert r.status_code == 201, r.text
    return r.json()


def page(client, h) -> list[dict]:
    return ok(client.get(f"{API}/notices", headers=h)).json()["notices"]


def readers_of(client, who) -> set[str]:
    return {name for name, h in who.items() if name not in ("admin", "founder") and page(client, h)}


def chat(client, h) -> dict:
    return ok(client.get(f"{API}/notices/chat", headers=h)).json()


# ---------- who gets it ----------
def test_everybody_means_students_and_teachers_and_the_office_only_if_ticked(client, who):
    assert sent(client, who["admin"])["sent_to"] == "Everybody"
    assert readers_of(client, who) == {"t1", "t2", "s1", "s2", "s3", "m1"}
    n = sent(client, who["admin"], with_staff="true")
    assert (n["sent_to"], n["people"]) == ("Everybody, also all employees", 8)
    assert len(page(client, who["hr"])) == 1


def test_a_program_a_section_a_subject_and_a_class(client, world, who):
    for audience, thing, names, sent_to in (
            ("programs", world.bit, {"t1", "t2", "s1", "s2", "s3"}, "BIT"),
            ("programs", world.mba, {"m1"}, "MBA"),
            ("sections", world.sec_n, {"t1", "s1", "s3"}, "BIT-N"),
            ("subjects", world.py, {"t2", "s2"}, "Basic of Python (PY101)"),
            ("classes", world.it_n, {"t1", "s1"}, "Information Technology (IT101), N")):
        n = sent(client, who["admin"], audience, thing.id)
        assert n["sent_to"] == sent_to
        assert readers_of(client, who) == names, audience
        ok(client.delete(f"{API}/notices/{n['id']}", headers=who["admin"]))


def test_several_at_once_reach_each_person_once(client, db, world, who):
    n = sent(client, who["admin"], "sections", world.sec_n.id, world.sec_m.id, world.sec_n.id)
    assert (n["sent_to"], n["people"]) == ("BIT-M, BIT-N", 5)
    bells = db.scalars(select(Notification.user_id)).all()
    assert len(bells) == len(set(bells)) == 5


def test_the_page_says_before_sending_how_many(client, db, world, who):
    def count(**body):
        return ok(client.post(f"{API}/notices/count", headers=who["admin"], json=body)).json()

    assert count(audience="all") == {"students": 4, "teachers": 2, "others": 0}
    assert count(audience="all", with_staff=True) == {"students": 4, "teachers": 2, "others": 2}  # not the admin who writes
    assert count(audience="classes", ids=[world.it_n.id]) == {"students": 1, "teachers": 1, "others": 0}
    assert db.scalars(select(Notice)).all() == []


def test_who_left_or_has_a_break_gets_nothing_new(client, db, world, who):
    world.student1.student_profile.study_status = "on_break"
    world.student2.is_active = False
    db.commit()
    n = sent(client, who["admin"])
    people = ok(client.get(f"{API}/notices/{n['id']}/people", headers=who["admin"])).json()["not_opened"]
    assert {p["person"]["login_id"] for p in people} == {"S003", "M001", "T001", "T002"}


def test_a_class_of_an_old_or_planned_session_is_not_a_choice(client, world, who):
    for o in (world.it_n_old, world.it_n_planned):
        assert send(client, who["admin"], "classes", o.id).status_code == 422
        assert send(client, who["t1"], "classes", o.id).status_code == 403


# ---------- who writes ----------
def test_only_the_admin_writes_to_more_than_the_own_classes(client, world, who):
    for name in ("s1", "founder", "hr"):
        assert send(client, who[name]).status_code == 403, name
        assert client.get(f"{API}/notices/choices", headers=who[name]).status_code == 403, name
    for audience, *ids in (("all",), ("programs", world.bit.id), ("sections", world.sec_n.id), ("subjects", world.it.id),
                           ("classes", world.py_m.id), ("classes", world.it_n.id, world.py_m.id)):
        assert send(client, who["t1"], audience, *ids).status_code == 403, audience
    assert sent(client, who["t1"], "classes", world.it_n.id)["as_admin"] is False
    assert page(client, who["s2"]) == []


def test_the_choices(client, world, who):
    mine = ok(client.get(f"{API}/notices/choices", headers=who["t1"])).json()
    assert [c["id"] for c in mine.pop("classes")] == [world.it_n.id]
    assert mine == {"programs": [], "sections": [], "subjects": []}
    every = ok(client.get(f"{API}/notices/choices", headers=who["admin"])).json()
    assert [p["name"] for p in every["programs"]] == ["BIT · Bachelor of IT", "MBA · Master of Business"]
    assert [s["name"] for s in every["sections"]] == ["BIT-M", "BIT-N", "MBA-X"]
    assert {c["id"] for c in every["classes"]} == {world.it_n.id, world.py_m.id}
    assert {s["id"] for s in every["subjects"]} == {world.it.id, world.py.id}  # only what runs now
    assert [chat(client, who[x])["can_write"] for x in ("admin", "t1", "s1", "founder")] == ["college", "classes", None, None]


def test_a_teacher_with_the_level_admin_writes_to_everybody(client, db, world, who):
    make_user(db, "teacher", "T9", program=world.bit, levels=("admin",))
    assert sent(client, auth(client, "T9", "teacher"))["as_admin"] is True


@pytest.mark.parametrize(("data", "words"), [
    ({"body": "   "}, "Write the notice"), ({"body": "x" * 4001}, "at most 4000"),
    ({"event_date": "2027-01-19"}, "The date of the event is over"), ({"audience": "sections"}, "Choose who gets this notice"),
    ({"audience": "sections", "ids": "99999"}, "not there any more"), ({"ids": "a"}, "must be numbers"),
    ({"audience": "programs", "ids": "1", "with_staff": "true"}, "only be added when the notice is for everybody"),
    ({"audience": "classes", "ids": ",".join(map(str, range(301)))}, "at most 300")])
def test_what_is_refused(client, db, who, data, words):
    r = client.post(f"{API}/notices", headers=who["admin"], data={"audience": "all", "body": "Hello"} | data)
    assert r.status_code == 422 and words in r.text
    assert db.scalars(select(Notice)).all() == []


def test_nobody_in_it(client, db, world, who):
    empty = ClassOffering(subject_id=world.py.id, section_id=world.sec_n.id, academic_session_id=world.current.id)
    db.add(empty)
    db.commit()
    assert "Nobody would get this notice" in send(client, who["admin"], "classes", empty.id).text


# ---------- reading ----------
def test_others_see_nothing_of_it_and_the_admin_and_founder_see_all(client, world, who):
    n = sent(client, who["t1"], "classes", world.it_n.id, file=PDF)
    for name in ("s2", "t2", "hr"):
        assert page(client, who[name]) == [], name
        assert client.get(f"{API}/files/{n['file']['id']}", headers=who[name]).status_code == 403, name
    for name in ("admin", "founder", "t1", "s1"):
        assert [x["id"] for x in page(client, who[name])] == [n["id"]], name
        assert client.get(f"{API}/files/{n['file']['id']}", headers=who[name]).status_code == 200, name
    assert client.get(f"{API}/files/{n['file']['id']}/preview", headers=who["s2"]).status_code == 403


def test_opened_by(client, db, world, who):
    n = sent(client, who["admin"], "classes", world.it_n.id)
    assert chat(client, who["s1"]) == {"unread": 1, "last_text": "No class on Friday", "last_at": n["created_at"], "can_write": None}
    assert page(client, who["s1"])[0]["is_new"] is True
    ok(client.post(f"{API}/notices/opened", headers=who["s1"], json={"ids": [n["id"]]}))
    ok(client.post(f"{API}/notices/opened", headers=who["s2"], json={"ids": [n["id"]]}))  # not for them: nothing happens
    assert (chat(client, who["s1"])["unread"], page(client, who["s1"])[0]["is_new"]) == (0, False)
    assert ok(client.get(f"{API}/me/notifications/unread", headers=who["s1"])).json() == {"unread": 0}  # the bell too
    mine = page(client, who["admin"])[0]
    assert (mine["opened"], mine["people"]) == (1, 2)
    people = ok(client.get(f"{API}/notices/{n['id']}/people", headers=who["admin"])).json()
    assert [p["person"]["login_id"] for p in people["opened"]] == ["S001"]
    assert [p["person"]["login_id"] for p in people["not_opened"]] == ["T001"]


def test_only_the_writer_and_the_admin_see_who_opened(client, world, who):
    n = sent(client, who["admin"], "classes", world.it_n.id)
    for name in ("s1", "t1", "founder"):
        assert (page(client, who[name])[0]["opened"], page(client, who[name])[0]["people"]) == (None, None), name
        assert client.get(f"{API}/notices/{n['id']}/people", headers=who[name]).status_code == 403, name
    assert client.get(f"{API}/notices/{n['id']}/people", headers=who["t2"]).status_code == 404
    n = sent(client, who["t1"], "classes", world.it_n.id)
    assert (n["people"], n["opened"]) == (1, 0)


def test_old_notices_come_in_parts(client, who, monkeypatch):
    for i in range(svc.PAGE + 1):
        sent(client, who["admin"], body=f"Notice {i}")
    first = ok(client.get(f"{API}/notices", headers=who["s1"])).json()
    assert (len(first["notices"]), first["has_more"], first["notices"][0]["body"]) == (svc.PAGE, True, f"Notice {svc.PAGE}")
    rest = ok(client.get(f"{API}/notices", headers=who["s1"], params={"before": first["notices"][-1]["id"]})).json()
    assert ([n["body"] for n in rest["notices"]], rest["has_more"]) == (["Notice 0"], False)


# ---------- a date ----------
def test_an_event_stands_on_home_until_its_day_is_over(client, who, monkeypatch):
    sent(client, who["admin"], body="Sports day\non the big field", event_date="2027-01-22")
    sent(client, who["admin"], body="Blood donation", event_date="2027-01-21")
    sent(client, who["admin"], body="Without a date")

    def texts(name):
        return [e["text"] for e in ok(client.get(f"{API}/me/home", headers=who[name])).json()["coming_up"]]

    for name in ("s1", "t1", "admin"):
        assert texts(name) == ["Blood donation", "Sports day on the big field"], name
    assert texts("hr") == []
    monkeypatch.setattr(attendance_svc, "today", lambda: date(2027, 1, 22))
    assert texts("s1") == ["Sports day on the big field"]
    monkeypatch.setattr(attendance_svc, "today", lambda: date(2027, 1, 23))
    assert texts("s1") == []


def test_who_comes_later_gets_only_what_is_still_to_come(client, db, world, who):
    sent(client, who["admin"], "classes", world.it_n.id, body="Trip", event_date="2027-01-25")
    sent(client, who["admin"], "classes", world.it_n.id, body="Old news")
    assert page(client, who["s3"]) == []
    db.add(Enrollment(class_offering_id=world.it_n.id, student_id=world.student3.id))
    db.add(TeacherAssignment(class_offering_id=world.it_n.id, teacher_id=world.teacher2.id))
    db.commit()
    for name in ("s3", "t2"):
        assert chat(client, who[name])["unread"] == 1
        assert [n["body"] for n in page(client, who[name])] == ["Trip"], name
    assert page(client, who["s2"]) == []


# ---------- change and remove ----------
def test_a_change_counts_as_new_again_without_a_second_notification(client, db, world, who):
    n = sent(client, who["admin"], "classes", world.it_n.id, event_date="2027-01-22")
    ok(client.post(f"{API}/notices/opened", headers=who["s1"], json={"ids": [n["id"]]}))
    url = f"{API}/notices/{n['id']}"
    same = ok(client.put(url, headers=who["admin"], json={"body": n["body"], "event_date": "2027-01-22"})).json()
    assert (same["changed_at"], same["opened"]) == (None, 1)
    new = ok(client.put(url, headers=who["admin"], json={"body": "On Monday", "event_date": "2027-01-25"})).json()
    assert new["changed_at"] and (new["body"], new["event_date"], new["opened"]) == ("On Monday", "2027-01-25", 0)
    assert page(client, who["s1"])[0]["is_new"] is True
    assert db.scalars(select(Notification.body)).all() == ["On Monday", "On Monday"]  # still one for each of the two
    assert client.put(url, headers=who["admin"], json={"body": "x", "event_date": "2027-01-10"}).status_code == 422


def test_a_teacher_changes_only_the_own_ones_and_the_admin_all(client, db, world, who):
    db.add(TeacherAssignment(class_offering_id=world.it_n.id, teacher_id=world.teacher2.id))
    db.commit()
    mine, office = sent(client, who["t1"], "classes", world.it_n.id), sent(client, who["admin"], "classes", world.it_n.id)
    for name, n in (("t2", mine), ("t1", office), ("s1", mine), ("founder", mine)):
        assert client.put(f"{API}/notices/{n['id']}", headers=who[name], json={"body": "x"}).status_code == 403, name
        assert client.delete(f"{API}/notices/{n['id']}", headers=who[name]).status_code == 403, name
    assert {n["id"]: n["can_change"] for n in page(client, who["t1"])} == {mine["id"]: True, office["id"]: False}
    ok(client.put(f"{API}/notices/{mine['id']}", headers=who["t1"], json={"body": "x"}))
    ok(client.delete(f"{API}/notices/{mine['id']}", headers=who["admin"]))


def test_the_notice_of_a_teacher_stays_when_the_session_is_over(client, db, world, who):
    n = sent(client, who["t1"], "classes", world.it_n.id)
    world.current.status = "completed"
    db.commit()
    r = client.delete(f"{API}/notices/{n['id']}", headers=who["t1"])
    assert (r.status_code, "session is completed" in r.text) == (403, True)
    assert len(page(client, who["s1"])) == 1


def test_a_removed_notice_is_gone_for_everybody_and_can_come_back(client, db, world, who):
    n = sent(client, who["admin"], event_date="2027-01-22", file=PDF)
    other = sent(client, who["admin"], body="Another one")
    ok(client.delete(f"{API}/notices/{n['id']}", headers=who["admin"]))
    for name in ("s1", "admin", "founder"):
        assert [x["id"] for x in page(client, who[name])] == [other["id"]], name
    assert ok(client.get(f"{API}/me/home", headers=who["s1"])).json()["coming_up"] == []
    assert client.get(f"{API}/files/{n['file']['id']}", headers=who["s1"]).status_code == 403
    assert client.delete(f"{API}/notices/{n['id']}", headers=who["admin"]).status_code == 404
    assert set(db.scalars(select(Notification.body))) == {"Another one"}
    assert db.get(StoredFile, n["file"]["id"]).unused_since is not None

    c = last(client, who["admin"])
    assert (c["kind"], c["title"]) == ("notices", "Removed the notice “No class on Friday” for Everybody")
    ok(revert(client, who["admin"], c["id"]))
    assert len(page(client, who["s1"])) == 2
    assert client.get(f"{API}/files/{n['file']['id']}", headers=who["s1"]).status_code == 200
    db.rollback()  # look again
    assert db.get(StoredFile, n["file"]["id"]).unused_since is None
    assert last(client, who["admin"])["title"].startswith("Reverted: Removed the notice")


def test_a_teacher_brings_the_own_notice_back_and_nobody_else_of_the_class(client, db, world, who):
    db.add(TeacherAssignment(class_offering_id=world.it_n.id, teacher_id=world.teacher2.id))
    db.commit()
    n = sent(client, who["t1"], "classes", world.it_n.id)
    ok(client.put(f"{API}/notices/{n['id']}", headers=who["t1"], json={"body": "Other words"}))
    ok(client.delete(f"{API}/notices/{n['id']}", headers=who["t1"]))
    c = last(client, who["t1"])
    assert c["title"].startswith("Removed the notice")
    assert "Only the writer of the notice" in detail(client, who["t2"], c["id"])["why_not"]
    assert revert(client, who["t2"], c["id"]).status_code == 403
    ok(revert(client, who["t1"], c["id"]))
    assert [x["body"] for x in page(client, who["s1"])] == ["Other words"]


def test_a_teacher_cannot_bring_back_what_the_admin_removed(client, world, who):
    n = sent(client, who["t1"], "classes", world.it_n.id)
    ok(client.delete(f"{API}/notices/{n['id']}", headers=who["admin"]))
    c = last(client, who["t1"])
    assert revert(client, who["t1"], c["id"]).status_code == 403
    ok(revert(client, who["admin"], c["id"]))


def test_after_365_days_a_removed_notice_is_gone_for_good(client, db, who, tmp_path):
    n, kept = sent(client, who["admin"], file=PDF), sent(client, who["admin"], body="Stays")
    ok(client.delete(f"{API}/notices/{n['id']}", headers=who["admin"]))
    c = last(client, who["admin"])
    old = utcnow() - timedelta(days=366)
    row = db.get(Notice, n["id"])
    row.removed_at = old
    db.get(StoredFile, n["file"]["id"]).unused_since = old
    db.commit()
    files.forget_old(db)
    db.expire_all()
    assert db.scalars(select(Notice.id)).all() == [kept["id"]]
    assert db.scalars(select(StoredFile.id)).all() == []
    assert {p.notice_id for p in db.scalars(select(NoticePerson))} == {kept["id"]}
    r = revert(client, who["admin"], c["id"])
    assert r.status_code == 409 and "kept for 365 days" in r.text


# ---------- notifications ----------
def test_the_admins_notice_always_pops_up_a_teachers_follows_the_switch(client, db, world, who, sender, phones):  # noqa: F811
    db.add(NotificationSettings(user_id=world.student1.id, messages=False, work=True, grades=True))
    db.commit()
    sender.sent.clear()
    sent(client, who["t1"], "classes", world.it_n.id)
    assert sender.to() == []
    n = sent(client, who["admin"], "classes", world.it_n.id)
    assert sender.to() == ["S001", "T001"]
    _, p = sender.sent[0]
    assert (p.title, p.body) == ("Notice for Information Technology (IT101), N", "No class on Friday")
    assert p.data == {"type": "notice", "notice_id": str(n["id"])}
    assert len(db.scalars(select(Notification).where(Notification.user_id == world.student1.id)).all()) == 2


def test_a_student_on_a_break_still_reads_the_old_ones(client, db, world, who):
    n = sent(client, who["admin"])
    world.student1.student_profile.study_status = "on_break"
    db.commit()
    assert len(page(client, who["s1"])) == 1
    ok(client.post(f"{API}/notices/opened", headers=who["s1"], json={"ids": [n["id"]]}))

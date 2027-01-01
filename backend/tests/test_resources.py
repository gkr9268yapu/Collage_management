"""Resources: the documents and links of a class.

it_n: teacher1 + student1. py_m: teacher2 + student2. it_n_old: completed. it_n_planned: not started.
it_m is added here: the same subject as it_n for section M, also taught by teacher1.
"""
from datetime import datetime

import pytest

from app.core.config import get_settings
from app.models import ClassOffering, Enrollment, Notification, Resource, StoredFile, TeacherAssignment
from app.services import resources as svc
from tests.conftest import auth

API = "/api/v1"
PDF = ("Chapter 1.pdf", b"%PDF-1.7 hello", "application/pdf")


@pytest.fixture(autouse=True)
def uploads(monkeypatch, tmp_path):
    monkeypatch.setattr(get_settings(), "upload_dir", tmp_path)
    return tmp_path


@pytest.fixture
def people(client, world):
    return {
        "t1": auth(client, "T001", "teacher"), "t2": auth(client, "T002", "teacher"),
        "s1": auth(client, "S001", "student"), "s2": auth(client, "S002", "student"),
        "s3": auth(client, "S003", "student"), "admin": auth(client, "admin1", "admin"),
    }


@pytest.fixture
def it_m(db, world) -> ClassOffering:
    o = ClassOffering(subject_id=world.it.id, section_id=world.sec_m.id, academic_session_id=world.current.id)
    db.add(o)
    db.flush()
    db.add(TeacherAssignment(class_offering_id=o.id, teacher_id=world.teacher1.id))
    db.add(Enrollment(class_offering_id=o.id, student_id=world.student2.id))
    db.commit()
    return o


def add(client, headers, offering, title="Chapter 1", file=None, **data):
    return client.post(f"{API}/offerings/{offering.id}/resources", headers=headers, data={"title": title, **data},
                       files={"file": file} if file else None)


def page(client, headers, offering):
    return client.get(f"{API}/offerings/{offering.id}/resources", headers=headers)


def on_disk(folder) -> int:
    return sum(p.is_file() for p in folder.rglob("*"))


def rows(db, model) -> int:
    db.rollback()  # look again: this session would otherwise keep seeing the database as it was
    return db.query(model).count()


def test_teacher_adds_a_document_and_a_link_and_the_student_opens_them(client, world, people):
    r = add(client, people["t1"], world.it_n, "  Chapter   1 ", PDF, description=" Slides of week 1 ")
    assert r.status_code == 201, r.text
    d = r.json()
    assert (d["title"], d["description"], d["url"]) == ("Chapter 1", "Slides of week 1", None)
    assert (d["file"]["name"], d["file"]["size_bytes"]) == ("Chapter 1.pdf", len(PDF[1]))
    assert add(client, people["t1"], world.it_n, "Online compiler", url="https://www.programiz.com/c").status_code == 201

    p = page(client, people["s1"], world.it_n).json()
    assert [x["title"] for x in p["documents"]] == ["Chapter 1"]
    assert [(x["title"], x["url"]) for x in p["links"]] == [("Online compiler", "https://www.programiz.com/c")]
    assert (p["can_edit"], p["other_classes"], p["max_file_mb"]) == (False, [], 50)
    got = client.get(f"{API}/files/{d['file']['id']}", headers=people["s1"])
    assert (got.status_code, got.content, got.headers["content-type"]) == (200, PDF[1], "application/pdf")


def test_the_newest_is_first(client, world, people, monkeypatch):
    for hour in (9, 11, 10):
        monkeypatch.setattr(svc, "now", lambda h=hour: datetime(2027, 1, 20, h))
        add(client, people["t1"], world.it_n, f"At {hour}", url="https://example.com")
    assert [x["title"] for x in page(client, people["s1"], world.it_n).json()["links"]] == ["At 11", "At 10", "At 9"]


def test_other_classes_get_nothing(client, world, people):
    d = add(client, people["t1"], world.it_n, file=PDF).json()
    for who in ("t2", "s2", "s3"):
        assert page(client, people[who], world.it_n).status_code == 403, who
        assert client.get(f"{API}/files/{d['file']['id']}", headers=people[who]).status_code == 403, who
        assert client.delete(f"{API}/resources/{d['id']}", headers=people[who]).status_code == 403, who
    assert add(client, people["t2"], world.it_n, file=PDF).status_code == 403


def test_a_student_can_not_change_anything(client, world, people):
    d = add(client, people["t1"], world.it_n, file=PDF).json()
    assert add(client, people["s1"], world.it_n, file=PDF).status_code == 403
    assert client.put(f"{API}/resources/{d['id']}", headers=people["s1"], json={"title": "x"}).status_code == 403
    assert client.delete(f"{API}/resources/{d['id']}", headers=people["s1"]).status_code == 403


def test_a_student_who_left_the_class_loses_the_files(client, db, world, people):
    d = add(client, people["t1"], world.it_n, file=PDF).json()
    db.query(Enrollment).filter_by(class_offering_id=world.it_n.id, student_id=world.student1.id).one().status = "dropped"
    db.commit()
    assert page(client, people["s1"], world.it_n).status_code == 403
    assert client.get(f"{API}/files/{d['file']['id']}", headers=people["s1"]).status_code == 403


def test_old_sessions_stay_readable_but_only_the_admin_changes_them(client, world, people):
    assert add(client, people["t1"], world.it_n_old, file=PDF).status_code == 403
    d = add(client, people["admin"], world.it_n_old, file=PDF).json()
    assert client.put(f"{API}/resources/{d['id']}", headers=people["t1"], json={"title": "x"}).status_code == 403
    assert client.delete(f"{API}/resources/{d['id']}", headers=people["t1"]).status_code == 403
    assert page(client, people["t1"], world.it_n_old).json()["can_edit"] is False
    assert len(page(client, people["s1"], world.it_n_old).json()["documents"]) == 1
    assert client.get(f"{API}/files/{d['file']['id']}", headers=people["s1"]).status_code == 200


def test_a_planned_session_is_only_for_the_admin(client, world, people):
    d = add(client, people["admin"], world.it_n_planned, file=PDF).json()
    for who in ("t1", "s1"):
        assert page(client, people[who], world.it_n_planned).status_code == 403, who
        assert client.get(f"{API}/files/{d['file']['id']}", headers=people[who]).status_code == 403, who


def test_one_upload_for_several_sections(client, db, world, people, it_m, uploads):
    assert page(client, people["t1"], world.it_n).json()["other_classes"] == [{"id": it_m.id, "section": "M"}]
    d = add(client, people["t1"], world.it_n, file=PDF, also_in=f"{it_m.id},{it_m.id}").json()
    m = page(client, people["s2"], it_m).json()["documents"]
    assert len(m) == 1 and m[0]["id"] != d["id"] and m[0]["file"]["id"] == d["file"]["id"]
    assert client.get(f"{API}/files/{d['file']['id']}", headers=people["s2"]).status_code == 200
    assert (on_disk(uploads), rows(db, StoredFile)) == (1, 1)

    # removing it in one section keeps it in the other; the file itself waits for a while (test_bring_back.py)
    assert client.delete(f"{API}/resources/{d['id']}", headers=people["t1"]).status_code == 204
    assert client.get(f"{API}/files/{d['file']['id']}", headers=people["s2"]).status_code == 200
    assert client.get(f"{API}/files/{d['file']['id']}", headers=people["s1"]).status_code == 403
    assert client.delete(f"{API}/resources/{m[0]['id']}", headers=people["t1"]).status_code == 204
    assert (on_disk(uploads), rows(db, StoredFile), rows(db, Resource)) == (1, 1, 2)  # the rows stay, marked as removed
    assert client.get(f"{API}/files/{d['file']['id']}", headers=people["s2"]).status_code == 403
    assert client.delete(f"{API}/resources/{d['id']}", headers=people["t1"]).status_code == 404


def test_only_my_own_sections_of_the_same_subject_can_be_ticked(client, db, world, people, it_m, uploads):
    db.query(TeacherAssignment).filter_by(class_offering_id=it_m.id).delete()  # now nobody teaches it_m
    db.commit()
    assert page(client, people["t1"], world.it_n).json()["other_classes"] == []
    for other in (it_m, world.py_m, world.it_n_old, world.it_n):
        assert add(client, people["t1"], world.it_n, file=PDF, also_in=str(other.id)).status_code == 403
    assert add(client, people["t1"], world.it_n, file=PDF, also_in="x").status_code == 422
    assert (rows(db, Resource), on_disk(uploads)) == (0, 0)
    assert add(client, people["admin"], world.it_n, file=PDF, also_in=str(it_m.id)).status_code == 201


def test_change_the_name_description_and_address(client, world, people):
    link = add(client, people["t1"], world.it_n, url="https://example.com", description="old").json()
    r = client.put(f"{API}/resources/{link['id']}", headers=people["t1"],
                   json={"title": "Compiler", "description": "", "url": "programiz.com/c"})
    assert r.status_code == 200, r.text
    assert (r.json()["title"], r.json()["description"], r.json()["url"]) == ("Compiler", None, "https://programiz.com/c")
    assert client.put(f"{API}/resources/{link['id']}", headers=people["t1"],
                      json={"title": "x", "url": "javascript:alert(1)"}).status_code == 422
    doc = add(client, people["t1"], world.it_n, file=PDF).json()
    r = client.put(f"{API}/resources/{doc['id']}", headers=people["t1"], json={"title": "Notes", "url": "https://x.com"})
    assert (r.json()["title"], r.json()["url"], r.json()["file"]["name"]) == ("Notes", None, "Chapter 1.pdf")


@pytest.mark.parametrize(("typed", "saved"), [
    ("https://youtu.be/abc?t=1", "https://youtu.be/abc?t=1"), ("http://example.com", "http://example.com"),
    (" www.youtube.com/watch?v=1 ", "https://www.youtube.com/watch?v=1"),
    ("example.com:8080/x", "https://example.com:8080/x"),
])
def test_good_addresses(typed, saved):
    assert svc.clean_url(typed) == saved


@pytest.mark.parametrize("typed", [
    "javascript:alert(1)", "JavaScript:alert(1)", "java\nscript:alert(1)", "data:text/html,<script>", "file:///C:/x", "ftp://example.com",
    "https://", "https:///x", "http://exa mple.com", "https://google.com@evil.com", "hello", "//evil.com",
    "https://x.com:abc", 'https://x.com/"onclick', "https://x.com/\\y", "https://x.com/" + "a" * 2000,
])
def test_bad_addresses(client, world, people, typed):
    assert add(client, people["t1"], world.it_n, url=typed).status_code == 422


def test_what_is_refused(client, db, world, people, uploads, monkeypatch):
    t1 = people["t1"]
    assert add(client, t1, world.it_n, " ", PDF).status_code == 422  # no name
    assert add(client, t1, world.it_n, "x" * 201, PDF).status_code == 422
    assert add(client, t1, world.it_n, file=PDF, description="x" * 501).status_code == 422
    assert add(client, t1, world.it_n).status_code == 422  # neither file nor link
    assert add(client, t1, world.it_n, file=PDF, url="https://x.com").status_code == 422  # both
    assert add(client, t1, world.it_n, file=("virus.exe", b"MZ", "application/pdf")).status_code == 422
    assert add(client, t1, world.it_n, file=("page.html", b"<script>", "text/html")).status_code == 422
    assert add(client, t1, world.it_n, file=("fake.pdf", b"MZ not a pdf", "application/pdf")).status_code == 422
    monkeypatch.setattr(get_settings(), "max_resource_bytes", 2 * 1024 * 1024)
    r = add(client, t1, world.it_n, file=("big.pdf", b"%PDF" + b"x" * 2 * 1024 * 1024, "application/pdf"))
    assert (r.status_code, r.json()["detail"]) == (413, "big.pdf is bigger than 2 MB")
    assert (rows(db, Resource), on_disk(uploads)) == (0, 0)


def test_a_document_may_be_bigger_than_other_uploads(client, world, people):
    big = ("slides.pdf", b"%PDF" + b"x" * 11 * 1024 * 1024, "application/pdf")
    assert add(client, people["t1"], world.it_n, file=big).status_code == 201
    chat = client.post(f"{API}/offerings/{world.it_n.id}/messages", headers=people["t1"], files={"file": big})
    assert (chat.status_code, chat.json()["detail"]) == (413, "slides.pdf is bigger than 10 MB")


def test_the_students_are_told(client, db, world, people, it_m):
    add(client, people["t1"], world.it_n, "Slides", PDF, also_in=str(it_m.id))
    db.rollback()
    told = db.query(Notification).order_by(Notification.user_id).all()
    assert [(n.user_id, n.kind, n.title, n.body) for n in told] == [
        (s.id, "work", "New resource in IT101", "Slides") for s in (world.student1, world.student2)]
    add(client, people["admin"], world.it_n_old, "Old", PDF)  # nobody needs to hear about an old session
    add(client, people["admin"], world.it_n_planned, "Later", PDF)
    assert rows(db, Notification) == 2


def test_a_class_with_resources_is_not_deleted_by_accident(client, db, world, people):
    empty = ClassOffering(subject_id=world.mb.id, section_id=world.sec_x.id, academic_session_id=world.current.id)
    db.add(empty)
    db.commit()
    r = add(client, people["admin"], empty, url="https://example.com").json()
    assert client.delete(f"{API}/admin/offerings/{empty.id}", headers=people["admin"]).status_code == 409
    client.delete(f"{API}/resources/{r['id']}", headers=people["admin"])
    assert client.delete(f"{API}/admin/offerings/{empty.id}", headers=people["admin"]).status_code == 204

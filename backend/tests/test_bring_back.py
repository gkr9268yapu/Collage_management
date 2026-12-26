"""Getting work back (Stage 11c, part 2): assignments, resources, replies in a DQ, handed-in work, files, photos;
and removing chat messages like in WhatsApp. The number in a test's name is the number of the rule on the college paper.

"Now" is Wed 20 Jan 2027 10:00 UTC, inside the world's current session (see test_class_changes).
"""
from datetime import datetime, timedelta

import pytest
from sqlalchemy import select, text

from app.core.config import get_settings
from app.core.database import utcnow
from app.models import ChangeLog, Notification, Resource, StoredFile, Submission, SubmissionVersion
from app.services import assignments as work_rules
from app.services import files
from tests.conftest import auth
from tests.test_access_levels import boss, founder, web  # noqa: F401  (fixtures)
from tests.test_changes import API, detail, last, ok, picture, revert
from tests.test_class_changes import CLASS, fixed, grade, hand_in, head, outside, t1, w  # noqa: F401
from tests.test_profile_photo import picture as jpeg

PDF = ("Chapter 1.pdf", b"%PDF-1.7 hello", "application/pdf")
ESSAY = {"kind": "assignment", "week_no": 3, "title": "Essay", "max_marks": 20, "due_at": "2027-01-25T10:00:00Z",
         "questions": ["What is a network?", "And a router?"], "publish": True}


@pytest.fixture
def s1(client, w):
    return auth(client, "S001", "student")


@pytest.fixture
def s3(client, w):
    return auth(client, "S003", "student")


def clock(monkeypatch, *when):
    monkeypatch.setattr(work_rules, "now", lambda: datetime(2027, 1, *when))


def make(client, h, w, **changes) -> int:
    return ok(client.post(f"{API}/offerings/{w.it_n.id}/assignments", headers=h, json=ESSAY | changes)).json()["id"]


def change(client, h, work: int, **changes):
    return client.put(f"{API}/assignments/{work}", headers=h, json=ESSAY | {"publish": None} | changes)


def answer(client, h, work: int, words="My answer", file=None, keep=""):
    return client.post(f"{API}/assignments/{work}/submission", headers=h, data={"answer_text": words, "keep_file_ids": keep},
                       files=[("files", file)] if file else [])


def mine(client, h, work: int) -> dict:
    return ok(client.get(f"{API}/assignments/{work}/submission/mine", headers=h)).json()


def give_back(client, h, sub: int, note=None):
    return client.post(f"{API}/submissions/{sub}/give-back", headers=h, json={"note": note})


def put_back(client, h, work: int, version: int):
    return client.post(f"{API}/assignments/{work}/submission/versions/{version}/restore", headers=h)


def add(client, h, w, title="Chapter 1", file=None, **data) -> dict:
    return ok(client.post(f"{API}/offerings/{w.it_n.id}/resources", headers=h, data={"title": title, **data},
                          files={"file": file} if file else None)).json()


def shown(client, h, w) -> list[str]:
    page = ok(client.get(f"{API}/offerings/{w.it_n.id}/resources", headers=h)).json()
    return [r["title"] for r in page["documents"] + page["links"]]


def on_disk() -> int:
    return sum(p.is_file() for p in get_settings().upload_dir.rglob("*"))


# ---------- 1.10: assignments, resources and replies can be reverted ----------
def _dq(client, h, w) -> tuple[int, int, int]:
    dq = make(client, h, w, kind="discussion", title="DQ 1")
    post = ok(answer(client, auth(client, "S001", "student"), dq, "My view")).json()["id"]
    s3 = auth(client, "S003", "student")
    ok(answer(client, s3, dq, "Another view"))
    return dq, post, ok(client.post(f"{API}/submissions/{post}/replies", headers=s3, json={"body": "I do not agree"})).json()["id"]


# name: (kind, title, what is there first, the action)
WORK = {
    "add an assignment": ("work", "Added the assignment Essay", None, lambda c, h, w, i: make(c, h, w)),
    "change it": ("work", "Changed the assignment New name", make,
                  lambda c, h, w, i: change(c, h, i, title="New name", max_marks=30, due_at="2027-01-28T10:00:00Z")),
    "change a question": ("work", "Changed the questions of Essay", make,
                          lambda c, h, w, i: change(c, h, i, questions=["What is a network?", "What is a switch?"])),
    "remove a question": ("work", "Changed the questions of Essay", make,
                          lambda c, h, w, i: change(c, h, i, questions=["And a router?"])),
    "add a question": ("work", "Changed the questions of Essay", make,
                       lambda c, h, w, i: change(c, h, i, questions=[*ESSAY["questions"], "And a hub?"])),
    "publish it": ("work", "Published the assignment Essay", lambda c, h, w: make(c, h, w, publish=False),
                   lambda c, h, w, i: c.post(f"{API}/assignments/{i}/publish", headers=h, json={"publish": True})),
    "hide it": ("work", "Hid DQ 1", lambda c, h, w: make(c, h, w, kind="discussion", title="DQ 1"),
                lambda c, h, w, i: c.post(f"{API}/assignments/{i}/publish", headers=h, json={"publish": False})),
    "delete it": ("work", "Deleted the assignment Essay", make,
                  lambda c, h, w, i: c.delete(f"{API}/assignments/{i}", headers=h)),
    "add a document": ("resources", "Added the resource Chapter 1", None, lambda c, h, w, i: add(c, h, w, file=PDF)),
    "change a link": ("resources", "Changed the resource Video", lambda c, h, w: add(c, h, w, url="example.com")["id"],
                      lambda c, h, w, i: c.put(f"{API}/resources/{i}", headers=h, json={"title": "Video", "url": "example.com/2"})),
    "remove a document": ("resources", "Deleted the resource Chapter 1", lambda c, h, w: add(c, h, w, file=PDF)["id"],
                          lambda c, h, w, i: c.delete(f"{API}/resources/{i}", headers=h)),
    "remove a reply": ("work", "Removed a reply of student S003 (S003) in DQ 1", lambda c, h, w: _dq(c, h, w)[2],
                       lambda c, h, w, i: c.delete(f"{API}/replies/{i}", headers=h)),
    "give work back": ("work", "Gave back the work of student S001 (S001) for DQ 1", lambda c, h, w: _dq(c, h, w)[1],
                       lambda c, h, w, i: give_back(c, h, i, "Wrong file")),
}


@pytest.mark.parametrize("case", WORK)
@pytest.mark.parametrize("who", ["teacher", "admin"])
def test_1_10_the_work_of_a_teacher_can_be_reverted(client, db, w, t1, admin_headers, case, who):
    kind, title, first, act = WORK[case]
    h = t1 if who == "teacher" else admin_headers
    thing = first(client, h, w) if first else None
    before = picture(db)
    r = act(client, h, w, thing)
    if not isinstance(r, int | dict):
        ok(r)
    after = picture(db)
    assert after != before
    c = last(client, h)
    assert (c["kind"], c["offering_id"], c["level"]) == (kind, w.it_n.id, who.capitalize())
    assert c["title"] == f"{title}: {CLASS}"
    page = detail(client, h, c["id"])
    assert page["can_revert"], page["why_not"]
    assert page["items"] and page["also"] == [] and picture(db) == after
    ok(revert(client, h, c["id"]))
    assert picture(db) == before
    ok(revert(client, h, last(client, h)["id"]))  # 1.14: a revert can be reverted
    assert picture(db) == after


def test_1_14_the_details_are_in_plain_words(client, w, t1):
    work = make(client, t1, w)
    ok(change(client, t1, work, kind="discussion", questions=["What is a LAN?"], end_at="2027-01-26T10:00:00Z"))
    items = detail(client, t1, last(client, t1)["id"])["items"]
    assert [(i["what"], i["label"], i["action"]) for i in items] == [
        ("Assignment or DQ", "Essay", "changed"), ("Question", "Essay, question 1", "changed"),
        ("Question", "Essay, question 2", "deleted")]
    fields = {f["name"]: (f["old"], f["new"]) for i in items for f in i["fields"] if i["action"] == "changed"}
    assert fields["Kind"] == ("Assignment", "DQ") and fields["Question"] == ("What is a network?", "What is a LAN?")
    assert fields["Closes"][1].startswith("26 Jan 2027, ") and "Week" not in fields

    add(client, t1, w, file=PDF)
    item = detail(client, t1, last(client, t1)["id"])["items"][0]
    assert {f["name"]: f["new"] for f in item["fields"]} == {"Title": "Chapter 1", "File": "Chapter 1.pdf"}


def test_1_14_saving_the_same_again_is_no_change(client, db, w, t1):
    work = make(client, t1, w)
    n = db.query(ChangeLog).count()
    ok(change(client, t1, work))
    db.rollback()
    assert db.query(ChangeLog).count() == n


def test_1_18_each_class_has_its_own_line(client, db, w, t1, admin_headers):
    """One document for two sections: the teacher takes it back in one of them."""
    from app.models import ClassOffering, TeacherAssignment

    other = ClassOffering(subject_id=w.it.id, section_id=w.sec_m.id, academic_session_id=w.current.id)
    db.add(other)
    db.flush()
    db.add(TeacherAssignment(class_offering_id=other.id, teacher_id=w.teacher1.id))
    db.commit()
    add(client, t1, w, file=PDF, also_in=str(other.id))
    lines = ok(client.get(f"{API}/changes", headers=t1)).json()[:2]
    assert {c["offering_id"] for c in lines} == {w.it_n.id, other.id} and {c["level"] for c in lines} == {"Teacher"}
    here = next(c for c in lines if c["offering_id"] == w.it_n.id)
    ok(revert(client, t1, here["id"]))
    assert shown(client, t1, w) == []
    db.rollback()
    assert db.scalars(select(Resource.class_offering_id)).all() == [other.id]
    assert db.scalar(select(StoredFile.unused_since)) is None  # the other section still has it


def test_1_27_a_teacher_can_not_revert_the_admin(client, w, t1, admin_headers):
    work = make(client, t1, w)
    ok(change(client, t1, work, title="Second"))
    by_teacher = last(client, t1)["id"]
    ok(change(client, admin_headers, work, title="Third"))
    page = detail(client, t1, last(client, t1)["id"])
    assert not page["can_revert"] and "did this as Admin" in page["why_not"]
    page = detail(client, t1, by_teacher)  # and not past it, with an older change
    assert not page["can_revert"] and "so it stays" in page["why_not"]
    assert detail(client, admin_headers, by_teacher)["can_revert"]


def test_1_26_a_head_gives_work_back_but_does_not_revert_assignments(client, db, w, t1):
    head(db, w.teacher2, w.bit)
    h = auth(client, "T002", "teacher")
    work = make(client, t1, w)
    page = detail(client, h, last(client, h)["id"])
    assert not page["can_revert"] and "Only the teacher of the class" in page["why_not"]
    ok(give_back(client, h, hand_in(client, w, work)))


def test_1_19_after_the_session_only_the_admin(client, db, w, t1, admin_headers):
    make(client, t1, w)
    c = last(client, t1)["id"]
    w.current.status = "completed"
    db.merge(w.current)
    db.commit()
    assert "only the admin" in detail(client, t1, c)["why_not"]
    assert detail(client, admin_headers, c)["can_revert"]


# ---------- 1.16: what stops a revert ----------
def test_1_16_students_have_answered_by_now(client, w, t1, s1):
    work = make(client, t1, w, publish=False)
    added = last(client, t1)["id"]
    ok(change(client, t1, work, kind="discussion"))
    other_kind = last(client, t1)["id"]
    ok(client.post(f"{API}/assignments/{work}/publish", headers=t1, json={"publish": True}))
    published = last(client, t1)["id"]
    ok(answer(client, s1, work))
    for c, words in ((added, "can’t be deleted"), (other_kind, "between assignment and DQ"), (published, "back to draft")):
        page = detail(client, t1, c)
        assert not page["can_revert"] and words in page["why_not"], page["why_not"]
        assert revert(client, t1, c).status_code == 409


def test_1_16_a_mark_is_higher_than_the_old_full_marks(client, w, t1, s1):
    work = make(client, t1, w, max_marks=10)
    ok(change(client, t1, work, max_marks=20))
    c = last(client, t1)["id"]
    ok(grade(client, t1, ok(answer(client, s1, work)).json()["id"], 15))
    assert "has a mark of 15" in detail(client, t1, c)["why_not"]


def test_1_16_the_session_is_shorter_now(client, db, w, t1):
    work = make(client, t1, w, week_no=8)
    ok(client.delete(f"{API}/assignments/{work}", headers=t1))
    db.execute(text("UPDATE academic_sessions SET weeks = 7 WHERE id = :i"), {"i": w.current.id})
    db.commit()
    assert "only 7 weeks" in detail(client, t1, last(client, t1)["id"])["why_not"]


def test_1_16_the_questions_were_changed_again(client, w, t1):
    work = make(client, t1, w)
    ok(change(client, t1, work, questions=["What is a network?"]))
    c = last(client, t1)["id"]
    ok(change(client, t1, work, questions=["What is a network?", "Something new"]))
    assert "questions were changed again" in detail(client, t1, c)["why_not"]
    ok(revert(client, t1, last(client, t1)["id"]))
    ok(revert(client, t1, c))
    assert ok(client.get(f"{API}/assignments/{work}", headers=t1)).json()["questions"] == ESSAY["questions"]


# ---------- 1.15: deleted files are kept, then removed for good ----------
def test_1_15_a_removed_document_comes_back_with_its_file(client, db, w, t1, s1):
    doc = add(client, t1, w, file=PDF)
    url = f"{API}/files/{doc['file']['id']}"
    ok(client.delete(f"{API}/resources/{doc['id']}", headers=t1))
    assert shown(client, s1, w) == [] and client.get(url, headers=s1).status_code == 403
    db.rollback()
    assert db.get(StoredFile, doc["file"]["id"]).unused_since is not None and on_disk() == 1
    ok(revert(client, t1, last(client, t1)["id"]))
    assert client.get(url, headers=s1).content == PDF[1]
    db.rollback()
    assert db.get(StoredFile, doc["file"]["id"]).unused_since is None


def _age(db, days: int) -> None:
    db.rollback()
    db.execute(text("UPDATE files SET unused_since = :t WHERE unused_since IS NOT NULL"), {"t": utcnow() - timedelta(days=days)})
    db.execute(text("UPDATE submission_versions SET replaced_at = :t"), {"t": utcnow() - timedelta(days=days)})
    db.commit()


def test_1_15_after_365_days_the_file_is_gone_for_good(client, db, w, t1, admin_headers):
    kept, gone = add(client, t1, w, title="Kept", file=PDF), add(client, t1, w, title="Gone", file=PDF)
    ok(client.delete(f"{API}/resources/{gone['id']}", headers=t1))
    _age(db, 364)
    assert files.forget_old(db) == 0 and on_disk() == 2
    _age(db, 366)
    assert files.forget_old(db) == 1 and on_disk() == 1
    page = detail(client, t1, last(client, t1)["id"])
    assert not page["can_revert"] and "kept for 365 days" in page["why_not"]
    assert ok(client.get(f"{API}/files/{kept['file']['id']}", headers=t1)).content == PDF[1]


def test_1_15_the_admin_chooses_how_long(client, db, w, t1, admin_headers):
    doc = add(client, t1, w, file=PDF)
    ok(client.delete(f"{API}/resources/{doc['id']}", headers=t1))
    for days, code in ((29, 422), (3651, 422), (30, 200)):
        assert client.put(f"{API}/admin/settings", headers=admin_headers, json={"keep_deleted_days": days}).status_code == code
    _age(db, 31)
    assert files.forget_old(db) == 1


def test_1_15_a_file_in_use_is_never_deleted(client, db, w, t1, s1):
    """Even if it was marked by mistake."""
    add(client, t1, w, file=PDF)
    ok(answer(client, s1, make(client, t1, w), file=PDF))
    ok(client.post(f"{API}/offerings/{w.it_n.id}/messages", headers=t1, files={"file": PDF}))
    ok(client.put(f"{API}/me/photo", headers=s1, files={"file": ("me.jpg", jpeg(), "image/jpeg")}))
    db.execute(text("UPDATE files SET unused_since = '2020-01-01'"))
    db.commit()
    assert files.forget_old(db) == 0 and on_disk() == 4


def test_1_10_a_photo_comes_back(client, db, w, s1, admin_headers, boss):
    ok(client.put(f"{API}/me/photo", headers=s1, files={"file": ("me.jpg", jpeg(), "image/jpeg")}))
    url = f"{API}/users/{w.student1.id}/photo"
    first = ok(client.get(url, headers=admin_headers)).content
    ok(client.delete(f"{API}/admin/users/{w.student1.id}/photo", headers=admin_headers))
    assert client.get(url, headers=admin_headers).status_code == 404
    c = last(client, admin_headers)
    assert c["title"] == "Removed the photo of student S001 (S001)" and c["kind"] == "people"
    assert detail(client, admin_headers, c["id"])["items"][0]["fields"] == [{"name": "Photo", "old": "A photo", "new": "–"}]
    ok(revert(client, admin_headers, c["id"]))
    assert ok(client.get(url, headers=admin_headers)).content == first
    # a new photo of the student: the founder sees it, and the old one is kept
    ok(client.put(f"{API}/me/photo", headers=s1, files={"file": ("me.jpg", jpeg(color=(0, 0, 200)), "image/jpeg")}))
    page = detail(client, boss, last(client, boss)["id"])
    assert page["items"][0]["fields"] == [{"name": "Photo", "old": "The old photo", "new": "A new photo"}]


# ---------- 1.10: earlier versions of handed-in work ----------
def test_1_10_a_student_puts_an_earlier_version_back(client, db, w, t1, s1, s3):
    work = make(client, t1, w)
    one = ok(answer(client, s1, work, "First", PDF)).json()
    assert one["can_change"] and one["versions"] == []
    ok(answer(client, s1, work, "Second"))
    now = mine(client, s1, work)
    assert (now["answer_text"], now["files"]) == ("Second", [])
    old = now["versions"][0]
    assert (old["answer_text"], [f["name"] for f in old["files"]]) == ("First", ["Chapter 1.pdf"])
    file_id = old["files"][0]["id"]
    # only the student sees it: not the teacher, not a classmate
    seen = ok(client.get(f"{API}/submissions/{one['id']}", headers=t1)).json()
    assert seen["versions"] == [] and client.get(f"{API}/files/{file_id}", headers=t1).status_code == 403
    assert put_back(client, s3, work, old["id"]).status_code == 404
    assert put_back(client, t1, work, old["id"]).status_code == 403

    back = ok(put_back(client, s1, work, old["id"])).json()
    assert (back["answer_text"], back["files"][0]["id"]) == ("First", file_id)
    assert [v["answer_text"] for v in back["versions"]] == ["Second"]  # and nothing is lost
    assert ok(client.get(f"{API}/files/{file_id}", headers=t1)).content == PDF[1]
    db.rollback()
    assert db.get(StoredFile, file_id).unused_since is None
    assert put_back(client, s1, work, old["id"]).status_code == 404  # it is the present one now


def test_handing_in_the_same_again_makes_no_version(client, w, t1, s1):
    work = make(client, t1, w)
    file_id = ok(answer(client, s1, work, "Same", PDF)).json()["files"][0]["id"]
    assert ok(answer(client, s1, work, "Same", keep=str(file_id))).json()["versions"] == []


@pytest.mark.parametrize("closed", ["marked", "due", "session"])
def test_1_10_only_as_long_as_the_answer_can_be_changed(client, db, w, t1, s1, monkeypatch, closed):
    work = make(client, t1, w)
    ok(answer(client, s1, work, "First"))
    ok(answer(client, s1, work, "Second"))
    version = mine(client, s1, work)["versions"][0]["id"]
    if closed == "marked":
        ok(grade(client, t1, mine(client, s1, work)["id"], 12))
    if closed == "due":
        clock(monkeypatch, 25, 11)
    if closed == "session":
        db.execute(text("UPDATE academic_sessions SET status = 'completed' WHERE id = :i"), {"i": w.current.id})
        db.commit()
    assert put_back(client, s1, work, version).status_code in (403, 409)
    assert mine(client, s1, work)["can_change"] is False and mine(client, s1, work)["answer_text"] == "Second"


def test_1_15_old_versions_go_after_365_days(client, db, w, t1, s1):
    work = make(client, t1, w)
    ok(answer(client, s1, work, "First", PDF))
    ok(answer(client, s1, work, "Second"))
    _age(db, 366)
    assert files.forget_old(db) == 1 and on_disk() == 0
    assert mine(client, s1, work)["versions"] == [] and db.query(SubmissionVersion).count() == 0


# ---------- giving work back ----------
def test_1_10_the_teacher_gives_work_back_after_the_end_date(client, db, w, t1, s1, s3, monkeypatch):
    work = make(client, t1, w)
    clock(monkeypatch, 26, 9)  # one day late
    sub = ok(answer(client, s1, work, "Wrong file", PDF)).json()["id"]
    clock(monkeypatch, 29, 9)  # after the end date (28 Jan): closed for everybody
    assert answer(client, s1, work, "Again").status_code == 403
    ok(give_back(client, t1, sub, " This is the wrong file "))
    got = mine(client, s1, work)
    assert got["can_change"] and got["result"]["returned"] and got["result"]["return_note"] == "This is the wrong file"
    assert got["answer_text"] == "Wrong file"  # it stays until the student hands in again
    assert ok(client.get(f"{API}/assignments/{work}", headers=s1)).json()["open"] is True
    assert ok(client.get(f"{API}/assignments/{work}", headers=s3)).json()["open"] is False
    assert answer(client, s3, work).status_code == 403  # only this one student
    assert [x["assignment_id"] for x in ok(client.get(f"{API}/me/home", headers=s1)).json()["work"]] == [work]
    told = db.scalars(select(Notification).where(Notification.user_id == w.student1.id).order_by(Notification.id.desc())).first()
    assert told.title == "Hand in again: Essay" and "wrong file" not in told.body

    again = ok(answer(client, s1, work, "The right one")).json()
    assert again["result"]["late_days"] == 4 and not again["result"]["returned"] and not again["can_change"]
    assert [v["answer_text"] for v in again["versions"]] == ["Wrong file"]
    assert answer(client, s1, work, "And again").status_code == 403


def test_1_10_giving_marked_work_back_takes_the_mark_away(client, db, w, t1, s1):
    work = make(client, t1, w)
    sub = ok(answer(client, s1, work)).json()["id"]
    ok(grade(client, t1, sub, 3, feedback="This is not the essay"))
    ok(give_back(client, t1, sub))
    assert mine(client, s1, work)["result"]["marks"] is None and mine(client, s1, work)["result"]["feedback"] is None
    assert give_back(client, t1, sub).status_code == 409  # once is enough
    # reverted: the mark is there again and the work is closed
    ok(revert(client, t1, last(client, t1)["id"]))
    got = mine(client, s1, work)
    assert (got["result"]["marks"], got["result"]["feedback"], got["can_change"]) == (3, "This is not the essay", False)
    # marking closes it too
    ok(give_back(client, t1, sub))
    ok(grade(client, t1, sub, 5))
    assert not mine(client, s1, work)["result"]["returned"] and answer(client, s1, work, "New").status_code == 409


def test_1_16_an_old_mark_never_lands_on_new_work(client, w, t1, s1):
    work = make(client, t1, w)
    sub = ok(answer(client, s1, work)).json()["id"]
    ok(grade(client, t1, sub, 5))
    ok(grade(client, t1, sub, 3))
    second = last(client, t1)["id"]
    ok(give_back(client, t1, sub))
    given_back = last(client, t1)["id"]
    ok(answer(client, s1, work, "New work"))
    for c in (second, given_back):
        page = detail(client, t1, c)
        assert not page["can_revert"] and "handed in again" in page["why_not"]
        assert revert(client, t1, c).status_code == 409
    ok(grade(client, t1, sub, 18))  # the mark of the new work can be reverted as always
    ok(revert(client, t1, last(client, t1)["id"]))


def test_who_may_give_work_back(client, db, w, t1, s1, admin_headers):
    work = make(client, t1, w)
    sub = ok(answer(client, s1, work)).json()["id"]
    for h in (s1, auth(client, "T002", "teacher"), auth(client, "S002", "student")):
        assert give_back(client, h, sub).status_code == 403
    assert give_back(client, t1, sub, "x" * 501).status_code == 422
    # 1.27: what the admin marked stays
    ok(grade(client, admin_headers, sub, 9))
    assert give_back(client, t1, sub).status_code == 403
    ok(give_back(client, admin_headers, sub))
    # a mark for work that came from outside: nothing to give back
    ok(outside(client, t1, w, work, 11))
    db.rollback()
    other = db.scalar(select(Submission.id).where(Submission.outside_app.is_(True)))
    assert give_back(client, t1, other).status_code == 409
    db.execute(text("UPDATE academic_sessions SET status = 'completed' WHERE id = :i"), {"i": w.current.id})
    db.commit()
    assert give_back(client, admin_headers, sub).status_code == 409


# ---------- replies in a DQ ----------
def test_1_10_a_student_puts_their_own_reply_back(client, db, w, t1, s1, s3):
    dq, post, reply = _dq(client, t1, w)

    def replies(h) -> list[tuple]:
        posts = ok(client.get(f"{API}/assignments/{dq}/discussion", headers=h)).json()
        return [(r["body"], r["removed"]) for r in next(p for p in posts if p["id"] == post)["replies"]]

    n = db.query(ChangeLog).count()
    ok(client.delete(f"{API}/replies/{reply}", headers=s3))
    assert replies(s3) == [("I do not agree", True)] and replies(s1) == replies(t1) == []
    for h in (s1, t1):
        assert client.post(f"{API}/replies/{reply}/restore", headers=h).status_code == 403
    ok(client.post(f"{API}/replies/{reply}/restore", headers=s3))
    assert replies(s1) == [("I do not agree", False)]
    db.rollback()
    assert db.query(ChangeLog).count() == n  # students' own work is not the business of the history
    # the teacher removed it: the student can't put it back, the teacher can
    ok(client.delete(f"{API}/replies/{reply}", headers=t1))
    assert replies(s3) == [] and client.post(f"{API}/replies/{reply}/restore", headers=s3).status_code == 403
    ok(client.post(f"{API}/replies/{reply}/restore", headers=t1))
    assert replies(s3) == [("I do not agree", False)]


def test_a_closed_dq_stays_as_it_is(client, w, t1, s3, monkeypatch):
    _, _, reply = _dq(client, t1, w)
    ok(client.delete(f"{API}/replies/{reply}", headers=s3))
    clock(monkeypatch, 29, 9)
    assert client.post(f"{API}/replies/{reply}/restore", headers=s3).status_code == 403


# ---------- 1.28: chat like WhatsApp ----------
def test_1_28_remove_for_me(client, w, t1, s1, s3):
    url = f"{API}/offerings/{w.it_n.id}/messages"
    first, second = (ok(client.post(url, headers=t1, data={"body": b})).json()["id"] for b in ("One", "Two"))

    def chat(h) -> list[str]:
        return [m["body"] for m in ok(client.get(url, headers=h)).json()["messages"]]

    def row(h) -> tuple:
        c = next(c for c in ok(client.get(f"{API}/announcements", headers=h)).json() if c["offering"]["id"] == w.it_n.id)
        return c["unread"], c["last_message"] and c["last_message"]["preview"]

    assert row(s1) == (2, "Two")
    for _ in range(2):  # twice does no harm
        ok(client.delete(f"{API}/messages/{second}", headers=s1, params={"for_me": True}))
    assert chat(s1) == ["One"] and row(s1) == (1, "One")
    assert chat(s3) == chat(t1) == ["One", "Two"] and row(s3) == (2, "Two")
    ok(client.delete(f"{API}/messages/{first}", headers=s1, params={"for_me": True}))
    assert chat(s1) == [] and row(s1) == (0, None)
    assert client.delete(f"{API}/messages/{first}", headers=auth(client, "S002", "student"),
                         params={"for_me": True}).status_code == 403


def test_1_28_also_the_line_message_removed_and_in_an_old_session(client, db, w, t1, s1):
    url = f"{API}/offerings/{w.it_n.id}/messages"
    message = ok(client.post(url, headers=t1, data={"body": "One"})).json()["id"]
    ok(client.delete(f"{API}/messages/{message}", headers=t1))
    assert ok(client.get(url, headers=s1)).json()["messages"][0]["removed"] is True
    db.execute(text("UPDATE academic_sessions SET status = 'completed' WHERE id = :i"), {"i": w.current.id})
    db.commit()
    ok(client.delete(f"{API}/messages/{message}", headers=s1, params={"for_me": True}))
    assert ok(client.get(url, headers=s1)).json()["messages"] == []


def test_1_28_a_removed_message_is_not_in_the_history_and_its_file_goes_later(client, db, w, t1, s1):
    url = f"{API}/offerings/{w.it_n.id}/messages"
    n = db.query(ChangeLog).count()
    m = ok(client.post(url, headers=t1, files={"file": PDF})).json()
    ok(client.delete(f"{API}/messages/{m['id']}", headers=t1))
    db.rollback()
    assert db.query(ChangeLog).count() == n
    assert client.get(f"{API}/files/{m['file']['id']}", headers=s1).status_code == 403
    _age(db, 366)
    assert files.forget_old(db) == 1 and on_disk() == 0
    assert ok(client.get(url, headers=s1)).json()["messages"][0]["removed"] is True


def test_the_server_deletes_old_files_by_itself(client, db, w, t1, session_factory, monkeypatch):
    from scripts import send_reminders

    doc = add(client, t1, w, file=PDF)
    ok(client.delete(f"{API}/resources/{doc['id']}", headers=t1))
    _age(db, 366)
    monkeypatch.setattr(send_reminders, "SessionLocal", session_factory)
    send_reminders.run_once()
    assert on_disk() == 0

"""Stage 14 part 1: the papers of an applicant, accept and refuse. The papers are private."""
from datetime import timedelta

import pytest

from app.core.config import get_settings
from app.core.database import utcnow
from app.models import Applicant, ApplicantDocument, StoredFile, UserLevel
from app.services import files
from tests.conftest import auth, make_user
from tests.test_access_levels import boss, founder, web  # noqa: F401  (fixtures)
from tests.test_changes import ADMIN, API, last, ok, revert
from tests.test_inquiries import ask, day, do, ram, sarita  # noqa: F401  (fixtures)
from tests.test_previews import pdf

AP = f"{API}/applications"
PAPERS = ["Citizenship copy", "Class 12 marksheet", "Character certificate", "Passport size photo"]


@pytest.fixture(autouse=True)
def folder(monkeypatch, tmp_path):
    monkeypatch.setattr(get_settings(), "upload_dir", tmp_path)
    return tmp_path


def come(client, h, world, name="Bikash Lama", phone="9841000222", **more) -> dict:
    return ok(client.post(AP, headers=h, json={"full_name": name, "phone": phone, "program_id": world.bit.id, **more})).json()


def act(client, h, a, what="", method="POST", **body):
    return client.request(method, f"{AP}/{a['id']}/{what}".rstrip("/"), headers=h, json=body)


def upload(client, h, a, kind_id, name="card.pdf", content=None):
    return client.post(f"{AP}/{a['id']}/documents", headers=h, data={"kind_id": kind_id}, files={"file": (name, content or pdf())})


def get(client, h, a) -> dict:
    return ok(client.get(f"{AP}/{a['id']}", headers=h)).json()


def all_right(client, h, a) -> dict:
    """Every paper is there and ticked."""
    for p in get(client, h, a)["papers"]:
        if not p["files"]:
            ok(upload(client, h, a, p["kind_id"], f"{p['kind_id']}.pdf"))
    for p in get(client, h, a)["papers"]:
        for f in p["files"]:
            ok(act(client, h, a, f"documents/{f['id']}", "PUT", right=True))
    return get(client, h, a)


def accepted(client, h, world, name="Bikash Lama", phone="9841000222", **more) -> dict:
    a = come(client, h, world, name, phone, **more)
    all_right(client, h, a)
    return ok(act(client, h, a, "accept")).json()


def change(client, h, a, **more):
    now = get(client, h, a)
    return client.put(f"{AP}/{a['id']}", headers=h, json={k: now[k] for k in ("full_name", "program_id", "academic_session_id", "wish")} | more)


def rows(client, h, show="waiting", **choose) -> dict:
    r = ok(client.get(AP, headers=h, params={"show": show, **choose}))
    assert r.headers["X-Total-Count"] == str(r.json()["total"])
    return {x["full_name"]: (x["missing"], x["unchecked"], x["papers_asked"]) for x in r.json()["applications"]}


def test_the_list_says_what_is_missing(client, world, ram):  # noqa: F811
    a = come(client, ram, world)
    assert [p["name"] for p in a["papers"]] == PAPERS and all(p["needed"] and not p["files"] for p in a["papers"])
    assert rows(client, ram) == {"Bikash Lama": (4, 0, False)}
    ok(upload(client, ram, a, a["papers"][0]["kind_id"]))
    assert rows(client, ram) == {"Bikash Lama": (3, 1, False)}
    ok(act(client, ram, a, "papers-asked", asked=True))
    assert rows(client, ram) == {"Bikash Lama": (3, 1, True)}
    ok(act(client, ram, a, "papers-asked", asked=False))  # the way back
    all_right(client, ram, a)
    assert rows(client, ram) == {"Bikash Lama": (0, 0, False)}


def test_accept_opens_when_every_paper_is_ticked(client, world, ram):  # noqa: F811
    a = come(client, ram, world)
    r = act(client, ram, a, "accept")
    assert r.status_code == 409 and r.json()["detail"] == f"Not checked yet: {', '.join(PAPERS)}"
    kind = a["papers"][0]["kind_id"]
    all_right(client, ram, a)
    two = ok(upload(client, ram, a, kind, "back side.jpg", _photo())).json()  # the second side is not checked
    assert not two["papers"][0]["right"] and act(client, ram, a, "accept").json()["detail"] == "Not checked yet: Citizenship copy"
    second = two["papers"][0]["files"][1]
    x = ok(act(client, ram, a, f"documents/{second['id']}", "PUT", right=True)).json()
    assert x["papers"][0]["files"][1]["checked_by"] == "Ram Admission"
    x = ok(act(client, ram, a, "accept")).json()
    assert (x["status"], x["answered_by"]) == ("accepted", "Ram Admission")
    assert rows(client, ram) == {} and list(rows(client, ram, "accepted")) == ["Bikash Lama"]
    for closed in ("accept", "papers-asked"):
        assert act(client, ram, a, closed, asked=True).status_code == 409
    assert upload(client, ram, a, kind).status_code == 409


def _photo() -> bytes:
    from io import BytesIO

    from PIL import Image
    out = BytesIO()
    Image.new("RGB", (30, 20), "blue").save(out, "JPEG")
    return out.getvalue()


def test_only_a_pdf_or_a_photo(client, world, ram):  # noqa: F811
    a = come(client, ram, world)
    kind = a["papers"][0]["kind_id"]
    assert upload(client, ram, a, kind, "card.docx", b"PK").status_code == 422
    assert upload(client, ram, a, kind, "card.pdf", b"not a pdf").status_code in (415, 422)
    assert upload(client, ram, a, 999).status_code == 409
    for i in range(6):
        ok(upload(client, ram, a, kind, f"{i}.pdf"))
    assert "at most 6" in upload(client, ram, a, kind).json()["detail"]


def test_a_removed_file_can_come_back(client, db, world, ram, folder):  # noqa: F811
    a = come(client, ram, world)
    a = ok(upload(client, ram, a, a["papers"][0]["kind_id"])).json()
    f = a["papers"][0]["files"][0]["id"]
    ok(act(client, ram, a, f"documents/{f}", "PUT", right=True))
    a = ok(act(client, ram, a, f"documents/{f}", "DELETE")).json()
    assert a["papers"][0]["files"] == [] and [x["id"] for x in a["removed"]] == [f] and a["removed_from"] == {str(f): "Citizenship copy"}
    a = ok(act(client, ram, a, f"documents/{f}/put-back")).json()
    assert a["removed"] == [] and a["papers"][0]["files"][0]["right"] is False  # look at it again
    assert act(client, ram, a, f"documents/{f}/put-back").status_code == 404
    ok(act(client, ram, a, f"documents/{f}", "DELETE"))
    _later(db)
    a = get(client, ram, a)
    assert a["removed"] == [] and not [p for p in folder.rglob("*") if p.is_file()]  # deleted for good


def _later(db):
    """After the days that deleted files are kept."""
    db.rollback()
    for f in db.query(StoredFile):
        if f.unused_since is not None:
            f.unused_since = utcnow() - timedelta(days=400)
    db.commit()
    files.forget_old(db)
    db.commit()


def test_the_papers_of_a_refused_person_are_deleted_later(client, db, world, ram, folder):  # noqa: F811
    a, b = come(client, ram, world), come(client, ram, world, "Stays", "9841000333")
    for x in (a, b):
        ok(upload(client, ram, x, x["papers"][0]["kind_id"]))
    assert act(client, ram, a, "refuse", reason=" ").status_code == 422
    a = ok(act(client, ram, a, "refuse", reason="The marks are too low")).json()
    assert (a["status"], a["answer"]) == ("refused", "The marks are too low") and len(a["papers"][0]["files"]) == 1  # not yet
    a = ok(act(client, ram, a, "undo", reason="Wrong person")).json()
    assert (a["status"], a["answer"]) == ("applied", "Wrong person")
    _later(db)
    assert len(get(client, ram, a)["papers"][0]["files"]) == 1  # taken back in time: nothing is lost
    ok(act(client, ram, a, "refuse", reason="Yes, too low"))
    _later(db)
    assert get(client, ram, a)["papers"][0]["files"] == [] and len(get(client, ram, b)["papers"][0]["files"]) == 1
    assert len([p for p in folder.rglob("*") if p.is_file()]) == 1


def test_undo_an_answer(client, world, ram):  # noqa: F811
    a = accepted(client, ram, world)
    assert act(client, ram, a, "undo", reason="").status_code == 422
    a = ok(act(client, ram, a, "undo", reason="One paper was wrong")).json()
    assert a["status"] == "applied" and all(p["right"] for p in a["papers"])
    assert act(client, ram, a, "undo", reason="again").status_code == 409


def test_the_details_use_the_form_of_a_student(client, db, world, ram, sarita):  # noqa: F811
    q = ok(ask(client, sarita, world, gender="Female", province="Bagmati", district="Kathmandu")).json()
    ok(do(client, sarita, q, "send"))
    fields = {f["key"]: f["value"] for g in get(client, ram, q)["details"] for f in g["fields"]}
    assert (fields["phone"], fields["gender"], fields["permanent_province"], fields["permanent_district"]) == ("9841000111", "Female", "Bagmati", "Kathmandu")
    assert fields.keys() == {f["key"] for g in ok(client.get(f"{ADMIN}/student-details", headers=auth(client, "admin1", "admin"))).json() for f in g["fields"]}
    x = ok(change(client, ram, q, details={"date_of_birth": "2008-05-14", "guardian_name": "Hari Rai", "permanent_district": "Lalitpur",
                                           "first_name": "Asha", "middle_name": "Devi", "last_name": "Rai"})).json()
    fields = {f["key"]: f["value"] for g in x["details"] for f in g["fields"]}
    assert (x["full_name"], fields["date_of_birth"], fields["guardian_name"], fields["permanent_district"]) == ("Asha Devi Rai", "2008-05-14", "Hari Rai", "Lalitpur")
    db.rollback()
    assert db.get(Applicant, q["id"]).district == "Lalitpur"  # the same field, not a second one
    assert change(client, ram, q, details={"date_of_birth": "yesterday"}).status_code == 422
    assert change(client, ram, q, details={"permanent_district": "Kaski"}).status_code == 422  # Kaski is in Gandaki
    assert change(client, ram, q, details={"phone": ""}).status_code == 422
    assert change(client, ram, q, details={"shoe_size": "44"}).status_code == 422
    x = ok(change(client, ram, q, details={"guardian_name": None}, academic_session_id=world.planned.id, program_id=world.mba.id)).json()
    assert (x["program"], x["session"]) == ("MBA", "Mar-Apr 2027")


def test_somebody_who_came_directly(client, world, ram, sarita):  # noqa: F811
    ok(ask(client, sarita, world))
    r = client.post(AP, headers=ram, json={"full_name": "Sister", "phone": "9841000111", "program_id": world.bit.id})
    assert r.status_code == 409 and "Asha Rai" in r.json()["detail"]
    a = come(client, ram, world, "Sister", "9841000111", same_phone_ok=True)
    assert a["direct"] and a["can_delete"]
    assert act(client, ram, a, method="DELETE").status_code == 204
    b = come(client, ram, world)
    ok(upload(client, ram, b, b["papers"][0]["kind_id"]))
    assert act(client, ram, b, method="DELETE").status_code == 409  # there is work in it


def test_nobody_else_opens_a_paper(client, db, world, ram, sarita, boss, folder):  # noqa: F811
    a = come(client, ram, world)
    a = ok(upload(client, ram, a, a["papers"][0]["kind_id"], "citizenship.pdf")).json()
    url = f"{AP}/{a['id']}/documents/{a['papers'][0]['files'][0]['id']}/file"
    r = client.get(url, headers=ram)
    assert r.status_code == 200 and r.content.startswith(b"%PDF") and "citizenship.pdf" in r.headers["content-disposition"]
    assert client.get(url, headers=boss).status_code == 200
    admin = auth(client, "admin1", "admin")
    for h in (admin, sarita, auth(client, "T001", "teacher"), auth(client, "S001", "student")):
        assert client.get(url, headers=h).status_code == 403
    db.rollback()
    file_id = db.get(ApplicantDocument, a["papers"][0]["files"][0]["id"]).file_id
    for h in (admin, ram, boss, sarita):  # the address of all other files does not know it
        for path in (f"/files/{file_id}", f"/files/{file_id}/preview"):
            assert client.get(API + path, headers=h).status_code == 404
    other = come(client, ram, world, "Other", "9841000444")
    assert client.get(url.replace(f"/{a['id']}/", f"/{other['id']}/"), headers=ram).status_code == 404
    level = db.get(UserLevel, (_id(db, "D1"), "admission"))  # who left the department does not open it any more
    db.delete(level)
    db.commit()
    assert client.get(url, headers=ram).status_code == 403


def _id(db, login_id) -> int:
    from sqlalchemy import select

    from app.models import User
    return db.scalar(select(User.id).where(User.login_id == login_id))


def test_the_founder_only_looks_unless_they_take_the_level(client, db, world, ram, boss):  # noqa: F811
    a = come(client, ram, world)
    assert get(client, boss, a)["full_name"] == "Bikash Lama"
    for r in (act(client, boss, a, "refuse", reason="x"), upload(client, boss, a, a["papers"][0]["kind_id"]), act(client, boss, a, method="DELETE")):
        assert r.status_code == 403 and r.json()["detail"] == "You can only look here"
    make_user(db, "staff", "F9", levels=("founder", "admission"))
    ok(act(client, web(client, "F9"), a, "refuse", reason="x"))


# ---------- the list of papers in College settings ----------
def kinds(client, h):
    return ok(client.get(f"{ADMIN}/document-kinds", headers=h)).json()


def save(client, h, *wanted):
    return client.put(f"{ADMIN}/document-kinds", headers=h, json={"kinds": list(wanted)})


def test_the_admin_changes_the_list(client, world, ram, admin_headers):  # noqa: F811
    old = kinds(client, admin_headers)
    assert [k["name"] for k in old] == PAPERS
    a = come(client, ram, world)
    ok(upload(client, ram, a, old[0]["id"]))
    new = ok(save(client, admin_headers, old[1], {"id": old[3]["id"], "name": "Photo"}, {"name": "Migration certificate"})).json()
    assert [k["name"] for k in new] == ["Class 12 marksheet", "Photo", "Migration certificate"]
    x = get(client, ram, a)
    assert [(p["name"], p["needed"], len(p["files"])) for p in x["papers"]] == [
        ("Class 12 marksheet", True, 0), ("Photo", True, 0), ("Migration certificate", True, 0), ("Citizenship copy", False, 1)]  # the file stays
    assert rows(client, ram) == {"Bikash Lama": (3, 0, False)}
    back = ok(save(client, admin_headers, {"name": "citizenship copy"}, *new)).json()
    assert back[0]["id"] == old[0]["id"]  # the same one again, with its files
    assert save(client, admin_headers, {"name": "Photo"}, {"name": "PHOTO"}).status_code == 422
    assert save(client, admin_headers, {"id": 9999, "name": "Photo"}).status_code == 409
    assert last(client, admin_headers)["title"] == "Changed the documents that an application needs"
    ok(save(client, admin_headers))  # an empty list: nothing is asked
    assert ok(act(client, ram, come(client, ram, world, "Nothing", "9841000777"), "accept")).json()["status"] == "accepted"


# ---------- the change history ----------
def test_answers_are_in_the_change_history(client, db, world, ram, boss):  # noqa: F811
    a = accepted(client, ram, world)
    c = last(client, boss)
    assert c["title"] == "Accepted Bikash Lama"
    ok(revert(client, boss, c["id"]))
    assert get(client, ram, a)["status"] == "applied"
    ok(act(client, ram, a, "refuse", reason="Too late"))
    c = last(client, boss)
    assert (c["title"], c["reason"]) == ("Refused Bikash Lama", "Too late")
    ok(act(client, ram, a, "undo", reason="In time after all"))
    assert last(client, boss)["title"] == "Took back the answer to Bikash Lama"
    r = revert(client, boss, c["id"])  # the refusal is gone already
    assert r.status_code == 409


def test_a_revert_never_leaves_an_accepted_person_without_papers(client, world, ram, boss):  # noqa: F811
    a = come(client, ram, world)
    ok(upload(client, ram, a, a["papers"][0]["kind_id"]))
    added = last(client, boss)
    assert added["title"] == "Added a document of Bikash Lama: Citizenship copy"
    all_right(client, ram, a)
    ok(act(client, ram, a, "accept"))
    r = revert(client, boss, added["id"])
    assert r.status_code == 409 and "accepted with these papers" in r.json()["detail"]


def test_a_revert_does_not_send_a_started_application_back(client, world, ram, sarita, boss):  # noqa: F811
    q = ok(ask(client, sarita, world)).json()
    ok(do(client, sarita, q, "send"))
    sent = last(client, boss)
    ok(upload(client, ram, q, get(client, ram, q)["papers"][0]["kind_id"]))
    r = revert(client, boss, sent["id"])
    assert r.status_code == 409 and "Admission has worked" in r.json()["detail"]

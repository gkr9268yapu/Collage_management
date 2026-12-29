"""Student records of Level 2 (Stage 13, part 2): everybody's record to read, nothing to change, and the lists behind the
numbers of Reports have exactly that many names."""
from datetime import date, datetime

import pytest

from app.models import AttendanceRecord, AttendanceSheet, Enrollment, UserLevel
from tests.conftest import auth, make_user
from tests.test_access_levels import boss, founder, manager, web  # noqa: F401  (fixtures)
from tests.test_reports import details, leaves, numbers

API = "/api/v1"


@pytest.fixture
def reader(client, db, world):
    make_user(db, "staff", "L2", levels=("records",), full_name="Rabi Records")
    return web(client, "L2")


def ask(client, h, **find):
    r = client.get(f"{API}/records/students", headers=h, params=find)
    assert r.status_code == 200, r.text
    return r


def names(client, h, **find) -> list[str]:
    return [x["student_no"] for x in ask(client, h, **find).json()]


def total(client, h, **find) -> int:
    return int(ask(client, h, limit=1, **find).headers["X-Total-Count"])


def test_the_list_search_and_filters(client, db, world, reader):
    w = world
    details(db, w.student1, permanent_province="Koshi", permanent_district="Morang", gender="Female")
    details(db, w.student2, permanent_province="Koshi")
    details(db, w.mba1, permanent_country="india", permanent_province="Bihar", section_id=None)
    assert sorted(names(client, reader)) == ["M001", "S001", "S002", "S003"]
    row = ask(client, reader, search="S001").json()[0]
    assert (row["full_name"], row["program"]["code"], row["section"]["name"], row["study_status"], row["place"], row["attendance"]) == \
        ("student S001", "BIT", "N", "studying", "Koshi", None)
    assert ask(client, reader, search="M001").json()[0]["place"] == "India"
    for find, want in (
        ({"search": "%"}, []), ({"search": "s00"}, ["S001", "S002", "S003"]), ({"program_id": w.mba.id}, ["M001"]),
        ({"section_id": w.sec_n.id}, ["S001", "S003"]), ({"section_id": 0}, ["M001"]), ({"program_id": w.bit.id, "section_id": 0}, []),
        ({"province": "Koshi"}, ["S001", "S002"]), ({"province": "Koshi", "district": "Morang"}, ["S001"]),
        ({"province": "Koshi", "district": "none"}, ["S002"]), ({"province": "abroad"}, ["M001"]),
        ({"province": "abroad", "district": "India"}, ["M001"]), ({"province": "abroad", "district": "Bhutan"}, []), ({"province": "none"}, ["S003"]),
        ({"gender": "Female"}, ["S001"]), ({"gender": "none"}, ["M001", "S002", "S003"]), ({"no_class": True}, ["M001", "S003"]),
        ({"event": "added", "session_id": w.current.id}, ["S002"]), ({"event": "added", "session_id": w.completed.id}, ["S001"]),
        ({"status": "dropped_out"}, []),
    ):
        assert sorted(names(client, reader, **find)) == want, find
    for wrong in ({"province": "Atlantis"}, {"event": "added"}, {"event": "added", "session_id": w.planned.id}, {"event": "added", "session_id": 999999}):
        assert client.get(f"{API}/records/students", headers=reader, params=wrong).status_code == 404, wrong
    for wrong in ({"status": "gone"}, {"event": "x"}, {"limit": 101}, {"gender": "x"}):
        assert client.get(f"{API}/records/students", headers=reader, params=wrong).status_code == 422, wrong


def test_ten_on_a_page(client, db, world, reader):
    for i in range(9):
        make_user(db, "student", f"Z{i}", program=world.bit)
    first, second = ask(client, reader), ask(client, reader, offset=10)
    assert (len(first.json()), len(second.json()), first.headers["X-Total-Count"]) == (10, 3, "13")
    assert len({x["id"] for x in first.json() + second.json()}) == 13


def test_every_number_of_reports_opens_that_many_names(client, db, world, reader, boss):
    w = world
    details(db, w.student1, permanent_province="Koshi", permanent_district="Morang", gender="Female")
    details(db, w.student2, permanent_country="India", gender="Male")
    details(db, w.mba1, section_id=None)
    s4 = make_user(db, "student", "S004", program=w.bit, section=w.sec_n)
    s5 = make_user(db, "student", "S005", program=w.bit, section=w.sec_m)
    db.add_all(Enrollment(class_offering_id=w.it_n.id, student_id=s.id) for s in (s4, s5))
    leaves(db, w, s4, "dropped_out", date(2027, 1, 12))
    leaves(db, w, s5, "dropped_out", date(2027, 1, 12))
    leaves(db, w, s5, "studying", date(2027, 1, 20))  # came back: in both numbers
    leaves(db, w, w.student3, "on_break", date(2027, 1, 12))
    asked = 0

    def same(n: int, **find):
        nonlocal asked
        asked += n > 0
        assert total(client, boss, **find) == n, find
    for program in (None, w.bit.id, w.mba.id):
        for session in (w.current.id, w.completed.id):
            r = numbers(client, boss, session_id=session, **({"program_id": program} if program else {}))
            only = {"program_id": program} if program else {}
            s = r["studying"]
            same(s["total"], status="studying", **only)
            for key, gender in (("women", "Female"), ("men", "Male"), ("other", "Other"), ("unknown", "none")):
                same(s[key], status="studying", gender=gender, **only)
            same(s["on_break"], status="on_break", **only)
            same(s["no_class"], status="studying", no_class=True, **only)
            for what in ("added", "dropped_out", "passed_out"):
                same(r["by_session"][-1][what], event=what, session_id=session, **only)
            for p in r["provinces"]:
                place = {"abroad": "abroad", "unknown": "none"}.get(p["kind"], p["name"])
                same(p["count"], status="studying", province=place, **only)
                for d in p["places"]:
                    same(d["count"], status="studying", province=place, district="none" if d["name"] == "Not filled in" else d["name"], **only)
            for p in r["by_program"]:
                for x in p["sections"]:
                    here = {"program_id": p["id"], "section_id": x["id"] or 0}
                    same(x["studying"], status="studying", **here)
                    for what in ("added", "dropped_out", "passed_out"):
                        same(x[what], event=what, session_id=session, **here)
    assert asked > 40


def test_the_attendance_is_the_one_on_the_page_of_the_student(client, db, world, reader):
    w = world
    db.add(Enrollment(class_offering_id=w.py_m.id, student_id=w.student1.id))
    for offering, marks in ((w.it_n, ("P", "LP", "LP", "LP", "A")), (w.py_m, ("P", "A")), (w.it_n_old, ("A",))):
        for i, m in enumerate(marks):
            sheet = AttendanceSheet(class_offering_id=offering.id, sheet_date=date(2027, 1, 4 + i) if offering is not w.it_n_old else date(2026, 11, 3),
                                    taken_by=w.teacher1.id)
            db.add(sheet)
            db.flush()
            db.add(AttendanceRecord(sheet_id=sheet.id, student_id=w.student1.id, status=m, marked_by=w.teacher1.id, client_marked_at=datetime(2027, 1, 4)))
    db.commit()
    got = ask(client, reader, search="S001").json()[0]["attendance"]
    page = client.get(f"{API}/records/students/{w.student1.id}", headers=reader).json()
    scores = [c["attendance"]["score"] for c in page["classes"]]
    assert len(scores) == 2 and sum(s["days"] for s in scores) == 7  # the old session does not count
    assert got == pytest.approx(sum(s["points"] for s in scores) / 7 * 100)
    assert ask(client, reader, search="S002").json()[0]["attendance"] is None  # nothing taken yet


def test_one_student_like_the_admin_sees_them(client, db, world, reader, admin_headers):
    w = world
    details(db, w.student1, national_id="12-34", ethnic_group="Rai", guardian_name="Ram Rai")
    leaves(db, w, w.student1, "on_break", date(2027, 1, 12))
    leaves(db, w, w.student1, "studying", date(2027, 1, 20))
    path = f"{API}/records/students/{w.student1.id}"
    mine, admins = client.get(path, headers=reader).json(), client.get(f"{API}/students/{w.student1.id}", headers=admin_headers).json()
    assert mine["student"] == admins["student"] and mine["student"]["private"]["guardian_name"] == "Ram Rai"
    assert "12-34" in str(mine["student"]["private"]["details"])
    assert mine["classes"] == admins["classes"]
    # a planned session is only for the admin
    assert [s["name"] for s in mine["sessions"]] == ["Jan-Feb 2027", "Nov-Dec 2026"]
    assert len(admins["sessions"]) == 3
    assert client.get(path, headers=reader, params={"academic_session": w.planned.id}).json()["classes"] == []
    assert client.get(path, headers=reader, params={"academic_session": w.completed.id}).json()["classes"] != []
    assert client.get(f"{path}/history", headers=reader).json() == client.get(f"{API}/admin/students/{w.student1.id}/history", headers=admin_headers).json()
    pdf = client.get(f"{path}/history/pdf", headers=reader)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    for nobody in (w.teacher1.id, w.admin.id, 999999):  # not a student
        for end in ("", "/history", "/history/pdf"):
            assert client.get(f"{API}/records/students/{nobody}{end}", headers=reader).status_code == 404


def test_the_filters_to_choose_from(client, db, world, reader):
    r = client.get(f"{API}/records/choices", headers=reader).json()
    assert [(p["code"], [s["name"] for s in p["sections"]]) for p in r["programs"]] == [("BIT", ["M", "N"]), ("MBA", ["X"])]
    assert [s["name"] for s in r["sessions"]] == ["Jan-Feb 2027", "Nov-Dec 2026"] and len(r["provinces"]) == 7


def test_who_may_open_them(client, db, world, boss, admin_headers):
    manager(db, "M1", "see_students")
    manager(db, "M2", "see_reports", "decide_access", "decide_section")
    make_user(db, "staff", "L2", levels=("records",))
    for level in ("numbers", "inquiry", "admission", "enrollment", "reception", "hr"):
        make_user(db, "staff", f"X-{level}", levels=(level,))
    make_user(db, "staff", "NONE")
    # a teacher who is also Level 2 sees every student here; the other pages of the teacher stay as they are
    make_user(db, "teacher", "T9", levels=("records",))
    paths = ["choices", "students", *(f"students/{world.student1.id}{end}" for end in ("", "/history", "/history/pdf"))]
    for h in (boss, admin_headers, web(client, "M1"), web(client, "L2"), auth(client, "T9", "teacher")):
        assert [client.get(f"{API}/records/{p}", headers=h).status_code for p in paths] == [200] * 5
    closed = [web(client, x) for x in ("M2", "NONE", *(f"X-{y}" for y in ("numbers", "inquiry", "admission", "enrollment", "reception", "hr")))]
    for h in (*closed, auth(client, "T001", "teacher"), auth(client, "S001", "student")):
        assert [client.get(f"{API}/records/{p}", headers=h).status_code for p in paths] == [403] * 5
    assert client.get(f"{API}/students/{world.student1.id}", headers=auth(client, "T9", "teacher")).status_code == 403


def test_level_2_changes_nothing_and_sees_nothing_else(client, db, world, reader):
    sid = world.student1.id
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        for path in (f"records/students/{sid}", "records/students", "records/choices"):
            assert client.request(method, f"{API}/{path}", headers=reader, json={}).status_code == 405
    for method, path in (("PUT", f"admin/students/{sid}"), ("DELETE", f"admin/students/{sid}"), ("POST", "admin/students/status"),
                         ("GET", "admin/students"), ("GET", f"admin/students/{sid}/history"), ("GET", "admin/requests"), ("GET", "access"),
                         ("GET", "reports"), ("GET", "absent"), ("GET", "changes"), ("GET", f"offerings/{world.it_n.id}/messages"),
                         ("GET", f"offerings/{world.it_n.id}/grades"), ("GET", f"students/{sid}")):
        assert client.request(method, f"{API}/{path}", headers=reader, json={}).status_code == 403, path


def test_the_search_on_top_finds_students_only(client, db, world, reader):
    make_user(db, "staff", "NONE")
    find = lambda h, q: [(x["kind"], x["title"]) for x in client.get(f"{API}/search", headers=h, params={"q": q}).json()["hits"]]
    assert find(reader, "S001") == [("student", "student S001")]
    assert find(reader, "T001") == [] and find(reader, "IT101") == []
    assert find(web(client, "NONE"), "S001") == []


def test_the_photo_of_a_student_but_not_of_an_employee(client, db, world, reader, monkeypatch, tmp_path):
    from app.models import StoredFile
    from app.services import photos
    monkeypatch.setattr(photos.get_settings(), "upload_dir", tmp_path)
    for u in (world.student1, world.teacher1):
        (tmp_path / f"{u.id}.jpg").write_bytes(b"x")
        f = StoredFile(uploaded_by=u.id, storage_path=f"{u.id}.jpg", original_name="a.jpg", mime_type="image/jpeg", size_bytes=1)
        db.add(f)
        db.flush()
        u.avatar_file_id = f.id
    db.commit()
    assert client.get(f"{API}/users/{world.student1.id}/photo", headers=reader).status_code == 200
    assert client.get(f"{API}/users/{world.teacher1.id}/photo", headers=reader).status_code == 403


def test_a_teacher_with_the_level_admin_opens_the_history(client, db, world):
    world.teacher2.level_rows.append(UserLevel(level="admin"))
    db.commit()
    h = auth(client, "T002", "teacher")
    for end in ("", "/pdf"):
        assert client.get(f"{API}/admin/students/{world.student1.id}/history{end}", headers=h).status_code == 200

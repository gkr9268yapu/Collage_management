"""Admin: programs, subjects, sections, academic sessions, classes, teacher assignment."""
from tests.conftest import auth

API = "/api/v1/admin"


def test_full_setup_flow_through_the_api(client, world, admin_headers):
    """Admin builds a new program from nothing; the teacher and students then see the class."""
    h = admin_headers
    program = client.post(f"{API}/programs", json={"code": "bba", "name": "Business"}, headers=h)
    assert program.status_code == 201
    assert program.json()["code"] == "BBA"  # stored in capitals
    pid = program.json()["id"]

    subject = client.post(f"{API}/subjects", json={"program_id": pid, "code": "ac101", "name": "Accounting", "credits": 3}, headers=h)
    assert subject.status_code == 201 and subject.json()["code"] == "AC101"
    section = client.post(f"{API}/sections", json={"program_id": pid, "name": "a"}, headers=h)
    assert section.status_code == 201 and section.json()["name"] == "A"
    session = client.post(f"{API}/academic-sessions", json={
        "name": "May-Jun 2027", "start_date": "2027-05-03", "end_date": "2027-06-25"}, headers=h)
    assert session.status_code == 201 and session.json()["status"] == "planned"

    offering = client.post(f"{API}/offerings", json={
        "subject_id": subject.json()["id"], "section_id": section.json()["id"],
        "academic_session_id": session.json()["id"]}, headers=h)
    assert offering.status_code == 201
    oid = offering.json()["id"]

    teacher = client.post(f"{API}/teachers", json={"employee_no": "E900", "full_name": "Ms Ledger", "program_id": pid}, headers=h)
    assert teacher.status_code == 201
    r = client.post(f"{API}/offerings/{oid}/teachers", json={"teacher_id": teacher.json()["teacher"]["id"]}, headers=h)
    assert r.status_code == 201 and r.json()["teachers"][0]["login_id"] == "E900"

    for no in ("B1", "B2"):
        r = client.post(f"{API}/students", json={"student_no": no, "full_name": f"Student {no}", "program_id": pid,
                                                 "section_id": section.json()["id"]}, headers=h)
        assert r.status_code == 201
    r = client.post(f"{API}/offerings/{oid}/enrollments/whole-section", headers=h)
    assert r.json() == {"enrolled": 2, "already_enrolled": 0}

    # still planned -> teacher cannot see it yet; after making it current they can
    temp = teacher.json()["temporary_password"]
    tokens = client.post("/api/v1/auth/login", json={"login_id": "E900", "password": temp}).json()
    th = {"Authorization": f"Bearer {tokens['access_token']}"}
    new = client.put("/api/v1/me/password", json={"current_password": temp, "new_password": "Teacher-pass-9"}, headers=th).json()
    th = {"Authorization": f"Bearer {new['access_token']}"}
    assert client.get("/api/v1/offerings/mine", headers=th).json() == []
    client.patch(f"{API}/academic-sessions/{session.json()['id']}/status", json={"status": "current"}, headers=h)
    mine = client.get("/api/v1/offerings/mine", headers=th).json()
    assert [o["id"] for o in mine] == [oid]


def test_duplicate_codes_are_rejected(client, world, admin_headers):
    h = admin_headers
    assert client.post(f"{API}/programs", json={"code": "bit", "name": "Again"}, headers=h).status_code == 409
    r = client.post(f"{API}/subjects", json={"program_id": world.bit.id, "code": "IT101", "name": "Again"}, headers=h)
    assert r.status_code == 409
    # same subject code in another program is fine
    r = client.post(f"{API}/subjects", json={"program_id": world.mba.id, "code": "IT101", "name": "IT for managers"}, headers=h)
    assert r.status_code == 201


def test_invalid_input_is_rejected(client, world, admin_headers):
    h = admin_headers
    assert client.post(f"{API}/programs", json={"code": "B I T", "name": "x"}, headers=h).status_code == 422
    assert client.post(f"{API}/programs", json={"code": "", "name": "x"}, headers=h).status_code == 422
    assert client.post(f"{API}/programs", json={"code": "OK", "name": "x", "extra": 1}, headers=h).status_code == 422
    assert client.post(f"{API}/subjects", json={"program_id": 99999, "code": "X1", "name": "x"}, headers=h).status_code == 422
    r = client.post(f"{API}/academic-sessions", json={"name": "Bad", "start_date": "2027-03-01", "end_date": "2027-02-01"}, headers=h)
    assert r.status_code == 422
    r = client.put(f"{API}/academic-sessions/{world.current.id}", json={"end_date": "2026-01-01"}, headers=h)
    assert r.status_code == 422


def test_section_names_are_unique_per_program(client, world, admin_headers):
    h = admin_headers
    assert client.post(f"{API}/sections", json={"program_id": world.bit.id, "name": "n"}, headers=h).status_code == 409
    assert client.post(f"{API}/sections", json={"program_id": world.mba.id, "name": "N"}, headers=h).status_code == 201
    # same name with a batch year is a different section
    assert client.post(f"{API}/sections", json={"program_id": world.bit.id, "name": "N", "batch_year": 2026}, headers=h).status_code == 201


def test_lists_by_program(client, world, admin_headers):
    h = admin_headers
    subjects = client.get(f"{API}/programs/{world.bit.id}/subjects", headers=h).json()
    assert [s["code"] for s in subjects] == ["IT101", "PY101"]
    sections = client.get(f"{API}/programs/{world.bit.id}/sections", headers=h).json()
    assert [s["name"] for s in sections] == ["M", "N"]
    assert client.get(f"{API}/programs/99999/subjects", headers=h).status_code == 404


def test_offering_subject_and_section_must_share_a_program(client, world, admin_headers):
    r = client.post(f"{API}/offerings", json={
        "subject_id": world.mb.id, "section_id": world.sec_n.id, "academic_session_id": world.current.id,
    }, headers=admin_headers)
    assert r.status_code == 422
    assert "different programs" in r.json()["detail"]


def test_same_offering_twice_is_rejected(client, world, admin_headers):
    r = client.post(f"{API}/offerings", json={
        "subject_id": world.it.id, "section_id": world.sec_n.id, "academic_session_id": world.current.id,
    }, headers=admin_headers)
    assert r.status_code == 409


def test_filter_offerings(client, world, admin_headers):
    r = client.get(f"{API}/offerings", params={"academic_session_id": world.current.id}, headers=admin_headers)
    assert {o["id"] for o in r.json()} == {world.it_n.id, world.py_m.id}
    r = client.get(f"{API}/offerings", params={"section_id": world.sec_n.id}, headers=admin_headers)
    assert len(r.json()) == 3


def test_things_in_use_cannot_be_deleted(client, world, admin_headers):
    h = admin_headers
    assert client.delete(f"{API}/programs/{world.bit.id}", headers=h).status_code == 409
    assert client.delete(f"{API}/subjects/{world.it.id}", headers=h).status_code == 409
    assert client.delete(f"{API}/sections/{world.sec_n.id}", headers=h).status_code == 409
    assert client.delete(f"{API}/academic-sessions/{world.current.id}", headers=h).status_code == 409
    assert client.delete(f"{API}/offerings/{world.it_n.id}", headers=h).status_code == 409  # has students


def test_unused_things_can_be_deleted(client, world, admin_headers):
    h = admin_headers
    pid = client.post(f"{API}/programs", json={"code": "TMP", "name": "Temp"}, headers=h).json()["id"]
    assert client.delete(f"{API}/programs/{pid}", headers=h).status_code == 204
    assert client.get(f"{API}/programs/{pid}", headers=h).status_code == 404
    # an offering with a teacher but no students can be deleted
    oid = client.post(f"{API}/offerings", json={
        "subject_id": world.py.id, "section_id": world.sec_n.id, "academic_session_id": world.current.id}, headers=h).json()["id"]
    client.post(f"{API}/offerings/{oid}/teachers", json={"teacher_id": world.teacher1.id}, headers=h)
    assert client.delete(f"{API}/offerings/{oid}", headers=h).status_code == 204


def test_update_and_deactivate_program(client, world, admin_headers):
    r = client.put(f"{API}/programs/{world.bit.id}", json={"name": "BIT (new)", "is_active": False}, headers=admin_headers)
    assert r.status_code == 200 and r.json()["is_active"] is False and r.json()["name"] == "BIT (new)"
    r = client.put(f"{API}/programs/{world.bit.id}", json={"name": None}, headers=admin_headers)
    assert r.status_code == 422


def test_teacher_assignment_rules(client, world, admin_headers):
    h = admin_headers
    oid = world.py_m.id
    assert client.post(f"{API}/offerings/{oid}/teachers", json={"teacher_id": world.student1.id}, headers=h).status_code == 422
    assert client.post(f"{API}/offerings/{oid}/teachers", json={"teacher_id": world.teacher2.id}, headers=h).status_code == 409
    assert client.post(f"{API}/offerings/{oid}/teachers", json={"teacher_id": world.teacher1.id}, headers=h).status_code == 201
    # teacher1 can now open the class
    assert client.get(f"/api/v1/offerings/{oid}", headers=auth(client, "T001", "teacher")).status_code == 200
    assert client.delete(f"{API}/offerings/{oid}/teachers/{world.teacher1.id}", headers=h).status_code == 204
    assert client.get(f"/api/v1/offerings/{oid}", headers=auth(client, "T001", "teacher")).status_code == 403
    assert client.delete(f"{API}/offerings/{oid}/teachers/{world.teacher1.id}", headers=h).status_code == 404


def test_session_status_change(client, world, admin_headers):
    r = client.patch(f"{API}/academic-sessions/{world.planned.id}/status", json={"status": "current"}, headers=admin_headers)
    assert r.status_code == 200 and r.json()["status"] == "current"
    r = client.patch(f"{API}/academic-sessions/{world.planned.id}/status", json={"status": "old"}, headers=admin_headers)
    assert r.status_code == 422

"""Admin: teachers, students, CSV import, passwords, activation."""
import pytest

from app.models import User
from tests.conftest import PASSWORD, auth, login

API = "/api/v1/admin"


def _csv(text: str):
    return {"file": ("people.csv", text.encode("utf-8"), "text/csv")}


def test_create_teacher_gives_temporary_password_that_works(client, world, admin_headers):
    r = client.post(f"{API}/teachers", json={
        "employee_no": "E100", "full_name": "Mr Byte", "email": "byte@example.com",
        "program_id": world.bit.id, "designation": "Lecturer"}, headers=admin_headers)
    assert r.status_code == 201
    body = r.json()
    assert body["teacher"]["login_id"] == "E100"
    assert body["teacher"]["program"]["code"] == "BIT"
    assert body["teacher"]["must_change_password"] is True
    tokens = login(client, "E100", "teacher", body["temporary_password"])
    assert tokens["must_change_password"] is True


def test_duplicate_number_or_email_is_rejected(client, world, admin_headers):
    h = admin_headers
    assert client.post(f"{API}/teachers", json={"employee_no": "T001", "full_name": "Copy"}, headers=h).status_code == 409
    client.post(f"{API}/teachers", json={"employee_no": "E1", "full_name": "A", "email": "a@example.com"}, headers=h)
    r = client.post(f"{API}/teachers", json={"employee_no": "E2", "full_name": "B", "email": "a@example.com"}, headers=h)
    assert r.status_code == 409
    assert client.post(f"{API}/teachers", json={"employee_no": "E3", "full_name": "C", "email": "not-an-email"}, headers=h).status_code == 422


def test_an_id_can_belong_to_only_one_user(client, world, admin_headers):
    """IDs are unique across admins, teachers and students (the role comes from the ID)."""
    r = client.post(f"{API}/teachers", json={"employee_no": "S001", "full_name": "Same ID as a student"},
                    headers=admin_headers)
    assert r.status_code == 409
    csv = "employee_no,full_name,program_code\nadmin1,Same ID as the admin,BIT\n"
    r = client.post(f"{API}/teachers/import", files=_csv(csv), headers=admin_headers)
    assert r.status_code == 422
    assert "already exists" in r.json()["detail"]["errors"][0]["error"]


def test_student_section_must_be_in_students_program(client, world, admin_headers):
    r = client.post(f"{API}/students", json={
        "student_no": "X1", "full_name": "Mixed", "program_id": world.mba.id, "section_id": world.sec_n.id,
    }, headers=admin_headers)
    assert r.status_code == 422


def test_update_student_number_changes_login_id(client, world, admin_headers):
    r = client.put(f"{API}/students/{world.student3.id}", json={"student_no": "S003-NEW", "phone": "9800000000"},
                   headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["login_id"] == "S003-NEW" and r.json()["phone"] == "9800000000"
    login(client, "S003-NEW", "student")


def test_moving_student_to_other_program_clears_old_section(client, world, admin_headers):
    r = client.put(f"{API}/students/{world.student3.id}", json={"program_id": world.mba.id}, headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["program"]["code"] == "MBA" and r.json()["section"] is None


def test_required_fields_cannot_be_cleared(client, world, admin_headers):
    r = client.put(f"{API}/students/{world.student3.id}", json={"full_name": None}, headers=admin_headers)
    assert r.status_code == 422


def test_role_specific_urls_do_not_mix(client, world, admin_headers):
    assert client.get(f"{API}/teachers/{world.student1.id}", headers=admin_headers).status_code == 404
    assert client.get(f"{API}/students/{world.teacher1.id}", headers=admin_headers).status_code == 404


def test_search_and_filters(client, world, admin_headers):
    r = client.get(f"{API}/students", params={"search": "S00"}, headers=admin_headers)
    assert {s["login_id"] for s in r.json()} == {"S001", "S002", "S003"}
    r = client.get(f"{API}/students", params={"section_id": world.sec_m.id}, headers=admin_headers)
    assert [s["login_id"] for s in r.json()] == ["S002"]
    r = client.get(f"{API}/students", params={"program_id": world.mba.id}, headers=admin_headers)
    assert [s["login_id"] for s in r.json()] == ["M001"]
    r = client.get(f"{API}/students", params={"search": "%"}, headers=admin_headers)
    assert r.json() == []  # % is searched literally, not as a wildcard
    r = client.get(f"{API}/teachers", headers=admin_headers)
    assert {t["login_id"] for t in r.json()} == {"T001", "T002"}


def test_delete_student_without_records_really_deletes(client, db, world, admin_headers):
    student_id = world.student3.id
    r = client.delete(f"{API}/students/{student_id}", headers=admin_headers)
    assert r.json() == {"result": "deleted"}
    db.expunge_all()
    assert db.get(User, student_id) is None


def test_delete_teacher_with_classes_deactivates_instead(client, db, world, admin_headers):
    r = client.delete(f"{API}/teachers/{world.teacher1.id}", headers=admin_headers)
    assert r.json() == {"result": "deactivated"}
    r = client.post("/api/v1/auth/login", json={"login_id": "T001", "password": PASSWORD})
    assert r.status_code == 403
    r = client.get(f"{API}/teachers", params={"include_inactive": True, "search": "T001"}, headers=admin_headers)
    assert r.json()[0]["is_active"] is False


@pytest.mark.parametrize("kind, off", [("teachers", "T001")])  # students: test_study_status.py
def test_filter_active_inactive_all(client, db, world, admin_headers, kind, off):
    def ids(**params):
        r = client.get(f"{API}/{kind}", params=params, headers=admin_headers)
        assert r.status_code == 200, r.text
        assert r.headers["X-Total-Count"] == str(len(r.json()))
        return {p["login_id"] for p in r.json()}

    everybody = ids()
    assert off in everybody and ids(accounts="inactive") == set()
    db.query(User).filter(User.login_id == off).update({"is_active": False})
    db.commit()
    assert ids() == ids(accounts="active") == everybody - {off}
    assert ids(accounts="inactive") == {off}
    assert ids(accounts="all") == ids(include_inactive=True) == everybody
    assert client.get(f"{API}/{kind}", params={"accounts": "x"}, headers=admin_headers).status_code == 422


def test_reset_password(client, world, admin_headers):
    old_tokens = login(client, "S002", "student")
    r = client.post(f"{API}/users/{world.student2.id}/reset-password", headers=admin_headers)
    temp = r.json()["temporary_password"]
    assert len(temp) >= 12
    bad = client.post("/api/v1/auth/login", json={"login_id": "S002", "password": PASSWORD})
    assert bad.status_code == 401
    assert login(client, "S002", "student", temp)["must_change_password"] is True
    # logged out everywhere
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": old_tokens["refresh_token"]}).status_code == 401


def test_activate_and_deactivate(client, world, admin_headers):
    r = client.patch(f"{API}/users/{world.teacher2.id}/active", json={"is_active": False}, headers=admin_headers)
    assert r.json() == {"is_active": False}
    r = client.post("/api/v1/auth/login", json={"login_id": "T002", "password": PASSWORD})
    assert r.status_code == 403
    client.patch(f"{API}/users/{world.teacher2.id}/active", json={"is_active": True}, headers=admin_headers)
    auth(client, "T002", "teacher")


def test_admin_cannot_deactivate_self(client, world, admin_headers):
    r = client.patch(f"{API}/users/{world.admin.id}/active", json={"is_active": False}, headers=admin_headers)
    assert r.status_code == 422


def test_import_students_csv(client, world, admin_headers):
    csv = (
        "student_no,full_name,email,phone,program_code,section_name,batch_year\n"
        "C1,Asha Rai,asha@example.com,,bit,n,2026\n"
        "C2,Bikash Thapa,,,BIT,M,\n"
        "\n"
        "C3,No Section,,,MBA,,\n"
    )
    r = client.post(f"{API}/students/import", files=_csv(csv), headers=admin_headers)
    assert r.status_code == 201, r.text
    created = r.json()["created"]
    assert [c["login_id"] for c in created] == ["C1", "C2", "C3"]
    login(client, "C1", "student", created[0]["temporary_password"])
    students = {s["login_id"]: s for s in client.get(f"{API}/students", params={"search": "C"}, headers=admin_headers).json()}
    assert students["C1"]["section"]["name"] == "N"
    assert students["C3"]["section"] is None


def test_import_with_bad_rows_saves_nothing_and_lists_every_problem(client, world, admin_headers):
    csv = (
        "student_no,full_name,email,phone,program_code,section_name,batch_year\n"
        "D1,Good Row,,,BIT,N,\n"
        "D2,Bad Program,,,XYZ,,\n"
        "D3,Bad Section,,,BIT,Q,\n"
        "S001,Already Exists,,,BIT,,\n"
        "D1,Repeated,,,BIT,,\n"
        "D6,,,,BIT,,\n"
    )
    r = client.post(f"{API}/students/import", files=_csv(csv), headers=admin_headers)
    assert r.status_code == 422
    errors = r.json()["detail"]["errors"]
    assert {e["line"] for e in errors} == {3, 4, 5, 6, 7}
    assert client.get(f"{API}/students", params={"search": "D1"}, headers=admin_headers).json() == []


def test_import_needs_required_columns(client, world, admin_headers):
    r = client.post(f"{API}/students/import", files=_csv("name,program\nA,BIT\n"), headers=admin_headers)
    assert r.status_code == 422
    assert "student_no" in r.json()["detail"]


def test_import_teachers_csv_with_excel_bom(client, world, admin_headers):
    csv = "﻿employee_no,full_name,email,phone,program_code,designation\nK1,Kiran,,,BIT,Lecturer\n"
    r = client.post(f"{API}/teachers/import", files=_csv(csv), headers=admin_headers)
    assert r.status_code == 201, r.text
    teacher = client.get(f"{API}/teachers", params={"search": "Kiran"}, headers=admin_headers).json()[0]
    assert teacher["designation"] == "Lecturer" and teacher["program"]["code"] == "BIT"

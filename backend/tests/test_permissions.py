"""Server-side permission rules: the most important tests in the project."""
import pytest

from app.models import Enrollment
from tests.conftest import auth

API = "/api/v1"

ADMIN_ONLY = [
    ("get", "/admin/programs"),
    ("post", "/admin/programs"),
    ("get", "/admin/teachers"),
    ("get", "/admin/students"),
    ("post", "/admin/students"),
    ("get", "/admin/offerings"),
    ("post", "/admin/offerings/1/enrollments/whole-section"),
    ("post", "/admin/users/1/reset-password"),
    ("patch", "/admin/users/1/active"),
    ("get", "/admin/settings"),
    ("put", "/admin/settings"),
    ("get", "/admin/academic-sessions"),
]


@pytest.mark.parametrize("who", [("T001", "teacher"), ("S001", "student")])
@pytest.mark.parametrize(("method", "path"), ADMIN_ONLY)
def test_admin_urls_are_forbidden_for_teachers_and_students(client, world, who, method, path):
    headers = auth(client, *who)
    r = client.request(method.upper(), API + path, headers=headers, json={})
    assert r.status_code == 403, r.text


def test_admin_urls_need_login(client, world):
    assert client.get(f"{API}/admin/programs").status_code == 401


def _ids(response) -> set[int]:
    assert response.status_code == 200, response.text
    return {o["id"] for o in response.json()}


def test_teacher_sees_only_own_current_classes(client, world):
    headers = auth(client, "T001", "teacher")
    assert _ids(client.get(f"{API}/offerings/mine", headers=headers)) == {world.it_n.id}
    headers2 = auth(client, "T002", "teacher")
    assert _ids(client.get(f"{API}/offerings/mine", headers=headers2)) == {world.py_m.id}


def test_teacher_cannot_open_other_teachers_class_or_planned_one(client, world):
    headers = auth(client, "T001", "teacher")
    assert client.get(f"{API}/offerings/{world.it_n.id}", headers=headers).status_code == 200
    assert client.get(f"{API}/offerings/{world.py_m.id}", headers=headers).status_code == 403
    assert client.get(f"{API}/offerings/{world.it_n_planned.id}", headers=headers).status_code == 403
    assert client.get(f"{API}/offerings/999999", headers=headers).status_code == 404


def test_teacher_cannot_list_planned_session_even_by_id(client, world):
    headers = auth(client, "T001", "teacher")
    r = client.get(f"{API}/offerings/mine", params={"academic_session": world.planned.id}, headers=headers)
    assert _ids(r) == set()


def test_previous_sessions_are_visible(client, world):
    for who in [("T001", "teacher"), ("S001", "student")]:
        headers = auth(client, *who)
        r = client.get(f"{API}/offerings/mine", params={"academic_session": world.completed.id}, headers=headers)
        assert _ids(r) == {world.it_n_old.id}


def test_student_sees_only_enrolled_classes(client, world):
    headers = auth(client, "S001", "student")
    assert _ids(client.get(f"{API}/offerings/mine", headers=headers)) == {world.it_n.id}
    assert client.get(f"{API}/offerings/{world.py_m.id}", headers=headers).status_code == 403
    assert client.get(f"{API}/offerings/{world.it_n_planned.id}", headers=headers).status_code == 403
    # same section, not enrolled -> sees nothing
    assert _ids(client.get(f"{API}/offerings/mine", headers=auth(client, "S003", "student"))) == set()


def test_dropped_enrollment_hides_the_class(client, db, world):
    enrollment = db.query(Enrollment).filter_by(
        student_id=world.student1.id, class_offering_id=world.it_n.id
    ).one()
    enrollment.status = "dropped"
    db.commit()
    headers = auth(client, "S001", "student")
    assert client.get(f"{API}/offerings/{world.it_n.id}", headers=headers).status_code == 403


def test_planned_sessions_are_hidden_from_teachers_and_students(client, world):
    for who in [("T001", "teacher"), ("S001", "student")]:
        r = client.get(f"{API}/academic-sessions", headers=auth(client, *who))
        assert {s["status"] for s in r.json()} == {"current", "completed"}
    r = client.get(f"{API}/academic-sessions", headers=auth(client, "admin1", "admin"))
    assert {s["status"] for s in r.json()} == {"current", "completed", "planned"}


def test_admin_sees_every_class(client, world, admin_headers):
    assert _ids(client.get(f"{API}/offerings/mine", headers=admin_headers)) == {world.it_n.id, world.py_m.id}
    r = client.get(f"{API}/offerings/mine", params={"academic_session": world.planned.id}, headers=admin_headers)
    assert _ids(r) == {world.it_n_planned.id}
    assert client.get(f"{API}/offerings/{world.it_n_planned.id}", headers=admin_headers).status_code == 200


def test_offering_details_show_subject_section_and_teachers(client, world):
    r = client.get(f"{API}/offerings/{world.it_n.id}", headers=auth(client, "S001", "student"))
    body = r.json()
    assert body["program"]["code"] == "BIT"
    assert body["subject"]["name"] == "Information Technology"
    assert body["section"]["name"] == "N"
    assert body["academic_session"]["status"] == "current"
    assert [t["login_id"] for t in body["teachers"]] == ["T001"]


def test_bad_academic_session_parameter(client, world):
    r = client.get(f"{API}/offerings/mine", params={"academic_session": "abc"}, headers=auth(client, "T001", "teacher"))
    assert r.status_code == 422

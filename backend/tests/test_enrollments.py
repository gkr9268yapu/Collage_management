"""Admin: enrolling students into classes."""
from tests.conftest import auth, make_user

API = "/api/v1/admin"


def test_enroll_whole_section(client, db, world, admin_headers):
    left = make_user(db, "student", "S004", program=world.bit, section=world.sec_n)
    left.student_profile.study_status = "dropped_out"
    db.commit()
    r = client.post(f"{API}/offerings/{world.it_n.id}/enrollments/whole-section", headers=admin_headers)
    # student1 was already in; student3 is new; who dropped out is skipped
    assert r.json() == {"enrolled": 1, "already_enrolled": 1}
    r = client.post(f"{API}/offerings/{world.it_n.id}/enrollments/whole-section", headers=admin_headers)
    assert r.json() == {"enrolled": 0, "already_enrolled": 2}
    listed = client.get(f"{API}/offerings/{world.it_n.id}/enrollments", headers=admin_headers).json()
    assert [e["student_no"] for e in listed] == ["S001", "S003"]
    # the newly enrolled student now sees the class
    mine = client.get("/api/v1/offerings/mine", headers=auth(client, "S003", "student")).json()
    assert [o["id"] for o in mine] == [world.it_n.id]


def test_a_student_whose_login_is_off_still_studies(client, db, world, admin_headers):
    make_user(db, "student", "S004", program=world.bit, section=world.sec_n, is_active=False)
    r = client.post(f"{API}/offerings/{world.it_n.id}/enrollments/whole-section", headers=admin_headers)
    assert r.json() == {"enrolled": 2, "already_enrolled": 1}


def test_enroll_chosen_students(client, world, admin_headers):
    r = client.post(f"{API}/offerings/{world.it_n.id}/enrollments",
                    json={"student_ids": [world.student2.id, world.student3.id]}, headers=admin_headers)
    assert r.json() == {"enrolled": 2, "already_enrolled": 0}


def test_enroll_rejects_other_program_and_non_students_and_saves_nothing(client, world, admin_headers):
    r = client.post(f"{API}/offerings/{world.it_n.id}/enrollments",
                    json={"student_ids": [world.student3.id, world.mba1.id, world.teacher1.id]}, headers=admin_headers)
    assert r.status_code == 422
    assert len(r.json()["detail"]["errors"]) == 2
    listed = client.get(f"{API}/offerings/{world.it_n.id}/enrollments", headers=admin_headers).json()
    assert [e["student_no"] for e in listed] == ["S001"]


def test_enroll_by_csv(client, world, admin_headers):
    files = {"file": ("e.csv", b"student_no\nS002\ns003\n", "text/csv")}
    r = client.post(f"{API}/offerings/{world.it_n.id}/enrollments/import", files=files, headers=admin_headers)
    assert r.status_code == 200, r.text
    assert r.json() == {"enrolled": 2, "already_enrolled": 0, "preview": False, "columns": {"student_no": "student_no"}}
    files = {"file": ("e.csv", b"student_no\nNOPE\n", "text/csv")}
    r = client.post(f"{API}/offerings/{world.it_n.id}/enrollments/import", files=files, headers=admin_headers)
    assert r.status_code == 422


def test_remove_enrollment(client, world, admin_headers):
    url = f"{API}/offerings/{world.it_n.id}/enrollments/{world.student1.id}"
    assert client.delete(url, headers=admin_headers).status_code == 204
    assert client.get(f"/api/v1/offerings/{world.it_n.id}", headers=auth(client, "S001", "student")).status_code == 403
    assert client.delete(url, headers=admin_headers).status_code == 404


def test_dropped_student_can_be_enrolled_again(client, db, world, admin_headers):
    from app.models import Enrollment

    e = db.query(Enrollment).filter_by(student_id=world.student1.id, class_offering_id=world.it_n.id).one()
    e.status = "dropped"
    db.commit()
    r = client.post(f"{API}/offerings/{world.it_n.id}/enrollments",
                    json={"student_ids": [world.student1.id]}, headers=admin_headers)
    assert r.json() == {"enrolled": 1, "already_enrolled": 0}


def test_unknown_class_is_404(client, world, admin_headers):
    assert client.post(f"{API}/offerings/99999/enrollments/whole-section", headers=admin_headers).status_code == 404

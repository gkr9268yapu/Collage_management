"""Timetable CSV: one upload creates classes, assigns teachers and enrolls whole sections."""
from sqlalchemy import func, select

from app.models import ClassOffering, Enrollment, Section, Subject, TeacherAssignment
from tests.conftest import auth

URL = "/api/v1/admin/timetable/import"


def upload(client, headers, text: str):
    return client.post(URL, files={"file": ("timetable.csv", text.encode(), "text/csv")}, headers=headers)


def offering(db, session, subject, section):
    return db.scalar(select(ClassOffering).where(
        ClassOffering.academic_session_id == session.id,
        ClassOffering.subject_id == subject.id,
        ClassOffering.section_id == section.id,
    ))


def enrolled_ids(db, off) -> set[int]:
    return set(db.scalars(select(Enrollment.student_id).where(
        Enrollment.class_offering_id == off.id, Enrollment.status == "active")))


def teacher_ids(db, off) -> set[int]:
    return set(db.scalars(select(TeacherAssignment.teacher_id).where(TeacherAssignment.class_offering_id == off.id)))


def test_sets_up_a_session_in_one_upload(client, db, world, admin_headers):
    csv = ("session,subject_code,section_name,employee_no\n"
           "Mar-Apr 2027,PY101,N,T002\n"     # new class
           "Mar-Apr 2027,IT101,M,T001\n"     # new class
           "mar-apr 2027,it101,n,t002\n")    # existing class, names in any case
    r = upload(client, admin_headers, csv)
    assert r.status_code == 200, r.text
    assert r.json() | {"columns": None} == {"rows": 3, "classes_created": 2, "teachers_assigned": 3, "students_enrolled": 4, "times_set": 0, "warnings": [],
                                         "preview": False, "columns": None}

    db.expire_all()
    py_n = offering(db, world.planned, world.py, world.sec_n)
    assert teacher_ids(db, py_n) == {world.teacher2.id}
    assert enrolled_ids(db, py_n) == {world.student1.id, world.student3.id}  # all of section N
    it_m = offering(db, world.planned, world.it, world.sec_m)
    assert enrolled_ids(db, it_m) == {world.student2.id}
    # the existing class got the second teacher and the missing student
    assert teacher_ids(db, world.it_n_planned) == {world.teacher1.id, world.teacher2.id}
    assert enrolled_ids(db, world.it_n_planned) == {world.student1.id, world.student3.id}


def test_a_whole_year_in_one_file_and_no_teacher_is_fine(client, db, world, admin_headers):
    csv = ("session,subject_code,section_name\n"
           "Jan-Feb 2027,PY101,N\n"
           "Mar-Apr 2027,PY101,M\n")
    r = upload(client, admin_headers, csv)
    assert r.status_code == 200, r.text
    assert r.json()["classes_created"] == 2
    assert r.json()["teachers_assigned"] == 0


def test_uploading_again_changes_nothing(client, db, world, admin_headers):
    csv = "session,subject_code,section_name,employee_no\nMar-Apr 2027,PY101,N,T002\n"
    assert upload(client, admin_headers, csv).status_code == 200
    count = db.scalar(select(func.count()).select_from(ClassOffering))
    r = upload(client, admin_headers, csv)
    assert r.json()["classes_created"] == r.json()["teachers_assigned"] == r.json()["students_enrolled"] == 0
    assert db.scalar(select(func.count()).select_from(ClassOffering)) == count


def test_students_removed_by_hand_stay_removed(client, db, world, admin_headers):
    db.add(Enrollment(class_offering_id=world.it_n_planned.id, student_id=world.student3.id, status="dropped"))
    db.commit()
    r = upload(client, admin_headers, "session,subject_code,section_name\nMar-Apr 2027,IT101,N\n")
    assert r.json()["students_enrolled"] == 0
    db.expire_all()
    assert enrolled_ids(db, world.it_n_planned) == {world.student1.id}


def test_a_student_with_the_login_off_still_studies_and_is_enrolled(client, db, world, admin_headers):
    world.student3.is_active = False
    db.commit()
    upload(client, admin_headers, "session,subject_code,section_name\nMar-Apr 2027,PY101,N\n")
    db.expire_all()
    assert enrolled_ids(db, offering(db, world.planned, world.py, world.sec_n)) == {world.student1.id, world.student3.id}


def test_any_wrong_row_means_nothing_changes(client, db, world, admin_headers):
    count = db.scalar(select(func.count()).select_from(ClassOffering))
    csv = ("session,subject_code,section_name,employee_no\n"
           "Mar-Apr 2027,PY101,N,T002\n"     # fine
           "Jul-Aug 2027,PY101,N,\n"         # unknown session
           "Mar-Apr 2027,XX999,N,\n"         # unknown subject
           "Mar-Apr 2027,MB101,N,\n"         # MBA subject + BIT section
           "Mar-Apr 2027,PY101,N,T999\n"     # unknown teacher
           "Nov-Dec 2026,PY101,N,\n")        # completed session
    r = upload(client, admin_headers, csv)
    assert r.status_code == 422
    errors = r.json()["detail"]["errors"]
    assert [e["line"] for e in errors] == [3, 4, 5, 6, 7]
    assert "unknown session" in errors[0]["error"]
    assert "unknown subject_code" in errors[1]["error"]
    assert "different programs" in errors[2]["error"]
    assert "unknown employee_no" in errors[3]["error"]
    assert "completed" in errors[4]["error"]
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(ClassOffering)) == count


def test_deactivated_teacher_is_refused(client, db, world, admin_headers):
    world.teacher2.is_active = False
    db.commit()
    r = upload(client, admin_headers, "session,subject_code,section_name,employee_no\nMar-Apr 2027,PY101,N,T002\n")
    assert r.status_code == 422
    assert "deactivated" in r.json()["detail"]["errors"][0]["error"]


def test_same_names_in_two_programs_need_program_code(client, db, world, admin_headers):
    # MBA also gets a subject IT101 and a section N
    db.add_all([Subject(program_id=world.mba.id, code="IT101", name="IT for managers"),
                Section(program_id=world.mba.id, name="N")])
    db.commit()
    r = upload(client, admin_headers, "session,subject_code,section_name\nMar-Apr 2027,IT101,N\n")
    assert r.status_code == 422
    assert "program_code" in r.json()["detail"]["errors"][0]["error"]
    r = upload(client, admin_headers, "session,subject_code,section_name,program_code\nMar-Apr 2027,IT101,N,BIT\n")
    assert r.status_code == 200, r.text


def test_missing_column_is_explained(client, world, admin_headers):
    r = upload(client, admin_headers, "session,subject_code\nMar-Apr 2027,PY101\n")
    assert r.status_code == 422
    assert "section_name" in r.json()["detail"]


def test_only_admin_can_upload_a_timetable(client, world):
    csv = "session,subject_code,section_name\nMar-Apr 2027,PY101,N\n"
    for login_id, role in [("T001", "teacher"), ("S001", "student")]:
        assert upload(client, auth(client, login_id, role), csv).status_code == 403
    assert upload(client, {}, csv).status_code == 401

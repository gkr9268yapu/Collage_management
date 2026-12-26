"""Academic history: the college's own example (3.80 GPA, 45 credits), and who sees what."""
from datetime import date, datetime

import pytest

from app.models import AcademicSession, ClassOffering, ComponentMark, Enrollment, GradeComponent, Setting, Subject
from app.services import history as svc
from tests.conftest import auth

API = "/api/v1"
MARK = {"A": 95, "B": 85, "F": 20}


@pytest.fixture
def add(db, world):
    """add("Fall 1", date, "CSE 100", "A"): a course of student1 with that published letter."""
    db.get(Setting, "attendance_max_marks").setting_value = "1"  # so that the typed mark decides the letter
    db.commit()
    sessions, subjects = {}, {}

    def _add(session, start, code, letter=None, credits=3, published=True, status="completed", student=None):
        if session not in sessions:
            sessions[session] = AcademicSession(name=session, start_date=start, end_date=start.replace(day=28), weeks=4,
                                                status=status)
            db.add(sessions[session])
        if code not in subjects:
            subjects[code] = Subject(program_id=world.bit.id, code=code, name=f"Course {code}", credits=credits)
            db.add(subjects[code])
        db.flush()
        o = ClassOffering(subject_id=subjects[code].id, section_id=world.sec_n.id, academic_session_id=sessions[session].id,
                          grades_published_at=datetime(2027, 1, 1) if published else None)
        part = db.query(GradeComponent).filter_by(subject_id=subjects[code].id).first() or GradeComponent(
            subject_id=subjects[code].id, name="Exam", type="exam", max_marks=99)
        db.add_all([o, part])
        db.flush()
        who = (student or world.student1).id
        db.add(Enrollment(class_offering_id=o.id, student_id=who))
        if letter:
            db.add(ComponentMark(component_id=part.id, class_offering_id=o.id, student_id=who, marks=MARK[letter],
                                 entered_by=world.admin.id))
        db.commit()
        return o

    return _add


def get(client, login="S001"):
    r = client.get(f"{API}/me/history", headers=auth(client, login, "student"))
    assert r.status_code == 200, r.text
    return r.json()


def test_the_college_example(client, db, world, add):
    """The user's picture: 12 courses A and 3 courses B, 3 credits each -> 45 credits, 3.80 GPA (B)."""
    world.bit.total_credits = 120
    db.commit()
    for i, letters in enumerate(["AB", "AB", "AA", "AAA", "AA", "AA", "AB"]):
        for j, letter in enumerate(letters):
            add(f"Session {i}", date(2025, i + 1, 1), f"C{i}{j}", letter)
    h = get(client)
    assert (h["gpa"], h["letter"], h["credits"], h["program"]["total_credits"]) == (3.8, "B", 45.0, 120.0)
    # oldest first; world's own sessions: one completed (not published) and the current one, not the planned one
    assert [s["name"] for s in h["sessions"]] == [f"Session {i}" for i in range(7)] + ["Nov-Dec 2026", "Jan-Feb 2027"]
    first = h["sessions"][0]
    assert (first["credits"], first["gpa"], first["letter"]) == (6.0, 3.5, "B")
    assert [(c["code"], c["credits"], c["earned"], c["letter"], c["points"], c["status"]) for c in first["courses"]] == [
        ("C00", 3.0, 3.0, "A", 4.0, "completed"), ("C01", 3.0, 3.0, "B", 3.0, "completed")]
    assert h["sessions"][2]["letter"] == "A"
    # each session says when it ended and the GPA until then: 3.5, then 3.5 of 4 courses, then 22 / 6
    assert [s["gpa_in_all"] for s in h["sessions"][:3]] == [3.5, 3.5, 3.67] and h["sessions"][6]["gpa_in_all"] == h["gpa"]
    assert [s["running"] for s in h["sessions"]] == [False] * 8 + [True]
    assert first["end_date"] > first["start_date"]
    assert h["program"]["started"] == "2025-01-01"
    assert h["credits_missing"] is False


def test_only_published_grades_show(client, world, add):
    add("Old", date(2025, 1, 1), "C1", "A", published=False)
    h = get(client)
    course = h["sessions"][0]["courses"][0]
    assert (course["status"], course["letter"], course["points"], course["earned"]) == ("waiting", None, None, 0.0)
    assert (h["gpa"], h["letter"], h["credits"]) == (None, None, 0.0)
    now = h["sessions"][-1]
    assert (now["courses"][0]["status"], now["courses"][0]["letter"], now["gpa"]) == ("enrolled", None, None)


def test_weights_fails_repeats_and_missing_credits(client, world, add):
    add("S1", date(2025, 1, 1), "BIG", "A", credits=4)
    add("S1", date(2025, 1, 1), "AGAIN", "F", credits=2)
    add("S2", date(2025, 2, 1), "AGAIN", "B")
    add("S3", date(2025, 3, 1), "AGAIN", "A")  # passed before: no second credits
    h = get(client)
    assert [s["credits"] for s in h["sessions"][:3]] == [4.0, 2.0, 0.0]
    assert h["sessions"][0]["gpa"] == 2.67  # (4x4 + 0x2) / 6
    assert (h["credits"], h["gpa"]) == (6.0, 3.0)  # (16 + 0 + 6 + 8) / 10
    add("S4", date(2025, 4, 1), "NOCRED", "B", credits=None)
    h = get(client)
    assert (h["gpa"], h["credits_missing"]) == (3.0, True)
    assert h["sessions"][3]["courses"][0]["letter"] == "B" and h["sessions"][3]["gpa"] is None


def test_same_grade_as_the_grade_page(client, db, world, add):
    """The history reads only one student's rows (faster): it must give the Grade page's result."""
    o = add("S1", date(2025, 1, 1), "C1", "B")
    s1 = auth(client, "S001", "student")
    page = client.get(f"{API}/me/grades/{o.id}", headers=s1).json()["grade"]
    course = client.get(f"{API}/me/history", headers=s1).json()["sessions"][0]["courses"][0]
    assert (course["letter"], course["points"]) == (page["letter"], page["points"])


def test_who_may_see_it(client, world, add, admin_headers):
    add("S1", date(2025, 1, 1), "C1", "A")
    url = f"{API}/admin/students/{world.student1.id}/history"
    assert client.get(url, headers=admin_headers).json()["gpa"] == 4.0
    for login, role in (("T001", "teacher"), ("S001", "student"), ("S002", "student")):
        for path in (url, url + "/pdf"):
            assert client.get(path, headers=auth(client, login, role)).status_code == 403
    assert client.get(f"{API}/me/history", headers=auth(client, "T001", "teacher")).status_code == 403
    assert get(client, "S002")["gpa"] is None  # another student: only their own (nothing yet)
    assert get(client, "S003")["sessions"] == []
    assert client.get(f"{API}/admin/students/{world.teacher1.id}/history", headers=admin_headers).status_code == 404


def test_pdf(client, db, world, add, admin_headers):
    for i in range(12):
        add(f"Session {i}", date(2025, i + 1, 1), f"C{i}", "A")
        add(f"Session {i}", date(2025, i + 1, 1), f"D{i}", "B")
    db.query(Subject).filter_by(code="C0").one().name = "A very long course name that can never fit on one line of the page " * 2
    db.commit()
    r = client.get(f"{API}/me/history/pdf", headers=auth(client, "S001", "student"))
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert r.headers["content-type"] == "application/pdf"
    assert 'filename="academic_history_S001.pdf"' in r.headers["content-disposition"]
    assert client.get(f"{API}/admin/students/{world.student3.id}/history/pdf", headers=admin_headers).content.startswith(b"%PDF")


def test_program_credits_are_saved(client, world, admin_headers):
    url = f"{API}/admin/programs/{world.bit.id}"
    assert client.put(url, json={"total_credits": 120}, headers=admin_headers).status_code == 200
    assert float(client.get(url, headers=admin_headers).json()["total_credits"]) == 120
    assert client.put(url, json={"total_credits": None}, headers=admin_headers).json()["total_credits"] is None
    assert client.put(url, json={"total_credits": 0}, headers=admin_headers).status_code == 422


@pytest.mark.parametrize(("gpa", "letter"), [(4.0, "A"), (3.99, "B"), (3.0, "B"), (0.5, "F"), (None, None)])
def test_letter_of_a_gpa(db, world, gpa, letter):
    from app.services.grades import scale
    assert svc.letter_of(gpa, scale(db)) == letter

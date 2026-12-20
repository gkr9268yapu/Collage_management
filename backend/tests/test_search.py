"""Stage 10c: search finds only what each role may see; My teachers shows the student's teachers with
email (never a phone number)."""
from app.models import User
from tests.conftest import auth, make_user
from tests.test_assignments import new

API = "/api/v1"


def find(client, headers, q) -> list[tuple[str, str]]:
    r = client.get(f"{API}/search", params={"q": q}, headers=headers)
    assert r.status_code == 200, r.text
    return [(h["kind"], h["title"]) for h in r.json()["hits"]]


def kinds(client, headers, q) -> set[str]:
    return {k for k, _ in find(client, headers, q)}


# ---------- students ----------
def test_student_finds_own_classes_and_published_work_only(client, world):
    t1, s1, s2 = auth(client, "T001", "teacher"), auth(client, "S001", "student"), auth(client, "S002", "student")
    new(client, t1, world.it_n, title="Network essay")
    new(client, t1, world.it_n, title="Network draft", publish=False)
    new(client, t1, world.it_n, kind="discussion", title="DQ network basics", questions=["Why?"])

    hits = find(client, s1, "IT101")
    assert hits == [("class", "IT101 · N"), ("class", "IT101 · N")]  # current and completed, not planned
    assert sorted(find(client, s1, "network")) == [("assignment", "Network essay"), ("dq", "DQ network basics")]
    assert find(client, s2, "network") == []  # not their class
    assert find(client, s2, "IT101") == []
    assert "student" not in kinds(client, s1, "S00") and "teacher" not in kinds(client, s1, "T00")  # no people


def test_hits_point_to_the_right_place(client, world):
    t1, s1 = auth(client, "T001", "teacher"), auth(client, "S001", "student")
    a = new(client, t1, world.it_n, title="Network essay").json()
    hit = client.get(f"{API}/search", params={"q": "essay"}, headers=s1).json()["hits"][0]
    assert hit == {"kind": "assignment", "id": a["id"], "title": "Network essay",
                   "subtitle": "Assignment · IT101 · N", "offering_id": world.it_n.id, "program_id": None}
    hit = client.get(f"{API}/search", params={"q": "python"}, headers=auth(client, "S002", "student")).json()["hits"][0]
    assert (hit["kind"], hit["id"], hit["subtitle"]) == ("class", world.py_m.id, "Basic of Python · Jan-Feb 2027")


# ---------- teachers ----------
def test_teacher_finds_own_classes_work_drafts_and_students(client, world):
    t1, t2 = auth(client, "T001", "teacher"), auth(client, "T002", "teacher")
    new(client, t1, world.it_n, title="Network draft", publish=False)
    assert find(client, t1, "draft") == [("assignment", "Network draft")]
    assert find(client, t2, "draft") == []
    assert find(client, t1, "S00") == [("student", "student S001")]  # only students of their classes
    assert find(client, t2, "S00") == [("student", "student S002")]
    assert find(client, t1, "student s001") == [("student", "student S001")]  # by name, any case
    assert "teacher" not in kinds(client, t1, "T00")
    assert find(client, t2, "IT101") == []


# ---------- admin ----------
def test_admin_finds_people_subjects_and_classes(client, db, world, admin_headers):
    make_user(db, "teacher", "T009", full_name="Anita Sharma", email="anita@college.edu", is_active=False)
    assert find(client, admin_headers, "anita@college") == [("teacher", "Anita Sharma")]
    hit = client.get(f"{API}/search", params={"q": "Anita"}, headers=admin_headers).json()["hits"][0]
    assert hit["subtitle"] == "T009 · inactive"
    assert find(client, admin_headers, "M001") == [("student", "student M001")]
    hits = find(client, admin_headers, "IT101")
    assert ("subject", "IT101 · Information Technology") in hits
    assert hits.count(("class", "IT101 · N")) == 3  # admin sees planned sessions too
    subject = next(h for h in client.get(f"{API}/search", params={"q": "MB101"}, headers=admin_headers).json()["hits"]
                   if h["kind"] == "subject")
    assert subject["program_id"] == world.mba.id and subject["subtitle"] == "MBA"


# ---------- the query ----------
def test_short_and_tricky_queries(client, world, admin_headers):
    assert find(client, admin_headers, "s") == []  # fewer than 2 letters
    assert find(client, admin_headers, "  ") == []
    assert find(client, admin_headers, "%%") == []  # LIKE wildcards are plain letters
    assert find(client, admin_headers, "__") == []
    assert client.get(f"{API}/search", params={"q": "x" * 101}, headers=admin_headers).status_code == 422
    assert client.get(f"{API}/search", headers=admin_headers).status_code == 422
    assert client.get(f"{API}/search", params={"q": "IT"}).status_code == 401


def test_at_most_8_of_each_kind(client, db, world, admin_headers):
    for i in range(12):
        make_user(db, "teacher", f"X{i:02d}", full_name=f"Extra Teacher {i}")
    assert len(find(client, admin_headers, "Extra Teacher")) == 8


# ---------- My teachers ----------
def test_my_teachers_this_session_with_email_and_no_phone(client, db, world):
    world.teacher1.email, world.teacher1.phone = "t1@college.edu", "9800000000"
    world.teacher1.teacher_profile.designation = "Lecturer"
    db.add(world.teacher1)
    db.commit()
    rows = client.get(f"{API}/me/teachers", headers=auth(client, "S001", "student")).json()
    assert rows == [{"teacher_id": world.teacher1.id, "full_name": "teacher T001", "designation": "Lecturer",
                     "email": "t1@college.edu", "offering_id": world.it_n.id, "subject_code": "IT101",
                     "subject_name": "Information Technology", "section_name": "N", "photo_id": None}]  # not old/planned
    assert "9800000000" not in str(rows)
    assert client.get(f"{API}/me/teachers", headers=auth(client, "S003", "student")).json() == []  # no classes


def test_my_teachers_hides_inactive_teachers_and_is_for_students(client, db, world):
    db.get(User, world.teacher2.id).is_active = False
    db.commit()
    assert client.get(f"{API}/me/teachers", headers=auth(client, "S002", "student")).json() == []
    for login_id, role in (("T001", "teacher"), ("admin1", "admin")):
        assert client.get(f"{API}/me/teachers", headers=auth(client, login_id, role)).status_code == 403

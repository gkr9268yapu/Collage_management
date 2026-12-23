"""The made-up files in docs/samples/ import without errors, in the order the admin does it."""
from pathlib import Path

from tests.conftest import auth, make_user

SAMPLES = Path(__file__).parents[2] / "docs" / "samples"
API = "/api/v1/admin"
PROGRAMS = {
    "BIT": ("Bachelor of Information Technology", ["N", "M"],
            {"CSE101": "Programming in Python", "CSE215": "Data Structures and Algorithms",
             "CSE105": "Database Management Systems"}),
    "BBA": ("Bachelor of Business Administration", ["A", "B"],
            {"MGT101": "Principles of Management", "ACC101": "Financial Accounting"}),
}


def test_the_sample_files_import(client, db):
    make_user(db, "admin", "admin1")
    headers = auth(client, "admin1", "admin")

    def post(path, **kw):
        r = client.post(f"{API}{path}", headers=headers, **kw)
        assert r.status_code in (200, 201), r.text
        return r.json()

    def upload(path, name):
        return post(path, files={"file": (name, (SAMPLES / name).read_bytes(), "text/csv")})

    for code, (name, sections, subjects) in PROGRAMS.items():
        pid = post("/programs", json={"code": code, "name": name})["id"]
        for s in sections:
            post("/sections", json={"program_id": pid, "name": s})
        added = upload(f"/programs/{pid}/subjects/import", f"subjects_{code.lower()}.csv")["created"]
        assert {s["code"]: s["name"] for s in added} == subjects
    assert [s["name"] for s in upload("/academic-sessions/import", "sessions.csv")["created"]] == ["Dec-Jan", "Feb-Mar"]
    sessions = client.get(f"{API}/academic-sessions", headers=headers).json()
    sid = next(s["id"] for s in sessions if s["name"] == "Dec-Jan")
    r = client.patch(f"{API}/academic-sessions/{sid}/status", headers=headers, json={"status": "current"})
    assert r.status_code == 200, r.text

    assert len(upload("/teachers/import", "teachers.csv")["created"]) == 5
    assert len(upload("/students/import", "students.csv")["created"]) == 10
    done = upload("/timetable/import", "timetable.csv")
    # N 3 and M 3 students x 3 subjects, A 2 and B 2 students x 2 subjects
    assert (done["rows"], done["classes_created"], done["teachers_assigned"], done["students_enrolled"]) == (10, 10, 10, 26)

"""Many subjects of one program from a file: all or nothing, only that program."""
from sqlalchemy import select

from app.models import Subject

API = "/api/v1/admin"


def send(client, headers, program_id, rows, preview=False):
    content = "\n".join(",".join(r) for r in rows).encode()
    return client.post(f"{API}/programs/{program_id}/subjects/import?preview={str(preview).lower()}", headers=headers,
                       files={"file": ("subjects.csv", content, "text/csv")})


def codes(db, program):
    db.rollback()
    return {s.code: (s.name, s.credits) for s in db.scalars(select(Subject).where(Subject.program_id == program.id))}


GOOD = [["Code", "Name", "Credits"], ["cse215", "Data Structures", "3"], ["ENG101", "Academic Writing", "1.5"],
        ["SOC110", "Art and Culture", ""]]


def test_preview_then_import(client, db, world, admin_headers):
    r = send(client, admin_headers, world.bit.id, GOOD, preview=True)
    assert r.status_code == 201, r.text
    assert r.json()["preview"] is True and len(r.json()["created"]) == 3
    assert r.json()["columns"] == {"subject_code": "Code", "subject_name": "Name", "credits": "Credits"}
    assert set(codes(db, world.bit)) == {"IT101", "PY101"}
    assert send(client, admin_headers, world.bit.id, GOOD).status_code == 201
    now = codes(db, world.bit)
    assert (now["CSE215"][0], float(now["CSE215"][1]), float(now["ENG101"][1]), now["SOC110"][1]) == (
        "Data Structures", 3, 1.5, None)
    assert set(codes(db, world.mba)) == {"MB101"}  # the other program is not touched


def test_every_problem_is_listed_and_nothing_is_saved(client, db, world, admin_headers):
    r = send(client, admin_headers, world.bit.id, [
        ["subject_code", "subject_name", "credits"], ["NEW1", "Fine", "3"], ["it101", "Already there", "3"],
        ["NEW1", "Twice", "3"], ["NEW2", "", "3"], ["NEW3", "Bad credits", "three"]])
    assert r.status_code == 422
    assert [e["line"] for e in r.json()["detail"]["errors"]] == [3, 4, 5, 6]
    assert set(codes(db, world.bit)) == {"IT101", "PY101"}
    # the same code in another program is fine
    assert send(client, admin_headers, world.mba.id, [["subject_code", "subject_name"], ["IT101", "IT"]]).status_code == 201
    assert send(client, admin_headers, 9999, GOOD).status_code == 404

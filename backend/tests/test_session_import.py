"""Academic sessions from a file: dates in several spellings, class days, holidays; all or nothing."""
import io
from datetime import date

import pytest
from openpyxl import Workbook
from sqlalchemy import func, select

from app.models import AcademicSession

URL = "/api/v1/admin/academic-sessions"


def send(client, headers, rows, preview=False):
    """rows: lists of cells, sent tab-separated like a paste from Excel."""
    content = "\n".join("\t".join(r) for r in rows).encode()
    return client.post(f"{URL}/import?preview={str(preview).lower()}", headers=headers,
                       files={"file": ("s.tsv", content, "text/plain")})


def count(db):
    db.rollback()
    return db.scalar(select(func.count()).select_from(AcademicSession))


HEAD = ["session", "start_date", "end_date", "weeks", "class_days", "holidays"]


def test_import_with_and_without_the_optional_columns(client, db, world, admin_headers):
    rows = [HEAD,
            ["Dec-Jan", "2026-12-07", "2027-01-29", "8", "Mon-Fri", "2026-12-25 Christmas; 2027-01-11 Prithvi Jayanti"],
            ["Feb-Mar", "1 Feb 2027", "26 March 2027", "", "", ""],
            ["Apr-May", "2027-04-04", "2027-05-28", "", "Sun-Fri", ""]]
    before = count(db)
    r = send(client, admin_headers, rows, preview=True)
    assert r.status_code == 201, r.text
    assert count(db) == before  # only checked
    r = send(client, admin_headers, rows)
    assert r.status_code == 201, r.text
    one, two, three = r.json()["created"]
    assert (one["weeks"], one["class_weekdays"], one["class_days"]) == (8, [1, 2, 3, 4, 5], 38)  # 40 - 2 holidays
    assert one["holidays"] == [{"date": "2026-12-25", "name": "Christmas"}, {"date": "2027-01-11", "name": "Prithvi Jayanti"}]
    assert (two["start_date"], two["end_date"], two["weeks"], two["class_days"]) == ("2027-02-01", "2027-03-26", 8, 40)
    assert three["class_weekdays"] == [1, 2, 3, 4, 5, 7]
    saved = {s["name"]: s for s in client.get(URL, headers=admin_headers).json()}
    assert saved["Dec-Jan"]["status"] == "planned"  # nobody but the office sees it yet
    assert (saved["Dec-Jan"]["class_days"], len(saved["Dec-Jan"]["holidays"])) == (38, 2)


def test_real_excel_dates(client, world, admin_headers):
    book = Workbook()
    book.active.append(["Session Name", "Start Date", "End Date"])
    book.active.append(["Dec-Jan", date(2026, 12, 7), date(2027, 1, 29)])
    out = io.BytesIO()
    book.save(out)
    r = client.post(f"{URL}/import", headers=admin_headers, files={"file": ("s.xlsx", out.getvalue())})
    assert r.status_code == 201, r.text
    assert (r.json()["created"][0]["start_date"], r.json()["created"][0]["weeks"]) == ("2026-12-07", 8)


@pytest.mark.parametrize(("start", "end", "expected"), [
    ("7/12/2026", "29/1/2027", "2026-12-07"),  # 29 shows: day first
    ("12/7/2026", "1/29/2027", "2026-12-07"),  # Excel in the USA: month first
])
def test_dates_with_slashes_when_the_file_shows_the_order(client, world, admin_headers, start, end, expected):
    r = send(client, admin_headers, [HEAD[:3], ["Dec-Jan", start, end]])
    assert r.status_code == 201, r.text
    assert (r.json()["created"][0]["start_date"], r.json()["created"][0]["end_date"]) == (expected, "2027-01-29")


def test_a_date_with_two_meanings_is_never_guessed(client, db, world, admin_headers):
    before = count(db)
    r = send(client, admin_headers, [HEAD[:3], ["Dec-Jan", "7/12/2026", "5/2/2027"]])
    assert r.status_code == 422 and "could be two different days" in str(r.json()["detail"])
    r = send(client, admin_headers, [HEAD[:3], ["A", "25/12/2026", "29/1/2027"], ["B", "2/25/2027", "3/3/2027"]])
    assert r.status_code == 422 and "mixes day/month and month/day" in r.json()["detail"]
    assert count(db) == before


def test_every_problem_is_listed_and_nothing_is_saved(client, db, world, admin_headers):
    before = count(db)
    good = ["2027-06-01", "2027-07-01"]
    r = send(client, admin_headers, [
        HEAD, ["Fine", *good, "", "", ""], ["jan-feb 2027", *good, "", "", ""], ["FINE", *good, "", "", ""],
        ["Back", "2027-07-01", "2027-06-01", "", "", ""], ["When", "soon", "2027-07-01", "", "", ""],
        ["Days", *good, "", "Funday", ""], ["Out", *good, "", "", "2027-08-01 Late"],
        ["Twice", *good, "", "", "2027-06-02 A; 2027-06-02 B"], ["Weeks", *good, "many", "", ""], ["", *good, "", "", ""]])
    assert r.status_code == 422
    errors = {e["line"]: e["error"] for e in r.json()["detail"]["errors"]}
    assert sorted(errors) == [3, 4, 5, 6, 7, 8, 9, 10, 11], errors
    assert "already exists" in errors[3] and "repeated (line 2)" in errors[4] and "on or after" in errors[5]
    assert "'soon' is not a date" in errors[6] and "'Funday'" in errors[7] and "outside the session" in errors[8]
    assert count(db) == before

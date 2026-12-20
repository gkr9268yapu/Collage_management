"""Stage 8b: imports read CSV (any separator / encoding), pasted rows, Excel .xlsx/.xls and .ods,
match the college's own column names, and can be checked first (preview) without saving."""
import io

import openpyxl
import pytest
import xlwt
from odf.opendocument import OpenDocumentSpreadsheet
from odf.table import Table, TableCell, TableRow
from odf.text import P
from sqlalchemy import func, select

from app.models import ClassOffering, CollegeInfo, StudentProfile, User

STUDENTS = "/api/v1/admin/students/import"
TIMETABLE = "/api/v1/admin/timetable/import"

# a typical export from another system: a title row, the college's own column names, extra columns
ROWS = [
    ["Student list 2027", "", "", "", "", ""],
    ["S.N.", "Roll No.", "Student Name", "Programme", "Section", "Batch"],
    [1, "B27-001", "Asha Rai", "BIT", "N", 2027],
    [2, "B27-002", "Bikash Lama", "bit", "m", 2027],
]


def xlsx(rows) -> bytes:
    book = openpyxl.Workbook()
    for row in rows:
        book.active.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def xls(rows) -> bytes:
    book = xlwt.Workbook()
    sheet = book.add_sheet("Students")
    for r, row in enumerate(rows):
        for c, v in enumerate(row):
            sheet.write(r, c, v)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def ods(rows, tmp_path) -> bytes:
    doc = OpenDocumentSpreadsheet()
    table = Table(name="Students")
    for row in rows:
        tr = TableRow()
        for v in row:
            cell = TableCell(valuetype="float", value=v) if isinstance(v, int) else TableCell(valuetype="string")
            cell.addElement(P(text=str(v)))
            tr.addElement(cell)
        tr.addElement(TableCell(numbercolumnsrepeated=16000))  # LibreOffice pads rows like this
        table.addElement(tr)
    table.addElement(TableRow(numberrowsrepeated=1000000))  # ... and the sheet too
    doc.spreadsheet.addElement(table)
    path = tmp_path / "s.ods"
    doc.save(str(path))
    return path.read_bytes()


def text(rows, sep=",", encoding="utf-8") -> bytes:
    return "\n".join(sep.join(str(v) for v in row) for row in rows).encode(encoding)


def send(client, headers, content: bytes, name="students", url=STUDENTS, preview=False):
    return client.post(url + ("?preview=true" if preview else ""), files={"file": (name, content)}, headers=headers)


def students(db) -> dict[str, tuple[str, int]]:
    return {no: (name, year) for no, name, year in db.execute(
        select(StudentProfile.student_no, User.full_name, StudentProfile.batch_year)
        .join(User, User.id == StudentProfile.user_id).where(StudentProfile.student_no.like("B27-%")))}


@pytest.mark.parametrize("kind", ["xlsx", "xls", "ods", "csv", "semicolon", "pasted", "ansi", "utf16"])
def test_every_format_is_read(client, db, world, admin_headers, tmp_path, kind):
    rows = [list(r) for r in ROWS]
    rows[3][2] = "Bikash Lamé"  # a letter that is not plain English
    content = {
        "xlsx": lambda: xlsx(rows), "xls": lambda: xls(rows), "ods": lambda: ods(rows, tmp_path),
        "csv": lambda: text(rows), "semicolon": lambda: text(rows, ";"),  # Excel in many countries
        "pasted": lambda: text(rows, "\t"),  # copied from Excel / Google Sheets
        "ansi": lambda: text(rows, encoding="cp1252"),  # Excel's plain "CSV" on Windows
        "utf16": lambda: b"\xff\xfe" + text(rows, "\t", "utf-16-le"),  # Excel's "Unicode text"
    }[kind]()
    r = send(client, admin_headers, content, name="any-name")  # the type comes from the content
    assert r.status_code == 201, r.text
    assert r.json()["columns"] == {"student_no": "Roll No.", "full_name": "Student Name",
                                   "program_code": "Programme", "section_name": "Section", "batch_year": "Batch"}
    assert students(db) == {"B27-001": ("Asha Rai", 2027), "B27-002": ("Bikash Lamé", 2027)}


def test_the_colleges_own_column_names(client, db, world, admin_headers):
    rows = [["Symbol Number", "Full Name", "Faculty"], ["B27-001", "Asha Rai", "BIT"]]
    assert "Missing column(s): student_no (or 'student no', 'student number', 'roll no')" in send(
        client, admin_headers, text(rows)).json()["detail"]
    db.add(CollegeInfo(id=1, name="MIT College", short_name="MIT", app_id="com.mitcollege.app",
                       import_columns={"student_no": ["Symbol Number"]}))
    db.commit()
    r = send(client, admin_headers, text(rows))
    assert r.status_code == 201, r.text
    assert r.json()["columns"]["student_no"] == "Symbol Number"


def test_problems_are_explained(client, world, admin_headers):
    def detail(content: bytes) -> str:
        r = send(client, admin_headers, content)
        assert r.status_code in (413, 422), r.text
        return str(r.json()["detail"])
    assert "could both be full_name" in detail(text([["student_no", "Name", "Student Name", "program_code"]]))
    assert "The file's columns are: 'Roll', 'Who'" in detail(text([["Roll", "Who"], ["1", "x"]]))
    assert detail(text([["student_no", "full_name", "program_code"]])) == "The file has a header but no data rows"
    assert detail(b"\n\n") == "The file is empty"
    assert "not a CSV, Excel" in detail(b"MZ\x90\x00\x03\x00\x00\x00 a program")
    assert "looks damaged" in detail(b"PK\x03\x04" + b"\x00" * 26 + b"junk")
    assert "larger than 5 MB" in detail(b"a" * 5_000_001)
    many = [["student_no", "full_name", "program_code"]] + [[f"X{i}", "A", "BIT"] for i in range(1001)]
    assert "more than 1000 rows" in detail(xlsx(many))
    # row errors still name the line in the file (the title row counts)
    bad = [list(r) for r in ROWS]
    bad[3][3] = "BBS"
    assert "'line': 4, 'error': \"unknown program_code 'BBS'\"" in detail(xlsx(bad))


def test_damaged_zip_is_refused(client, world, admin_headers):
    z = io.BytesIO()
    import zipfile
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("hello.txt", "hi")
    r = send(client, admin_headers, z.getvalue())
    assert r.status_code == 422 and "not a spreadsheet" in r.json()["detail"]


def test_preview_checks_but_saves_nothing(client, db, world, admin_headers):
    r = send(client, admin_headers, xlsx(ROWS), preview=True)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["preview"] is True
    assert [(p["login_id"], p["full_name"], p["temporary_password"]) for p in body["created"]] == [
        ("B27-001", "Asha Rai", None), ("B27-002", "Bikash Lama", None)]
    assert students(db) == {}
    r = send(client, admin_headers, xlsx(ROWS))
    assert r.json()["preview"] is False and all(p["temporary_password"] for p in r.json()["created"])
    db.rollback()  # end this test's read snapshot to see the new rows
    assert len(students(db)) == 2


def test_timetable_and_enrollment_previews(client, db, world, admin_headers):
    sheet = xlsx([["Term", "Course Code", "Section", "Teacher ID"], ["Mar-Apr 2027", "PY101", "N", "T002"]])
    before = db.scalar(select(func.count()).select_from(ClassOffering))
    r = send(client, admin_headers, sheet, url=TIMETABLE, preview=True)
    assert r.status_code == 200, r.text
    assert (r.json()["classes_created"], r.json()["preview"]) == (1, True)
    assert r.json()["columns"] == {"session": "Term", "subject_code": "Course Code", "section_name": "Section",
                                   "employee_no": "Teacher ID"}
    assert db.scalar(select(func.count()).select_from(ClassOffering)) == before

    url = f"/api/v1/admin/offerings/{world.it_n.id}/enrollments/import"
    r = send(client, admin_headers, text([["Roll No"], ["S003"]]), url=url, preview=True)
    assert (r.json()["enrolled"], r.json()["preview"]) == (1, True)
    r = send(client, admin_headers, text([["Roll No"], ["S003"]]), url=url)
    assert (r.json()["enrolled"], r.json()["preview"]) == (1, False)

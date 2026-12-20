"""Read an import file in any common format and match its columns to ours.

Accepted: CSV / TSV / text pasted from Excel or Google Sheets (comma, semicolon, tab or | between
values; UTF-8, UTF-16 or Windows "ANSI"), Excel .xlsx and old .xls, OpenDocument .ods (LibreOffice,
Google Sheets download). The type is found from the file's content, not its name.

Column names are matched without caring about capitals, spaces, dots, dashes and underscores
("Roll No." = "roll_no"). For each of our columns we accept, in this order:
  1. our own name (student_no),
  2. the college's own names from college.json "import_columns" (saved in college_info),
  3. common names (app.core.college.IMPORT_FIELDS: "Roll No", "Registration No", ...).
Other columns in the file are ignored. A title row above the header (e.g. "Student list 2027") is skipped.
"""
import csv
import io
import re
import zipfile
from dataclasses import dataclass
from datetime import date, datetime, time

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.college import IMPORT_FIELDS
from app.models import CollegeInfo

MAX_IMPORT_BYTES = 5_000_000
MAX_ROWS = 1000  # each new account's password hash takes ~50 ms
MAX_UNZIPPED = 60_000_000  # an .xlsx / .ods is a zip; refuse "zip bombs"
HEADER_SEARCH = 10  # the header may be one of the first 10 rows


def _http(code: int, detail) -> HTTPException:
    return HTTPException(code, detail)


def _bad(msg: str) -> HTTPException:
    return _http(status.HTTP_422_UNPROCESSABLE_CONTENT, msg)


def norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


@dataclass
class Table:
    rows: list[tuple[int, dict[str, str]]]  # (line in the file, {our column: value})
    columns: dict[str, str]  # our column -> the file's header


# ---------- cell values ----------
def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        return str(int(value)) if value.is_integer() else format(value, "g")
    if isinstance(value, datetime):
        return value.date().isoformat() if value.time() == time(0) else value.isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    return str(value).strip()


# ---------- readers: each returns a list of rows (lists of text) ----------
def _check_zip(content: bytes) -> zipfile.ZipFile:
    try:
        z = zipfile.ZipFile(io.BytesIO(content))
    except zipfile.BadZipFile:
        raise _bad("The file looks damaged. Open it in Excel, save it again and retry.") from None
    if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED:
        raise _bad("The spreadsheet is too large when opened. Keep only the needed rows and retry.")
    return z


def _limit(rows_iter):
    """Stop reading early when a file has far too many rows."""
    rows = []
    for row in rows_iter:
        rows.append(row)
        if len(rows) > MAX_ROWS + HEADER_SEARCH + 50:
            break
    return rows


def _read_xlsx(content: bytes) -> list[list[str]]:
    import openpyxl
    _check_zip(content)
    try:
        book = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception:  # openpyxl raises many kinds of errors for broken files
        raise _bad("Can't read this Excel file. Open it in Excel, save it again as .xlsx and retry.") from None
    try:
        sheet = book.worksheets[0]
        return _limit([_text(v) for v in row] for row in sheet.iter_rows(values_only=True))
    finally:
        book.close()


def _read_xls(content: bytes) -> list[list[str]]:
    import xlrd
    try:
        book = xlrd.open_workbook(file_contents=content)
    except Exception:
        raise _bad("Can't read this old Excel (.xls) file. Save it as .xlsx or CSV and retry.") from None
    sheet = book.sheet_by_index(0)

    def cell(c):
        if c.ctype == xlrd.XL_CELL_DATE:
            return _text(xlrd.xldate_as_datetime(c.value, book.datemode))
        if c.ctype == xlrd.XL_CELL_BOOLEAN:
            return _text(bool(c.value))
        return _text(c.value)
    return _limit([cell(c) for c in sheet.row(r)] for r in range(sheet.nrows))


def _read_ods(content: bytes) -> list[list[str]]:
    from odf import teletype
    from odf.opendocument import load
    from odf.table import Table as OdsTable
    from odf.table import TableRow
    _check_zip(content)
    try:
        doc = load(io.BytesIO(content))
        sheet = doc.spreadsheet.getElementsByType(OdsTable)[0]
    except Exception:
        raise _bad("Can't read this .ods file. Save it again (or as .xlsx / CSV) and retry.") from None

    def rows():
        for row in sheet.getElementsByType(TableRow):
            values: list[str] = []
            for c in row.childNodes:
                if c.qname[1] not in ("table-cell", "covered-table-cell"):
                    continue
                repeat = int(c.getAttribute("numbercolumnsrepeated") or 1)
                kind = c.getAttribute("valuetype")
                if kind in ("float", "percentage", "currency"):
                    v = _text(float(c.getAttribute("value")))
                elif kind == "date":
                    v = (c.getAttribute("datevalue") or "")[:10]
                else:
                    v = teletype.extractText(c).strip()
                values.extend([v] * (repeat if v else min(repeat, 50)))  # empty cells repeat up to 16k times
            row_repeat = int(row.getAttribute("numberrowsrepeated") or 1)
            if any(values):
                yield from [values] * min(row_repeat, MAX_ROWS + 1)
            else:
                yield []
    return _limit(rows())


def _decode(content: bytes) -> str:
    if content[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return content.decode("utf-16")
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return content.decode("cp1252", errors="replace")  # Excel's "CSV" on Windows (ANSI)


def _read_text(content: bytes) -> list[list[str]]:
    if b"\x00" in content[:4096] and content[:2] not in (b"\xff\xfe", b"\xfe\xff"):
        raise _bad("This is not a CSV, Excel or OpenDocument file.")
    text = _decode(content)
    first = next((line for line in text.splitlines() if line.strip()), "")
    counts = {d: first.count(d) for d in ("\t", ";", ",", "|")}
    delimiter = max(counts, key=counts.get) if any(counts.values()) else ","
    return _limit([cell.strip() for cell in row] for row in csv.reader(io.StringIO(text), delimiter=delimiter))


def read_rows(content: bytes) -> list[list[str]]:
    if len(content) > MAX_IMPORT_BYTES:
        raise _http(status.HTTP_413_CONTENT_TOO_LARGE, "The file is larger than 5 MB")
    if content.startswith(b"PK\x03\x04"):
        names = _check_zip(content).namelist()
        if "mimetype" in names and b"opendocument.spreadsheet" in content[:200]:
            return _read_ods(content)
        if "xl/workbook.xml" in names:
            return _read_xlsx(content)
        raise _bad("This zip file is not a spreadsheet. Use CSV, .xlsx, .xls or .ods.")
    if content.startswith(b"\xd0\xcf\x11\xe0"):
        return _read_xls(content)
    return _read_text(content)


# ---------- columns ----------
def names_for(field: str, college: dict[str, list[str]]) -> list[str]:
    """Every header name accepted for one of our columns, best first."""
    return [field, *college.get(field, []), *IMPORT_FIELDS.get(field, [])]


def _match(headers: list[str], fields: list[str], college: dict[str, list[str]]) -> dict[str, int]:
    """our column -> index of the file's column. Raises if two file columns fit one of ours."""
    by_norm: dict[str, list[int]] = {}
    for i, h in enumerate(headers):
        if h.strip():
            by_norm.setdefault(norm(h), []).append(i)
    found: dict[str, int] = {}
    taken: set[int] = set()
    for priority in range(3):  # exact names first, then the college's, then common names
        for field in fields:
            if field in found:
                continue
            names = [field] if priority == 0 else college.get(field, []) if priority == 1 else IMPORT_FIELDS.get(field, [])
            hits = sorted({i for n in names for i in by_norm.get(norm(n), []) if i not in taken})
            if len(hits) > 1:
                both = " and ".join(repr(headers[i]) for i in hits[:2])
                raise _bad(f"Columns {both} could both be {field}. Rename or delete one of them.")
            if hits:
                found[field] = hits[0]
                taken.add(hits[0])
    return found


def read_table(db: Session, content: bytes, required: list[str], optional: list[str] = ()) -> Table:
    """The rows of an import file as {our column: value}, with their line numbers in the file."""
    rows = read_rows(content)
    info = db.get(CollegeInfo, 1)
    college = (info.import_columns if info else None) or {}
    fields = [*required, *[f for f in optional if f not in required]]

    header_at, found, first_filled, best = None, {}, None, {}
    for i, row in enumerate(rows[:HEADER_SEARCH]):
        if not any(row):
            continue
        match = _match(row, fields, college)
        if all(f in match for f in required):
            header_at, found = i, match
            break
        if first_filled is None:  # remembered for the error message
            first_filled, best = i, match
    if header_at is None:
        if first_filled is None:
            raise _bad("The file is empty")
        missing = [f for f in required if f not in best]
        hints = "; ".join(f"{f} (or {', '.join(repr(n) for n in names_for(f, college)[1:4])})" for f in missing)
        seen = ", ".join(repr(h) for h in rows[first_filled] if h)
        raise _bad(f"Missing column(s): {hints}. The file's columns are: {seen}. Rename the column in the file, "
                   "or add the college's name for it under import_columns in college.json.")

    headers = rows[header_at]
    data: list[tuple[int, dict[str, str]]] = []
    for offset, row in enumerate(rows[header_at + 1:], start=header_at + 2):  # line numbers start at 1
        values = {f: (row[i].strip() if i < len(row) else "") for f, i in found.items()}
        if any(values.values()):
            data.append((offset, values))
    if not data:
        raise _bad("The file has a header but no data rows")
    if len(data) > MAX_ROWS:
        raise _bad(f"The file has more than {MAX_ROWS} rows. Split it into smaller files.")
    return Table(rows=data, columns={f: headers[i] for f, i in found.items()})

"""Stage 12a: the full details of a student (the college's enrollment form).
The office fills them in, the student reads their own, a teacher never gets them."""
import io

import openpyxl
import pytest
from sqlalchemy import select

from app.core.college import IMPORT_FIELDS
from app.core.nepal import PROVINCE_OF, PROVINCES, find
from app.core.student_fields import DETAILS, GROUPS, IN_USERS, LONG_LABELS, PLACES
from app.models import StudentProfile, User
from app.services.table_import import norm
from tests.conftest import auth

API = "/api/v1"
SAMPLE = {"date": "2006-05-14", "year": "2026", "email": "second@example.com", "phone": "+977 9800000001"}


def sample(key: str) -> str:
    d = DETAILS[key]
    if key == "email":
        return "first@example.com"
    return d.options[-1] if d.options else SAMPLE.get(d.kind) or f"{key}"[:d.max]


def values(groups: list[dict]) -> dict:
    return {f["key"]: f["value"] for g in groups for f in g["fields"]}


@pytest.fixture
def url(world):
    return f"{API}/admin/students/{world.student1.id}"


def put(client, url, h, **details):
    return client.put(url, json={"details": details}, headers=h)


def test_every_detail_is_saved_and_read(client, world, admin_headers, url):
    want = {k: sample(k) for k in DETAILS}
    r = put(client, url, admin_headers, **want)
    assert r.status_code == 200, r.text
    assert values(r.json()["details"]) == want
    assert values(client.get(url, headers=admin_headers).json()["details"]) == want
    page = client.get(f"{API}/students/{world.student1.id}", headers=admin_headers).json()["student"]["private"]
    assert values(page["details"]) == want
    # the older fields are the same details
    assert (page["guardian_name"], page["address"]) == (want["guardian_name"], want["address"])


def test_nothing_known_is_null_and_nothing_is_required(client, world, admin_headers, url):
    assert put(client, url, admin_headers, national_id="12-34").status_code == 200
    r = put(client, url, admin_headers, national_id="  ", sevis_id=None)
    assert r.status_code == 200
    v = values(r.json()["details"])
    assert v["national_id"] is None and v["sevis_id"] is None
    made = client.post(f"{API}/admin/students", headers=admin_headers,
                       json={"student_no": "N1", "full_name": "New One", "program_id": world.bit.id})
    assert made.status_code == 201


def test_only_what_is_sent_changes(client, admin_headers, url):
    put(client, url, admin_headers, national_id="12-34", address_city="Pokhara")
    v = values(put(client, url, admin_headers, address_city="Butwal").json()["details"])
    assert (v["national_id"], v["address_city"]) == ("12-34", "Butwal")
    # the older app sends no details at all
    r = client.put(url, json={"guardian_name": "Ram Rai", "address": "Lakeside 6"}, headers=admin_headers)
    v = values(r.json()["details"])
    assert (v["guardian_name"], v["address"], v["national_id"]) == ("Ram Rai", "Lakeside 6", "12-34")


@pytest.mark.parametrize("key, text, says", [
    ("ea_signed_on", "14/05/2006", "EA signed on is not a date"),
    ("enrollment_year", "soon", "Enrollment year is not a year"),
    ("gender", "x", "Gender must be Female, Male or Other"),
    ("second_email", "not-an-email", "Second email is not an email address"),
    ("contact2_city", "x" * 81, "Emergency contact 2: City is too long"),
    ("password_hash", "x", "password_hash is not a detail of a student"),
    ("student_no", "x", "student_no is not a detail of a student"),
])
def test_a_wrong_value_is_told_and_nothing_is_saved(client, admin_headers, url, key, text, says):
    r = put(client, url, admin_headers, national_id="9", **{key: text})
    assert r.status_code == 422 and says in r.json()["detail"]
    assert values(client.get(url, headers=admin_headers).json()["details"])["national_id"] is None


def test_the_shown_name_follows_first_middle_and_last(client, admin_headers, url):
    r = put(client, url, admin_headers, first_name="Asha", last_name="Rai")
    assert r.json()["full_name"] == "Asha Rai"
    # the form sends the old full name along: it still follows
    r = client.put(url, json={"full_name": "Asha Rai", "details": {"middle_name": "Devi"}}, headers=admin_headers)
    assert r.json()["full_name"] == "Asha Devi Rai"
    # typed by hand: that is the name
    r = client.put(url, json={"full_name": "A. D. Rai", "details": {"middle_name": "Kumari"}}, headers=admin_headers)
    assert r.json()["full_name"] == "A. D. Rai"
    # only a first name is not enough for a whole name; and an unrelated change leaves the name alone
    put(client, url, admin_headers, last_name="")
    assert put(client, url, admin_headers, address_city="Pokhara").json()["full_name"] == "A. D. Rai"


def test_a_new_student_with_details(client, db, world, admin_headers):
    r = client.post(f"{API}/admin/students", headers=admin_headers, json={
        "student_no": "N1", "full_name": "Asha D. Rai", "program_id": world.bit.id,
        "details": {"first_name": "Asha", "last_name": "Rai", "gender": "female", "address_district": "Kaski"}})
    assert r.status_code == 201, r.text
    p = db.scalar(select(StudentProfile).where(StudentProfile.student_no == "N1"))
    assert (p.gender, p.address_district, p.user.full_name) == ("Female", "Kaski", "Asha D. Rai")
    bad = client.post(f"{API}/admin/students", headers=admin_headers, json={
        "student_no": "N2", "full_name": "B", "program_id": world.bit.id, "details": {"gender": "?"}})
    assert bad.status_code == 422


def test_the_form_of_a_new_student_is_empty(client, admin_headers):
    groups = client.get(f"{API}/admin/student-details", headers=admin_headers).json()
    assert [g["title"] for g in groups] == [g.title for g in GROUPS]
    assert set(values(groups).values()) == {None}


def test_an_email_belongs_to_one_person(client, world, admin_headers, url):
    client.put(f"{API}/admin/students/{world.student2.id}", json={"email": "taken@example.com"}, headers=admin_headers)
    assert put(client, url, admin_headers, email="taken@example.com").status_code == 409


# ---------- who sees them ----------
def test_a_teacher_never_gets_them(client, world, admin_headers, url):
    put(client, url, admin_headers, national_id="SECRET-1", ethnic_group="SECRET-2", contact2_name="SECRET-3",
        permanent_address="SECRET-4", second_email="secret5@example.com")
    h = auth(client, "T001", "teacher")
    r = client.get(f"{API}/students/{world.student1.id}", headers=h)
    assert r.status_code == 200 and r.json()["student"]["private"] is None
    assert "secret" not in r.text.lower() and "sevis" not in r.text.lower()
    assert client.get(url, headers=h).status_code == 403
    assert client.get(f"{API}/admin/student-details", headers=h).status_code == 403
    assert put(client, url, h, national_id="1").status_code == 403
    assert client.get(f"{API}/me/details", headers=h).status_code == 403


def test_a_student_reads_only_their_own_and_changes_nothing(client, world, admin_headers, url):
    put(client, url, admin_headers, national_id="12-34")
    other = f"{API}/admin/students/{world.student2.id}"
    put(client, other, admin_headers, national_id="OTHER")
    h = auth(client, "S001", "student")
    r = client.get(f"{API}/me/details", headers=h)
    assert r.status_code == 200 and values(r.json())["national_id"] == "12-34" and "OTHER" not in r.text
    assert put(client, url, h, national_id="mine").status_code == 403
    assert client.get(other, headers=h).status_code == 403
    assert client.put(f"{API}/me/details", json={"national_id": "x"}, headers=h).status_code == 405
    client.put(f"{API}/me/contact", json={"phone": "1", "email": None, "details": {"national_id": "x"}}, headers=h)
    assert values(client.get(f"{API}/me/details", headers=h).json())["national_id"] == "12-34"


def test_lists_do_not_carry_them(client, admin_headers, url):
    put(client, url, admin_headers, national_id="SECRET-1")
    r = client.get(f"{API}/admin/students", headers=admin_headers)
    assert "SECRET-1" not in r.text and "details" not in r.json()[0]


# ---------- the import ----------
def book(*rows) -> dict:
    b = openpyxl.Workbook()
    for row in rows:
        b.active.append(row)
    out = io.BytesIO()
    b.save(out)
    return {"file": ("students.xlsx", out.getvalue(), "application/octet-stream")}


def test_the_import_takes_every_detail_by_key_or_by_name(client, db, world, admin_headers):
    more = [k for k in DETAILS if k not in IN_USERS]
    base, row = ["student_no", "full_name", "program_code"], [sample(k) for k in more]
    r = client.post(f"{API}/admin/students/import", headers=admin_headers,
                    files=book([*base, *more], ["K1", "By Key", "BIT", *row]))
    assert r.status_code == 201, r.text
    r = client.post(f"{API}/admin/students/import", headers=admin_headers,
                    files=book([*base, "phone", *[LONG_LABELS[k] for k in more]], ["K2", "By Name", "BIT", "1", *row]))
    assert r.status_code == 201, r.text
    for no, name in (("K1", "By Key"), ("K2", "By Name")):
        u = db.scalar(select(User).where(User.login_id == no))
        assert u.full_name == name  # the name of the file, not first + last
        got = client.get(f"{API}/admin/students/{u.id}", headers=admin_headers).json()["details"]
        assert {k: v for k, v in values(got).items() if k in more} == dict(zip(more, row, strict=True))


def test_the_import_reads_other_names_and_dates(client, db, world, admin_headers):
    r = client.post(f"{API}/admin/students/import", headers=admin_headers, files=book(
        ["Roll No", "Name", "Program", "Mobile", "DOB", "Sex", "City", "Agent", "EA signed", "Guardian Name"],
        ["K1", "Asha Rai", "BIT", "980", "25/12/2006", "f", "Pokhara", "y", "7/12/2026", "Ram Rai"],
        ["K2", "Bikash Lama", "BIT", "", "", "", "", "", "", ""]))
    assert r.status_code == 201, r.text
    p = db.scalar(select(StudentProfile).where(StudentProfile.student_no == "K1"))
    assert (p.user.phone, str(p.date_of_birth), p.gender, p.address_city) == ("980", "2006-12-25", "Female", "Pokhara")
    assert (p.agent, str(p.ea_signed_on), p.guardian_name) == ("Yes", "2026-12-07", "Ram Rai")  # day first, as in 25/12


def test_the_import_tells_wrong_details_with_their_line(client, db, world, admin_headers):
    r = client.post(f"{API}/admin/students/import", headers=admin_headers, files=book(
        ["student_no", "full_name", "program_code", "gender", "date_of_birth"],
        ["K1", "A", "BIT", "Male", "7/12/2006"], ["K2", "B", "BIT", "what", ""], ["K3", "C", "BIT", "", ""]))
    assert r.status_code == 422
    errors = {e["line"]: e["error"] for e in r.json()["detail"]["errors"]}
    assert "could be two different days" in errors[2] and "Gender must be" in errors[3] and 4 not in errors
    assert db.scalar(select(User).where(User.login_id == "K3")) is None


def test_no_two_columns_of_the_import_share_a_name():
    student = ["student_no", "full_name", "email", "phone", "program_code", "section_name", "batch_year",
               *[k for k in DETAILS if k not in IN_USERS]]
    # "Mobile" alone in a file is the phone, as before; next to a column "phone" it is the mobile
    seen: dict[str, str] = {}
    for field in student:
        for name in {norm(n) for n in (field, *IMPORT_FIELDS.get(field, []))}:
            assert name == "mobile" or seen.setdefault(name, field) == field, (name, field)


# ---------- change history ----------
def test_a_changed_detail_is_in_the_history_and_can_be_reverted(client, admin_headers, url):
    put(client, url, admin_headers, ethnic_group="Rai", permanent_city="Dharan")
    put(client, url, admin_headers, ethnic_group="Newar", permanent_city="Dharan", ea_signed_on="2026-12-07")
    change = client.get(f"{API}/changes", headers=admin_headers).json()[0]
    page = client.get(f"{API}/changes/{change['id']}", headers=admin_headers)
    assert "Ethnic group" in page.text and "Newar" in page.text and "7 Dec 2026" in page.text
    assert "Permanent address: City" not in page.text  # it did not change
    r = client.post(f"{API}/changes/{change['id']}/revert", json={"reason": "Wrong student"}, headers=admin_headers)
    assert r.status_code == 200, r.text
    v = values(client.get(url, headers=admin_headers).json()["details"])
    assert (v["ethnic_group"], v["permanent_city"], v["ea_signed_on"]) == ("Rai", "Dharan", None)


def test_the_list_fits_the_database():
    for key, d in DETAILS.items():
        column = User.__table__.c[key] if key in IN_USERS else StudentProfile.__table__.c[key]
        if d.kind not in ("date", "year"):
            assert column.type.length >= d.max, key
    assert len(DETAILS) == sum(len(g.fields) for g in GROUPS)  # no key twice


# ---------- provinces and districts of Nepal (Stage 13) ----------
def test_the_list_of_nepal():
    assert len(PROVINCES) == 7 and len(PROVINCE_OF) == 77 == sum(len(d) for d in PROVINCES.values())
    assert [find("province", x) for x in ("KOSHI", "Province No. 3", "Gandaki Pradesh", "province 7")] == ["Koshi", "Bagmati", "Gandaki", "Sudurpashchim"]
    assert [find("district", x) for x in ("kaski", "Kavre", "Morang District", "rukum west")] == ["Kaski", "Kavrepalanchok", "Morang", "Rukum West"]


@pytest.mark.parametrize("details, says", [
    ({"address_district": "Ktm"}, "Present address: District “Ktm” is not a district of Nepal"),
    ({"permanent_district": "Kathmndu"}, "Did you mean Kathmandu?"),
    ({"permanent_district": "Rukum"}, "is not a district of Nepal"),  # there are two, so nobody guesses
    ({"contact1_province": "Bihar"}, "Emergency contact 1: Province “Bihar” is not a province of Nepal"),
    ({"address_province": "Bagmati", "address_district": "Morang"}, "Present address: District Morang is in Koshi, not in Bagmati"),
    ({"address_province": "x", "address_district": "Morang", "address_country": "Nepal"}, "Province “x”"),
])
def test_a_place_that_is_not_in_the_list_is_refused(client, admin_headers, url, details, says):
    r = put(client, url, admin_headers, **details)
    assert r.status_code == 422 and says in r.json()["detail"], r.text


def test_province_and_district_fit_together(client, admin_headers, url):
    v = values(put(client, url, admin_headers, permanent_district="morang").json()["details"])
    assert (v["permanent_province"], v["permanent_district"]) == ("Koshi", "Morang")  # the district gives the province
    r = put(client, url, admin_headers, permanent_province="Bagmati")  # looks at what is saved
    assert "Morang is in Koshi" in r.json()["detail"]
    v = values(put(client, url, admin_headers, permanent_province="Bagmati", permanent_district=None).json()["details"])
    assert (v["permanent_province"], v["permanent_district"]) == ("Bagmati", None)
    # another country: typed freely; back to Nepal: the list again
    v = values(put(client, url, admin_headers, permanent_country="India", permanent_province="Bihar", permanent_district="Patna").json()["details"])
    assert (v["permanent_province"], v["permanent_district"]) == ("Bihar", "Patna")
    assert put(client, url, admin_headers, permanent_country=None).status_code == 422
    assert put(client, url, admin_headers, address_city="Butwal").status_code == 200  # another address is not looked at


def test_the_form_gets_the_lists(client, admin_headers):
    fields = {f["key"]: f for g in client.get(f"{API}/admin/student-details", headers=admin_headers).json() for f in g["fields"]}
    assert fields["address_province"]["options"] == list(PROVINCES) and fields["address_province"]["country"] == "address_country"
    d = fields["permanent_district"]
    assert (d["within"], d["country"], d["districts"]["Gandaki"][0]) == ("permanent_province", "permanent_country", "Baglung")
    assert fields["address_city"]["country"] is None and fields["address_city"]["districts"] == {}
    assert all(k in DETAILS for places in PLACES for k in places if k)


def test_import_with_places(client, admin_headers, db):
    def send(*rows):
        text = "student_no,full_name,program_code,Permanent address: District,Permanent address: Country\n" + "\n".join(rows)
        return client.post(f"{API}/admin/students/import", headers=admin_headers, files={"file": ("s.csv", text.encode(), "text/csv")})
    r = send("P1,One Rai,BIT,KASKI,", "P2,Two Rai,BIT,Ktm,")
    assert r.status_code == 422 and "Ktm" in r.text and "3" in r.text  # the row in the file
    assert db.scalar(select(StudentProfile).where(StudentProfile.student_no == "P1")) is None
    assert send("P1,One Rai,BIT,KASKI,", "P2,Two Rai,BIT,Patna,India").status_code in (200, 201)
    db.rollback()
    saved = {p.student_no: (p.permanent_province, p.permanent_district) for p in db.scalars(select(StudentProfile).where(StudentProfile.student_no.in_(("P1", "P2"))))}
    assert saved == {"P1": ("Gandaki", "Kaski"), "P2": (None, "Patna")}

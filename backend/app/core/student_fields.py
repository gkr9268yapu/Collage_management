"""Every detail the college keeps about a student: one list for the database, the pages, the import and the history.

A new detail needs only a line here and a column in a migration. The website and the app draw their forms and pages
from this list (the server sends it with the values), so they need no change.

`phone` and `email` are kept with the login (table users), all others in student_profiles. Three older columns got a
wider meaning in Stage 12a: guardian_name and guardian_phone are emergency contact 1, address is the first line of the
present address. They keep their names, so the older app and the change history still work.
"""
from dataclasses import dataclass

from app.core.nepal import PROVINCES

IN_USERS = ("phone", "email")

# what a student is now (student_profiles.study_status), see app/services/student_status.py
STUDYING, DROPPED_OUT, PASSED_OUT, ON_BREAK = "studying", "dropped_out", "passed_out", "on_break"
STUDY_STATUS = {STUDYING: "Studying", DROPPED_OUT: "Dropped out", PASSED_OUT: "Passed out", ON_BREAK: "Study break"}
# after a name: "Asha Rai has dropped out"
STUDY_WORDS = {STUDYING: "is studying", DROPPED_OUT: "has dropped out", PASSED_OUT: "has passed out", ON_BREAK: "is on a study break"}


@dataclass(frozen=True)
class Detail:
    key: str
    label: str
    max: int = 80  # letters
    kind: str = "text"  # text / phone / email / date / year / choice
    options: tuple[str, ...] = ()
    also: tuple[str, ...] = ()  # more names for the column of an import file


@dataclass(frozen=True)
class Group:
    key: str
    title: str
    fields: tuple[Detail, ...]
    repeats: bool = False  # its labels are used in other groups too, so elsewhere they need the title in front


def _place(prefix: str, first: str, *, district: bool = True, bare: bool = False) -> tuple[Detail, ...]:
    def also(name: str) -> tuple[str, ...]:
        return (name,) if bare else ()
    return (
        Detail(first, "Address line 1", 255),
        Detail(f"{prefix}_line2", "Address line 2", 150, also=also("address line 2")),
        Detail(f"{prefix}_city", "City", also=also("city")),
        Detail(f"{prefix}_province", "Province", also=(*also("province"), *also("state"))),
        *((Detail(f"{prefix}_district", "District", also=also("district")),) if district else ()),
        Detail(f"{prefix}_country", "Country", also=also("country")),
        Detail(f"{prefix}_postal_code", "Postal code", 20, also=(*also("postal code"), *also("zip code"))),
    )


def _contact(no: int, name: str, phone: str) -> tuple[Detail, ...]:
    first = no == 1
    return (
        Detail(name, "Name", 150, also=("guardian name", "guardian", "parent name") if first else ()),
        Detail(f"contact{no}_relationship", "Relationship", 60),
        Detail(phone, "Phone", 30, "phone", also=("guardian phone", "guardian phone no", "parent phone") if first else ()),
        Detail(f"contact{no}_phone2", "Second phone", 30, "phone"),
        *_place(f"contact{no}", f"contact{no}_address", district=False),
    )


GROUPS: tuple[Group, ...] = (
    Group("name", "Name", (
        Detail("title", "Title", 20),
        Detail("first_name", "First name", 50),
        Detail("middle_name", "Middle name", 45),
        Detail("last_name", "Last name", 50, also=("surname",)),
        Detail("preferred_name", "Preferred name", 100),
    )),
    Group("identity", "Identity", (
        Detail("date_of_birth", "Date of birth", 10, "date", also=("dob", "birth date")),
        Detail("gender", "Gender", 10, "choice", ("Female", "Male", "Other"), also=("sex",)),
        Detail("national_id", "National ID number", 50, also=("national id", "citizenship no", "citizenship number")),
        Detail("ethnic_group", "Ethnic group"),
        Detail("college_location", "College location", 100, also=("campus",)),
    )),
    Group("contact", "Contact", (
        Detail("phone", "Phone", 30, "phone"),
        Detail("mobile_phone", "Mobile", 30, "phone", also=("mobile phone", "cell phone")),
        Detail("mobile_country", "Country of the mobile"),
        Detail("work_phone", "Work phone", 30, "phone"),
        Detail("email", "Email", 190, "email"),
        Detail("second_email", "Second email", 190, "email"),
    )),
    Group("present", "Present address", _place("address", "address", bare=True), repeats=True),
    Group("permanent", "Permanent address", _place("permanent", "permanent_address"), repeats=True),
    Group("contact1", "Emergency contact 1", _contact(1, "guardian_name", "guardian_phone"), repeats=True),
    Group("contact2", "Emergency contact 2", _contact(2, "contact2_name", "contact2_phone"), repeats=True),
    Group("enrollment", "Enrollment", (
        Detail("enrollment_term", "Enrollment term", 50),
        Detail("enrollment_year", "Enrollment year", 4, "year"),
        Detail("ea_signed_on", "EA signed on", 10, "date", also=("ea signed", "ea date", "ea signed date")),
    )),
    Group("enrolled", "Address at enrollment", _place("enrolled", "enrolled_address"), repeats=True),
    Group("came", "How the student came", (
        Detail("agent", "Agent", 3, "choice", ("Yes", "No")),
        Detail("came_source", "Source", 100),
        Detail("came_other_source", "Other source", 100),
        Detail("referred_by", "Referred by a student", 150, also=("referred by",)),
    )),
    Group("usa", "For the USA", (
        Detail("sevis_id", "SEVIS ID", 30),
        Detail("military_status", "Military status", 60),
        Detail("military_branch", "Military branch", 60),
    )),
)

PROVINCE_NAMES = tuple(PROVINCES)
DETAILS: dict[str, Detail] = {f.key: f for g in GROUPS for f in g.fields}
# The boxes that belong together: province, district, country. In Nepal the first two come from the list (app/core/nepal.py)
PLACES: tuple[tuple[str, str | None, str], ...] = tuple(
    (f"{p}_province", f"{p}_district" if f"{p}_district" in DETAILS else None, f"{p}_country")
    for p in ("address", "permanent", "contact1", "contact2", "enrolled"))
# the name of a detail when its group is not next to it: "City" -> "Present address: City"
LONG_LABELS: dict[str, str] = {f.key: f"{g.title}: {f.label}" if g.repeats else f.label for g in GROUPS for f in g.fields}
# the names an import file may use for a column, besides our own ("national_id")
IMPORT_NAMES: dict[str, list[str]] = {
    f.key: [LONG_LABELS[f.key], *([g.title] if f.key == "address" else []), *f.also]
    for g in GROUPS for f in g.fields if f.key not in IN_USERS
}

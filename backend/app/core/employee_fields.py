"""The details the college keeps about a person who works there, as the pages show them (Stage 16).

`phone` and `email` are kept with the login (table users), the others in the table employees. The pages draw their
forms from this list, like those of the students. The position, the department and the work time are not in it: they
have their own boxes.
"""
from app.core.student_fields import Detail, Group

TEACHER, OTHER = "teacher", "other"
GROUPS: tuple[Group, ...] = (
    Group("personal", "Personal details", (
        Detail("gender", "Gender", 10, "choice", ("Female", "Male", "Other")),
        Detail("date_of_birth", "Date of birth", 10, "date"),
        Detail("national_id", "National ID number", 50),
        Detail("pan", "PAN", 20),
    )),
    Group("contact", "Contact", (
        Detail("phone", "Phone", 30, "phone"),
        Detail("email", "Email", 190, "email"),
        Detail("address", "Address", 255),
    )),
    Group("emergency", "Emergency contact", (
        Detail("contact_name", "Name", 150),
        Detail("contact_relationship", "Relationship", 60),
        Detail("contact_phone", "Phone", 30, "phone"),
    ), repeats=True),
)
DETAILS: dict[str, Detail] = {f.key: f for g in GROUPS for f in g.fields}
LABELS: dict[str, str] = {f.key: f"{g.title}: {f.label}" if g.repeats else f.label for g in GROUPS for f in g.fields}
PRIVATE = ("national_id", "pan")  # only HR, the founder and the person
OWN = ("phone", "address", "contact_name", "contact_relationship", "contact_phone")  # everybody changes these alone
# the page "Details missing" asks for these (the relationship and the working days have a meaning when they are empty)
NEEDED = ("gender", "date_of_birth", "national_id", "pan", "phone", "email", "address", "contact_name", "contact_phone")
NEEDED_WORK = {"position": "Position", "department": "Department", "part_time": "Full or part time", "first_day": "First day at the college"}

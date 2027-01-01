"""Who may do what: the access levels of the college (Stage 11a).

A person can have several levels. They are read from the database on every request, so a change by the
founder works at once. The numbers (1.1 ...) are the rules of the college paper.

`users.role` only says which kind of login it is: student, teacher, admin, or staff (everybody else).
What a person may do comes from the levels, never from the role or from a teacher's title (rule 1.21).
"""
from app.models.levels import ProgramHead
from app.models.users import User

FOUNDER, MANAGEMENT, ADMIN, HEAD, NUMBERS, RECORDS, INQUIRY, ADMISSION, ENROLLMENT, RECEPTION, HR = (
    "founder", "management", "admin", "head", "numbers", "records", "inquiry", "admission", "enrollment", "reception", "hr")
# key -> name on the page
LEVELS: dict[str, str] = {
    FOUNDER: "Founder", MANAGEMENT: "Management", ADMIN: "Admin", HEAD: "Head of program",
    NUMBERS: "Level 1: numbers", RECORDS: "Level 2: student records", INQUIRY: "Inquiry department",
    ADMISSION: "Admission department", ENROLLMENT: "Enrollment department", RECEPTION: "Reception",
    HR: "HR department",
}
CODE_LEVELS = frozenset({FOUNDER, MANAGEMENT, ADMIN, HR})  # they need a code on a new device (1.25)
RIGHTS = ("see_reports", "see_students", "see_employees", "see_salaries", "see_ratings",
          "decide_leave", "decide_section", "decide_salaries", "decide_access")
HEAD_TICKS = ("see", "correct", "teachers", "move")

# What a person in management must have before they can give a level (1.9: nobody gives more than they have).
_NEEDS = {
    NUMBERS: ("see_reports",), RECORDS: ("see_students",), INQUIRY: ("see_students",),
    ADMISSION: ("see_students",), ENROLLMENT: ("see_students",), RECEPTION: ("see_students",),
    HR: ("see_employees", "see_salaries"),
}
_RIGHT_NAME = {"see_reports": "reports", "see_students": "student records", "see_employees": "employees",
               "see_salaries": "salaries"}


def is_founder(user: User) -> bool:
    return FOUNDER in user.levels


def is_admin(user: User) -> bool:
    return ADMIN in user.levels


def needs_code(user: User) -> bool:
    """1.25: on a new device the password alone is not enough (app/services/logins.py)."""
    return bool(user.levels & CODE_LEVELS)


def rights_of(user: User) -> frozenset[str]:
    """The ticks of a person in management. The founder has them all (1.2)."""
    if FOUNDER in user.levels:
        return frozenset(RIGHTS)
    return frozenset(r.right_key for r in user.right_rows) if MANAGEMENT in user.levels else frozenset()


def head_of(user: User) -> ProgramHead | None:
    """The program this teacher is head of. A title alone is not enough (1.21): the founder must give the level."""
    return user.head_row if user.role == "teacher" and HEAD in user.levels else None


def may_manage_access(user: User) -> bool:
    """The page People and access: the founder, or management with this tick (1.2, 1.5)."""
    return "decide_access" in rights_of(user)


def may_decide_section(user: User) -> bool:
    """Answers section changes and study breaks: the founder, or management with this tick (3.1, 9.6)."""
    return "decide_section" in rights_of(user)


def may_see_reports(user: User) -> bool:
    """The page Reports: counts without names. The founder, management with this tick, the admin and Level 1."""
    return "see_reports" in rights_of(user) or is_admin(user) or NUMBERS in user.levels


def may_see_records(user: User) -> bool:
    """Every student's record, only to look: Level 2, the founder, management with this tick, and the admin."""
    return "see_students" in rights_of(user) or is_admin(user) or RECORDS in user.levels


def may_call(user: User) -> bool:
    """The page Absent today: Reception and the admin (9.4, 9.10). A page of the website only."""
    return RECEPTION in user.levels or is_admin(user)


def may_see_inquiries(user: User) -> bool:
    """The page Inquiries. The founder only looks; to work there they take that level too (1.23)."""
    return INQUIRY in user.levels or is_founder(user)


def may_see_applications(user: User) -> bool:
    """The page Applications with its documents. Not the admin: a citizenship copy is private."""
    return ADMISSION in user.levels or is_founder(user)


def may_see_logins(user: User) -> bool:
    """The pages Login waiting and Has a login. Not the admin (2.3): they choose the section."""
    return ENROLLMENT in user.levels or is_founder(user)


def may_see_new_students(user: User) -> bool:
    """Accepted students who wait for a section. The admin chooses it (2.2), the founder looks."""
    return is_admin(user) or is_founder(user)


def may_see_timetable(user: User) -> bool:
    """The page Timetable: the admin, the founder, and a head of program with the tick to see (only that program).
    A teacher and a student see their own week on their own page."""
    head = head_of(user)
    return is_admin(user) or is_founder(user) or (head is not None and head.may_see)


def timetable_program(user: User) -> int | None:
    """The one program whose timetable this person sees. None = every program."""
    return None if is_admin(user) or is_founder(user) else head_of(user).program_id


def may_see_class_control(user: User) -> bool:
    """The page Class control. Only the admin changes something there; the founder looks."""
    return is_admin(user) or is_founder(user)


def is_hr(user: User) -> bool:
    return HR in user.levels


def may_see_employees(user: User) -> bool:
    """The page Employees: HR, the founder and management with this tick. The admin sees only the teachers there."""
    return is_hr(user) or is_admin(user) or "see_employees" in rights_of(user)


def only_teachers(user: User) -> bool:
    """The admin without another right: no office people, no leave, no national ID and no PAN."""
    return not (is_hr(user) or "see_employees" in rights_of(user))


def may_see_private(user: User) -> bool:
    """The national ID and PAN of employees. Everybody sees their own."""
    return is_hr(user) or is_founder(user)


def may_decide_leave(user: User) -> bool:
    """Approves or refuses the leave of employees: the founder, or management with this tick (6.8)."""
    return "decide_leave" in rights_of(user)


def may_see_salaries(user: User) -> bool:
    """Every salary, only to look: HR, the founder, and management with this tick. Not the admin."""
    return is_hr(user) or "see_salaries" in rights_of(user)


def may_decide_salaries(user: User) -> bool:
    """Agrees to salaries: the founder, or management with this tick (8.3). Not HR, which makes the list (8.7)."""
    return "decide_salaries" in rights_of(user) and (is_founder(user) or not is_hr(user))


def may_see_times(user: User) -> bool:
    """The pages Today and Missing records: HR, the founder and management with the tick "See employees". Management
    with only the tick "Leave" sees there the people whose times they correct (services/staff_times.py). Not the admin."""
    return is_hr(user) or bool({"see_employees", "decide_leave"} & rights_of(user))


def only_theirs(user: User) -> bool:
    """Management that corrects times, but may not see all employees."""
    return not (is_hr(user) or "see_employees" in rights_of(user))


def acting_level(user: User) -> str:
    """As what this person works, for the change history. The highest level counts (1.11, 1.12)."""
    order = (FOUNDER, MANAGEMENT, ADMIN, *(x for x in LEVELS if x not in (FOUNDER, MANAGEMENT, ADMIN, HEAD)))
    if user.role == "teacher" and not user.levels & {FOUNDER, MANAGEMENT, ADMIN}:
        return HEAD if head_of(user) else "teacher"
    return next((x for x in order if x in user.levels), user.role)


def why_not_give(actor: User, level: str) -> str | None:
    """None if `actor` may give and take away this level, or the reason why not (1.9)."""
    if is_founder(actor):
        return None
    if level in (FOUNDER, MANAGEMENT, HEAD):
        return "Only the founder gives this level"
    if level == ADMIN:
        return None if is_admin(actor) else "You can’t give this level, because you are not an admin"
    missing = [r for r in _NEEDS[level] if r not in rights_of(actor)]
    return f"You can’t give this level, because you can’t see {_RIGHT_NAME[missing[0]]}" if missing else None


def why_not_handle(actor: User, target: User) -> str | None:
    """May `actor` give this person a new password, or turn the login off and on? None = yes.
    Without this check an admin could give the founder a new password and then log in as the founder."""
    theirs = target.levels
    if FOUNDER in theirs:
        given = next(r for r in target.level_rows if r.level == FOUNDER)
        if actor.id == target.id or (is_founder(actor) and given.given_by == actor.id):
            return None
        return "Only the founder who gave this person the level Founder can do this"  # 1.11, 1.24
    if is_founder(actor):
        return None
    if MANAGEMENT in theirs:
        return "Only the founder can do this for a person in management"
    if target.role in ("student", "teacher"):  # the admin's work (1.20)
        if is_admin(actor) and theirs <= {ADMIN, HEAD}:
            return None
        return "This person has more access than you. Ask the founder" if is_admin(actor) else "Only the admin can do this"
    if is_admin(actor) and theirs == {ADMIN}:
        return None
    if not may_manage_access(actor):
        return "Only the founder or management can do this for this person"
    return next((why for why in (why_not_give(actor, x) for x in sorted(theirs)) if why), None)

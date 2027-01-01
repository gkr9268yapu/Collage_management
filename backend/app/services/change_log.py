"""Writes the change history (Stage 11b, rule 1.14): who changed what and when, with the old value.

It works by itself: SQLAlchemy tells us before every save which rows change. So a new page of the office is in
the history without a line of code for it, if its table is in TRACKED.

  before the save    read the changed rows as they are in the database (the old value)
  at the commit      read them again (the new value), and write one change_log line with its change_rows

Only what a logged-in person does is written: app/core/deps.py calls acting(). Commands on the server, tests and
background work have nobody logged in. `db.execute(update(...))` and `db.execute(delete(...))` go past this, so
don't use them for a table in TRACKED (tests/test_changes.py checks that).
"""
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import event, insert, inspect, select, tuple_
from sqlalchemy.orm import Session

from app.core.access import works_as
from app.core.levels import acting_level
from app.models import (
    AbsenceCall,
    AcademicSession,
    Applicant,
    ApplicantDocument,
    ApplicantNote,
    Assignment,
    AssignmentQuestion,
    AttendanceRecord,
    AttendanceSheet,
    ChangeLog,
    ChangeRow,
    ClassAction,
    ClassChange,
    ClassHour,
    ClassOffering,
    ClassTaught,
    ClassTime,
    ComponentMark,
    DiscussionReply,
    DocumentKind,
    Department,
    Employee,
    EmployeeLeave,
    Enrollment,
    GradeComponent,
    GradeScale,
    ManagementRight,
    Notice,
    Program,
    ProgramHead,
    QrScreen,
    Resource,
    ResourceQuestion,
    SalaryAccount,
    SalaryLine,
    SalaryRate,
    SalaryTerm,
    Section,
    SessionHoliday,
    Setting,
    StaffDay,
    StudentLogin,
    StudentProfile,
    StudentRequest,
    StudentStatus,
    Subject,
    Submission,
    TeacherAssignment,
    TeacherProfile,
    User,
    UserLevel,
)

# parents first: a revert adds rows in this order, and deletes them in the opposite order
TRACKED = (Program, Subject, Section, AcademicSession, SessionHoliday, Department, User, StudentProfile, StudentStatus, TeacherProfile, Employee, UserLevel,
           ManagementRight, ProgramHead, ClassHour, ClassOffering, ClassTime, ClassAction, ClassChange, TeacherAssignment, Enrollment, GradeComponent, Assignment, AssignmentQuestion, Resource, ResourceQuestion, Notice,
           AttendanceSheet, AttendanceRecord, ComponentMark, Submission, DiscussionReply,
           StudentRequest, EmployeeLeave, QrScreen, StaffDay, ClassTaught, SalaryTerm, SalaryRate, SalaryLine, SalaryAccount, AbsenceCall, DocumentKind, Applicant, ApplicantNote, ApplicantDocument, StudentLogin, GradeScale, Setting)
BY_NAME = {m.__tablename__: m for m in TRACKED}
# what the database deletes by itself together with the row (ON DELETE CASCADE)
WITH_IT = {
    AcademicSession: ((SessionHoliday, "academic_session_id"),),
    ClassOffering: ((TeacherAssignment, "class_offering_id"), (GradeComponent, "class_offering_id"),
                    (ClassTime, "class_offering_id"), (ClassChange, "class_offering_id")),
    Assignment: ((AssignmentQuestion, "assignment_id"),),
    Applicant: ((ApplicantNote, "applicant_id"),),
    SalaryTerm: ((SalaryRate, "term_id"),),
    User: ((StudentProfile, "user_id"), (TeacherProfile, "user_id"), (Employee, "user_id"), (UserLevel, "user_id"),
           (ManagementRight, "user_id"), (ProgramHead, "user_id"), (SalaryAccount, "user_id")),
}
# never written: passwords and logins are secret
SECRET = {"users": {"password_hash", "must_change_password", "temp_password_expires_at", "last_login_at", "email_confirmed_at",
                    "failed_logins", "locked_until"},
          "qr_screens": {"link_hash", "key_hash", "last_ip", "last_seen_at", "opened_at"}}
NOISE = {"created_at", "updated_at", "given_at", "client_marked_at", "client_uuid", "version", "reminded_at", "admin_told_at", "hr_told_at", "request_id",
         "joined_classes", "changed_at"}  # change by themselves;
# kept only to bring a deleted row back
# go together with a mark: saved and put back with it, but alone they are not a change
QUIET = {"taken_by", "marked_by", "entered_by", "graded_by", "graded_at", "waived_by", "corrected_by", "returned_by", "deleted_by",
         "answered_by", "answered_level", "answered_at", "checked_by", "checked_at", "called_by", "called_at", "placed_by", "accounts_by", "made_by", "ended_by",
         "typed_by", "typed_at", "confirmed_by", "confirmed_at", "removed_by", "is_right"}
PUBLISHED = {"grades_published_at", "grades_published_by"}
_CHUNK = 500


@dataclass
class Row:
    table: str
    key: str
    old: dict | None
    new: dict | None

    @property
    def op(self) -> str:
        return "added" if self.old is None else "deleted" if self.new is None else "changed"

    @property
    def all(self) -> dict:
        """The values of an added or deleted row; of a changed row the new ones."""
        return self.new if self.new is not None else self.old


# ---------- values <-> JSON ----------
def plain(value):
    if isinstance(value, datetime | date | time):
        return value.isoformat()
    return str(value) if isinstance(value, Decimal) else value


def typed(model, column: str, value):
    kind = model.__table__.c[column].type.python_type
    if value is None or isinstance(value, bool):
        return value
    if kind in (datetime, date, time):
        return kind.fromisoformat(value)
    return Decimal(value) if kind is Decimal else value


def key_text(key: Sequence) -> str:
    return ",".join(str(k) for k in key)


def key_of(model, text: str) -> tuple:
    parts = text.split(",")
    return tuple(int(p) if c.type.python_type is int else p for c, p in zip(model.__table__.primary_key, parts, strict=True))


def read(db: Session, model, keys: Iterable[tuple], lock: bool = False) -> dict[tuple, dict]:
    """The rows as they are in the database now, without the secret columns."""
    table, out, keys = model.__table__, {}, list(keys)
    pk = list(table.primary_key)
    columns = [c for c in table.c if c.name not in SECRET.get(table.name, ())]
    for i in range(0, len(keys), _CHUNK):
        part = keys[i:i + _CHUNK]
        where = pk[0].in_([k[0] for k in part]) if len(pk) == 1 else tuple_(*pk).in_(part)
        stmt = select(*columns).where(where)
        for r in db.connection().execute(stmt.with_for_update() if lock else stmt):
            out[tuple(r._mapping[c] for c in pk)] = {c.name: plain(r._mapping[c]) for c in columns}
    return out


# ---------- who is working ----------
def acting(db: Session, user: User, level: str | None = None) -> None:
    """Said once for each request, after the login was checked. `level`: as what this person works on this page."""
    who = db.info.setdefault("who", {})
    who["user"] = user
    if level is not None:
        who["level"] = level


def note(db: Session, kind: str, title: str) -> None:
    """Something that is only told, because it can't be reverted: a new password."""
    if "who" in db.info:
        db.info.setdefault("change_notes", []).append((kind, title))


def describe(db: Session, **meta) -> None:
    """For a revert: the title, the reason, the level and which change it reverts."""
    db.info["change_meta"] = meta


# ---------- noticing the changes ----------
def _watched(db: Session, obj) -> bool:
    # Students get their own work back on its page: an earlier version of an answer, a reply they removed, a request.
    # Of the others only removing a reply is written down, not each reply. The same for notices and questions.
    if isinstance(obj, Submission | DiscussionReply | StudentRequest | ResourceQuestion) and db.info["who"]["user"].role == "student":
        return False
    if isinstance(obj, EmployeeLeave) and obj.employee_id == db.info["who"]["user"].id:  # the own leave: on the page My leave
        return False
    if isinstance(obj, StaffDay) and obj.user_id == db.info["who"]["user"].id:  # the own scan
        return False
    return isinstance(obj, TRACKED) and not (isinstance(obj, DiscussionReply | ResourceQuestion | Notice) and inspect(obj).pending)


def _key(obj) -> tuple | None:
    state = inspect(obj)
    return state.identity if state.identity else None


@event.listens_for(Session, "before_flush")
def _before_flush(db: Session, _context, _instances) -> None:
    if "who" not in db.info:
        return
    changed = [o for o in db.dirty if _watched(db, o) and db.is_modified(o)]
    gone = [o for o in db.deleted if _watched(db, o)]
    for o in list(changed):  # rows taken out of a list, like session.holidays, are deleted by the save itself
        state = inspect(o)
        for rel in state.mapper.relationships:
            if rel.cascade.delete_orphan:
                gone += [x for x in state.attrs[rel.key].history.deleted if isinstance(x, TRACKED)]
    first = db.info.setdefault("change_first", {})  # (model, key) -> the row before this action, None = was not there
    want: dict[type, set] = {}
    for o in changed + gone:
        if (key := _key(o)) is not None and (type(o), key) not in first:
            want.setdefault(type(o), set()).add(key)
    for model, keys in want.items():
        found = read(db, model, keys)
        first.update({(model, k): found.get(k) for k in keys})
    for o in gone:
        for child, column in WITH_IT.get(type(o), ()):
            pk = list(child.__table__.primary_key)
            keys = [tuple(r) for r in db.connection().execute(
                select(*pk).where(child.__table__.c[column] == _key(o)[0]))]
            for k, values in read(db, child, [k for k in keys if (child, k) not in first]).items():
                first[(child, k)] = values
    db.info["change_new"] = [o for o in db.new if _watched(db, o)]


@event.listens_for(Session, "after_flush")
def _after_flush(db: Session, _context) -> None:
    for o in db.info.pop("change_new", ()):  # now they have their number
        db.info["change_first"].setdefault((type(o), tuple(inspect(o).mapper.primary_key_from_instance(o))), None)


def collect(db: Session) -> list[Row]:
    """Everything that is different now from before this action."""
    first = db.info.get("change_first", {})
    keys: dict[type, list] = {}
    for model, key in first:
        keys.setdefault(model, []).append(key)
    now = {model: read(db, model, ks) for model, ks in keys.items()}
    rows = []
    for model in TRACKED:
        for key in keys.get(model, ()):
            old, new = first[(model, key)], now[model].get(key)
            if old is not None and new is not None:
                names = [c for c in new if c not in NOISE and old.get(c) != new[c]]
                if QUIET.issuperset(names):
                    continue
                old, new = {c: old[c] for c in names}, {c: new[c] for c in names}
            if old or new:
                rows.append(Row(model.__tablename__, key_text(key), old, new))
    return rows


# ---------- writing ----------
@event.listens_for(Session, "before_commit")
def _before_commit(db: Session) -> None:
    if "who" not in db.info or db.in_nested_transaction():
        return
    db.flush()
    notes, meta = db.info.pop("change_notes", []), db.info.pop("change_meta", {})
    if not db.info.get("change_first") and not notes:
        return
    from app.services.change_text import Names, by_class  # they read this file too

    rows = collect(db)
    db.info.pop("change_first", None)
    if not rows and not notes:
        return
    who, conn = db.info["who"], db.connection()
    base = {"actor_id": who["user"].id, "actor_name": who["user"].full_name,
            "level": meta.get("level") or who.get("level") or acting_level(who["user"])}
    if rows:
        names = Names(db, rows)
        parts = by_class(names, rows)
        for class_id, part in (parts if len(parts) == 1 or not meta else {None: rows}).items():
            _write(db, names, class_id, part, base, meta)
    for kind, title in notes:
        conn.execute(insert(ChangeLog.__table__).values(**base, kind=kind, title=title[:255], revertable=False))


def _write(db: Session, names, class_id: int | None, rows: list[Row], base: dict, meta: dict) -> None:
    """One line of the history. A document added to three classes at once is three lines, one for each class."""
    from app.services.change_text import title_of

    kind, title = title_of(names, rows, class_id)
    if class_id is not None:  # in a class it counts whether this person teaches it
        base = base | {"level": works_as(db, db.info["who"]["user"], db.get(ClassOffering, class_id))}
    conn = db.connection()
    change_id = conn.execute(insert(ChangeLog.__table__).values(
        **base, class_offering_id=class_id, kind=meta.get("kind") or kind, title=(meta.get("title") or title)[:255],
        reason=meta.get("reason"), reverts_id=meta.get("reverts_id"))).inserted_primary_key[0]
    conn.execute(insert(ChangeRow.__table__), [
        {"change_id": change_id, "table_name": r.table, "row_key": r.key, "label": names.row(r)[:255],
         "old_values": r.old, "new_values": r.new} for r in rows])


def forget(db: Session) -> None:
    for name in ("change_first", "change_new", "change_notes", "change_meta"):
        db.info.pop(name, None)


@event.listens_for(Session, "after_soft_rollback")
def _after_rollback(db: Session, previous) -> None:
    if not previous.nested:  # after a part (savepoint) that failed, collect() still sees what is really saved
        forget(db)

"""The page Change history: see what was changed, and revert it (Stage 11b). The numbers are rules of the paper.

A revert puts the old values back with the same code that saves every other change. So it is in the history too
(1.14), and a revert can be reverted again. Before that, the page shows what else will change (1.16): the server
really does the revert, looks at the result, and then takes everything back without saving.
"""
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import delete as delete_rows
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.core import access as classes
from app.core import levels as lv
from app.core.database import utcnow
from app.core.security import generate_temporary_password, hash_password
from app.core.student_fields import DROPPED_OUT
from app.models import (
    AcademicSession,
    Applicant,
    ApplicantDocument,
    Assignment,
    AssignmentQuestion,
    AttendanceAudit,
    AttendanceRecord,
    AttendanceSheet,
    ChangeLog,
    ChangeRow,
    ClassOffering,
    ClassTime,
    ComponentMark,
    Enrollment,
    GradeComponent,
    GradeScale,
    Notice,
    Resource,
    ResourceQuestion,
    ResourceReaction,
    ResourceView,
    SalaryTerm,
    Setting,
    StoredFile,
    StudentProfile,
    StudentRequest,
    Submission,
    SubmissionVersion,
    User,
    UserLevel,
)
from app.schemas.changes import ChangeDetail, ChangeField, ChangeItem, ChangeLink, ChangeOut
from app.services import access, applicants, attendance, change_log, employees, files, grades, office_requests, people, requests, sessions, student_status
from app.services.change_log import BY_NAME, PUBLISHED, QUIET, TRACKED, WITH_IT, Row, key_of, read, typed
from app.services.change_text import FIELDS, PROFILES, WHAT, Names, fields_of, when_text
from app.services.notify import forget_all_devices, on_marked

LEVEL_NAMES = {**lv.LEVELS, "teacher": "Teacher", "student": "Student", "staff": "Without a level"}
MAX_ITEMS = 100
ACCESS_TABLES = {"user_levels", "management_rights", "program_heads"}
FILE_COLUMNS = {"resources": "file_id", "notices": "file_id", "users": "avatar_file_id", "applicant_documents": "file_id"}
_COUNTED_AGAIN = "The attendance marks and percentages of the classes are counted again at once"


class Blocked(Exception):
    """This can't be reverted now; the text says why and what to do."""


# ---------- who sees and reverts what ----------
def seen_levels(actor: User) -> set[str] | None:
    """None = everything. Everybody else sees only what their own level did (the user's decision of 2026-12-26)."""
    if lv.is_founder(actor):
        return None
    management = lv.may_manage_access(actor) or lv.may_decide_section(actor) or lv.may_decide_leave(actor) or lv.may_decide_salaries(actor)
    return ({lv.MANAGEMENT} if management else set()) | ({lv.ADMIN} if lv.is_admin(actor) else set()) | ({lv.HR} if lv.is_hr(actor) else set())


def _visible(actor: User):
    """The work in a class is seen by the admin, the teachers of the class, and the head with the tick to correct;
    also who corrected it (1.18). The work of the office only by the level that did it."""
    levels, in_class = seen_levels(actor), ChangeLog.class_offering_id
    if levels is None:
        return ChangeLog.id.is_not(None)
    office = ChangeLog.level.in_(levels)
    if lv.MANAGEMENT in levels and not lv.may_manage_access(actor):  # who only answers requests sees only the answers
        answers = [k for k, may in (("requests", lv.may_decide_section), ("leave", lv.may_decide_leave), ("times", lv.may_decide_leave), ("salary", lv.may_decide_salaries)) if may(actor)]
        office = or_(ChangeLog.level.in_(levels - {lv.MANAGEMENT}), (ChangeLog.level == lv.MANAGEMENT) & ChangeLog.kind.in_(answers))
    if lv.is_admin(actor):
        return or_(in_class.is_not(None), office)
    return or_(in_class.in_(classes.visible_offerings_stmt(actor, classes.CORRECT).with_only_columns(ClassOffering.id)),
               in_class.is_(None) & office)


def _why_not(db: Session, actor: User, change: ChangeLog, rows: list[Row]) -> str | None:
    """1.11, 1.12, 1.24: may this person revert this change? None = yes."""
    if change.level == lv.FOUNDER and change.actor_id != actor.id:
        doer = db.get(User, change.actor_id)
        if doer is not None and doer.is_active and lv.is_founder(doer):  # a founder who left can't do it any more
            return f"Only {change.actor_name} can revert this, because each founder reverts only their own changes"
    if not change.revertable and change.kind == "times":
        return "There is nothing to revert: the next scan remembers the phone again"
    if not change.revertable and change.kind == "salary":
        return "This has its own way back, on the pages Salary and Approvals"
    if change.kind == "salary" and actor.id in _whose_salary(db, rows):
        return "Nobody changes the own salary"
    if not change.revertable:
        return "The old password is not kept anywhere. Give a new first password again"
    if change.class_offering_id is not None:
        return _why_not_in_class(db, actor, change, rows)
    if change.level == lv.MANAGEMENT and change.kind == "requests" and not lv.may_decide_section(actor):  # 1.13
        return "Only who may answer section changes and study breaks can revert this"
    for r in rows:
        email = r.table == "users" and r.op == "changed" and "email" in r.new
        if r.table not in ACCESS_TABLES and not (r.table == "users" and (r.op != "changed" or "is_active" in r.new or email)):
            continue
        target = db.get(User, int(r.key.split(",")[0]))
        if target is None:
            continue
        if email and (why := people.why_not_email(actor, target)):
            return why
        if email and "is_active" not in r.new:
            continue
        if r.table == "users":
            if target.id == actor.id:
                return "You can’t turn off or delete your own login"
            why = employees.why_not_leave(actor, target) if change.level == lv.HR and lv.is_hr(actor) else lv.why_not_handle(actor, target)
        else:
            why = access.why_not_change(actor, target)
            if why is None and r.table == "user_levels":
                why = lv.why_not_give(actor, r.key.split(",")[1])
            if why is None and r.table == "program_heads" and not lv.is_founder(actor):
                why = "Only the founder changes what a head of program may do"
        if why:
            return why
    return None


def _whose_salary(db: Session, rows: list[Row]) -> set[int]:
    names, out = Names(db, rows), set()
    for r in rows:
        v = names.find(r.table, r.key) or r.all
        if r.table == "salary_rates":
            v = names.find("salary_terms", r.key.split(",")[0]) or {}
        out.add(int(r.key) if r.table == "salary_accounts" else v.get("user_id"))
    return out


def _why_not_in_class(db: Session, actor: User, change: ChangeLog, rows: list[Row]) -> str | None:
    """The same rules as on the pages of the class: who, for how long (1.19, 1.26), and never above (1.27)."""
    offering = db.get(ClassOffering, change.class_offering_id)
    if offering is None:
        return "This class was deleted. Revert that deletion first"
    if classes.RANKS.get(change.level, 0) > classes.rank(actor, offering):
        return f"{change.actor_name} did this as {LEVEL_NAMES[change.level]}, so it stays. Ask {change.actor_name} if it is wrong"
    tables, office = {r.table for r in rows}, lv.is_founder(actor) or lv.is_admin(actor)
    if "notices" in tables and not office and any(
            (Names(db, rows).find(r.table, r.key) or {}).get("written_by") != actor.id for r in rows):
        return "Only the writer of the notice or the admin can revert this"
    if tables & {"attendance_sheets", "attendance_records"}:
        problem = attendance.edit_problem(db, actor, offering, *_day_of(db, rows))
        return problem[1] if problem and not (lv.is_founder(actor) and problem[0] == status.HTTP_403_FORBIDDEN) else None
    if office:
        return None
    if "class_offerings" in tables:
        return None if classes.may(db, actor, offering) else "Only the teacher of the class or the admin can do this"
    what = classes.CORRECT if tables & {"component_marks", "submissions"} else classes.OWN
    if grades.can_edit(db, actor, offering, what):
        return None
    if offering.academic_session.status != "current":
        return f"This session is {offering.academic_session.status}; only the admin can change it"
    return "Only the teacher of the class or the admin can do this"


def _day_of(db: Session, rows: list[Row]) -> tuple[date, date]:
    """When the class took place, and its class day in the timetable (missing in changes before Stage 15: the same)."""
    def days(sheet: dict) -> tuple[date, date]:
        return date.fromisoformat(sheet["sheet_date"]), date.fromisoformat(sheet.get("for_day") or sheet["sheet_date"])

    for r in rows:
        if r.table == "attendance_sheets":
            return days(r.all)
    names = Names(db, rows)
    r = rows[0]
    record = names.find("attendance_records", r.key) if r.op == "changed" else r.all
    return days(names.find("attendance_sheets", record["sheet_id"]))


# ---------- reading ----------
_Later = aliased(ChangeLog)


def _link(c: ChangeLog | None) -> ChangeLink | None:
    return None if c is None else ChangeLink(id=c.id, title=c.title, actor_name=c.actor_name, made_at=c.made_at)


def _out(c: ChangeLog, reverted_by: ChangeLog | None) -> ChangeOut:
    return ChangeOut(id=c.id, made_at=c.made_at, actor_name=c.actor_name, level=LEVEL_NAMES.get(c.level, c.level),
                     kind=c.kind, offering_id=c.class_offering_id, title=c.title, reason=c.reason, reverted_by=_link(reverted_by))


def _utc(day: date) -> datetime:
    """Midnight at the college, as the database keeps it."""
    return datetime.combine(day, datetime.min.time()).astimezone(UTC).replace(tzinfo=None)


def find_changes(db: Session, actor: User, search: str | None, kind: str | None, first: date | None, last: date | None,
                 area: str | None, offering_id: int | None, limit: int, offset: int) -> tuple[list[ChangeOut], int]:
    where = [_visible(actor)]
    if area:
        where.append(ChangeLog.class_offering_id.is_(None) if area == "office" else ChangeLog.class_offering_id.is_not(None))
    if offering_id is not None:
        where.append(ChangeLog.class_offering_id == offering_id)
    if search:
        where.append(or_(
            ChangeLog.actor_name.contains(search, autoescape=True), ChangeLog.title.contains(search, autoescape=True),
            ChangeLog.id.in_(select(ChangeRow.change_id).where(ChangeRow.label.contains(search, autoescape=True)))))
    if kind:
        where.append(ChangeLog.kind == kind)
    if first:
        where.append(ChangeLog.made_at >= _utc(first))
    if last:
        where.append(ChangeLog.made_at < _utc(last + timedelta(days=1)))
    total = db.scalar(select(func.count()).select_from(ChangeLog).where(*where))
    rows = db.execute(select(ChangeLog, _Later).outerjoin(_Later, _Later.reverts_id == ChangeLog.id)
                      .where(*where).order_by(ChangeLog.id.desc()).limit(limit).offset(offset))
    found = [_out(c, later) for c, later in rows]
    if offering_id is not None and found:  # the page of one class says its name once, on top
        where = f": {Names(db, []).name('class_offerings', offering_id)}"
        for c in found:
            c.title = c.title.removesuffix(where)
    return found, total


def _get(db: Session, actor: User, change_id: int, lock: bool = False) -> ChangeLog:
    stmt = select(ChangeLog).where(ChangeLog.id == change_id, _visible(actor))
    change = db.scalar(stmt.with_for_update() if lock else stmt)
    if change is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Change not found")
    return change


def _rows(db: Session, change: ChangeLog) -> list[Row]:
    return [Row(r.table_name, r.row_key, r.old_values, r.new_values) for r in db.scalars(
        select(ChangeRow).where(ChangeRow.change_id == change.id).order_by(ChangeRow.id))]


PERSON = ("users", *PROFILES)


def _items(names: Names, rows: list[Row], actor: User) -> list[ChangeItem]:
    """A person and their student or teacher details are two rows of the database, but one thing on the page."""
    out: dict[tuple, ChangeItem] = {}
    for r in rows:
        person = r.table in PERSON
        item = ChangeItem(what=WHAT[r.table], label=names.row(r), action=r.op,
                          fields=[ChangeField(name=n, old=o, new=w) for n, o, w in fields_of(names, r, lv.may_see_private(actor))])
        if person:
            item.what = {"student": "Student", "teacher": "Teacher"}.get((names.find("users", r.key) or {}).get("role"), "Person")
            for f in item.fields:
                f.name = "Login works" if f.name == FIELDS["is_active"] else f.name
        key = ("person", r.key) if person else (r.table, r.key)
        if key in out:
            out[key].fields += item.fields
        elif len(out) < MAX_ITEMS:
            out[key] = item
    return list(out.values())


def _count(rows: list[Row]) -> int:
    return len({("person" if r.table in PERSON else r.table, r.key) for r in rows})


def detail(db: Session, actor: User, change_id: int) -> ChangeDetail:
    change = _get(db, actor, change_id)
    rows = _rows(db, change)
    names = Names(db, rows)
    later = db.scalar(select(ChangeLog).where(ChangeLog.reverts_id == change.id))
    out = ChangeDetail(
        change=_out(change, later), reverts=_link(db.get(ChangeLog, change.reverts_id)) if change.reverts_id else None,
        items=_items(names, rows, actor), items_total=_count(rows), can_revert=False, why_not=None, warnings=[], also=[])
    if later is not None:
        out.why_not = f"{later.actor_name} already reverted this, {when_text(later.made_at)}"
        return out
    if why := _why_not(db, actor, change, rows):
        out.why_not = why
        return out
    if lv.is_founder(actor) and change.level != lv.FOUNDER:
        out.warnings.append(f"This is the work of the level {out.change.level}. That level normally reverts it")  # 1.12
    try:
        out.warnings += _apply(db, actor, change, rows)
        own = {(r.table, r.key) for r in rows}
        extra = [r for r in change_log.collect(db) if (r.table, r.key) not in own]
        out.also = _items(Names(db, extra), extra, actor)
        out.can_revert = True
    except Blocked as e:
        out.why_not = str(e)
    finally:
        db.rollback()  # it was only a look: nothing is saved
    return out


# ---------- reverting ----------
def revert(db: Session, actor: User, change_id: int, reason: str) -> int:
    change = _get(db, actor, change_id, lock=True)
    if db.scalar(select(ChangeLog.id).where(ChangeLog.reverts_id == change.id)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "This change was already reverted")
    rows = _rows(db, change)
    if why := _why_not(db, actor, change, rows):
        raise HTTPException(status.HTTP_403_FORBIDDEN, why)
    first = change.title.removeprefix("Done again: ").removeprefix("Reverted: ")
    title = f"{'Done again' if change.title.startswith('Reverted: ') else 'Reverted'}: {first}"
    change_log.describe(db, title=title, kind=change.kind, reason=reason, reverts_id=change.id,
                        level=lv.FOUNDER if lv.is_founder(actor) else change.level)
    try:
        _apply(db, actor, change, rows)
        db.commit()
    except Blocked as e:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from None
    return db.scalar(select(ChangeLog.id).where(ChangeLog.reverts_id == change_id))


_AGAIN = {AttendanceSheet: "the attendance of this day was taken again by now. Delete or change that one first",
          AttendanceRecord: "this student was marked again on that day",
          ComponentMark: "this student has a new mark by now. Remove that one first",
          Submission: "this student has handed in or was marked again by now",
          ClassTime: "this class has another time by now. Change it on the page Timetable",
          SalaryTerm: "there is another amount from this month on by now. Change it on the page of the employee",
         AssignmentQuestion: "the questions were changed again by now. Revert that change first"}


def _save(db: Session, added: bool, label: str, hint: str = "", model=None) -> None:
    """Sends the changes to the database, and turns its refusal into plain words."""
    try:
        db.flush()
    except IntegrityError as e:
        code = e.orig.args[0]
        if code == 1062 and model in _AGAIN:
            raise Blocked(f"{label}: {_AGAIN[model]}") from None
        if code == 1062:
            raise Blocked(f"{label}: the same code, number, email or name is used again by now. Change that one first") from None
        if added:
            raise Blocked(f"{label} belongs to something that was deleted too. Revert that deletion first") from None
        raise Blocked(f"{label} is already used, for example by classes, attendance or marks, so it can’t be deleted{hint}") from None


def tell_students(background, db: Session, change_id: int) -> None:
    """A revert that gives a student another mark, or another answer to a request: tell the student (1.17)."""
    for r in _rows(db, db.get(ChangeLog, change_id)):
        if r.table == "student_requests":
            if (asked := db.get(StudentRequest, int(r.key))) is not None:  # None: the admin had asked for it by mistake
                requests.tell_student(background, db, asked)
            continue
        sub = db.get(Submission, int(r.key)) if r.table == "submissions" else None
        if sub is not None and sub.marks is not None:
            a = db.get(Assignment, sub.assignment_id)
            on_marked(background, db, a, db.get(ClassOffering, a.class_offering_id), sub.student_id)


def _with_parent(rows: list[Row]) -> set[tuple[str, str]]:
    """Rows that go away together with their parent, which this revert deletes: no need to delete them alone."""
    gone = {(r.table, r.key) for r in rows if r.op == "added"}
    out = set()
    for parent, children in WITH_IT.items():
        columns = {c.__tablename__: column for c, column in children}
        for r in rows:
            if r.op == "added" and r.table in columns:
                owner = r.new.get(columns[r.table], r.key.split(",")[0])
                if (parent.__tablename__, str(owner)) in gone:
                    out.add((r.table, r.key))
    return out


def _changed_later(db: Session, actor: User, change: ChangeLog, r: Row, column: str, label: str,
                   offering: ClassOffering | None) -> str:
    """Somebody changed the same value again after this change. Reverting also overwrites that (1.16), but a lower
    level never overwrites what a higher level did (1.11)."""
    later = next((c for c, values in db.execute(
        select(ChangeLog, ChangeRow.old_values).join(ChangeRow, ChangeRow.change_id == ChangeLog.id)
        .where(ChangeRow.table_name == r.table, ChangeRow.row_key == r.key, ChangeLog.id > change.id)
        .order_by(ChangeLog.id.desc())) if values is None or column in values), None)
    field = "Login works" if (r.table, column) == ("users", "is_active") else FIELDS.get(column, column)
    if later is None:
        return f"“{field}” of {label} is different by now. The revert overwrites it"
    levels = seen_levels(actor)
    if levels is not None and later.class_offering_id is None and later.level not in levels:
        raise Blocked(f"“{field}” of {label} was changed again later by somebody with more access. Ask the founder")
    if later.level == lv.FOUNDER and later.actor_id != actor.id:
        raise Blocked(f"“{field}” of {label} was changed again later by {later.actor_name}, a founder. "
                      "Each founder reverts only their own changes")
    if offering and "corrected_by" not in BY_NAME[r.table].__table__.c \
            and classes.RANKS.get(later.level, 0) > classes.rank(actor, offering):
        raise Blocked(f"“{field}” of {label} was changed again later by {later.actor_name}, {LEVEL_NAMES[later.level]}, so it stays")
    return f"“{field}” of {label} was changed again by {later.actor_name}, {when_text(later.made_at)}. The revert also overwrites that"


@dataclass
class ClassWork:
    """For a change in a class: who may overwrite what, and whether this revert is a correction that stays (1.27)."""

    db: Session
    actor: User
    offering: ClassOffering
    corrects: bool  # a higher level puts right what a lower one did
    kept: list[str]  # what stays, because a higher level corrected it

    def stays(self, label: str, now: dict) -> str | None:
        who = classes.locked_by(self.db, self.actor, self.offering, now.get("corrected_by"))
        return f"{label} stays as it is now, because {who.full_name} set it" if who else None


def _class_work(db: Session, actor: User, change: ChangeLog) -> ClassWork | None:
    offering = db.get(ClassOffering, change.class_offering_id) if change.class_offering_id else None
    if offering is None:
        return None
    ranks, mine = classes.RANKS, classes.works_as(db, actor, offering)
    return ClassWork(db, actor, offering, ranks.get(mine, 0) > ranks.get(change.level, 0), [])


def _apply(db: Session, actor: User, change: ChangeLog, rows: list[Row]) -> list[str]:
    """Puts the old values back, without saving for good. Returns what the person must know before."""
    if step := next((r for r in rows if r.table == "student_logins"), None):
        raise Blocked(_LOGIN_PAGE if step.op == "changed" and "accounts_at" in step.new or "made_at" in step.all and step.all["made_at"] else _SECTION_PAGE)
    if any(r.table in ("class_actions", "class_changes") and r.op != "deleted" for r in rows):  # deleted: together with its class
        raise Blocked(_CONTROL_PAGE)
    if any(r.table == "employee_leaves" for r in rows):
        raise Blocked(_LEAVE_PAGE)
    if any(r.table in ("staff_days", "classes_taught", "qr_screens") for r in rows):
        raise Blocked(_SCREEN_PAGE if any(r.table == "qr_screens" for r in rows) else _TIMES_PAGE)
    if any(r.table == "employees" and r.op == "changed" and "last_day" in r.new for r in rows):
        raise Blocked(_EMPLOYEE_PAGE)
    work = _class_work(db, actor, change)
    names, warnings, did = Names(db, rows), [], 0
    had_founder = _founder_there(db)
    by: dict[type, list[Row]] = {}
    for r in rows:
        by.setdefault(BY_NAME[r.table], []).append(r)
    now = {m: read(db, m, [key_of(m, r.key) for r in rs], lock=True) for m, rs in by.items()}
    together = _with_parent(rows)
    _same_version(db, change, by.get(Submission, ()), names)
    if GradeScale in by:
        _whole_scale(db, by[GradeScale])
    if change.reverts_id and any(r.table == "student_requests" and (names.find(r.table, r.key) or r.all)["kind"] in requests.TWO_STEPS
                                 for r in rows):  # the classes and marks may be different by now
        raise Blocked("This can’t be done again from here. The request waits: answer it again on its page")

    def delete(model) -> int:
        n = 0
        for r in by.get(model, ()):
            key = key_of(model, r.key)
            if r.op != "added" or key not in now[model] or (r.table, r.key) in together:
                continue
            label, obj = names.row(r), db.get(model, key)
            if model is User and obj.levels:
                raise Blocked(f"{label} has an access level. Take it away first, on the page People and access")
            if work and (stays := work.stays(label, now[model][key])):
                raise Blocked(stays)
            if model is Resource and not _untouched(db, obj.id):
                raise Blocked(f"Students have opened “{label}” or asked about it by now. Remove it on the page Resources instead")
            if model is StudentRequest and obj.status != requests.WITH_OFFICE:
                raise Blocked(f"{label}: this request was answered by now. Revert the answer first")
            if model is Applicant and obj.documents:
                raise Blocked(f"Admission has files of {label} by now. Refuse the application instead")
            if model is Assignment and _answers(db, obj.id):
                raise Blocked(f"Students have answered “{label}” by now, so it can’t be deleted")
            if model is AttendanceRecord:
                db.execute(delete_rows(AttendanceAudit).where(AttendanceAudit.record_id == obj.id))
            if model is AttendanceSheet:
                db.expire(obj)
                others = len(obj.records)
                if others and not work:  # made by a section change; the teacher marked the other students on it later
                    continue
                if others:
                    raise Blocked(f"Later {others} more student{'s were' if others > 1 else ' was'} marked on this day. "
                                  "Revert that change first")
            if any(now[model][key].get(c) != v for c, v in r.new.items() if c not in change_log.NOISE | QUIET):
                warnings.append(f"{label} was changed later. It is deleted with those changes")
            db.delete(obj)
            _save(db, False, label, ". Turn it off instead" if hasattr(model, "is_active") else "")
            n += 1
        return n

    small = [m for m in TRACKED if m.__tablename__ in ACCESS_TABLES or m in (GradeScale, GradeComponent) or m in _AGAIN
             or m.__tablename__ in ("session_holidays", "teacher_assignments", "enrollments")]
    for model in reversed(small):  # first, because a new letter "A" blocks the old letter "A"
        did += delete(model)
    for model in TRACKED:
        for r in by.get(model, ()):
            if r.op == "deleted" and key_of(model, r.key) not in now[model]:
                _bring_back(db, model, r, names, warnings, work)
                did += 1
    for model in TRACKED:
        for r in by.get(model, ()):
            if r.op == "changed":
                did += _old_values(db, actor, change, model, r, now[model].get(key_of(model, r.key)), names, warnings, work)
    for model in reversed(TRACKED):
        if model not in small:
            did += delete(model)
    if work:
        warnings += work.kept
    if not did and work and work.kept:
        raise Blocked(work.kept[0])
    if not did:
        raise Blocked("There is nothing to revert: everything is already as it was before")
    _still_right(db, actor, change, rows, had_founder, names, warnings)
    if work:
        _right_class(db, work, rows, names)
    files.note_use(db, [v.get(FILE_COLUMNS[r.table]) for r in rows if r.table in FILE_COLUMNS for v in (r.old, r.new) if v]
                   + [obj.file_id for r in rows if r.table in ("resources", "notices") and r.op == "changed"
                      and (obj := db.get(BY_NAME[r.table], int(r.key))) is not None])
    db.flush()
    return list(dict.fromkeys(warnings))


_SECTION_PAGE = "This has its own way back: on the page New students, where the student can be put back in the list or placed again"
_CONTROL_PAGE = "This has its own way back: on the page Class control, under Record of changes. The students and teachers are told there"
_LEAVE_PAGE = "This has its own way back: on the pages Leave and Approvals. The employee is told there"
_TIMES_PAGE = "This has its own way back: on the page of the employee, under Times, and on the page Missing records. The employee is told there"
_SCREEN_PAGE = "This has its own way back: on the page QR screen, where a screen can be switched on, off and renamed"
_EMPLOYEE_PAGE = "This has its own way back: on the page Employees, where the person can be brought back or marked as left"
_LOGIN_PAGE = "This has its own way back: on the pages of Enrollment, where the login can be closed or opened and the tick taken away"


def _untouched(db: Session, resource_id: int) -> bool:
    return all(db.scalar(select(m.resource_id).where(m.resource_id == resource_id).limit(1)) is None
               for m in (ResourceView, ResourceReaction, ResourceQuestion))


def _answers(db: Session, assignment_id: int) -> list[Submission]:
    return list(db.scalars(select(Submission).where(Submission.assignment_id == assignment_id)))


def _same_version(db: Session, change: ChangeLog, rows, names: Names) -> None:
    """A mark, or giving work back, belongs to what was handed in at that time."""
    for r in rows:
        if db.scalar(select(SubmissionVersion.id).where(
                SubmissionVersion.submission_id == int(r.key), SubmissionVersion.last_change_id >= change.id).limit(1)):
            raise Blocked(f"{names.row(r)}: the student has handed in again since then. Mark the new work on its page")


def _file_there(db: Session, r: Row, label: str) -> None:
    file_id = r.old.get(FILE_COLUMNS.get(r.table))
    if file_id and db.get(StoredFile, file_id) is None:
        raise Blocked(f"{label}: the file is not there any more. Deleted files are kept for {files.keep_days(db)} days")


def _bring_back(db: Session, model, r: Row, names: Names, warnings: list[str], work: ClassWork | None) -> None:
    obj = model(**{c: typed(model, c, v) for c, v in r.old.items()})
    label = names.row(r)
    _file_there(db, r, label)
    if model is User:  # the password is never written into the history
        obj.password_hash = hash_password(generate_temporary_password())
        obj.must_change_password, obj.temp_password_expires_at = True, utcnow() - timedelta(minutes=1)
        warnings.append(f"{label} needs a new first password, because the old one is not kept")
    if work and work.corrects and "corrected_by" in r.old:
        obj.corrected_by = work.actor.id
    db.add(obj)
    _save(db, True, label, model=model)
    if model is AttendanceRecord:
        _audit(db, work, obj, None)


def _audit(db: Session, work: ClassWork | None, record: AttendanceRecord, old: str | None) -> None:
    if work:
        db.add(AttendanceAudit(record_id=record.id, old_status=old, new_status=record.status, changed_by=work.actor.id,
                               source="admin" if lv.is_admin(work.actor) else "online"))


def _old_values(db: Session, actor: User, change: ChangeLog, model, r: Row, now: dict | None, names: Names,
                warnings: list[str], work: ClassWork | None) -> int:
    label = names.row(r)
    if now is None and r.new.get("removed_at") and not _deleted_by_a_person(db, r):
        raise Blocked(f"{label} is not there any more. What was removed is kept for {files.keep_days(db)} days")
    if now is None:
        raise Blocked(f"{label} was deleted later. Revert that deletion first")
    todo = [c for c in r.old if now[c] != r.old[c]]
    if QUIET.issuperset(todo):
        return 0
    if model is ResourceQuestion and not now["body"]:
        raise Blocked(f"The text is not there any more. What was removed is kept for {files.keep_days(db)} days")
    if model is StudentRequest and now["status"] == requests.TAKEN_BACK:
        raise Blocked(f"{label}: the student has taken this request back")
    if model is StudentRequest and "status" in r.new and now["status"] != r.new["status"]:
        raise Blocked(f"{label}: this request was answered again later. Revert that change first")
    if model is StudentProfile and change.kind == "requests" and "section_id" in todo and now["section_id"] != r.new["section_id"]:
        raise Blocked(f"The section of {label} was changed again later. Revert that change first")
    if model is Applicant and "status" in r.new and now["status"] != r.new["status"]:
        raise Blocked(f"{label} went one step further by now. Revert that change first")
    if work and (stays := work.stays(label, now)):
        work.kept.append(stays)
        return 0
    for c in todo:
        if now[c] != r.new[c] and c != "role" and c not in QUIET:  # the kind of login follows from the levels, see _right_access
            warnings.append(_changed_later(db, actor, change, r, c, label, work and work.offering))
    _file_there(db, r, label)
    obj = db.get(model, key_of(model, r.key))
    for c in todo:
        setattr(obj, c, typed(model, c, r.old[c]))
    if work and work.corrects and "corrected_by" in model.__table__.c:
        obj.corrected_by = actor.id
    _save(db, True, label)
    if model is AttendanceRecord:
        _audit(db, work, obj, now["status"])
    if model is User and "is_active" in todo and not obj.is_active:
        people.revoke_all_refresh_tokens(db, obj.id)
        forget_all_devices(db, obj.id)
    if model is StudentProfile and "study_status" in todo and obj.study_status == DROPPED_OUT:
        people.revoke_all_refresh_tokens(db, obj.user_id)
        forget_all_devices(db, obj.user_id)
    return 1


def _deleted_by_a_person(db: Session, r: Row) -> bool:
    """Was this row deleted by a person, for example with its class? That can be reverted first."""
    return db.scalar(select(ChangeRow.id).where(ChangeRow.table_name == r.table, ChangeRow.row_key == r.key,
                                                ChangeRow.new_values.is_(None)).limit(1)) is not None


def _whole_scale(db: Session, rows: list[Row]) -> None:
    """The letter table is always saved as a whole: old and new letters must never be mixed."""
    if {str(i) for i in db.scalars(select(GradeScale.id))} != {r.key for r in rows if r.op == "added"}:
        raise Blocked("The letter grades were changed again later. Revert that change first")


# ---------- a revert must follow the same rules as the pages ----------
def _founder_there(db: Session) -> bool:
    return db.scalar(select(User.id).join(UserLevel, UserLevel.user_id == User.id).where(
        UserLevel.level == lv.FOUNDER, User.is_active.is_(True)).limit(1).with_for_update()) is not None


def _still_right(db: Session, actor: User, change: ChangeLog, rows: list[Row], had_founder: bool, names: Names, warnings: list[str]) -> None:
    tables = {r.table for r in rows}
    try:
        if tables & (ACCESS_TABLES | {"users"}):
            if had_founder and not _founder_there(db):
                raise Blocked("There must always be one founder. Give somebody else this level first")
            for user_id in {int(r.key.split(",")[0]) for r in rows if r.table in ACCESS_TABLES}:
                _right_access(db, user_id, names)
        if "student_profiles" in tables:
            for r in rows:
                p = db.get(StudentProfile, int(r.key)) if r.table == "student_profiles" else None
                if p is not None:
                    people.check_section_in_program(db, p.section_id, p.program_id)
        if tables & {"student_profiles", "student_statuses", "enrollments"}:
            student_status.still_fits(db, *_students_in(db, rows))
        if "student_requests" in tables and (why := office_requests.still_right(db, rows, change)):
            raise Blocked(why)
        if "student_requests" in tables and (why := requests.still_right(db, [int(r.key) for r in rows if r.table == "student_requests"])):
            raise Blocked(why)
        if tables & {"applicants", "applicant_documents"} and (why := applicants.still_right(
                db, _applicants_in(db, rows), papers="applicant_documents" in tables)):
            raise Blocked(why)
        if tables & {"academic_sessions", "session_holidays"}:
            _right_sessions(db, rows)
            warnings.append(_COUNTED_AGAIN)
        if "grade_components" in tables:
            _right_parts(db, rows, names)
        if tables & {"grade_components", "grade_scale"}:
            warnings.append("The totals and letters of the classes are counted again at once")
        if "settings" in tables:
            _right_settings(db)
            if any(r.key in ("lp_weight", "attendance_max_marks", "late_streak_absent") for r in rows):
                warnings.append(_COUNTED_AGAIN)
    except HTTPException as e:  # the pages say no in the same words
        raise Blocked(e.detail) from None


def _applicants_in(db: Session, rows: list[Row]) -> set[int]:
    ids = {int(r.key) for r in rows if r.table == "applicants"} | {
        int(r.all["applicant_id"]) for r in rows if r.table == "applicant_documents" and r.all.get("applicant_id")}
    return ids | set(db.scalars(select(ApplicantDocument.applicant_id).where(
        ApplicantDocument.id.in_([int(r.key) for r in rows if r.table == "applicant_documents"]))))


def _students_in(db: Session, rows: list[Row]) -> tuple[set[int], dict[int, int]]:
    """The students of these rows, and which status changes are in them."""
    statuses = {int(r.key): r.all["student_id"] for r in rows if r.table == "student_statuses"}
    ids = {int(r.key) for r in rows if r.table == "student_profiles"} | set(statuses.values())
    for r in rows:
        if r.table == "enrollments" and (e := db.get(Enrollment, int(r.key))) is not None:
            ids.add(e.student_id)
    return ids, statuses


def _right_access(db: Session, user_id: int, names: Names) -> None:
    user = db.get(User, user_id)
    if user is None:
        return
    db.flush()
    db.refresh(user, ["level_rows", "right_rows", "head_row"])
    levels, rights = set(user.levels), {r.right_key for r in user.right_rows}
    mixed = Blocked(f"The access of {names.name('users', user_id)} was changed again later, and the two do not fit together. "
                    "Change it on the page People and access")
    if access.checked_rights(rights, levels) != rights or (lv.HEAD in levels) != (user.head_row is not None) or (
            lv.HEAD in levels and user.role != "teacher"):
        raise mixed
    if user.role != "teacher":
        user.role = "admin" if lv.ADMIN in levels else "staff"


def _right_sessions(db: Session, rows: list[Row]) -> None:
    ids = {int(r.key) for r in rows if r.table == "academic_sessions"} | {
        r.all["academic_session_id"] for r in rows if r.table == "session_holidays" and r.op != "changed"}
    reopened = {r.key for r in rows if r.table == "academic_sessions" and r.op == "changed" and r.new.get("status") == "completed"}
    for session_id in ids:
        session = db.get(AcademicSession, session_id)
        if session is None:
            continue
        db.flush()
        db.refresh(session)
        sessions.holidays_in_range([h.holiday_date for h in session.holidays], session.start_date, session.end_date)
        sessions.attendance_still_fits(db, session)
        if str(session_id) in reopened and session.status != "completed":
            sessions.unpublish_grades(db, session)


def _right_parts(db: Session, rows: list[Row], names: Names) -> None:
    for r in rows:
        part = db.get(GradeComponent, int(r.key)) if r.table == "grade_components" else None
        if part is None:
            continue
        highest = db.scalar(select(func.max(ComponentMark.marks)).where(ComponentMark.component_id == part.id))
        if highest is not None and highest > part.max_marks:
            raise Blocked(f"“{part.name}” already has a mark of {highest:g}, which is more than {part.max_marks:g}")
        others = or_(GradeComponent.class_offering_id.is_(None), GradeComponent.class_offering_id == part.class_offering_id) \
            if part.class_offering_id else GradeComponent.id.is_not(None)
        if db.scalar(select(GradeComponent.id).where(
                GradeComponent.subject_id == part.subject_id, GradeComponent.id != part.id, others,
                func.lower(GradeComponent.name) == part.name.lower()).limit(1)):
            raise Blocked(f"There is already another part “{part.name}” in this subject or one of its classes")
        if r.op == "changed" and "type" in r.old and highest is not None:
            raise Blocked(f"“{part.name}” already has marks, so its kind can’t change")


def _right_class(db: Session, work: ClassWork, rows: list[Row], names: Names) -> None:
    """The full marks may be lower by now, the class days different, or the session open again."""
    db.flush()
    for r in rows:
        if r.table not in ("component_marks", "submissions"):
            continue
        obj = db.get(BY_NAME[r.table], int(r.key))
        if obj is None or obj.marks is None:
            continue
        top = db.get(GradeComponent, obj.component_id) if r.table == "component_marks" else db.get(Assignment, obj.assignment_id)
        if obj.marks > top.max_marks:
            raise Blocked(f"{names.row(r)}: the old mark was {float(obj.marks):g}, but the full marks are only {float(top.max_marks):g} now")
    session = work.offering.academic_session
    for r in rows:
        if r.table == "assignments" and (a := db.get(Assignment, int(r.key))) is not None:
            _right_work(a, r, _answers(db, a.id), session.weeks)
    try:
        if any(r.table == "attendance_sheets" for r in rows):
            sessions.attendance_still_fits(db, session)
    except HTTPException as e:
        raise Blocked(e.detail) from None
    if any(r.table == "class_offerings" and set(r.new or ()) <= PUBLISHED for r in rows) and session.status != "completed" \
            and work.offering.grades_published_at is not None:
        raise Blocked("The session is open again. Grades can be published only after the admin marks it completed")


def _right_work(a: Assignment, r: Row, answers: list[Submission], weeks: int) -> None:
    if a.week_no > weeks:
        raise Blocked(f"“{a.title}” was in week {a.week_no}, but this session has only {weeks} weeks now")
    if not answers:
        return
    if a.published_at is None:
        raise Blocked(f"Students have answered “{a.title}” by now, so it can’t go back to draft")
    if r.op == "changed" and "kind" in r.old:
        raise Blocked(f"Students have answered “{a.title}” by now, so it can’t change between assignment and DQ")
    highest = max((s.marks for s in answers if s.marks is not None), default=0)
    if highest > a.max_marks:
        raise Blocked(f"“{a.title}” has a mark of {float(highest):g}, which is more than {float(a.max_marks):g}")


def _right_settings(db: Session) -> None:
    values = {s.setting_key: s.setting_value for s in db.scalars(select(Setting))}
    if int(values.get("dq_per_week_min", 0)) > int(values.get("dq_per_week_max", 0)):
        raise Blocked("The fewest DQs in a week can’t be more than the most. Change both under Settings")


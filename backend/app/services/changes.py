"""The page Change history: see what was changed, and revert it (Stage 11b). The numbers are rules of the paper.

A revert puts the old values back with the same code that saves every other change. So it is in the history too
(1.14), and a revert can be reverted again. Before that, the page shows what else will change (1.16): the server
really does the revert, looks at the result, and then takes everything back without saving.
"""
from datetime import UTC, date, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.core import levels as lv
from app.core.database import utcnow
from app.core.security import generate_temporary_password, hash_password
from app.models import (
    AcademicSession,
    ChangeLog,
    ChangeRow,
    ComponentMark,
    GradeComponent,
    GradeScale,
    Setting,
    StudentProfile,
    User,
    UserLevel,
)
from app.schemas.changes import ChangeDetail, ChangeField, ChangeItem, ChangeLink, ChangeOut
from app.services import access, change_log, people, sessions
from app.services.change_log import BY_NAME, TRACKED, WITH_IT, Row, key_of, read, typed
from app.services.change_text import FIELDS, WHAT, Names, fields_of, when_text
from app.services.notify import forget_all_devices

LEVEL_NAMES = {**lv.LEVELS, "teacher": "Teacher", "student": "Student", "staff": "Without a level"}
MAX_ITEMS = 100
ACCESS_TABLES = {"user_levels", "management_rights", "program_heads"}
_COUNTED_AGAIN = "The attendance marks and percentages of the classes are counted again at once"


class Blocked(Exception):
    """This can't be reverted now; the text says why and what to do."""


# ---------- who sees and reverts what ----------
def seen_levels(actor: User) -> set[str] | None:
    """None = everything. Everybody else sees only what their own level did (the user's decision of 2026-12-26)."""
    if lv.is_founder(actor):
        return None
    return ({lv.MANAGEMENT} if lv.may_manage_access(actor) else set()) | ({lv.ADMIN} if lv.is_admin(actor) else set())


def _visible(actor: User):
    levels = seen_levels(actor)
    return ChangeLog.id.is_not(None) if levels is None else ChangeLog.level.in_(levels)


def _why_not(db: Session, actor: User, change: ChangeLog, rows: list[Row]) -> str | None:
    """1.11, 1.12, 1.24: may this person revert this change? None = yes."""
    if change.level == lv.FOUNDER and change.actor_id != actor.id:
        doer = db.get(User, change.actor_id)
        if doer is not None and doer.is_active and lv.is_founder(doer):  # a founder who left can't do it any more
            return f"Only {change.actor_name} can revert this, because each founder reverts only their own changes"
    if not change.revertable:
        return "The old password is not kept anywhere. Give a new first password again"
    for r in rows:
        if r.table not in ACCESS_TABLES and not (r.table == "users" and (r.op != "changed" or "is_active" in r.new)):
            continue
        target = db.get(User, int(r.key.split(",")[0]))
        if target is None:
            continue
        if r.table == "users":
            if target.id == actor.id:
                return "You can’t turn off or delete your own login"
            why = lv.why_not_handle(actor, target)
        else:
            why = access.why_not_change(actor, target)
            if why is None and r.table == "user_levels":
                why = lv.why_not_give(actor, r.key.split(",")[1])
            if why is None and r.table == "program_heads" and not lv.is_founder(actor):
                why = "Only the founder changes what a head of program may do"
        if why:
            return why
    return None


# ---------- reading ----------
_Later = aliased(ChangeLog)


def _link(c: ChangeLog | None) -> ChangeLink | None:
    return None if c is None else ChangeLink(id=c.id, title=c.title, actor_name=c.actor_name, made_at=c.made_at)


def _out(c: ChangeLog, reverted_by: ChangeLog | None) -> ChangeOut:
    return ChangeOut(id=c.id, made_at=c.made_at, actor_name=c.actor_name, level=LEVEL_NAMES.get(c.level, c.level),
                     kind=c.kind, title=c.title, reason=c.reason, reverted_by=_link(reverted_by))


def _utc(day: date) -> datetime:
    """Midnight at the college, as the database keeps it."""
    return datetime.combine(day, datetime.min.time()).astimezone(UTC).replace(tzinfo=None)


def find_changes(db: Session, actor: User, search: str | None, kind: str | None, first: date | None, last: date | None,
                 limit: int, offset: int) -> tuple[list[ChangeOut], int]:
    where = [_visible(actor)]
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
    return [_out(c, later) for c, later in rows], total


def _get(db: Session, actor: User, change_id: int, lock: bool = False) -> ChangeLog:
    stmt = select(ChangeLog).where(ChangeLog.id == change_id, _visible(actor))
    change = db.scalar(stmt.with_for_update() if lock else stmt)
    if change is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Change not found")
    return change


def _rows(db: Session, change: ChangeLog) -> list[Row]:
    return [Row(r.table_name, r.row_key, r.old_values, r.new_values) for r in db.scalars(
        select(ChangeRow).where(ChangeRow.change_id == change.id).order_by(ChangeRow.id))]


def _items(names: Names, rows: list[Row]) -> list[ChangeItem]:
    """A person and their student or teacher details are two rows of the database, but one thing on the page."""
    out: dict[tuple, ChangeItem] = {}
    for r in rows:
        person = r.table in ("users", "student_profiles", "teacher_profiles")
        item = ChangeItem(what=WHAT[r.table], label=names.row(r), action=r.op,
                          fields=[ChangeField(name=n, old=o, new=w) for n, o, w in fields_of(names, r)])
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
    return len({("person" if r.table in ("users", "student_profiles", "teacher_profiles") else r.table, r.key) for r in rows})


def detail(db: Session, actor: User, change_id: int) -> ChangeDetail:
    change = _get(db, actor, change_id)
    rows = _rows(db, change)
    names = Names(db, rows)
    later = db.scalar(select(ChangeLog).where(ChangeLog.reverts_id == change.id))
    out = ChangeDetail(
        change=_out(change, later), reverts=_link(db.get(ChangeLog, change.reverts_id)) if change.reverts_id else None,
        items=_items(names, rows), items_total=_count(rows), can_revert=False, why_not=None, warnings=[], also=[])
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
        out.also = _items(Names(db, extra), extra)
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


def _save(db: Session, added: bool, label: str, hint: str = "") -> None:
    """Sends the changes to the database, and turns its refusal into plain words."""
    try:
        db.flush()
    except IntegrityError as e:
        code = e.orig.args[0]
        if code == 1062:
            raise Blocked(f"{label}: the same code, number, email or name is used again by now. Change that one first") from None
        if added:
            raise Blocked(f"{label} belongs to something that was deleted too. Revert that deletion first") from None
        raise Blocked(f"{label} is already used, for example by classes, attendance or marks, so it can’t be deleted{hint}") from None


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


def _changed_later(db: Session, actor: User, change: ChangeLog, r: Row, column: str, label: str) -> str:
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
    if levels is not None and later.level not in levels:
        raise Blocked(f"“{field}” of {label} was changed again later by somebody with more access. Ask the founder")
    if later.level == lv.FOUNDER and later.actor_id != actor.id:
        raise Blocked(f"“{field}” of {label} was changed again later by {later.actor_name}, a founder. "
                      "Each founder reverts only their own changes")
    return f"“{field}” of {label} was changed again by {later.actor_name}, {when_text(later.made_at)}. The revert also overwrites that"


def _apply(db: Session, actor: User, change: ChangeLog, rows: list[Row]) -> list[str]:
    """Puts the old values back, without saving for good. Returns what the person must know before."""
    names, warnings, did = Names(db, rows), [], 0
    had_founder = _founder_there(db)
    by: dict[type, list[Row]] = {}
    for r in rows:
        by.setdefault(BY_NAME[r.table], []).append(r)
    now = {m: read(db, m, [key_of(m, r.key) for r in rs], lock=True) for m, rs in by.items()}
    together = _with_parent(rows)
    if GradeScale in by:
        _whole_scale(db, by[GradeScale])

    def delete(model) -> int:
        n = 0
        for r in by.get(model, ()):
            key = key_of(model, r.key)
            if r.op != "added" or key not in now[model] or (r.table, r.key) in together:
                continue
            label, obj = names.row(r), db.get(model, key)
            if model is User and obj.levels:
                raise Blocked(f"{label} has an access level. Take it away first, on the page People and access")
            if any(now[model][key].get(c) != v for c, v in r.new.items() if c not in change_log.NOISE):
                warnings.append(f"{label} was changed later. It is deleted with those changes")
            db.delete(obj)
            _save(db, False, label, ". Turn it off instead" if hasattr(model, "is_active") else "")
            n += 1
        return n

    small = [m for m in TRACKED if m.__tablename__ in ACCESS_TABLES or m in (GradeScale, GradeComponent)
             or m.__tablename__ in ("session_holidays", "teacher_assignments", "enrollments")]
    for model in reversed(small):  # first, because a new letter "A" blocks the old letter "A"
        did += delete(model)
    for model in TRACKED:
        for r in by.get(model, ()):
            if r.op == "deleted" and key_of(model, r.key) not in now[model]:
                _bring_back(db, model, r, names, warnings)
                did += 1
    for model in TRACKED:
        for r in by.get(model, ()):
            if r.op == "changed":
                did += _old_values(db, actor, change, model, r, now[model].get(key_of(model, r.key)), names, warnings)
    for model in reversed(TRACKED):
        if model not in small:
            did += delete(model)
    if not did:
        raise Blocked("There is nothing to revert: everything is already as it was before")
    _still_right(db, actor, rows, had_founder, names, warnings)
    db.flush()
    return list(dict.fromkeys(warnings))


def _bring_back(db: Session, model, r: Row, names: Names, warnings: list[str]) -> None:
    obj = model(**{c: typed(model, c, v) for c, v in r.old.items()})
    label = names.row(r)
    if model is User:  # the password is never written into the history
        obj.password_hash = hash_password(generate_temporary_password())
        obj.must_change_password, obj.temp_password_expires_at = True, utcnow() - timedelta(minutes=1)
        warnings.append(f"{label} needs a new first password, because the old one is not kept")
    db.add(obj)
    _save(db, True, label)


def _old_values(db: Session, actor: User, change: ChangeLog, model, r: Row, now: dict | None, names: Names,
                warnings: list[str]) -> int:
    label = names.row(r)
    if now is None:
        raise Blocked(f"{label} was deleted later. Revert that deletion first")
    todo = [c for c in r.old if now[c] != r.old[c]]
    for c in todo:
        if now[c] != r.new[c] and c != "role":  # the kind of login follows from the levels, see _right_access
            warnings.append(_changed_later(db, actor, change, r, c, label))
    if not todo:
        return 0
    obj = db.get(model, key_of(model, r.key))
    for c in todo:
        setattr(obj, c, typed(model, c, r.old[c]))
    _save(db, True, label)
    if model is User and "is_active" in todo and not obj.is_active:
        people.revoke_all_refresh_tokens(db, obj.id)
        forget_all_devices(db, obj.id)
    return 1


def _whole_scale(db: Session, rows: list[Row]) -> None:
    """The letter table is always saved as a whole: old and new letters must never be mixed."""
    if {str(i) for i in db.scalars(select(GradeScale.id))} != {r.key for r in rows if r.op == "added"}:
        raise Blocked("The letter grades were changed again later. Revert that change first")


# ---------- a revert must follow the same rules as the pages ----------
def _founder_there(db: Session) -> bool:
    return db.scalar(select(User.id).join(UserLevel, UserLevel.user_id == User.id).where(
        UserLevel.level == lv.FOUNDER, User.is_active.is_(True)).limit(1).with_for_update()) is not None


def _still_right(db: Session, actor: User, rows: list[Row], had_founder: bool, names: Names, warnings: list[str]) -> None:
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
        if part.class_offering_id is None and db.scalar(select(GradeComponent.id).where(
                GradeComponent.subject_id == part.subject_id, GradeComponent.id != part.id,
                func.lower(GradeComponent.name) == part.name.lower()).limit(1)):
            raise Blocked(f"There is already another part “{part.name}” in this subject or one of its classes")
        if r.op == "changed" and "type" in r.old and highest is not None:
            raise Blocked(f"“{part.name}” already has marks, so its kind can’t change")


def _right_settings(db: Session) -> None:
    values = {s.setting_key: s.setting_value for s in db.scalars(select(Setting))}
    if int(values.get("dq_per_week_min", 0)) > int(values.get("dq_per_week_max", 0)):
        raise Blocked("The fewest DQs in a week can’t be more than the most. Change both under Settings")


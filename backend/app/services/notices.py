"""Notices (Stage 19): one message for everybody, or for chosen programs, sections, subjects or classes.

- The admin writes to all of them. A teacher writes only to the own classes of the running session. Nobody else writes,
  the founder neither (the decision of 2027-01-02).
- Who gets it is written down when it is sent (notice_people), each person once. Somebody who comes later gets the
  notices whose date is still to come, and no older ones.
- Everybody reads what was sent to them. The admin and the founder read all.
- Who has opened it: the writer and the admin. After a change it counts as new again, without another pop-up.
- The writer changes and removes the own ones, the admin all. A removed notice is in the Change history, which can
  bring it back. Sending is not in that history: the notice itself says who wrote it and when.
- A notice never changes the timetable. Holidays and moved classes are made in Class control.
"""
from datetime import date, datetime
from typing import Literal

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import Select, and_, delete, exists, func, insert, or_, select, update
from sqlalchemy.orm import Session

from app.core.access import my_offerings_stmt
from app.core.database import utcnow
from app.core.levels import is_admin, is_founder
from app.core.student_fields import STUDYING
from app.models import (
    AcademicSession,
    ClassOffering,
    Enrollment,
    Notice,
    NoticePerson,
    Program,
    Section,
    StudentProfile,
    Subject,
    TeacherAssignment,
    User,
)
from app.schemas.notices import (
    AudienceIn,
    Choice,
    ComingUp,
    NoticeChoices,
    NoticeCount,
    NoticeEdit,
    NoticeOut,
    NoticeReader,
    NoticeReaders,
    NoticesChat,
    NoticesPage,
)
from app.services import assignments as work
from app.services import attendance, inbox
from app.services.files import note_use

MAX_TEXT = 4000
PAGE = 20
NAMES_SHOWN = 6  # "BIT-N, BIT-M and 3 more"


def now() -> datetime:
    """UTC now (tests replace this)."""
    return utcnow().replace(microsecond=0)


def _error(code: int, message: str) -> HTTPException:
    return HTTPException(code, message)


def _no(message: str) -> HTTPException:
    return _error(status.HTTP_422_UNPROCESSABLE_CONTENT, message)


def may_write(user: User) -> Literal["college", "classes"] | None:
    return "college" if is_admin(user) else "classes" if user.role == "teacher" else None


def _require_writer(user: User) -> str:
    may = may_write(user)
    if may is None:
        raise _error(status.HTTP_403_FORBIDDEN, "Only the admin and teachers write notices")
    return may


# ---------- to whom ----------
def _class_name(o: ClassOffering) -> str:
    return f"{o.subject.name} ({o.subject.code}), {o.section.name}"


def choices(db: Session, user: User) -> NoticeChoices:
    may = _require_writer(user)
    # the admin may write to every class, a teacher with the level Admin too
    stmt = _all_running() if may == "college" else my_offerings_stmt(user).where(AcademicSession.status == "current")
    classes = sorted(db.scalars(stmt).unique(), key=lambda o: (o.subject.name, o.section.name))
    out = NoticeChoices(programs=[], sections=[], subjects=[],
                        classes=[Choice(id=o.id, name=_class_name(o), program_id=o.subject.program_id) for o in classes])
    if may == "college":
        codes = {p.id: p.code for p in db.scalars(select(Program))}
        out.programs = [Choice(id=p.id, name=f"{p.code} · {p.name}", program_id=p.id)
                        for p in db.scalars(select(Program).order_by(Program.code))]
        out.sections = [Choice(id=s.id, name=_section_name(codes, s), program_id=s.program_id)
                        for s in sorted(db.scalars(select(Section)), key=lambda s: (codes[s.program_id], s.name, s.batch_year or 0))]
        out.subjects = list({o.subject_id: Choice(id=o.subject_id, name=f"{o.subject.name} ({o.subject.code})",
                                                  program_id=o.subject.program_id) for o in classes}.values())
    return out


def _all_running() -> Select:
    return select(ClassOffering).join(AcademicSession, AcademicSession.id == ClassOffering.academic_session_id).where(
        AcademicSession.status == "current")


def _section_name(codes: dict[int, str], s: Section) -> str:
    return f"{codes[s.program_id]}-{s.name}" + (f" ({s.batch_year})" if s.batch_year else "")


def checked(db: Session, user: User, to: AudienceIn) -> tuple[list[int], str]:
    """The chosen ids, and how they are called. Refuses what this person may not choose."""
    may = _require_writer(user)
    ids = list(dict.fromkeys(to.ids))
    if may == "classes" and to.audience != "classes":
        raise _error(status.HTTP_403_FORBIDDEN, "Teachers write only to their own classes")
    if to.with_staff and to.audience != "all":
        raise _no("The other employees can only be added when the notice is for everybody")
    if to.audience == "all":
        return [], "Everybody, also all employees" if to.with_staff else "Everybody"
    if not ids:
        raise _no("Choose who gets this notice")
    found = {c.id: c.name for c in getattr(choices(db, user), to.audience)}
    if any(i not in found for i in ids):
        if may == "classes":
            raise _error(status.HTTP_403_FORBIDDEN, "Teachers write only to their own classes of this session")
        raise _no("One of the chosen ones is not there any more. Load the page again")
    names = [n for i, n in found.items() if i in ids]
    if to.audience == "programs":
        names = [n.split(" · ")[0] for n in names]
    text = ", ".join(names[:NAMES_SHOWN]) + (f" and {len(names) - NAMES_SHOWN} more" if len(names) > NAMES_SHOWN else "")
    return ids, text if len(text) <= 300 else text[:299] + "…"


def _in_classes(audience: str, ids: list[int]):
    """The running classes that belong to the chosen ones."""
    wanted = {"programs": Subject.program_id, "sections": ClassOffering.section_id, "subjects": ClassOffering.subject_id,
              "classes": ClassOffering.id}[audience]
    return select(ClassOffering.id).join(AcademicSession, AcademicSession.id == ClassOffering.academic_session_id).join(
        Subject, Subject.id == ClassOffering.subject_id).where(AcademicSession.status == "current", wanted.in_(ids))


def _groups(audience: str, ids: list[int], with_staff: bool) -> dict[str, Select]:
    """Who gets it: the students who study now, the teachers of these classes, and the office if it was ticked."""
    people = select(User.id).where(User.is_active.is_(True))
    students = people.join(StudentProfile, StudentProfile.user_id == User.id).where(StudentProfile.study_status == STUDYING)
    teachers = people.where(User.role == "teacher")
    if audience == "programs":
        students = students.where(StudentProfile.program_id.in_(ids))
    elif audience == "sections":
        students = students.where(StudentProfile.section_id.in_(ids))
    elif audience != "all":
        students = students.where(User.id.in_(select(Enrollment.student_id).where(
            Enrollment.status == "active", Enrollment.class_offering_id.in_(_in_classes(audience, ids)))))
    if audience != "all":
        teachers = teachers.where(User.id.in_(select(TeacherAssignment.teacher_id).where(
            TeacherAssignment.class_offering_id.in_(_in_classes(audience, ids)))))
    others = people.where(User.role.in_(("admin", "staff")) if with_staff else User.id.is_(None))
    return {"students": students, "teachers": teachers, "others": others}


def count(db: Session, user: User, to: AudienceIn) -> NoticeCount:
    """For the page, before sending."""
    ids, _ = checked(db, user, to)
    return NoticeCount(**{name: db.scalar(select(func.count()).select_from(stmt.where(User.id != user.id).subquery())) or 0
                          for name, stmt in _groups(to.audience, ids, to.with_staff).items()})


def catch_up(db: Session, user: User) -> None:
    """Somebody who came after the notice was sent still gets it while its day is to come."""
    missing = db.scalars(select(Notice).where(
        Notice.event_date >= attendance.today(), Notice.removed_at.is_(None), Notice.written_by != user.id,
        ~exists().where(NoticePerson.notice_id == Notice.id, NoticePerson.user_id == user.id))).all()
    mine = [n.id for n in missing if any(db.scalar(stmt.where(User.id == user.id)) is not None
                                         for stmt in _groups(n.audience, n.target_ids, n.with_staff).values())]
    if mine:  # IGNORE: two pages of the same person can ask at the same moment
        db.execute(insert(NoticePerson).prefix_with("IGNORE"), [{"notice_id": i, "user_id": user.id} for i in mine])
        db.commit()


# ---------- reading ----------
def _sees(user: User):
    if is_admin(user) or is_founder(user):
        return Notice.removed_at.is_(None)
    return and_(Notice.removed_at.is_(None), or_(Notice.written_by == user.id, exists().where(
        NoticePerson.notice_id == Notice.id, NoticePerson.user_id == user.id)))


def _classes_run(db: Session, n: Notice) -> bool:
    return db.scalar(_all_running().where(ClassOffering.id.in_(n.target_ids)).with_only_columns(ClassOffering.id).limit(1)) is not None


def _can_change(db: Session, user: User, n: Notice) -> bool:
    if is_admin(user):
        return True
    return user.role == "teacher" and n.written_by == user.id and not n.as_admin and _classes_run(db, n)


def _out(db: Session, user: User, rows: list[Notice]) -> list[NoticeOut]:
    ids = [n.id for n in rows]
    numbers = {i: (people, opened) for i, people, opened in db.execute(
        select(NoticePerson.notice_id, func.count(), func.count(NoticePerson.opened_at))
        .where(NoticePerson.notice_id.in_(ids)).group_by(NoticePerson.notice_id))}
    new = set(db.scalars(select(NoticePerson.notice_id).where(
        NoticePerson.notice_id.in_(ids), NoticePerson.user_id == user.id, NoticePerson.opened_at.is_(None))))
    out = []
    for n in rows:
        people, opened = numbers.get(n.id, (0, 0)) if sees_readers(user, n) else (None, None)
        out.append(NoticeOut(
            id=n.id, body=n.body, file=None if n.file is None else work.file_out(n.file), event_date=n.event_date,
            sent_to=n.sent_to, writer=work.person(n.writer), as_admin=n.as_admin, created_at=n.created_at,
            changed_at=n.changed_at, is_new=n.id in new, can_change=_can_change(db, user, n), people=people, opened=opened))
    return out


def page(db: Session, user: User, before: int | None, limit: int = PAGE) -> NoticesPage:
    catch_up(db, user)
    stmt = select(Notice).where(_sees(user))
    if before is not None:
        stmt = stmt.where(Notice.id < before)
    rows = list(db.scalars(stmt.order_by(Notice.id.desc()).limit(limit + 1)))
    return NoticesPage(notices=_out(db, user, rows[:limit]), has_more=len(rows) > limit, can_write=may_write(user))


def chat(db: Session, user: User) -> NoticesChat:
    """The line on top of the chats."""
    catch_up(db, user)
    unread = db.scalar(select(func.count()).select_from(NoticePerson).join(Notice, Notice.id == NoticePerson.notice_id).where(
        NoticePerson.user_id == user.id, NoticePerson.opened_at.is_(None), Notice.removed_at.is_(None))) or 0
    last = db.scalar(select(Notice).where(_sees(user)).order_by(Notice.id.desc()).limit(1))
    return NoticesChat(unread=unread, last_text=None if last is None else first_words(last.body),
                       last_at=None if last is None else last.created_at, can_write=may_write(user))


def first_words(text: str, limit: int = 120) -> str:
    words = " ".join(text.split())
    return words if len(words) <= limit else words[:limit - 1].rstrip() + "…"


def coming_up(db: Session, user: User) -> list[ComingUp]:
    """For Home: my notices whose day is not over, the next one first. The writer sees the own ones too."""
    catch_up(db, user)
    mine = or_(Notice.written_by == user.id, exists().where(NoticePerson.notice_id == Notice.id, NoticePerson.user_id == user.id))
    return [ComingUp(id=n.id, text=first_words(n.body), event_date=n.event_date, sent_to=n.sent_to) for n in db.scalars(
        select(Notice).where(Notice.removed_at.is_(None), Notice.event_date >= attendance.today(), mine)
        .order_by(Notice.event_date, Notice.id))]


def opened(db: Session, user: User, ids: list[int]) -> None:
    """These notices were on my screen."""
    db.execute(update(NoticePerson).where(NoticePerson.user_id == user.id, NoticePerson.notice_id.in_(ids),
                                          NoticePerson.opened_at.is_(None)).values(opened_at=now()))
    inbox.notices_were_opened(db, user.id, ids)
    db.commit()


def _get(db: Session, user: User, notice_id: int) -> Notice:
    n = db.scalar(select(Notice).where(Notice.id == notice_id, _sees(user)))
    if n is None:  # removed, or not for this person: both look the same
        raise _error(status.HTTP_404_NOT_FOUND, "Notice not found")
    return n


def sees_readers(user: User, n: Notice) -> bool:
    return is_admin(user) or n.written_by == user.id


def readers(db: Session, user: User, notice_id: int) -> NoticeReaders:
    n = _get(db, user, notice_id)
    if not sees_readers(user, n):
        raise _error(status.HTTP_403_FORBIDDEN, "Only the writer and the admin see who has opened a notice")
    rows = [NoticeReader(person=work.person(u), opened_at=at) for u, at in db.execute(
        select(User, NoticePerson.opened_at).join(NoticePerson, NoticePerson.user_id == User.id)
        .where(NoticePerson.notice_id == n.id).order_by(User.full_name, User.id)).unique()]
    return NoticeReaders(opened=[r for r in rows if r.opened_at], not_opened=[r for r in rows if r.opened_at is None])


def file_readable(db: Session, user: User, file_id: int) -> bool:
    return db.scalar(select(Notice.id).where(Notice.file_id == file_id, _sees(user)).limit(1)) is not None


# ---------- writing ----------
def _text(body: str | None) -> str:
    text = (body or "").strip()
    if not text:
        raise _no("Write the notice")
    if len(text) > MAX_TEXT:
        raise _no(f"A notice can be at most {MAX_TEXT} characters")
    return text


def _date(day: date | None) -> date | None:
    if day is not None and day < attendance.today():
        raise _no("The date of the event is over. Choose today or a later day")
    return day


def send(db: Session, user: User, to: AudienceIn, body: str | None, event_date: date | None,
         upload: UploadFile | None) -> tuple[Notice, list[int]]:
    """Returns the notice and who gets it."""
    ids, sent_to = checked(db, user, to)
    text, day = _text(body), _date(event_date)
    people = {i for stmt in _groups(to.audience, ids, to.with_staff).values() for i in db.scalars(stmt)} - {user.id}
    if not people:
        raise _no("Nobody would get this notice: there is no one in what you chose")
    stored = None
    if upload is not None:
        stored = work.save_file(user, upload)
        db.add(stored)
        db.flush()
    n = Notice(written_by=user.id, as_admin=is_admin(user), audience=to.audience, target_ids=ids, with_staff=to.with_staff,
               sent_to=sent_to, body=text, file_id=stored.id if stored else None, event_date=day, created_at=now())
    db.add(n)
    db.flush()
    db.execute(insert(NoticePerson), [{"notice_id": n.id, "user_id": i} for i in sorted(people)])
    db.commit()
    db.refresh(n)
    return n, sorted(people)


def _to_change(db: Session, user: User, notice_id: int) -> Notice:
    n = _get(db, user, notice_id)
    if not _can_change(db, user, n):
        raise _error(status.HTTP_403_FORBIDDEN, "This session is completed, so the notice stays as it is"
                     if n.written_by == user.id and not n.as_admin else "Only the writer and the admin change a notice")
    return n


def change(db: Session, user: User, notice_id: int, body: NoticeEdit) -> NoticeOut:
    n = _to_change(db, user, notice_id)
    text, day = _text(body.body), body.event_date
    if day != n.event_date:
        _date(day)
    if (text, day) != (n.body, n.event_date):
        n.body, n.event_date, n.changed_at = text, day, now()
        # everybody should see the new words, also who had opened the old ones
        db.execute(update(NoticePerson).where(NoticePerson.notice_id == n.id).values(opened_at=None))
        inbox.notice_was_changed(db, n.id, first_words(text, 80))
        db.commit()
        db.refresh(n)
    return _out(db, user, [n])[0]


def remove(db: Session, user: User, notice_id: int) -> None:
    n = _to_change(db, user, notice_id)
    n.removed_at = now()
    note_use(db, [n.file_id])
    inbox.notice_was_removed(db, n.id)
    db.commit()


def out(db: Session, user: User, n: Notice) -> NoticeOut:
    return _out(db, user, [n])[0]


def forget_old(db: Session, limit: datetime, file_ids: list[int]) -> None:
    """Deletes for good what was removed before `limit`, or whose file goes away now (app/services/files.py)."""
    table = Notice.__table__
    db.execute(delete(table).where(table.c.removed_at.is_not(None), or_(table.c.removed_at < limit, table.c.file_id.in_(file_ids))))

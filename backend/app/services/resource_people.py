"""What a class does with its documents and links (Stage 19): who opened one, the emojis, and the numbers for Reports.

- A student opened a document = the server gave out the file (looking and downloading are the same). A link opens in
  another website, so the app says when it was tapped. The page says "opened", never "read".
- Who opened it: the teachers of the class and the admin, and the founder on the page Reports. A student sees only
  the own tick. Nobody else, also not a head of program or management.
- One emoji for each student. The class sees the numbers, the teacher also the names.
- Remind: the students who have not opened it get one notification, at most once in 24 hours for each document.
- None of this changes marks or attendance.
"""
from collections import defaultdict
from datetime import datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import delete, func, or_, select
from sqlalchemy.dialects.mysql import insert
from sqlalchemy.orm import Session

from app.core.access import get_offering_for_user, in_academic_session, visible_offerings_stmt
from app.core.database import utcnow
from app.core.levels import is_admin, is_founder
from app.models import (
    AcademicSession,
    ClassOffering,
    Enrollment,
    Resource,
    ResourceQuestion,
    ResourceReaction,
    ResourceView,
    User,
)
from app.schemas.academics import offering_out
from app.schemas.resources import (
    MaterialClass,
    MaterialGroup,
    MaterialReport,
    OpenedBy,
    OpenedOut,
    Reaction,
    ResourceNumbers,
)
from app.services.assignments import person

REMIND_AGAIN = timedelta(hours=24)


def now() -> datetime:
    """UTC now (tests replace this)."""
    return utcnow().replace(microsecond=0)


def sees_opened(db: Session, user: User, offering: ClassOffering) -> bool:
    """The teachers of this class, the admin and the founder."""
    return is_admin(user) or is_founder(user) or (user.role == "teacher" and user.id in {t.id for t in offering.teachers})


def students_of(db: Session, offering_id: int) -> list[User]:
    return list(db.scalars(select(User).join(Enrollment, Enrollment.student_id == User.id).where(
        Enrollment.class_offering_id == offering_id, Enrollment.status == "active").order_by(User.full_name, User.id)).unique())


def get(db: Session, user: User, resource_id: int, what: str = "own") -> tuple[Resource, ClassOffering]:
    """404 when it was removed, 403 when it is not my class."""
    r = db.get(Resource, resource_id)
    if r is None or r.removed_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This was already removed")
    return r, get_offering_for_user(db, user, r.class_offering_id, what)


def require_running(offering: ClassOffering) -> None:
    if offering.academic_session.status != "current":
        raise HTTPException(status.HTTP_409_CONFLICT, "This session is not running, so here you can only read")


# ---------- opened ----------
def _opened(db: Session, student_id: int, resource_ids: list[int]) -> None:
    if resource_ids:
        moment = now()
        db.execute(insert(ResourceView).values([{"resource_id": i, "student_id": student_id, "first_at": moment, "last_at": moment}
                                                for i in resource_ids]).on_duplicate_key_update(last_at=moment))
        db.commit()


def file_was_opened(db: Session, user: User, file_id: int) -> None:
    """Called when the server gives out a file. The same file can be in several sections: only the own classes count."""
    if user.role == "student":
        _opened(db, user.id, list(db.scalars(select(Resource.id).where(
            Resource.file_id == file_id, Resource.removed_at.is_(None),
            Resource.class_offering_id.in_(visible_offerings_stmt(user).with_only_columns(ClassOffering.id))))))


def was_opened(db: Session, user: User, resource_id: int) -> None:
    """A link was tapped. (For a file the server knows it itself.)"""
    r, _ = get(db, user, resource_id)
    if user.role == "student" and r.url is not None:
        _opened(db, user.id, [r.id])


def who_opened(db: Session, user: User, resource_id: int) -> OpenedOut:
    r = db.get(Resource, resource_id)
    offering = db.get(ClassOffering, r.class_offering_id) if r is not None else None
    if user.role == "student" or offering is not None and not sees_opened(db, user, offering):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the teachers of the class and the admin see who opened it")
    if r is None or r.removed_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This was already removed")
    views = {v.student_id: v for v in db.scalars(select(ResourceView).where(ResourceView.resource_id == r.id))}
    emojis = dict(db.execute(select(ResourceReaction.student_id, ResourceReaction.emoji).where(
        ResourceReaction.resource_id == r.id)).tuples().all())
    rows = [OpenedBy(student=person(s), first_at=v.first_at if v else None, last_at=v.last_at if v else None, emoji=emojis.get(s.id))
            for s in students_of(db, offering.id) for v in (views.get(s.id),)]
    return OpenedOut(
        id=r.id, title=r.title, opened=[o for o in rows if o.first_at], not_opened=[o for o in rows if o.first_at is None],
        can_remind=_may_remind(db, user, offering) and not _reminded(r) and any(o.first_at is None for o in rows),
        reminded_at=r.reminded_at)


def _may_remind(db: Session, user: User, offering: ClassOffering) -> bool:
    teaches = user.role == "teacher" and user.id in {t.id for t in offering.teachers}
    return (is_admin(user) or teaches) and offering.academic_session.status == "current"


def _reminded(r: Resource) -> bool:
    return r.reminded_at is not None and now() < r.reminded_at + REMIND_AGAIN


def remind(db: Session, user: User, resource_id: int) -> tuple[Resource, ClassOffering, list[int]]:
    """Returns who has not opened it."""
    _, offering = get(db, user, resource_id)
    if not _may_remind(db, user, offering):
        if offering.academic_session.status != "current":
            require_running(offering)
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the teachers of the class and the admin can remind")
    r = db.scalar(select(Resource).where(Resource.id == resource_id).with_for_update(of=Resource).execution_options(populate_existing=True))
    if _reminded(r):  # the lock: two clicks at the same moment are one reminder
        raise HTTPException(status.HTTP_409_CONFLICT, "The students were already reminded in the last 24 hours")
    seen = set(db.scalars(select(ResourceView.student_id).where(ResourceView.resource_id == r.id)))
    people = [s.id for s in students_of(db, offering.id) if s.id not in seen and s.is_active]
    if not people:
        raise HTTPException(status.HTTP_409_CONFLICT, "Everybody has opened it by now")
    r.reminded_at = now()
    db.commit()
    return r, offering, people


# ---------- emojis ----------
def react(db: Session, user: User, resource_id: int, emoji: str | None) -> Reaction:
    """Another tap changes it, None takes it away."""
    r, offering = get(db, user, resource_id)
    require_running(offering)
    if emoji is None:
        db.execute(delete(ResourceReaction).where(ResourceReaction.resource_id == r.id, ResourceReaction.student_id == user.id))
    else:
        db.execute(insert(ResourceReaction).values(resource_id=r.id, student_id=user.id, emoji=emoji)
                   .on_duplicate_key_update(emoji=emoji))
    db.commit()
    return reactions(db, user, [r.id])[r.id]


def reactions(db: Session, user: User, resource_ids: list[int]) -> dict[int, Reaction]:
    out = {i: Reaction(counts={}, mine=None) for i in resource_ids}
    for i, emoji, n in db.execute(select(ResourceReaction.resource_id, ResourceReaction.emoji, func.count()).where(
            ResourceReaction.resource_id.in_(resource_ids)).group_by(ResourceReaction.resource_id, ResourceReaction.emoji)):
        out[i].counts[emoji] = n
    for i, emoji in db.execute(select(ResourceReaction.resource_id, ResourceReaction.emoji).where(
            ResourceReaction.resource_id.in_(resource_ids), ResourceReaction.student_id == user.id)):
        out[i].mine = emoji
    return out


# ---------- numbers ----------
def opened_counts(db: Session, resource_ids: list[int]) -> dict[int, int]:
    """How many students who are in the class now have opened each one."""
    return dict(db.execute(
        select(ResourceView.resource_id, func.count()).join(Resource, Resource.id == ResourceView.resource_id)
        .join(Enrollment, (Enrollment.class_offering_id == Resource.class_offering_id) & (Enrollment.student_id == ResourceView.student_id))
        .where(ResourceView.resource_id.in_(resource_ids), Enrollment.status == "active")
        .group_by(ResourceView.resource_id)).tuples().all())


def question_counts(db: Session, resource_ids: list[int]) -> dict[int, tuple[int, int]]:
    """(questions, without an answer of a teacher). An answer that the teacher marked as right counts too."""
    answers: dict[int, bool] = defaultdict(bool)
    for to, right, role in db.execute(select(ResourceQuestion.answer_to, ResourceQuestion.is_right, User.role).join(
            User, User.id == ResourceQuestion.author_id).where(
            ResourceQuestion.resource_id.in_(resource_ids), ResourceQuestion.answer_to.is_not(None), ResourceQuestion.removed_at.is_(None))):
        answers[to] |= right or role != "student"
    out: dict[int, tuple[int, int]] = {}
    for q, resource_id in db.execute(select(ResourceQuestion.id, ResourceQuestion.resource_id).where(
            ResourceQuestion.resource_id.in_(resource_ids), ResourceQuestion.answer_to.is_(None), ResourceQuestion.removed_at.is_(None))):
        asked, still_open = out.get(resource_id, (0, 0))
        out[resource_id] = (asked + 1, still_open + (not answers[q]))
    return out


# ---------- the tab Study material of Reports ----------
def require_material(user: User) -> None:
    if not (is_admin(user) or is_founder(user)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")


def _share(opened: int, possible: int) -> int | None:
    """Percent, None when there is nothing to open. 100 only when really everything was opened."""
    return None if not possible else min(99, round(100 * opened / possible)) if opened < possible else 100


def report(db: Session, session_id: int | None) -> MaterialReport:
    """Every class of the session, by teacher and by course. Without a session: the running one."""
    stmt = in_academic_session(select(ClassOffering).join(AcademicSession, AcademicSession.id == ClassOffering.academic_session_id),
                               "current" if session_id is None else str(session_id))
    offerings = list(db.scalars(stmt).unique())
    ids = [o.id for o in offerings]
    items = list(db.execute(select(Resource.id, Resource.class_offering_id, Resource.url.is_not(None)).where(
        Resource.class_offering_id.in_(ids), Resource.removed_at.is_(None))))
    students = dict(db.execute(select(Enrollment.class_offering_id, func.count()).where(
        Enrollment.class_offering_id.in_(ids), Enrollment.status == "active").group_by(Enrollment.class_offering_id)).tuples().all())
    opened, asked = opened_counts(db, [i for i, _, _ in items]), question_counts(db, [i for i, _, _ in items])

    classes: dict[int, MaterialClass] = {}
    for o in sorted(offerings, key=lambda o: (o.subject.name, o.section.name)):
        mine = [(i, is_link) for i, of, is_link in items if of == o.id]
        n = students.get(o.id, 0)
        seen = sum(opened.get(i, 0) for i, _ in mine)
        classes[o.id] = MaterialClass(
            offering=offering_out(o), documents=sum(not link for _, link in mine), links=sum(link for _, link in mine), students=n,
            opened=seen, possible=n * len(mine), opened_percent=_share(seen, n * len(mine)),
            questions=sum(asked.get(i, (0, 0))[0] for i, _ in mine), open_questions=sum(asked.get(i, (0, 0))[1] for i, _ in mine))

    teachers: dict[tuple, list[MaterialClass]] = defaultdict(list)
    subjects: dict[tuple, list[MaterialClass]] = defaultdict(list)
    for o in offerings:
        for t in o.teachers:
            teachers[(t.full_name, t.id)].append(classes[o.id])
        if not o.teachers:
            teachers[("", 0)].append(classes[o.id])
        subjects[(f"{o.subject.name} ({o.subject.code})", o.subject_id)].append(classes[o.id])
    session = offerings[0].academic_session if offerings else (
        db.get(AcademicSession, session_id) if session_id is not None else db.scalar(
            select(AcademicSession).where(AcademicSession.status == "current")))
    return MaterialReport(session_id=session.id if session else None, session=session.name if session else None,
                          teachers=_groups(teachers), subjects=_groups(subjects))


def _groups(found: dict[tuple, list[MaterialClass]]) -> list[MaterialGroup]:
    out = []
    for (name, key), classes in sorted(found.items(), key=lambda x: (not x[0][0], x[0][0].lower())):  # "no teacher" last
        opened, possible = sum(c.opened for c in classes), sum(c.possible for c in classes)
        out.append(MaterialGroup(
            id=key, name=name or "No teacher yet", documents=sum(c.documents for c in classes), links=sum(c.links for c in classes),
            opened_percent=_share(opened, possible), questions=sum(c.questions for c in classes),
            open_questions=sum(c.open_questions for c in classes),
            classes=sorted(classes, key=lambda c: (c.offering.subject.name, c.offering.section.name))))
    return out


def material_of(db: Session, offering_id: int) -> list[ResourceNumbers]:
    """Every document and link of one class with its numbers."""
    if db.get(ClassOffering, offering_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Class not found")
    rows = list(db.scalars(select(Resource).where(Resource.class_offering_id == offering_id, Resource.removed_at.is_(None))
                           .order_by(Resource.created_at.desc(), Resource.id.desc())))
    ids, n = [r.id for r in rows], len(students_of(db, offering_id))
    opened, asked = opened_counts(db, ids), question_counts(db, ids)
    return [ResourceNumbers(id=r.id, title=r.title, is_link=r.url is not None, created_at=r.created_at, opened=opened.get(r.id, 0),
                            students=n, questions=asked.get(r.id, (0, 0))[0], open_questions=asked.get(r.id, (0, 0))[1]) for r in rows]


# ---------- for good ----------
def purge(db: Session, resource_ids: list[int]) -> None:
    """A removed document goes away for good, with everything the class did with it. The caller saves."""
    if not resource_ids:
        return
    table = Resource.__table__
    _purge_children(db, resource_ids)
    db.execute(delete(table).where(table.c.id.in_(resource_ids)))


def _purge_children(db: Session, resource_ids: list[int]) -> None:
    questions = ResourceQuestion.__table__
    for model in (ResourceView, ResourceReaction):
        db.execute(delete(model).where(model.resource_id.in_(resource_ids)))
    db.execute(delete(questions).where(questions.c.resource_id.in_(resource_ids), questions.c.answer_to.is_not(None)))
    db.execute(delete(questions).where(questions.c.resource_id.in_(resource_ids)))


def forget_old(db: Session, limit: datetime, file_ids: list[int]) -> None:
    """What was removed before `limit`, or whose file goes away now (app/services/files.py)."""
    purge(db, list(db.scalars(select(Resource.id).where(Resource.removed_at.is_not(None),
                                                        or_(Resource.removed_at < limit, Resource.file_id.in_(file_ids))))))
    questions = ResourceQuestion.__table__
    db.execute(questions.update().where(questions.c.removed_at < limit).values(body=""))  # answers may still hang on it


def forget_removed(db: Session, offering_id: int) -> None:
    """The class is being deleted, and documents that were removed from it should not stop that. The rows themselves go
    through the history, so a revert of the deletion brings them back, still removed. The caller saves."""
    gone = list(db.scalars(select(Resource).where(Resource.class_offering_id == offering_id, Resource.removed_at.is_not(None))))
    _purge_children(db, [r.id for r in gone])
    for r in gone:
        db.delete(r)
    db.flush()

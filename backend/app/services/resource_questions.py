"""Questions and answers under a document or link (Stage 19).

- The whole class reads them, with the names. Students of the class ask; the teachers, the admin and classmates answer.
- The answer of a teacher is marked and stands first. The teacher can mark one answer as right: a classmate can be
  right too. Then the question counts as answered.
- Everybody changes and removes the own text. Removing it is final, like in the chat (1.28). When others have answered
  a question that its student removes, the answers stay.
- A teacher of the class or the admin removes what is wrong or rude. That is in the Change history, which brings it back.
- Only while the session runs. A student on a study break or who passed out only reads (app/core/deps.py).
"""
from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access import SEE, my_offerings_stmt
from app.core.database import utcnow
from app.core.levels import is_admin
from app.models import AcademicSession, ClassOffering, Resource, ResourceQuestion, User
from app.schemas.resources import OpenQuestion, PostOut, QuestionOut, QuestionsOut
from app.services.assignments import person
from app.services.resource_people import get, require_running

MAX_TEXT = 1000


def now() -> datetime:
    """UTC now (tests replace this)."""
    return utcnow().replace(microsecond=0)


def _no(code: int, message: str) -> HTTPException:
    return HTTPException(code, message)


def _text(body: str) -> str:
    text = body.strip()
    if not text:
        raise _no(status.HTTP_422_UNPROCESSABLE_CONTENT, "Write something first")
    return text


def _manages(user: User, offering: ClassOffering) -> bool:
    return is_admin(user) or (user.role == "teacher" and user.id in {t.id for t in offering.teachers})


def _running(offering: ClassOffering) -> bool:
    return offering.academic_session.status == "current"


def _post(user: User, p: ResourceQuestion, offering: ClassOffering) -> PostOut:
    removed, run = p.removed_at is not None, _running(offering)
    return PostOut(id=p.id, author=person(p.author), body=None if removed else p.body, created_at=p.created_at, changed_at=p.changed_at,
                   from_teacher=p.author.role != "student", is_right=p.is_right, removed=removed,
                   can_change=run and not removed and p.author_id == user.id,
                   can_remove=run and not removed and (p.author_id == user.id or _manages(user, offering)))


def answered(answers: list[ResourceQuestion]) -> bool:
    return any(a.is_right or a.author.role != "student" for a in answers)


def _may_read_only(user: User) -> bool:
    return user.student_profile is not None and user.student_profile.study_status != "studying"


def questions_of(db: Session, user: User, resource_id: int) -> QuestionsOut:
    r, offering = get(db, user, resource_id, SEE)
    answers: dict[int, list[ResourceQuestion]] = {}
    asked = []
    for p in db.scalars(select(ResourceQuestion).where(ResourceQuestion.resource_id == r.id).order_by(ResourceQuestion.id)).unique():
        if p.answer_to is None:
            asked.append(p)
        elif p.removed_at is None:
            answers.setdefault(p.answer_to, []).append(p)
    out = []
    for q in reversed(asked):  # the newest question first, its answers in the order they came, the teacher's on top
        mine = sorted(answers.get(q.id, []), key=lambda a: (not a.is_right, a.author.role == "student", a.id))
        if q.removed_at is not None and (q.removed_by != q.author_id or not mine):
            continue
        out.append(QuestionOut(question=_post(user, q, offering), answers=[_post(user, a, offering) for a in mine], answered=answered(mine)))
    writes = _running(offering) and not _may_read_only(user)
    teaches = _manages(user, offering)
    return QuestionsOut(resource_id=r.id, title=r.title, questions=out, can_ask=writes and user.role == "student",
                        can_answer=writes and (user.role == "student" or teaches), can_mark=writes and teaches)


def ask(db: Session, user: User, resource_id: int, body: str) -> tuple[ResourceQuestion, Resource, ClassOffering]:
    r, offering = get(db, user, resource_id)
    if user.role != "student":
        raise _no(status.HTTP_403_FORBIDDEN, "Students ask here. Write to the class in Announcement")
    return _add(db, user, r, offering, body, None)


def _get(db: Session, user: User, post_id: int) -> tuple[ResourceQuestion, Resource, ClassOffering]:
    p = db.get(ResourceQuestion, post_id)
    if p is None or p.removed_at is not None:
        raise _no(status.HTTP_404_NOT_FOUND, "This was already removed")
    return p, *get(db, user, p.resource_id)


def answer(db: Session, user: User, question_id: int, body: str) -> tuple[ResourceQuestion, Resource, ClassOffering, int]:
    """Returns also who asked."""
    q, r, offering = _get(db, user, question_id)
    if q.answer_to is not None:
        raise _no(status.HTTP_422_UNPROCESSABLE_CONTENT, "Answer the question, not an answer")
    return *_add(db, user, r, offering, body, q.id), q.author_id


def _add(db: Session, user: User, r: Resource, offering: ClassOffering, body: str, to: int | None):
    require_running(offering)
    p = ResourceQuestion(resource_id=r.id, answer_to=to, author_id=user.id, body=_text(body), created_at=now())
    db.add(p)
    db.commit()
    db.refresh(p)
    return p, r, offering


def change(db: Session, user: User, post_id: int, body: str) -> None:
    p, _, offering = _get(db, user, post_id)
    require_running(offering)
    if p.author_id != user.id:
        raise _no(status.HTTP_403_FORBIDDEN, "You can only change your own text")
    if (text := _text(body)) != p.body:
        p.body, p.changed_at = text, now()
        db.commit()


def remove(db: Session, user: User, post_id: int) -> None:
    p, _, offering = _get(db, user, post_id)
    require_running(offering)
    if p.author_id != user.id and not _manages(user, offering):
        raise _no(status.HTTP_403_FORBIDDEN, "You can only remove your own text")
    p.removed_at, p.removed_by = now(), user.id
    db.commit()


def mark_right(db: Session, user: User, answer_id: int, right: bool) -> None:
    """One right answer for each question. Marking another one takes the mark from the first."""
    a, _, offering = _get(db, user, answer_id)
    require_running(offering)
    if not _manages(user, offering):
        raise _no(status.HTTP_403_FORBIDDEN, "Only the teachers of the class mark the right answer")
    if a.answer_to is None:
        raise _no(status.HTTP_422_UNPROCESSABLE_CONTENT, "Only an answer can be marked as right")
    for other in db.scalars(select(ResourceQuestion).where(ResourceQuestion.answer_to == a.answer_to)).unique():
        other.is_right = right and other.id == a.id
    db.commit()


def open_questions(db: Session, user: User) -> list[OpenQuestion]:
    """For Home of a teacher: questions of the own running classes without an answer, the oldest first."""
    mine = my_offerings_stmt(user).where(AcademicSession.status == "current").with_only_columns(ClassOffering.id)
    rows = list(db.execute(select(ResourceQuestion, Resource).join(Resource, Resource.id == ResourceQuestion.resource_id).where(
        Resource.class_offering_id.in_(mine), Resource.removed_at.is_(None), ResourceQuestion.removed_at.is_(None))
        .order_by(ResourceQuestion.id)).unique())
    done = {p.answer_to for p, _ in rows if p.answer_to is not None and answered([p])}
    left = [(p, r) for p, r in rows if p.answer_to is None and p.id not in done]
    names = {o.id: o for o in db.scalars(select(ClassOffering).where(ClassOffering.id.in_({r.class_offering_id for _, r in left}))).unique()}
    return [OpenQuestion(id=p.id, resource_id=r.id, offering_id=r.class_offering_id, title=r.title, body=p.body, author=p.author.full_name,
                         subject_code=names[r.class_offering_id].subject.code, section_name=names[r.class_offering_id].section.name,
                         created_at=p.created_at) for p, r in left]

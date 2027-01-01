"""Resources: the documents and links of a class (subject + section + session).

Who may do what (checked here, on the server):
- See and download: the class's active students, its teachers and the admin (app.core.access).
- Add, change, remove: the class's teachers while the session is CURRENT; the admin always.
- A teacher may add the same thing to their other sections of the subject in one go. The file is
  stored once. When the last class that has it removes it, it is kept for a while, so that Change history can
  bring it back (services/files.py). The row stays too (removed_at), with the questions and who opened it.
- Who opened it, the emojis and the questions: services/resource_people.py and resource_questions.py.
"""
import re
from datetime import datetime
from urllib.parse import urlsplit

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access import SEE, get_offering_for_user, may, visible_offerings_stmt
from app.core.levels import is_admin
from app.core.config import get_settings
from app.core.database import utcnow
from app.core.student_fields import STUDYING
from app.models import ClassOffering, Resource, ResourceView, User
from app.schemas.resources import OtherClass, ResourceEdit, ResourceOut, ResourcesOut
from app.services.assignments import file_out, require_staff_can_change, save_file
from app.services.files import note_use
from app.services import resource_people as people_svc

MAX_TITLE, MAX_DESCRIPTION, MAX_URL = 200, 500, 2000
UNPROCESSABLE = status.HTTP_422_UNPROCESSABLE_CONTENT


def now() -> datetime:
    """UTC now (tests replace this)."""
    return utcnow().replace(microsecond=0)


def _error(code: int, message: str) -> HTTPException:
    return HTTPException(code, message)


def can_edit(db: Session, user: User, offering: ClassOffering) -> bool:
    """The admin always; the teacher of the class while its session is current."""
    return is_admin(user) or (user.role == "teacher" and offering.academic_session.status == "current"
                              and may(db, user, offering))


# ---------- checking what was typed ----------
def clean_url(text: str) -> str:
    """Only web addresses. "youtube.com/x" becomes https://…; javascript:, file: and the like are refused."""
    url = text.strip()
    if re.match(r"[\w-]+(\.[\w-]+)+([:/?#]|$)", url):
        url = "https://" + url
    try:
        parts = urlsplit(url)
        ok = parts.scheme in ("http", "https") and parts.hostname and parts.port != 0 and "@" not in parts.netloc
    except ValueError:  # e.g. a port that is not a number
        ok = False
    if not ok or re.search(r"[\s\x00-\x1f\x7f\\<>\"]", url):
        raise _error(UNPROCESSABLE, "Write a full web address, for example https://www.youtube.com/watch?v=…")
    if len(url) > MAX_URL:
        raise _error(UNPROCESSABLE, "This web address is too long")
    return url


def _clean_title(text: str | None) -> str:
    title = " ".join((text or "").split())
    if not title:
        raise _error(UNPROCESSABLE, "Give it a name")
    if len(title) > MAX_TITLE:
        raise _error(UNPROCESSABLE, f"The name can be at most {MAX_TITLE} characters")
    return title


def _clean_description(text: str | None) -> str | None:
    description = (text or "").strip()
    if len(description) > MAX_DESCRIPTION:
        raise _error(UNPROCESSABLE, f"The description can be at most {MAX_DESCRIPTION} characters")
    return description or None


# ---------- output ----------
def resource_out(r: Resource, **more) -> ResourceOut:
    return ResourceOut(id=r.id, offering_id=r.class_offering_id, title=r.title, description=r.description,
                       file=None if r.file is None else file_out(r.file), url=r.url, created_at=r.created_at, **more)


def _with_numbers(db: Session, user: User, offering: ClassOffering, rows: list[Resource]) -> list[ResourceOut]:
    """Each one with its emojis and questions; for the teacher how many opened it, for a student the own tick."""
    ids = [r.id for r in rows]
    emojis, asked = people_svc.reactions(db, user, ids), people_svc.question_counts(db, ids)
    opened = people_svc.opened_counts(db, ids) if people_svc.sees_opened(db, user, offering) else None
    students = len(people_svc.students_of(db, offering.id)) if opened is not None else None
    mine = set(db.scalars(select(ResourceView.resource_id).where(ResourceView.resource_id.in_(ids), ResourceView.student_id == user.id)))
    return [resource_out(r, i_opened=r.id in mine if user.role == "student" else None,
                         opened=None if opened is None else opened.get(r.id, 0), students=students, reactions=emojis[r.id],
                         questions=asked.get(r.id, (0, 0))[0], open_questions=asked.get(r.id, (0, 0))[1]) for r in rows]


def _other_classes(db: Session, user: User, offering: ClassOffering) -> list[ClassOffering]:
    """The other sections with this subject in the same session that this person may add to."""
    others = db.scalars(visible_offerings_stmt(user).where(
        ClassOffering.subject_id == offering.subject_id, ClassOffering.id != offering.id,
        ClassOffering.academic_session_id == offering.academic_session_id)).unique()
    return sorted((o for o in others if can_edit(db, user, o)), key=lambda o: o.section.name)


def resources_of(db: Session, user: User, offering: ClassOffering) -> ResourcesOut:
    rows = db.scalars(select(Resource).where(Resource.class_offering_id == offering.id, Resource.removed_at.is_(None))
                      .order_by(Resource.created_at.desc(), Resource.id.desc())).all()
    edit, shown = can_edit(db, user, offering), _with_numbers(db, user, offering, list(rows))
    return ResourcesOut(
        documents=[r for r in shown if r.file is not None],
        links=[r for r in shown if r.url is not None],
        can_edit=edit,
        can_react=user.role == "student" and offering.academic_session.status == "current" and user.student_profile.study_status == STUDYING,
        other_classes=[OtherClass(id=o.id, section=o.section.name) for o in _other_classes(db, user, offering)]
        if edit else [],
        max_file_mb=get_settings().max_resource_bytes // (1024 * 1024),
    )


# ---------- changing ----------
def add(db: Session, user: User, offering: ClassOffering, title: str, description: str | None, url: str | None,
        upload: UploadFile | None, also_in: list[int]) -> list[tuple[Resource, ClassOffering]]:
    """Adds one document or link to this class, and to the other sections that were ticked."""
    require_staff_can_change(user, offering)
    title, description = _clean_title(title), _clean_description(description)
    if (upload is None) == (not (url or "").strip()):
        raise _error(UNPROCESSABLE, "Choose a file or write a web address (one of the two)")
    link = None if upload is not None else clean_url(url)
    allowed = {o.id: o for o in _other_classes(db, user, offering)}
    if any(i not in allowed for i in also_in):
        raise _error(status.HTTP_403_FORBIDDEN, "You can only add this to your own sections of the same subject")
    classes = [offering] + [allowed[i] for i in dict.fromkeys(also_in)]

    stored = None
    if upload is not None:
        stored = save_file(user, upload, get_settings().max_resource_bytes)
        db.add(stored)
        db.flush()
    made = [(Resource(class_offering_id=o.id, title=title, description=description, url=link,
                      file_id=stored.id if stored else None, added_by=user.id, created_at=now()), o) for o in classes]
    db.add_all(r for r, _ in made)
    db.commit()
    return made


def _get_to_change(db: Session, user: User, resource_id: int) -> Resource:
    r = db.get(Resource, resource_id)
    if r is None or r.removed_at is not None:
        raise _error(status.HTTP_404_NOT_FOUND, "This was already removed")
    require_staff_can_change(user, get_offering_for_user(db, user, r.class_offering_id))
    return r


def change(db: Session, user: User, resource_id: int, body: ResourceEdit) -> Resource:
    r = _get_to_change(db, user, resource_id)
    r.title, r.description = _clean_title(body.title), _clean_description(body.description)
    if r.url is not None and body.url is not None:
        r.url = clean_url(body.url)
    db.commit()
    db.refresh(r)
    return r


def remove(db: Session, user: User, resource_id: int) -> None:
    r = _get_to_change(db, user, resource_id)
    r.removed_at = now()
    note_use(db, [r.file_id])  # another section may still have it
    db.commit()


# ---------- downloading ----------
def resource_file_readable(db: Session, user: User, file_id: int) -> bool:
    """Anyone who may open a class that has this file."""
    classes = select(Resource.class_offering_id).where(Resource.file_id == file_id, Resource.removed_at.is_(None))
    return db.scalar(visible_offerings_stmt(user, SEE).where(ClassOffering.id.in_(classes)).limit(1)) is not None

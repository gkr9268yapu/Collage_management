"""Deleted files (Stage 11c). A removed document, photo or file of an answer is not deleted at once: a revert can
still bring it back. It is only marked as unused. After `keep_deleted_days` days (a setting, 365) it goes for good.
scripts/send_reminders.py does that every 5 minutes.
"""
import logging
from collections.abc import Iterable
from datetime import timedelta

from sqlalchemy import delete, exists, or_, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import utcnow
from app.models import Applicant, ApplicantDocument, Message, Notice, Resource, StoredFile, StudentRequest, SubmissionVersion, User, submission_files, version_files
from app.services.previews import picture_of
from app.services.settings import get_int

log = logging.getLogger(__name__)
KEEP_DAYS = 365
_ROUND = 200

# An earlier version of an answer and a chat message that was removed for everyone don't count. The papers of a person
# who was refused don't count either: they are private, so they go after the same time.
_IN_USE = or_(
    exists().where(Resource.file_id == StoredFile.id, Resource.removed_at.is_(None)),
    exists().where(Notice.file_id == StoredFile.id, Notice.removed_at.is_(None)),
    exists().where(User.avatar_file_id == StoredFile.id),
    exists().where(StudentRequest.file_id == StoredFile.id),
    exists().where(submission_files.c.file_id == StoredFile.id),
    exists().where(Message.file_id == StoredFile.id, Message.deleted_at.is_(None)),
    exists().where(ApplicantDocument.file_id == StoredFile.id, ApplicantDocument.removed_at.is_(None),
                   Applicant.id == ApplicantDocument.applicant_id, Applicant.status != "refused"),
)


def keep_days(db: Session) -> int:
    return get_int(db, "keep_deleted_days", KEEP_DAYS)


def note_use(db: Session, file_ids: Iterable[int | None]) -> None:
    """Say this after something was removed, or came back: is the file still shown somewhere?"""
    ids = {i for i in file_ids if i}
    if not ids:
        return
    db.flush()
    for f, used in db.execute(select(StoredFile, _IN_USE).where(StoredFile.id.in_(ids))).all():
        f.unused_since = None if used else f.unused_since or utcnow()


def forget_old(db: Session) -> int:
    """Deletes for good what was removed more than `keep_deleted_days` days ago. Returns how many files."""
    limit = utcnow() - timedelta(days=keep_days(db))
    db.execute(delete(SubmissionVersion).where(SubmissionVersion.replaced_at < limit))
    old = list(db.scalars(select(StoredFile).where(StoredFile.unused_since < limit, ~_IN_USE)
                          .order_by(StoredFile.id).limit(_ROUND).with_for_update(of=StoredFile)))
    ids, paths = [f.id for f in old], [get_settings().upload_dir / f.storage_path for f in old]
    from app.services import notices, resource_people  # they use this file too

    notices.forget_old(db, limit, ids)
    resource_people.forget_old(db, limit, ids)
    if ids:
        db.execute(update(Message).where(Message.file_id.in_(ids)).values(file_id=None))
        db.execute(delete(version_files).where(version_files.c.file_id.in_(ids)))
        db.execute(delete(StoredFile).where(StoredFile.id.in_(ids)))
    db.commit()
    for path in paths:  # after the save: a file without its row does no harm, a row without its file does
        try:
            path.unlink(missing_ok=True)
            picture_of(path).unlink(missing_ok=True)
        except OSError:
            log.warning("Could not delete an old file: %s", path.name)
    return len(ids)

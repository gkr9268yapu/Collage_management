"""Profile photos and editing my own phone / email (Stage 10d).

- Everyone may change their own phone, email and photo. Name, IDs, program and section stay admin-only.
- Email stays unique (any case): someone else's email is refused with 409.
- A photo must be a real JPG or PNG of at most 5 MB. The server turns it upright (phone EXIF), cuts the
  middle square, makes it 512 x 512 and saves it as a small JPG; the original is not kept.
- Who sees a photo: the person, admins, and anyone who shares a class with them (the same classes the
  app already shows: chat, lists, My teachers). Admins' photos: anyone logged in (they post in any chat).
- The admin can remove anyone's photo.
- An old photo is kept for a while, so that Change history can bring it back (services/files.py).
"""
import io
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.access import SEE, visible_offerings_stmt
from app.core.levels import is_admin, may_decide_leave, may_see_employees, may_see_records, needs_code
from app.core.config import get_settings
from app.models import ClassOffering, Enrollment, StoredFile, TeacherAssignment, User
from app.services.files import note_use

MAX_PHOTO_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 40_000_000  # a 40-megapixel picture is plenty; bigger = probably a trick file
SIZE = 512
FOLDER = "photos"


def _error(code: int, message: str) -> HTTPException:
    return HTTPException(code, message)


# ---------- phone and email ----------
def change_contact(db: Session, user: User, changes: dict) -> None:
    """changes: only the fields that were sent; "" or null clears it."""
    if "email" in changes:
        email = (changes["email"] or "").strip() or None
        if email is not None:
            taken = db.scalar(select(User.id).where(func.lower(User.email) == email.lower(), User.id != user.id))
            if taken is not None:
                raise _error(status.HTTP_409_CONFLICT, "This email is already used by another account")
        if email != user.email and needs_code(user):
            raise _error(status.HTTP_409_CONFLICT, "Your email address needs a code. Change it with the button Change email")
        user.email = email
    if "phone" in changes:
        user.phone = (changes["phone"] or "").strip() or None
    db.commit()


# ---------- the photo file ----------
def _square_jpeg(data: bytes) -> bytes:
    try:
        with Image.open(io.BytesIO(data)) as probe:
            kind = probe.format
            if probe.width * probe.height > MAX_PIXELS:
                raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT, "This picture is too big (use a normal photo)")
            probe.verify()  # a broken or fake file fails here
        if kind not in ("JPEG", "PNG"):
            raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT, "Use a JPG or PNG photo")
        with Image.open(io.BytesIO(data)) as img:
            img = ImageOps.exif_transpose(img)  # phones save some photos sideways
            if img.mode in ("RGBA", "LA", "P"):
                img = img.convert("RGBA")
                white = Image.new("RGB", img.size, "white")
                white.paste(img, mask=img.getchannel("A"))
                img = white
            else:
                img = img.convert("RGB")
            img = ImageOps.fit(img, (SIZE, SIZE), Image.Resampling.LANCZOS)  # the middle square
            out = io.BytesIO()
            img.save(out, "JPEG", quality=85, optimize=True)
            return out.getvalue()
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT, "This is not a JPG or PNG photo") from None


def set_photo(db: Session, user: User, upload: UploadFile) -> None:
    data = upload.file.read(MAX_PHOTO_BYTES + 1)
    if len(data) > MAX_PHOTO_BYTES:
        raise _error(status.HTTP_413_CONTENT_TOO_LARGE, "The photo is bigger than 5 MB")
    if not data:
        raise _error(status.HTTP_422_UNPROCESSABLE_CONTENT, "The photo is empty")
    jpeg = _square_jpeg(data)
    relative = Path(FOLDER) / f"{uuid.uuid4().hex}.jpg"
    target = get_settings().upload_dir / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(jpeg)
    try:
        f = StoredFile(uploaded_by=user.id, storage_path=relative.as_posix(), original_name="photo.jpg",
                       mime_type="image/jpeg", size_bytes=len(jpeg))
        db.add(f)
        db.flush()
        old = user.avatar_file_id
        user.avatar_file_id = f.id
        note_use(db, [old])
        db.commit()
    except Exception:
        db.rollback()
        target.unlink(missing_ok=True)
        raise


def remove_photo(db: Session, user: User) -> None:
    old = user.avatar_file_id
    user.avatar_file_id = None
    note_use(db, [old])
    db.commit()


# ---------- who may see whose photo ----------
def _share_a_class(db: Session, viewer: User, target: User) -> bool:
    mine = visible_offerings_stmt(viewer, SEE).with_only_columns(ClassOffering.id)
    theirs = or_(
        ClassOffering.id.in_(select(TeacherAssignment.class_offering_id).where(TeacherAssignment.teacher_id == target.id)),
        ClassOffering.id.in_(select(Enrollment.class_offering_id).where(
            Enrollment.student_id == target.id, Enrollment.status == "active")),
    )
    return db.scalar(select(ClassOffering.id).where(ClassOffering.id.in_(mine), theirs).limit(1)) is not None


def photo_path(db: Session, viewer: User, user_id: int) -> Path:
    target = db.get(User, user_id)
    if target is None or target.avatar_file_id is None:
        raise _error(status.HTTP_404_NOT_FOUND, "No photo")
    allowed = is_admin(viewer) or viewer.id == target.id or target.role == "admin" \
        or (target.role == "student" and may_see_records(viewer)) \
        or (target.role != "student" and (may_see_employees(viewer) or may_decide_leave(viewer))) or _share_a_class(db, viewer, target)
    if not allowed:
        raise _error(status.HTTP_403_FORBIDDEN, "You do not have access to this photo")
    f = db.get(StoredFile, target.avatar_file_id)
    path = get_settings().upload_dir / f.storage_path if f else None
    if path is None or not path.is_file():
        raise _error(status.HTTP_404_NOT_FOUND, "No photo")
    return path

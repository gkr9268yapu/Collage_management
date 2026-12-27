"""Editing my phone, email and photo; seeing photos (Stage 10d). Rules: app/services/photos.py."""
from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_admin
from app.models import User
from app.schemas.auth import ContactIn, MeOut
from app.services import photos as svc
from app.services.people import me_out

router = APIRouter(tags=["profile"])


@router.put("/me/contact", response_model=MeOut)
def change_contact(body: ContactIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Change my own phone and/or email (send only what changes; null clears it). Not for students."""
    if user.role == "student":  # the user's decision of 2026-12-26
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the college office changes the phone and email of a student")
    svc.change_contact(db, user, body.model_dump(include=body.model_fields_set))
    return me_out(user)


@router.put("/me/photo", response_model=MeOut)
def set_my_photo(file: UploadFile = File(...), user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    """A JPG or PNG up to 5 MB; the server makes it a 512 x 512 square."""
    svc.set_photo(db, user, file)
    return me_out(user)


@router.delete("/me/photo", response_model=MeOut)
def remove_my_photo(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    svc.remove_photo(db, user)
    return me_out(user)


@router.get("/users/{user_id}/photo")
def photo(user_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The photo, for people who may see it (yourself, admins, people sharing a class)."""
    path = svc.photo_path(db, user, user_id)
    # the app asks with ?v=<photo id>, so a new photo is a new address: caching for a day is safe
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


@router.delete("/admin/users/{user_id}/photo", status_code=status.HTTP_204_NO_CONTENT, tags=["admin: users"])
def admin_remove_photo(user_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Remove someone's photo (e.g. not suitable)."""
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    svc.remove_photo(db, target)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

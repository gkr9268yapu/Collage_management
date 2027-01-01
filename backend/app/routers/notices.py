"""Notices (Stage 19): the chat "Notices" on top of Announcement. The rules are in app.services.notices."""
from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.levels import ADMIN, FOUNDER, is_admin, is_founder
from app.models import User
from app.schemas.notices import (
    Audience,
    AudienceIn,
    NoticeChoices,
    NoticeCount,
    NoticeEdit,
    NoticeOut,
    NoticeReaders,
    NoticesChat,
    NoticesOpened,
    NoticesPage,
)
from app.services import notices as svc
from app.services import notify
from app.services.change_log import acting

router = APIRouter(prefix="/notices", tags=["notices"])


def writer(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
    """The admin, or a teacher (for the own classes)."""
    if svc.may_write(user) is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only the admin and teachers write notices")
    if is_admin(user):
        acting(db, user, FOUNDER if is_founder(user) else ADMIN)
    return user


@router.get("", response_model=NoticesPage)
def my_notices(before: int | None = Query(None, description="older than this notice id"),
               user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """What was sent to me and what I wrote, newest first. The admin and the founder see all."""
    return svc.page(db, user, before)


@router.get("/chat", response_model=NoticesChat)
def chat_line(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return svc.chat(db, user)


@router.get("/choices", response_model=NoticeChoices)
def choices(user: User = Depends(writer), db: Session = Depends(get_db)):
    return svc.choices(db, user)


@router.post("/count", response_model=NoticeCount)
def count(body: AudienceIn, user: User = Depends(writer), db: Session = Depends(get_db)):
    """How many people would get it. Saves nothing."""
    return svc.count(db, user, body)


@router.post("/opened", status_code=status.HTTP_204_NO_CONTENT)
def opened(body: NoticesOpened, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    svc.opened(db, user, body.ids)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("", response_model=NoticeOut, status_code=201)
def send(
    background: BackgroundTasks,
    audience: Audience = Form(),
    ids: str = Form("", description="of the chosen programs, sections, subjects or classes, comma separated"),
    with_staff: bool = Form(False, description="only for everybody: also HR, Reception and the others"),
    body: str = Form(""),
    event_date: date | None = Form(None, description="the notice stands on Home until this day is over"),
    file: UploadFile | None = File(None),
    user: User = Depends(writer),
    db: Session = Depends(get_db),
):
    """Text, if needed with one photo or file (10 MB). Everybody gets one notification."""
    try:
        chosen = [int(x) for x in ids.split(",") if x.strip()]
    except ValueError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "ids must be numbers") from None
    if len(chosen) > 300:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Choose at most 300, or write to everybody")
    notice, people = svc.send(db, user, AudienceIn(audience=audience, ids=chosen, with_staff=with_staff), body, event_date, file)
    notify.on_notice(background, db, notice, people)
    return svc.out(db, user, notice)


@router.put("/{notice_id}", response_model=NoticeOut)
def change(notice_id: int, body: NoticeEdit, user: User = Depends(writer), db: Session = Depends(get_db)):
    """The text and the date. It then says "changed" and counts as new again."""
    return svc.change(db, user, notice_id, body)


@router.delete("/{notice_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove(notice_id: int, user: User = Depends(writer), db: Session = Depends(get_db)):
    """Gone for everybody, with its notification. The Change history can bring it back."""
    svc.remove(db, user, notice_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{notice_id}/people", response_model=NoticeReaders)
def who_opened(notice_id: int, user: User = Depends(writer), db: Session = Depends(get_db)):
    return svc.readers(db, user, notice_id)

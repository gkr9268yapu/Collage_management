"""Announcements (Stage 7): class chats with text, files, photos and polls.
The rules are in app.services.announcements; every route finds the class through app.core.access."""
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.core.access import get_offering_for_user
from app.core.database import get_db
from app.core.deps import get_current_user, require_role
from app.models import StoredFile, User
from app.schemas.announcements import ChatOut, MessageOut, MessagesPage, PollIn, ReadIn, VoteIn, VoterOut
from app.services import announcements as svc
from app.services import notify

router = APIRouter(tags=["announcements"])

staff = require_role("admin", "teacher")
student_only = require_role("student")


@router.get("/announcements", response_model=list[ChatOut])
def my_chats(
    academic_session: str = Query("current", description='"current" or an academic session id'),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """The class chats I may open, with how many new messages each has."""
    return svc.chats(db, user, academic_session)


@router.get("/offerings/{offering_id}/messages", response_model=MessagesPage)
def messages(
    offering_id: int,
    before: int | None = Query(None, description="older than this message id (scrolling up)"),
    limit: int = Query(svc.PAGE, ge=1, le=100),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    offering = get_offering_for_user(db, user, offering_id)
    return svc.page(db, user, offering, before, limit)


@router.post("/offerings/{offering_id}/messages", response_model=MessageOut, status_code=201)
def send_message(
    offering_id: int,
    background: BackgroundTasks,
    body: str | None = Form(None),
    file: UploadFile | None = File(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Text, or one file/photo (10 MB) with an optional caption. The class gets a push notification."""
    offering = get_offering_for_user(db, user, offering_id)
    message = svc.send(db, user, offering, body, file)
    stored = db.get(StoredFile, message.file_id) if message.file_id else None
    notify.on_message(background, db, offering, message, user, file_name=stored.original_name if stored else None)
    return svc.message_out(user, message, offering)


@router.post("/offerings/{offering_id}/polls", response_model=MessageOut, status_code=201)
def create_poll(offering_id: int, body: PollIn, background: BackgroundTasks, user: User = Depends(staff),
                db: Session = Depends(get_db)):
    offering = get_offering_for_user(db, user, offering_id)
    message = svc.create_poll(db, user, offering, body)
    notify.on_message(background, db, offering, message, user, poll_question=body.question)
    return svc.message_out(user, message, offering)


@router.post("/offerings/{offering_id}/messages/read", status_code=status.HTTP_204_NO_CONTENT)
def mark_read(offering_id: int, body: ReadIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """I have read the chat up to this message (clears the "new" badge)."""
    offering = get_offering_for_user(db, user, offering_id)
    svc.mark_read(db, user, offering, body.last_message_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/messages/{message_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_message(message_id: int, for_me: bool = Query(False, description="only I don't see it any more"),
                   user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """For everyone (my own; teachers also those of students; the admin all), or only for me (every message)."""
    (svc.remove_for_me if for_me else svc.remove)(db, user, message_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/polls/{poll_id}/vote", response_model=MessageOut)
def vote(poll_id: int, body: VoteIn, user: User = Depends(student_only), db: Session = Depends(get_db)):
    """Pick (or change) my answer while the poll is open."""
    m = svc.vote(db, user, poll_id, body.option_ids)
    _, offering = svc.get_message(db, user, m.id)
    return svc.message_out(user, m, offering)


@router.get("/polls/{poll_id}/votes", response_model=list[VoterOut])
def who_voted(poll_id: int, user: User = Depends(staff), db: Session = Depends(get_db)):
    """Teachers and admin: which students picked which option."""
    return svc.voters(db, user, poll_id)

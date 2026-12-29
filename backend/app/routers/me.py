"""The logged-in user's own profile and password."""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, get_current_user_allow_temp_password, require_role
from app.core.security import hash_password, verify_password
from app.models import LoginDevice, User
from app.schemas.assignments import DueSoonOut
from app.schemas.auth import ChangePasswordIn, DeviceIn, MeOut, TokenOut
from app.schemas.home import HomeOut
from app.schemas.logins import BackupCodesOut, LoginsOut, NewEmailCodesIn, NewEmailIn, PasswordIn, StepOut
from app.schemas.notifications import NotificationSettingsIn, NotificationSettingsOut, NotificationsOut, OpenedIn, UnreadOut
from app.schemas.students import DetailGroup
from app.services import attendance, home, inbox, logins, notify, reminders, student_details
from app.services import assignments as work
from app.services.people import me_out

router = APIRouter(prefix="/me", tags=["me"])


@router.get("", response_model=MeOut)
def get_me(user: User = Depends(get_current_user_allow_temp_password)):
    return me_out(user)


@router.get("/details", response_model=list[DetailGroup])
def my_details(user: User = Depends(require_role("student"))):
    """What the college knows about me (only to read). Not a part of /me, so the phone does not keep it."""
    return student_details.groups(user)


@router.put("/password", response_model=TokenOut)
def change_password(
    body: ChangePasswordIn,
    user: User = Depends(get_current_user_allow_temp_password),
    db: Session = Depends(get_db),
):
    """Change my password. All my other sessions are logged out; new tokens are returned."""
    ok, _ = verify_password(body.current_password, user.password_hash)
    if not ok:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Current password is wrong")
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    user.temp_password_expires_at = None
    device = db.get(LoginDevice, db.info["device_id"])
    logins.log_out_everywhere(db, user.id, keep=device.id)
    tokens = logins.issue_tokens(db, user, device)
    db.commit()
    return tokens


# ---------- Where I am logged in (Stage 11d) ----------
@router.get("/logins", response_model=LoginsOut)
def my_logins(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """My phones and browsers, with the last time and network address."""
    return logins.my_logins(db, user, db.info["device_id"])


@router.delete("/logins/{device_id}", response_model=LoginsOut)
def log_out_device(device_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """That device is logged out at once, gets no notifications, and is unknown the next time."""
    logins.remove_device(db, user, device_id, db.info["device_id"])
    return logins.my_logins(db, user, db.info["device_id"])


@router.post("/backup-codes", response_model=BackupCodesOut)
def new_backup_codes(body: PasswordIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Ten new backup codes; the old ones stop working."""
    return BackupCodesOut(codes=logins.new_backup_codes(db, user, body.password))


@router.post("/email", response_model=StepOut)
def ask_new_email(body: NewEmailIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """For people who need a code: sends one code to the old address and one to the new address."""
    return logins.ask_new_email(db, user, body.password, body.email)


@router.post("/email/confirm", response_model=MeOut)
def change_email(body: NewEmailCodesIn, background: BackgroundTasks, user: User = Depends(get_current_user),
                 db: Session = Depends(get_db)):
    logins.change_email(db, user, body.ticket, body.new_code, body.old_code, background)
    return me_out(user)


@router.post("/devices", status_code=status.HTTP_204_NO_CONTENT)
def register_device(body: DeviceIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """This phone gets my push notifications (the app sends its Firebase token after login).
    Logging out (POST /auth/logout with device_token) stops them."""
    notify.register_device(db, user, body.token, body.platform, db.info["device_id"])
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/due-soon", response_model=list[DueSoonOut])
def due_soon(user: User = Depends(require_role("student")), db: Session = Depends(get_db)):
    """My assignments and DQs not handed in whose due date (or, once late, end date) is within 24 hours.
    The app shows them as a banner on the home screen."""
    return [DueSoonOut(assignment_id=d.assignment.id, offering_id=d.offering.id, subject_code=d.offering.subject.code,
                       title=d.assignment.title, kind=d.assignment.kind, stage=d.stage, deadline=d.deadline)
            for d in reminders.due_soon(db, work.now(), user.id)]


@router.get("/home", response_model=HomeOut)
def home_card(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The blue "Upcoming activities" card. Student: my work not handed in yet. Teacher: my classes
    today and whether attendance is taken. Admin: today's attendance in all classes, and work due this week."""
    return home.home(db, user, work.now(), attendance.today())


# ---------- the bell (Stage 10b): only my own notifications ----------
@router.get("/notifications", response_model=NotificationsOut)
def my_notifications(before_id: int | None = Query(None, ge=1), limit: int = Query(inbox.PAGE, ge=1, le=100),
                     user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """My notifications of the last 30 days, newest first. For older ones: before_id = the last id."""
    return inbox.page(db, user, before_id, limit)


@router.get("/notifications/unread", response_model=UnreadOut)
def my_unread(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """The red number on the bell."""
    return UnreadOut(unread=inbox.unread(db, user))


@router.post("/notifications/read-all", status_code=status.HTTP_204_NO_CONTENT)
def read_all(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    inbox.mark_all_read(db, user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/notifications/opened", response_model=UnreadOut)
def page_opened(body: OpenedIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """I opened a page myself, not from the bell: my notifications that lead to it are read."""
    return UnreadOut(unread=inbox.page_was_opened(db, user, body.page, body.ids))


@router.post("/notifications/{notification_id}/read", status_code=status.HTTP_204_NO_CONTENT)
def read_one(notification_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    inbox.mark_read(db, user, notification_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/notification-settings", response_model=NotificationSettingsOut)
def my_notification_settings(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Which phone pop-ups I get. The bell list always shows everything."""
    return inbox.get_settings(db, user)


@router.put("/notification-settings", response_model=NotificationSettingsOut)
def change_notification_settings(body: NotificationSettingsIn, user: User = Depends(get_current_user),
                                 db: Session = Depends(get_db)):
    return inbox.change_settings(db, user, body)

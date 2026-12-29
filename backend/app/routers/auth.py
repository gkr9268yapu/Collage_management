"""Login, token refresh and logout."""
from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db, utcnow
from app.core.levels import may_use_app
from app.core.security import hash_token, verify_dummy, verify_password
from app.models import RefreshToken, User
from app.schemas.auth import LoginIn, LoginOut, LogoutIn, RefreshIn, TokenOut
from app.schemas.logins import AppStepCodeIn, StepEmailIn, StepIn, StepOut
from app.services import logins
from app.services.notify import forget_device
from app.services.people import me_out, temp_password_expired

router = APIRouter(prefix="/auth", tags=["auth"])

_BAD_LOGIN = HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong login ID or password")
WEBSITE_ONLY = "Please use the website. The phone app has no pages for your work."
_BAD_REFRESH = HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired, please log in again")


def _locked(minutes: int) -> HTTPException:
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        f"Too many wrong passwords. This login is locked; try again in {minutes} minute"
        f"{'' if minutes == 1 else 's'}, or ask the admin to reset your password.",
    )


class AppStepOut(StepOut):
    device_key: str


@router.post("/login", response_model=LoginOut | AppStepOut)
def app_login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    """The phone app. Office people without a page in the app are sent to the website (levels.may_use_app).
    `device_key`: the app keeps it and sends it with the next login, so this phone is known."""
    client = logins.client_of(request, body.device_key, "app", body.device_name)
    user = check_password(body, db, app=True)
    out = logins.start(db, user, client)
    if isinstance(out, StepOut):
        return AppStepOut(**out.model_dump(), device_key=client.key)
    db.commit()
    return LoginOut(**out.model_dump(), user=me_out(user), device_key=client.key)


@router.post("/step/email", response_model=StepOut)
def step_email(body: StepEmailIn, db: Session = Depends(get_db)):
    """The first login of somebody without an email address (app and website)."""
    return logins.set_step_email(db, body.ticket, body.email)


@router.post("/step/resend", response_model=StepOut)
def step_resend(body: StepIn, db: Session = Depends(get_db)):
    """A new code (app and website)."""
    return logins.resend(db, body.ticket)


@router.post("/step/code", response_model=LoginOut)
def app_step_code(body: AppStepCodeIn, request: Request, background: BackgroundTasks, db: Session = Depends(get_db)):
    """The code from the email, or a backup code."""
    client = logins.client_of(request, body.device_key, "app")
    done = logins.finish_step(db, body.ticket, body.code, client, background)
    return LoginOut(**done.tokens.model_dump(), user=me_out(done.user), device_key=client.key,
                    backup_codes=done.backup_codes)


def check_password(body: LoginIn, db: Session, app: bool = False) -> User:
    """The person of this ID and password. The caller commits."""
    user = db.scalar(select(User).where(User.login_id == body.login_id))
    if user is None:
        verify_dummy(body.password)
        raise _BAD_LOGIN
    settings = get_settings()
    now = utcnow()
    if user.locked_until is not None and now < user.locked_until:
        minutes = max(1, -(-int((user.locked_until - now).total_seconds()) // 60))  # rounded up
        raise _locked(minutes)
    ok, new_hash = verify_password(body.password, user.password_hash)
    if not ok:
        # Too many wrong passwords in a row: lock this login for a while (stops password guessing).
        user.failed_logins += 1
        if user.failed_logins >= settings.login_max_failures:
            user.failed_logins, user.locked_until = 0, now + timedelta(minutes=settings.login_lock_minutes)
            db.commit()
            raise _locked(settings.login_lock_minutes)
        db.commit()
        raise _BAD_LOGIN
    user.failed_logins, user.locked_until = 0, None
    if user.student_profile is not None and user.student_profile.no_login:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your login is not open yet. Please ask the college office")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account is deactivated. Contact the admin.")
    if not user.may_log_in:  # a student who dropped out
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Your account is closed. Please ask the college office")
    if temp_password_expired(user):
        db.commit()  # (keeps the reset of failed_logins above)
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Your temporary password has expired. Ask the college office for a new one.",
        )
    if app and not may_use_app(user):
        db.commit()
        raise HTTPException(status.HTTP_403_FORBIDDEN, WEBSITE_ONLY)
    if new_hash:
        user.password_hash = new_hash
    return user


@router.post("/refresh", response_model=TokenOut)
def refresh(body: RefreshIn, request: Request, db: Session = Depends(get_db)):
    """Swap a refresh token for a new pair. The old refresh token stops working.
    The session still ends `session_days` after the original login."""
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(body.refresh_token)))
    if row is None:
        raise _BAD_REFRESH
    if row.revoked_at is not None:
        # An old token was used again: it may have been stolen. Log out everywhere.
        logins.end_sessions(db, row.user_id)
        db.commit()
        raise _BAD_REFRESH
    user = db.get(User, row.user_id)
    if row.expires_at <= utcnow() or user is None or not user.may_log_in or not may_use_app(user):
        raise _BAD_REFRESH
    device = logins.refreshed(db, user, row, request.client.host if request.client else None)
    if device is None:
        raise _BAD_REFRESH
    row.revoked_at = utcnow()
    tokens = logins.issue_tokens(db, user, device, expires_at=row.expires_at)
    db.commit()
    return tokens


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(body: LogoutIn, db: Session = Depends(get_db)):
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(body.refresh_token)))
    if row is not None and row.revoked_at is None:
        row.revoked_at = utcnow()
    if body.device_token and row is not None:  # only with a real login of this phone
        forget_device(db, body.device_token)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

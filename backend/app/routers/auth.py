"""Login, token refresh and logout."""
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db, utcnow
from app.core.levels import may_use_app
from app.core.security import (
    create_access_token,
    hash_token,
    new_refresh_token,
    verify_dummy,
    verify_password,
)
from app.models import RefreshToken, User
from app.schemas.auth import LoginIn, LoginOut, LogoutIn, RefreshIn, TokenOut
from app.services import settings as settings_service
from app.services.notify import forget_device
from app.services.people import me_out, revoke_all_refresh_tokens, temp_password_expired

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


def issue_tokens(
    db: Session, user: User, device_name: str | None = None, expires_at: datetime | None = None
) -> TokenOut:
    """Create an access token and a refresh token. The caller commits."""
    if expires_at is None:
        days = settings_service.get_int(db, "session_days", 30)
        expires_at = utcnow() + timedelta(days=days)
    raw, token_hash = new_refresh_token()
    db.add(RefreshToken(
        user_id=user.id, token_hash=token_hash, device_name=device_name, expires_at=expires_at
    ))
    return TokenOut(
        access_token=create_access_token(user.id, user.role),
        refresh_token=raw,
        expires_in=get_settings().access_token_minutes * 60,
        session_expires_at=expires_at,
        must_change_password=user.must_change_password,
    )


@router.post("/login", response_model=LoginOut)
def app_login(body: LoginIn, db: Session = Depends(get_db)):
    """The phone app. Office people without a page in the app are sent to the website (levels.may_use_app)."""
    return login(body, db, app=True)


def login(body: LoginIn, db: Session, app: bool = False) -> LoginOut:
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
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account is deactivated. Contact the admin.")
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
    user.last_login_at = utcnow()
    tokens = issue_tokens(db, user, body.device_name)
    db.commit()
    return LoginOut(**tokens.model_dump(), user=me_out(user))


@router.post("/refresh", response_model=TokenOut)
def refresh(body: RefreshIn, db: Session = Depends(get_db)):
    """Swap a refresh token for a new pair. The old refresh token stops working.
    The session still ends `session_days` after the original login."""
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(body.refresh_token)))
    if row is None:
        raise _BAD_REFRESH
    if row.revoked_at is not None:
        # An old token was used again: it may have been stolen. Log out everywhere.
        revoke_all_refresh_tokens(db, row.user_id)
        db.commit()
        raise _BAD_REFRESH
    user = db.get(User, row.user_id)
    if row.expires_at <= utcnow() or user is None or not user.is_active or not may_use_app(user):
        raise _BAD_REFRESH
    row.revoked_at = utcnow()
    tokens = issue_tokens(db, user, row.device_name, expires_at=row.expires_at)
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

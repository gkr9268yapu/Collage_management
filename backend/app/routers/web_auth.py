"""Login for the browser portal (portal/).

The same accounts, passwords and lock-out as the app (routers/auth.py). The difference is where the long
login (30 days) is kept: in a cookie the page's own code can't read (HttpOnly) and that other websites can't
use (SameSite=Strict). The short access token is only in the page's memory.

The cookie's token is not swapped on every refresh like the app's: two tabs would refresh at the same moment,
and the second one would look like a stolen token. It ends on logout, on a password change or reset, and after
`session_days`.
"""
from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Cookie, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db, utcnow
from app.core.deps import get_current_user_allow_temp_password
from app.core.security import create_access_token, hash_token
from app.models import RefreshToken, User
from app.routers.auth import check_password
from app.routers.me import change_password
from app.schemas.auth import ChangePasswordIn, LoginIn, MeOut
from app.schemas.common import OutModel
from app.schemas.logins import StepCodeIn, StepOut
from app.services import logins
from app.services.people import me_out

router = APIRouter(prefix="/auth/web", tags=["auth: portal"])

COOKIE = "portal_session"
DEVICE = "portal_device"  # the key of this browser (app/services/logins.py); it stays after a logout
DEVICE_DAYS = 400  # the longest that browsers allow
PATH = "/api/v1/auth/web"  # the browser sends it only here


class WebSessionOut(OutModel):
    access_token: str
    expires_in: int  # seconds
    user: MeOut
    backup_codes: list[str] | None = None  # only after the first login with a code


def _set_cookie(response: Response, token: str, expires_at: datetime) -> None:
    response.set_cookie(COOKIE, token, max_age=max(0, int((expires_at - utcnow()).total_seconds())), path=PATH,
                        httponly=True, samesite="strict", secure=get_settings().is_production)


def _set_device(response: Response, key: str) -> None:
    response.set_cookie(DEVICE, key, max_age=DEVICE_DAYS * 86400, path=PATH, httponly=True, samesite="strict",
                        secure=get_settings().is_production)


def _row(db: Session, token: str | None) -> RefreshToken | None:
    if not token:
        return None
    return db.scalar(select(RefreshToken).where(RefreshToken.token_hash == hash_token(token)))


@router.post("/login", response_model=WebSessionOut | StepOut)
def web_login(body: LoginIn, request: Request, response: Response, portal_device: str | None = Cookie(None),
              db: Session = Depends(get_db)):
    """On a new device the founder, management, admin and HR get a ticket instead, and a code by email."""
    client = logins.client_of(request, portal_device, "web")
    user = check_password(body, db)
    out = logins.start(db, user, client)
    _set_device(response, client.key)
    if isinstance(out, StepOut):
        return out
    db.commit()
    _set_cookie(response, out.refresh_token, out.session_expires_at)
    return WebSessionOut(access_token=out.access_token, expires_in=out.expires_in, user=me_out(user))


@router.post("/step/code", response_model=WebSessionOut)
def web_step_code(body: StepCodeIn, request: Request, response: Response, background: BackgroundTasks,
                  portal_device: str | None = Cookie(None), db: Session = Depends(get_db)):
    """The code from the email, or a backup code."""
    client = logins.client_of(request, portal_device, "web")
    done = logins.finish_step(db, body.ticket, body.code, client, background)
    _set_device(response, client.key)
    _set_cookie(response, done.tokens.refresh_token, done.tokens.session_expires_at)
    return WebSessionOut(access_token=done.tokens.access_token, expires_in=done.tokens.expires_in,
                         user=me_out(done.user), backup_codes=done.backup_codes)


@router.post("/refresh", response_model=WebSessionOut)
def web_refresh(request: Request, portal_session: str | None = Cookie(None), db: Session = Depends(get_db)):
    """A new short access token for a browser that is still logged in."""
    row = _row(db, portal_session)
    user = db.get(User, row.user_id) if row is not None else None
    if row is None or row.revoked_at is not None or row.expires_at <= utcnow() or user is None or not user.may_log_in:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired, please log in again")
    device = logins.refreshed(db, user, row, request.client.host if request.client else None)
    if device is None:  # taken out of the list, or this person needs a code now
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired, please log in again")
    db.commit()
    return WebSessionOut(access_token=create_access_token(user.id, user.role, device.id),
                         expires_in=get_settings().access_token_minutes * 60, user=me_out(user))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def web_logout(portal_session: str | None = Cookie(None), db: Session = Depends(get_db)):
    row = _row(db, portal_session)
    if row is not None and row.revoked_at is None:
        row.revoked_at = utcnow()
        db.commit()
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(COOKIE, path=PATH, httponly=True, samesite="strict",
                           secure=get_settings().is_production)
    return response


@router.put("/password", response_model=WebSessionOut)
def web_password(body: ChangePasswordIn, response: Response,
                 user: User = Depends(get_current_user_allow_temp_password), db: Session = Depends(get_db)):
    """Change my password: every other phone and browser is logged out, this one stays logged in."""
    out = change_password(body, user, db)
    _set_cookie(response, out.refresh_token, out.session_expires_at)
    return WebSessionOut(access_token=out.access_token, expires_in=out.expires_in, user=me_out(user))

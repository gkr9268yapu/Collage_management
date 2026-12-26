"""FastAPI dependencies: find the logged-in user and check their role.

Use in a route like:  user: User = Depends(require_admin)
"""
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.levels import ADMIN, FOUNDER, MANAGEMENT, is_admin, is_founder, may_manage_access
from app.core.security import decode_access_token
from app.models import User
from app.services import logins
from app.services.change_log import acting

_bearer = HTTPBearer(auto_error=False)


def _unauthorized(detail: str = "Not logged in or session expired") -> HTTPException:
    return HTTPException(
        status.HTTP_401_UNAUTHORIZED, detail, headers={"WWW-Authenticate": "Bearer"}
    )


def get_current_user_allow_temp_password(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    """Logged-in user, even if they still have to change their temporary password.
    Only used by /me, /me/password."""
    if creds is None:
        raise _unauthorized()
    try:
        payload = decode_access_token(creds.credentials)
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, ValueError):
        raise _unauthorized() from None
    user = db.get(User, user_id)
    # Checked on every request, so deactivating a user takes effect immediately.
    if user is None or not user.is_active or user.role != payload.get("role"):
        raise _unauthorized()
    device = logins.device_of(db, user, payload.get("did"))
    if device is None:  # logged out from another device, or a level was given that needs a code
        raise _unauthorized()
    db.info["device_id"] = device.id
    acting(db, user)  # what this person saves goes into the change history
    return user


def get_current_user(user: User = Depends(get_current_user_allow_temp_password)) -> User:
    """Logged-in user who has already replaced their temporary password."""
    if user.must_change_password:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Password change required")
    return user


def require_role(*roles: str):
    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
        return user

    return dependency


def require_admin(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
    """The level Admin (a teacher or the founder can have it too, 1.23)."""
    if not is_admin(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
    acting(db, user, FOUNDER if is_founder(user) else ADMIN)
    return user


def require_access(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
    """The page People and access: the founder, or management with this right."""
    if not may_manage_access(user):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
    acting(db, user, FOUNDER if is_founder(user) else MANAGEMENT)
    return user


def require_changes(user: User = Depends(get_current_user)) -> User:
    """The page Change history: the founder, management that may give access, and the admin. A teacher finds the
    changes of their own classes (app.services.changes decides which)."""
    if not (is_admin(user) or may_manage_access(user) or user.role == "teacher"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this")
    return user

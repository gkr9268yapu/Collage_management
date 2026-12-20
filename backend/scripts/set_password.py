"""Set a new password for an existing account (e.g. an admin who forgot theirs).
Needs access to this PC and the .env file, so only the server owner can use it.

Run from the backend folder:
    .\\.venv\\Scripts\\python.exe -m scripts.set_password
"""
import getpass
import sys

from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import User
from app.schemas.auth import PASSWORD_MAX, PASSWORD_MIN
from app.services.people import revoke_all_refresh_tokens


def main() -> None:
    login_id = input("Login ID: ").strip()
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.login_id == login_id))
        if user is None:
            sys.exit(f"No user with login ID {login_id!r}.")
        password = getpass.getpass(f"New password ({PASSWORD_MIN}+ characters, hidden): ")
        if not PASSWORD_MIN <= len(password) <= PASSWORD_MAX:
            sys.exit(f"Password must be {PASSWORD_MIN}-{PASSWORD_MAX} characters.")
        if getpass.getpass("Repeat password: ") != password:
            sys.exit("Passwords do not match.")
        user.password_hash = hash_password(password)
        user.must_change_password = False
        user.temp_password_expires_at = None
        revoke_all_refresh_tokens(db, user.id)
        db.commit()
    print(f"Password updated for {user.role} {login_id!r}.")


if __name__ == "__main__":
    main()

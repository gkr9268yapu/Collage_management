"""Help somebody who lost their email and their backup codes, e.g. the founder (Stage 11d).
Needs access to this computer and the .env file, so only the owner of the server can use it. (For everybody else the
founder does this on the page "People and access".)

Run from the backend folder:
    .\\.venv\\Scripts\\python.exe -m scripts.clear_email_step

The next login asks for the password and a new email address, and sends a code there.
"""
import sys

from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.levels import needs_code
from app.models import User
from app.services.logins import clear_email_step


def main() -> None:
    login_id = input("Login ID: ").strip()
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.login_id == login_id))
        if user is None:
            sys.exit(f"No user with login ID {login_id!r}.")
        if not needs_code(user):
            sys.exit(f"{user.full_name} logs in without a code. There is nothing to clear.")
        if input(f"Clear the email step of {user.full_name}? They are logged out everywhere. (y/n): ").strip().lower() != "y":
            sys.exit("Cancelled. Nothing was changed.")
        clear_email_step(db, user)
        db.commit()
    print(f"Done. {login_id!r} types a new email address at the next login.")


if __name__ == "__main__":
    main()

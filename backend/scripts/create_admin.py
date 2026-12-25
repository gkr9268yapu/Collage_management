"""Create an admin account (the first admin, or another one).

Run from the backend folder:
    .\\.venv\\Scripts\\python.exe -m scripts.create_admin

You choose the password; it is typed hidden and never shown.
"""
import getpass
import sys

from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import User, UserLevel
from app.schemas.auth import PASSWORD_MAX, PASSWORD_MIN


def ask(prompt: str) -> str:
    value = input(prompt).strip()
    if not value:
        sys.exit("Cancelled: value cannot be empty.")
    return value


def ask_password() -> str:
    password = getpass.getpass(f"Password ({PASSWORD_MIN}+ characters, hidden): ")
    if not PASSWORD_MIN <= len(password) <= PASSWORD_MAX:
        sys.exit(f"Password must be {PASSWORD_MIN}-{PASSWORD_MAX} characters.")
    if getpass.getpass("Repeat password: ") != password:
        sys.exit("Passwords do not match.")
    return password


def main() -> None:
    login_id = ask("Admin login ID (e.g. admin): ")
    full_name = ask("Full name: ")
    password = ask_password()

    with SessionLocal() as db:
        exists = db.scalar(select(User).where(User.login_id == login_id))
        if exists:
            sys.exit(f"Login ID {login_id!r} is already used by a {exists.role}.")
        db.add(User(
            role="admin", login_id=login_id, full_name=full_name,
            password_hash=hash_password(password), must_change_password=False, is_active=True,
            level_rows=[UserLevel(level="admin")],
        ))
        db.commit()
    print(f"Admin {login_id!r} created.")


if __name__ == "__main__":
    main()

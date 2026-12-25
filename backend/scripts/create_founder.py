"""Make the first founder: a new login, or a person who already has a login (e.g. the admin).

Run from the backend folder:
    .\\.venv\\Scripts\\python.exe -m scripts.create_founder

You choose the password; it is typed hidden and never shown. More founders are added on the website, on the
page "People and access".
"""
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.levels import FOUNDER
from app.core.security import hash_password
from app.models import User, UserLevel
from scripts.create_admin import ask, ask_password


def active_founder(db: Session) -> User | None:
    return db.scalar(select(User).join(UserLevel, UserLevel.user_id == User.id)
                     .where(UserLevel.level == FOUNDER, User.is_active.is_(True)).limit(1))


def make_founder(db: Session, user: User) -> None:
    """The level Founder, on top of the levels the person has. The caller commits."""
    user.level_rows.append(UserLevel(user_id=user.id, level=FOUNDER))


def main() -> None:
    with SessionLocal() as db:
        founder = active_founder(db)
        if founder is not None:
            sys.exit(f"{founder.full_name} ({founder.login_id}) is the founder already. "
                     "The founder can add a second one on the website, on the page People and access.")
        login_id = ask("Founder login ID (e.g. founder): ")
        user = db.scalar(select(User).where(User.login_id == login_id))
        if user is not None:
            if user.role == "student" or not user.is_active:
                sys.exit(f"Login ID {login_id!r} is a student, or the account is off. Choose another one.")
            if input(f"{user.full_name} has this login already. Make this person the founder too? (y/n): "
                     ).strip().lower() != "y":
                sys.exit("Cancelled. Nothing was changed.")
        else:
            full_name = ask("Full name: ")
            title = ask("Position (e.g. Founder and chairperson): ")
            user = User(role="staff", login_id=login_id, full_name=full_name[:150], job_title=title[:100],
                        password_hash=hash_password(ask_password()), must_change_password=False, is_active=True)
            db.add(user)
            db.flush()
        make_founder(db, user)
        db.commit()
    print(f"Founder {login_id!r} is ready. Log in on the website and open the page People and access.")


if __name__ == "__main__":
    main()

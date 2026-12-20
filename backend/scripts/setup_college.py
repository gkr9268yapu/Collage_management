"""Set up (or update) the server for one college from its config file.

Run from the backend folder:
    .\\.venv\\Scripts\\python.exe -m scripts.setup_college ..\\colleges\\mit\\college.json
    (add --reset-rules to write the file's rules and letter grades again)

Steps:
  1. check the config file (mistakes are explained in plain words)
  2. create backend\\.env with new random secrets, if it does not exist yet
  3. create / update the database tables (the database itself must exist: on this PC run
     scripts\\setup_db.ps1 once; on a server the Docker package creates it)
     On the server (Docker):  docker compose exec api python -m scripts.setup_college /college/college.json
  4. save the college's name, rules, letter grades, programs, sections and subjects
  5. create the first admin if there is none (you type the password; it is never shown)
"""
import argparse
import os
import secrets
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
ENV_FILE = BACKEND / ".env"


def write_env(database: str) -> None:
    """A new .env with random secrets. The secrets are written only to the file, never printed."""
    ENV_FILE.write_text(
        "# Made by scripts/setup_college.py. Keep this file secret; never share or commit it.\n"
        "MIT_ENVIRONMENT=development\n"
        "MIT_DB_HOST=127.0.0.1\n"
        "MIT_DB_PORT=3306\n"
        "MIT_DB_USER=mit_app\n"
        f"MIT_DB_PASSWORD={secrets.token_urlsafe(24)}\n"
        f"MIT_DB_NAME={database}\n"
        f"MIT_TEST_DB_NAME={database}_test\n"
        f"MIT_JWT_SECRET={secrets.token_urlsafe(48)}\n"
        "MIT_ACCESS_TOKEN_MINUTES=15\n",
        encoding="utf-8",
    )


def env_database() -> str | None:
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("MIT_DB_NAME="):
            return line.split("=", 1)[1].strip()
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Set up the server for one college.")
    parser.add_argument("config", help="path to the college's college.json")
    parser.add_argument("--reset-rules", action="store_true",
                        help="write the file's rules and letter grades again (overwrites changes made in the app)")
    args = parser.parse_args()

    from app.core.college import ConfigError, load_config
    print("1. Checking the config file ...")
    try:
        config, _ = load_config(args.config)
    except ConfigError as e:
        sys.exit(f"\n{e}\n\nFix the file and run this again. Nothing was changed.")
    print(f"   OK: {config.college.name} ({config.college.short_name})")

    print("2. Secrets file (.env) ...")
    if os.environ.get("MIT_DB_PASSWORD"):  # inside the Docker server package: settings come from deploy/.env
        if os.environ.get("MIT_DB_NAME", "mit_college") != config.server.database:
            sys.exit(f"\nThe server uses database {os.environ.get('MIT_DB_NAME')!r} but the config file says "
                     f"{config.server.database!r}. Nothing was changed.")
        print("   Given by the server package (deploy/.env).")
    elif ENV_FILE.exists():
        db_name = env_database()
        if db_name != config.server.database:
            sys.exit(f"\n.env uses database {db_name!r} but the config file says {config.server.database!r}.\n"
                     "Each college needs its own server folder (or fix one of the two). Nothing was changed.")
        print("   Already there; kept as it is.")
    else:
        write_env(config.server.database)
        print("   Created with new random secrets (not shown). Next: run scripts\\setup_db.ps1 once to create")
        print("   the database and its user, then run this script again.")
        return

    print("3. Database tables ...")
    from alembic import command
    from alembic.config import Config
    from sqlalchemy.exc import OperationalError
    try:
        command.upgrade(Config(str(BACKEND / "alembic.ini")), "head")
    except OperationalError as e:
        sys.exit(f"\nCan't reach the database ({e.orig}).\nIs MySQL running, and did scripts\\setup_db.ps1 run? "
                 "Nothing was changed.")
    print("   Up to date.")

    print("4. College details ...")
    from app.core.database import SessionLocal
    from app.services.college_setup import apply_config, has_admin
    with SessionLocal() as db:
        done = apply_config(db, config, reset_rules=args.reset_rules)
        for line in done or ["Nothing new."]:
            print(f"   {line}")
        need_admin = not has_admin(db)

    print("5. First admin ...")
    if need_admin:
        from scripts.create_admin import main as create_admin
        create_admin()
    else:
        print("   An admin already exists.")
    print(f"\nDone. {config.college.name} is set up.")


if __name__ == "__main__":
    main()

"""Make deploy/.env (the server package's settings and secrets) for one college.

    .\\.venv\\Scripts\\python.exe -m scripts.make_deploy_env ..\\colleges\\mit\\college.json

The passwords and the token secret are new random values, written only into the file (never shown).
An existing deploy/.env is never replaced: its database password must keep matching the database.
"""
import argparse
import secrets
import sys
from pathlib import Path
from urllib.parse import urlparse

from app.core.college import ConfigError, load_config

DEPLOY = Path(__file__).resolve().parents[2] / "deploy"


def env_text(college_code: str, api_address: str, database: str) -> str:
    host = urlparse(api_address).hostname or "localhost"
    domain = host if api_address.startswith("https://") else "localhost"  # http = testing on this PC
    return (
        "# Settings for the server package (docker-compose.yml). Keep this file secret.\n"
        "# Made by scripts/make_deploy_env.py; the random values are not written anywhere else.\n"
        f"COLLEGE={college_code}\n"
        f"DOMAIN={domain}\n"
        "MIT_ENVIRONMENT=production\n"
        f"MIT_DB_NAME={database}\n"
        "MIT_DB_USER=mit_app\n"
        f"MIT_DB_PASSWORD={secrets.token_urlsafe(24)}\n"
        f"MYSQL_ROOT_PASSWORD={secrets.token_urlsafe(24)}\n"
        f"MIT_JWT_SECRET={secrets.token_urlsafe(48)}\n"
        "MIT_ACCESS_TOKEN_MINUTES=15\n"
        "BACKUP_KEEP_DAYS=14\n"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Make deploy/.env for one college.")
    parser.add_argument("config")
    args = parser.parse_args()
    try:
        config, folder = load_config(args.config)
    except ConfigError as e:
        sys.exit(f"\n{e}")
    target = DEPLOY / ".env"
    if target.exists():
        sys.exit(f"{target} already exists; it was kept. (Delete it only for a brand-new server with an empty "
                 "database: the database password in it must match the database.)")
    target.write_text(env_text(folder.name, config.server.api_address, config.server.database), encoding="utf-8")
    print(f"Made {target} for {config.college.name} (secrets not shown).")


if __name__ == "__main__":
    main()

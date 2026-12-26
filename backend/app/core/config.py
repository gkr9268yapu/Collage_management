"""App settings, read from backend/.env (see .env.example)."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env", env_prefix="MIT_", extra="ignore"
    )

    db_host: str = "127.0.0.1"
    db_port: int = 3306
    db_user: str
    db_password: str
    db_name: str = "mit_college"
    test_db_name: str = "mit_college_test"

    jwt_secret: str
    access_token_minutes: int = 15  # short: a stolen access token stops working soon (the app renews it)

    # "development" (this PC) or "production" (the real server: /docs is off, weak secrets refuse to start)
    environment: str = "development"
    login_max_failures: int = 10  # wrong passwords in a row before the login is locked
    login_lock_minutes: int = 15

    # where uploaded files (assignment submissions) are saved; tests use a temporary folder
    upload_dir: Path = BACKEND_DIR / "uploads"
    max_upload_bytes: int = 10 * 1024 * 1024  # 10 MB per file
    max_resource_bytes: int = 50 * 1024 * 1024  # teachers' course files (deploy/Caddyfile lets 60 MB through)

    # the folder of this server's college (college.json, logo, campus photo): the portal's branding
    college_dir: Path = BACKEND_DIR.parent / "colleges" / "mit"

    # push notifications (Stage 8c): the Firebase service-account key (SECRET, never shared).
    # No file = no notifications are sent; everything else works the same.
    firebase_key_file: Path = BACKEND_DIR / "firebase-key.json"

    # emails (Stage 11d): the code for a login on a new device. The password is SECRET. Empty = on a test computer
    # the emails are shown in the window of the server; a real server does not start without them.
    mail_host: str = ""  # e.g. smtp.gmail.com
    mail_port: int = 587
    mail_user: str = ""
    mail_password: str = ""
    mail_from: str = ""  # the address that people see

    def db_url(self, database: str | None = None) -> URL:
        return URL.create(
            "mysql+pymysql",
            username=self.db_user,
            password=self.db_password,
            host=self.db_host,
            port=self.db_port,
            database=database or self.db_name,
            query={"charset": "utf8mb4"},
        )


    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    def problems(self) -> list[str]:
        """Settings that are not safe for a real server."""
        found = []
        if len(self.jwt_secret) < 32 or "change-me" in self.jwt_secret:
            found.append("MIT_JWT_SECRET must be a long random text (at least 32 characters)")
        if len(self.db_password) < 12 or "change-me" in self.db_password:
            found.append("MIT_DB_PASSWORD must be a strong password (at least 12 characters)")
        if self.environment.lower() not in ("development", "production"):
            found.append('MIT_ENVIRONMENT must be "development" or "production"')
        if not (self.mail_host and self.mail_from):
            found.append("MIT_MAIL_HOST and MIT_MAIL_FROM must be set: the founder and the admins get their login code by email")
        return found


@lru_cache
def get_settings() -> Settings:
    return Settings()

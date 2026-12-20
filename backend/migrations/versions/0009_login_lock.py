"""Login lock (Stage 8a security): after too many wrong passwords a login is locked for a while.

- users.failed_logins: wrong passwords in a row (back to 0 after a good login)
- users.locked_until: no login before this time (UTC); NULL = not locked

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-17
"""
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE users "
               "ADD COLUMN failed_logins SMALLINT UNSIGNED NOT NULL DEFAULT 0 AFTER last_login_at, "
               "ADD COLUMN locked_until DATETIME NULL AFTER failed_logins")


def downgrade() -> None:
    op.execute("ALTER TABLE users DROP COLUMN locked_until, DROP COLUMN failed_logins")

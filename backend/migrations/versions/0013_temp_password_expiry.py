"""Temporary passwords expire (after Stage 8): a new account's or a reset password works for
`temp_password_days` days (7); after that the admin has to reset it again.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-18
"""
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # NULL = no time limit (the user's own password, or temporary passwords given before this change)
    op.execute("ALTER TABLE users ADD COLUMN temp_password_expires_at DATETIME NULL AFTER must_change_password")
    op.execute(
        "INSERT IGNORE INTO settings (setting_key, setting_value, description) VALUES "
        "('temp_password_days', '7', 'Days a temporary password works; after that the admin resets it again')"
    )


def downgrade() -> None:
    op.execute("DELETE FROM settings WHERE setting_key = 'temp_password_days'")
    op.execute("ALTER TABLE users DROP COLUMN temp_password_expires_at")

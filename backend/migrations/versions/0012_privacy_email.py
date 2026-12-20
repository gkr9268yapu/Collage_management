"""Privacy contact (Stage 8d): the college's email for privacy questions, shown on /privacy.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-17
"""
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE college_info ADD COLUMN privacy_email VARCHAR(254) NULL AFTER app_id")


def downgrade() -> None:
    op.execute("ALTER TABLE college_info DROP COLUMN privacy_email")

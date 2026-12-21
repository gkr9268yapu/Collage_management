"""Academic history: how many credits a program needs (e.g. BIT 120), for "45 of 120 credits".
Empty = not known; the page then shows only the credits earned.

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-21
"""
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE programs ADD COLUMN total_credits DECIMAL(5,1) NULL AFTER name")


def downgrade() -> None:
    op.execute("ALTER TABLE programs DROP COLUMN total_credits")

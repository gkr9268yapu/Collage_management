"""Answers keep their formatting (bold, lists, spacing...), like in Word.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-21
"""
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # answer_text stays the plain words (old answers have only that). MEDIUMTEXT: 50 000 Nepali letters
    # need about 150 KB, more than TEXT holds.
    op.execute("ALTER TABLE submissions MODIFY COLUMN answer_text MEDIUMTEXT NULL")
    op.execute("ALTER TABLE submissions ADD COLUMN answer_format MEDIUMTEXT NULL AFTER answer_text")


def downgrade() -> None:
    op.execute("ALTER TABLE submissions DROP COLUMN answer_format")
    op.execute("ALTER TABLE submissions MODIFY COLUMN answer_text TEXT NULL")

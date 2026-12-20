"""Grades are published per class (Stage 5b change asked by the college).

Students see their attendance marks, typed marks (class activity) and the total only after the
session is completed (by the admin) AND the teacher or admin has published the class's grades.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-17
"""
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE class_offerings "
        "ADD COLUMN grades_published_at DATETIME NULL, "
        "ADD COLUMN grades_published_by BIGINT UNSIGNED NULL, "
        "ADD CONSTRAINT fk_class_offerings_published_by FOREIGN KEY (grades_published_by) REFERENCES users (id)"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE class_offerings DROP FOREIGN KEY fk_class_offerings_published_by, "
        "DROP COLUMN grades_published_by, DROP COLUMN grades_published_at"
    )

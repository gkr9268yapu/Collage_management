"""Login ID unique across ALL users (one login page; the role comes from the ID).

Before: the same login ID could exist once per role (admin/teacher/student).
After:  each login ID belongs to exactly one user.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-16
"""
from alembic import op
from sqlalchemy import text

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    duplicates = op.get_bind().execute(text(
        "SELECT login_id, COUNT(*) FROM users GROUP BY login_id HAVING COUNT(*) > 1"
    )).all()
    if duplicates:
        ids = ", ".join(row[0] for row in duplicates)
        raise RuntimeError(f"These login IDs are used by more than one user; rename them first: {ids}")
    op.execute("ALTER TABLE users ADD UNIQUE KEY uq_users_login_id (login_id)")
    op.execute("ALTER TABLE users DROP INDEX uq_users_role_login")


def downgrade() -> None:
    op.execute("ALTER TABLE users ADD UNIQUE KEY uq_users_role_login (role, login_id)")
    op.execute("ALTER TABLE users DROP INDEX uq_users_login_id")

"""Initial schema: runs docs/schema.sql (the single source of truth for version 1).

Revision ID: 0001
Revises:
Create Date: 2026-12-15
"""
import re
from pathlib import Path

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

SCHEMA_FILE = Path(__file__).resolve().parents[3] / "docs" / "schema.sql"

# Reverse creation order, so children are dropped before parents.
TABLES = [
    "poll_votes", "poll_options", "polls", "messages", "submission_files", "submissions",
    "assignment_questions", "assignments", "component_marks", "grade_components",
    "attendance_audit", "attendance_records", "attendance_sheets", "enrollments",
    "teacher_assignments", "class_offerings", "files", "refresh_tokens", "teacher_profiles",
    "student_profiles", "users", "academic_sessions", "sections", "subjects", "programs",
    "settings",
]


def split_statements(sql: str) -> list[str]:
    """Remove full-line comments and split on ';' at the end of a line."""
    lines = [line for line in sql.splitlines() if not line.lstrip().startswith("--")]
    parts = re.split(r";\s*$", "\n".join(lines), flags=re.MULTILINE)
    return [p.strip() for p in parts if p.strip()]


def upgrade() -> None:
    for statement in split_statements(SCHEMA_FILE.read_text(encoding="utf-8")):
        op.execute(statement)


def downgrade() -> None:
    # users.avatar_file_id -> files and files.uploaded_by -> users point at each other
    op.execute("SET FOREIGN_KEY_CHECKS = 0")
    for table in TABLES:
        op.execute(f"DROP TABLE IF EXISTS {table}")
    op.execute("SET FOREIGN_KEY_CHECKS = 1")

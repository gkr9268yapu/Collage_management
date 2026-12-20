"""The college this server belongs to (one row), written by scripts/setup_college.py.

- name / short_name: shown by GET /college (lets anyone check which college a server is for)
- import_columns: this college's own column names for our import columns (JSON), e.g.
  {"student_no": ["Roll No"]}

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-17
"""
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE college_info (
          id TINYINT UNSIGNED NOT NULL PRIMARY KEY,
          name VARCHAR(150) NOT NULL,
          short_name VARCHAR(20) NOT NULL,
          app_id VARCHAR(150) NOT NULL,
          import_columns JSON NULL,
          updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
          CONSTRAINT chk_college_one_row CHECK (id = 1)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
    """)


def downgrade() -> None:
    op.execute("DROP TABLE college_info")

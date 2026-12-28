"""The result of a call to an absent student (Stage 12b part 3, rules 9.4 to 9.10).

- absence_calls: one row for a student and a day. The old texts are in the change history.

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-28
"""
from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE absence_calls (
          id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          student_id  BIGINT UNSIGNED NOT NULL,
          absent_on   DATE NOT NULL,
          result      ENUM('reason','no_answer') NULL,
          reason      VARCHAR(500) NULL,
          called_by   BIGINT UNSIGNED NOT NULL,
          called_at   DATETIME NOT NULL,
          created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          updated_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
          PRIMARY KEY (id),
          UNIQUE KEY uq_absence_calls_student_day (student_id, absent_on),
          KEY ix_absence_calls_day (absent_on),
          CONSTRAINT fk_absence_calls_student FOREIGN KEY (student_id) REFERENCES users (id),
          CONSTRAINT fk_absence_calls_called_by FOREIGN KEY (called_by) REFERENCES users (id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
    """)


def downgrade() -> None:
    op.execute("DROP TABLE absence_calls")

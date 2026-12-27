"""Studying, dropped out, passed out (Stage 12a, rules 3.3 to 3.6).

- student_profiles.study_status: what the student is now. Everybody starts as studying.
- student_statuses: each change with its date, reason, session and who did it. It is never overwritten.
- enrollments.status 'passed_out': the class was still running when the student passed out ('dropped' = dropped out).

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-27
"""
from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None

_STATUS = "ENUM('studying','dropped_out','passed_out') NOT NULL"


def upgrade() -> None:
    op.execute(f"ALTER TABLE student_profiles ADD COLUMN study_status {_STATUS} DEFAULT 'studying' AFTER batch_year, "
               "ADD KEY ix_student_profiles_study_status (study_status)")
    op.execute(f"""
        CREATE TABLE student_statuses (
          id                   BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          student_id           BIGINT UNSIGNED NOT NULL,
          status               {_STATUS},
          on_date              DATE NOT NULL,
          reason               VARCHAR(500) NULL,
          academic_session_id  BIGINT UNSIGNED NULL,
          made_by              BIGINT UNSIGNED NOT NULL,
          created_at           DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY (id),
          KEY ix_student_statuses_student (student_id, id),
          CONSTRAINT fk_student_statuses_student FOREIGN KEY (student_id) REFERENCES users (id),
          CONSTRAINT fk_student_statuses_session FOREIGN KEY (academic_session_id)
            REFERENCES academic_sessions (id) ON DELETE SET NULL,
          CONSTRAINT fk_student_statuses_made_by FOREIGN KEY (made_by) REFERENCES users (id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
    """)
    op.execute("ALTER TABLE enrollments MODIFY COLUMN status ENUM('active','dropped','passed_out') NOT NULL DEFAULT 'active'")


def downgrade() -> None:
    op.execute("UPDATE enrollments SET status = 'dropped' WHERE status = 'passed_out'")
    op.execute("ALTER TABLE enrollments MODIFY COLUMN status ENUM('active','dropped') NOT NULL DEFAULT 'active'")
    op.execute("DROP TABLE student_statuses")
    op.execute("ALTER TABLE student_profiles DROP KEY ix_student_profiles_study_status, DROP COLUMN study_status")

"""Class days of a session, holidays, and attendance marks per class.

- academic_sessions.class_weekdays: the weekdays classes happen, ISO numbers "1,2,3,4,5"
  (1 = Monday ... 7 = Sunday). Default Mon-Fri.
- session_holidays: dates without class in a session (taken out of the total class days).
- class_offerings.attendance_max_marks: "100 % attendance = N marks" for this class;
  NULL = the college setting attendance_max_marks (68).

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-17
"""
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE academic_sessions "
               "ADD COLUMN class_weekdays VARCHAR(20) NOT NULL DEFAULT '1,2,3,4,5' AFTER weeks")
    op.execute("""
        CREATE TABLE session_holidays (
          id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
          academic_session_id BIGINT UNSIGNED NOT NULL,
          holiday_date DATE NOT NULL,
          name VARCHAR(100) NOT NULL,
          created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
          UNIQUE KEY uq_session_holiday (academic_session_id, holiday_date),
          CONSTRAINT fk_holiday_session FOREIGN KEY (academic_session_id)
            REFERENCES academic_sessions (id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
    """)
    op.execute("ALTER TABLE class_offerings ADD COLUMN attendance_max_marks DECIMAL(6,2) NULL "
               "AFTER academic_session_id, "
               "ADD CONSTRAINT chk_offering_attendance_max CHECK (attendance_max_marks IS NULL "
               "OR (attendance_max_marks > 0 AND attendance_max_marks <= 1000))")


def downgrade() -> None:
    op.execute("ALTER TABLE class_offerings DROP CHECK chk_offering_attendance_max, "
               "DROP COLUMN attendance_max_marks")
    op.execute("DROP TABLE session_holidays")
    op.execute("ALTER TABLE academic_sessions DROP COLUMN class_weekdays")

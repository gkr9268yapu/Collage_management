"""Section change and study break (Stage 12b part 2, rules 3.1, 3.2, 3.5, 8.7, 9.6 and 9.7).

- student_requests: what these two need. The admin checks a request (checked_by) and sends it on, somebody else answers.
  done_at: when it took effect; a study break starts on its first day, not on the day of the answer.
  A new kind 'come_back': a student on a study break asks to study again.
- student_profiles.study_status and student_statuses.status 'on_break', with the day the student wants to come back.
- enrollments.status 'on_break' (the class was running when the break began) and 'moved' (goes on in another section).
- Setting study_break_max_days: 0 = no limit.

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-28
"""
from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None

_OLD = "ENUM('studying','dropped_out','passed_out') NOT NULL"
_NEW = "ENUM('studying','dropped_out','passed_out','on_break') NOT NULL"


def upgrade() -> None:
    op.execute("""
        ALTER TABLE student_requests
          MODIFY COLUMN kind ENUM('leave','section_change','study_break','come_back') NOT NULL,
          ADD COLUMN from_section_id BIGINT UNSIGNED NULL AFTER sent_late,
          ADD COLUMN to_section_id BIGINT UNSIGNED NULL AFTER from_section_id,
          ADD COLUMN takes_effect ENUM('next_session','now') NULL AFTER to_section_id,
          ADD COLUMN marks_rule ENUM('by_week','attendance_only') NULL AFTER takes_effect,
          ADD COLUMN last_session_id BIGINT UNSIGNED NULL AFTER marks_rule,
          ADD COLUMN asked_by BIGINT UNSIGNED NULL AFTER file_id,
          ADD COLUMN advice VARCHAR(500) NULL AFTER asked_by,
          ADD COLUMN checked_by BIGINT UNSIGNED NULL AFTER advice,
          ADD COLUMN checked_at DATETIME NULL AFTER checked_by,
          ADD COLUMN done_at DATETIME NULL AFTER answered_at,
          ADD CONSTRAINT fk_student_requests_from_section FOREIGN KEY (from_section_id) REFERENCES sections (id),
          ADD CONSTRAINT fk_student_requests_to_section FOREIGN KEY (to_section_id) REFERENCES sections (id),
          ADD CONSTRAINT fk_student_requests_last_session FOREIGN KEY (last_session_id)
            REFERENCES academic_sessions (id) ON DELETE SET NULL,
          ADD CONSTRAINT fk_student_requests_asked_by FOREIGN KEY (asked_by) REFERENCES users (id),
          ADD CONSTRAINT fk_student_requests_checked_by FOREIGN KEY (checked_by) REFERENCES users (id)
    """)
    op.execute(f"ALTER TABLE student_profiles MODIFY COLUMN study_status {_NEW} DEFAULT 'studying'")
    op.execute(f"""
        ALTER TABLE student_statuses
          MODIFY COLUMN status {_NEW},
          ADD COLUMN back_on DATE NULL AFTER on_date,
          ADD COLUMN reminded_at DATETIME NULL AFTER made_by
    """)
    op.execute("ALTER TABLE enrollments MODIFY COLUMN status "
               "ENUM('active','dropped','passed_out','on_break','moved') NOT NULL DEFAULT 'active'")
    op.execute("INSERT INTO settings (setting_key, setting_value, description) VALUES "
               "('study_break_max_days', '0', 'The longest study break in days; 0 = no limit')")


def downgrade() -> None:
    op.execute("DELETE FROM settings WHERE setting_key = 'study_break_max_days'")
    op.execute("UPDATE enrollments SET status = 'dropped' WHERE status IN ('on_break','moved')")
    op.execute("ALTER TABLE enrollments MODIFY COLUMN status ENUM('active','dropped','passed_out') NOT NULL DEFAULT 'active'")
    op.execute("DELETE FROM student_statuses WHERE status = 'on_break'")
    op.execute(f"ALTER TABLE student_statuses DROP COLUMN reminded_at, DROP COLUMN back_on, MODIFY COLUMN status {_OLD}")
    op.execute("UPDATE student_profiles SET study_status = 'studying' WHERE study_status = 'on_break'")
    op.execute(f"ALTER TABLE student_profiles MODIFY COLUMN study_status {_OLD} DEFAULT 'studying'")
    op.execute("DELETE FROM student_requests WHERE kind = 'come_back'")
    op.execute("""
        ALTER TABLE student_requests
          DROP FOREIGN KEY fk_student_requests_from_section, DROP FOREIGN KEY fk_student_requests_to_section,
          DROP FOREIGN KEY fk_student_requests_last_session, DROP FOREIGN KEY fk_student_requests_asked_by,
          DROP FOREIGN KEY fk_student_requests_checked_by
    """)
    op.execute("""
        ALTER TABLE student_requests
          DROP COLUMN from_section_id, DROP COLUMN to_section_id, DROP COLUMN takes_effect, DROP COLUMN marks_rule,
          DROP COLUMN last_session_id, DROP COLUMN asked_by, DROP COLUMN advice, DROP COLUMN checked_by,
          DROP COLUMN checked_at, DROP COLUMN done_at,
          MODIFY COLUMN kind ENUM('leave','section_change','study_break') NOT NULL
    """)

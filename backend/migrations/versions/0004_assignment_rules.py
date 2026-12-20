"""Assignment rules of this college (decided in Stage 5a):

- Every assignment / DQ has a due date AND an end date (submitting closes at the end date).
  Teachers and admin can set and change both. New: assignments.end_at
- Each late day cuts late_penalty_percent (10) % of the mark the teacher gives; the end date
  starts as due date + late_days (3). New settings: late_penalty_percent, late_days
- The teacher (or admin) can remove the penalty for a genuine reason.
  New: submissions.penalty_waived, waive_reason, waived_by
- DQ is a class forum: students reply to each other's answers. New table: discussion_replies

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-16
"""
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE assignments ADD COLUMN end_at DATETIME NULL AFTER due_at")
    op.execute(
        "ALTER TABLE submissions "
        "ADD COLUMN penalty_waived TINYINT(1) NOT NULL DEFAULT 0 AFTER marks, "
        "ADD COLUMN waive_reason VARCHAR(255) NULL AFTER penalty_waived, "
        "ADD COLUMN waived_by BIGINT UNSIGNED NULL AFTER waive_reason, "
        "ADD CONSTRAINT fk_submissions_waived_by FOREIGN KEY (waived_by) REFERENCES users (id)"
    )
    op.execute("""
        CREATE TABLE discussion_replies (
          id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          submission_id BIGINT UNSIGNED NOT NULL,      -- the answer being replied to
          author_id     BIGINT UNSIGNED NOT NULL,      -- a student of the class, or a teacher/admin
          body          TEXT NOT NULL,
          deleted_at    DATETIME NULL,                 -- removed by its author or a teacher/admin
          created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          updated_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
          PRIMARY KEY (id),
          KEY ix_discussion_replies_submission (submission_id),
          KEY ix_discussion_replies_author (author_id),
          CONSTRAINT fk_discussion_replies_submission FOREIGN KEY (submission_id) REFERENCES submissions (id) ON DELETE CASCADE,
          CONSTRAINT fk_discussion_replies_author FOREIGN KEY (author_id) REFERENCES users (id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    op.execute(
        "INSERT IGNORE INTO settings (setting_key, setting_value, description) VALUES "
        "('late_penalty_percent', '10', 'Percent of the given mark cut for each day an answer is late'), "
        "('late_days', '3', 'Days after the due date until the end date (submitting closes)')"
    )


def downgrade() -> None:
    op.execute("DELETE FROM settings WHERE setting_key IN ('late_penalty_percent', 'late_days')")
    op.execute("DROP TABLE discussion_replies")
    op.execute(
        "ALTER TABLE submissions DROP FOREIGN KEY fk_submissions_waived_by, "
        "DROP COLUMN waived_by, DROP COLUMN waive_reason, DROP COLUMN penalty_waived"
    )
    op.execute("ALTER TABLE assignments DROP COLUMN end_at")

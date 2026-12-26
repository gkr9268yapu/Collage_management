"""Bringing back the work of teachers and students, and removing chat messages (Stage 11c, part 2).

- files.unused_since: nothing shows this file any more. It is kept for `keep_deleted_days` days, so that a revert
  can bring it back, and then it is deleted for good (app/services/files.py).
- submissions.returned_at / returned_by / return_note: the teacher gave the work back, the student hands in again.
- submission_versions: what a student had handed in before they changed it.
- discussion_replies.deleted_by: who removed a reply. Only that person can put it back.
- message_hides: "Remove for me" in a chat (rule 1.28).

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-26
"""
from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None

_END = "ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci"


def upgrade() -> None:
    op.execute("ALTER TABLE files ADD COLUMN unused_since DATETIME NULL, ADD KEY ix_files_unused (unused_since)")
    op.execute("""
        ALTER TABLE submissions
          ADD COLUMN returned_at DATETIME NULL,
          ADD COLUMN returned_by BIGINT UNSIGNED NULL,
          ADD COLUMN return_note VARCHAR(500) NULL,
          ADD CONSTRAINT fk_submissions_returned_by FOREIGN KEY (returned_by) REFERENCES users (id)
    """)
    op.execute(f"""
        CREATE TABLE submission_versions (
          id              BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          submission_id   BIGINT UNSIGNED NOT NULL,
          answer_text     MEDIUMTEXT NULL,
          answer_format   MEDIUMTEXT NULL,
          submitted_at    DATETIME NOT NULL,
          replaced_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          last_change_id  BIGINT UNSIGNED NULL,
          PRIMARY KEY (id),
          KEY ix_submission_versions_submission (submission_id, id),
          KEY ix_submission_versions_replaced (replaced_at),
          CONSTRAINT fk_submission_versions_submission FOREIGN KEY (submission_id)
            REFERENCES submissions (id) ON DELETE CASCADE
        ) {_END}
    """)
    op.execute(f"""
        CREATE TABLE submission_version_files (
          version_id  BIGINT UNSIGNED NOT NULL,
          file_id     BIGINT UNSIGNED NOT NULL,
          PRIMARY KEY (version_id, file_id),
          CONSTRAINT fk_version_files_version FOREIGN KEY (version_id)
            REFERENCES submission_versions (id) ON DELETE CASCADE,
          CONSTRAINT fk_version_files_file FOREIGN KEY (file_id) REFERENCES files (id)
        ) {_END}
    """)
    op.execute("""
        ALTER TABLE discussion_replies
          ADD COLUMN deleted_by BIGINT UNSIGNED NULL,
          ADD CONSTRAINT fk_discussion_replies_deleted_by FOREIGN KEY (deleted_by) REFERENCES users (id)
    """)
    op.execute(f"""
        CREATE TABLE message_hides (
          user_id     BIGINT UNSIGNED NOT NULL,
          message_id  BIGINT UNSIGNED NOT NULL,
          PRIMARY KEY (user_id, message_id),
          CONSTRAINT fk_message_hides_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
          CONSTRAINT fk_message_hides_message FOREIGN KEY (message_id) REFERENCES messages (id) ON DELETE CASCADE
        ) {_END}
    """)
    op.execute("INSERT INTO settings (setting_key, setting_value, description) VALUES "
               "('keep_deleted_days', '365', 'Days a deleted file is kept, so that it can come back')")


def downgrade() -> None:
    op.execute("DELETE FROM settings WHERE setting_key = 'keep_deleted_days'")
    op.execute("DROP TABLE message_hides")
    op.execute("ALTER TABLE discussion_replies DROP FOREIGN KEY fk_discussion_replies_deleted_by, DROP COLUMN deleted_by")
    op.execute("DROP TABLE submission_version_files")
    op.execute("DROP TABLE submission_versions")
    op.execute("ALTER TABLE submissions DROP FOREIGN KEY fk_submissions_returned_by, DROP COLUMN returned_at, "
               "DROP COLUMN returned_by, DROP COLUMN return_note")
    op.execute("ALTER TABLE files DROP KEY ix_files_unused, DROP COLUMN unused_since")

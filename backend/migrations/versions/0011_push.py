"""Push notifications (Stage 8c).

- device_tokens: the phones that receive a user's notifications (Firebase device token).
  One token belongs to one user at a time (a shared phone moves to whoever logged in last).
- reminders_sent: "not submitted" reminders already sent, so each is sent only once
  (kind 'due' = 24 h before the due date, 'end' = 24 h before the end date).

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-17
"""
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE device_tokens (
          id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
          user_id BIGINT UNSIGNED NOT NULL,
          token VARCHAR(512) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
          platform VARCHAR(10) NOT NULL DEFAULT 'android',
          created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          last_seen_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          UNIQUE KEY uq_device_token (token),
          KEY ix_device_user (user_id),
          CONSTRAINT fk_device_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
    """)
    op.execute("""
        CREATE TABLE reminders_sent (
          assignment_id BIGINT UNSIGNED NOT NULL,
          student_id BIGINT UNSIGNED NOT NULL,
          kind ENUM('due','end') NOT NULL,
          sent_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY (assignment_id, student_id, kind),
          CONSTRAINT fk_reminder_assignment FOREIGN KEY (assignment_id) REFERENCES assignments (id) ON DELETE CASCADE,
          CONSTRAINT fk_reminder_student FOREIGN KEY (student_id) REFERENCES users (id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
    """)


def downgrade() -> None:
    op.execute("DROP TABLE reminders_sent")
    op.execute("DROP TABLE device_tokens")

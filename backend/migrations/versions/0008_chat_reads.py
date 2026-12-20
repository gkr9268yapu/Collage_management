"""Announcements: how far each user has read each class chat (the unread badge).

The chat tables themselves (messages, polls, poll_options, poll_votes) were created in 0001.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-17
"""
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE chat_reads (
          user_id BIGINT UNSIGNED NOT NULL,
          class_offering_id BIGINT UNSIGNED NOT NULL,
          last_read_message_id BIGINT UNSIGNED NOT NULL,
          updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
          PRIMARY KEY (user_id, class_offering_id),
          CONSTRAINT fk_chat_reads_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
          CONSTRAINT fk_chat_reads_offering FOREIGN KEY (class_offering_id)
            REFERENCES class_offerings (id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
    """)


def downgrade() -> None:
    op.execute("DROP TABLE chat_reads")

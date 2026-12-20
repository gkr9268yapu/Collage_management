"""The bell (Stage 10b).

- notifications: every notification a user got (also those without a phone pop-up), for the bell list.
  kind: messages / work / grades / submitted (teachers: a student handed in; bell only).
  data: JSON telling the app which screen to open (the same as the push notification's data).
  Kept 30 days.
- notification_settings: which phone pop-ups a user wants (one row once they change something;
  no row = everything on). The bell list always shows everything.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-19
"""
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE notifications (
          id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
          user_id BIGINT UNSIGNED NOT NULL,
          kind VARCHAR(12) NOT NULL,
          title VARCHAR(200) NOT NULL,
          body VARCHAR(300) NOT NULL,
          data VARCHAR(500) NOT NULL DEFAULT '{}',
          created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          read_at DATETIME NULL,
          KEY ix_notifications_user (user_id, id),
          KEY ix_notifications_created (created_at),
          CONSTRAINT fk_notifications_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
    """)
    op.execute("""
        CREATE TABLE notification_settings (
          user_id BIGINT UNSIGNED NOT NULL PRIMARY KEY,
          messages BOOLEAN NOT NULL DEFAULT TRUE,
          work BOOLEAN NOT NULL DEFAULT TRUE,
          grades BOOLEAN NOT NULL DEFAULT TRUE,
          updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
          CONSTRAINT fk_notification_settings_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
    """)


def downgrade() -> None:
    op.execute("DROP TABLE notification_settings")
    op.execute("DROP TABLE notifications")

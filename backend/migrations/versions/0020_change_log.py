"""Change history (Stage 11b): who changed what and when, with the old value, so it can be reverted.

- change_log: one line for one action (one save), for example "Deleted the subject Python"
- change_rows: every row of the database that this action added, changed or deleted, old and new value

There is no link (foreign key) to the person or the thing: the history stays when they are deleted.

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-26
"""
from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE change_log (
          id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          made_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          actor_id    BIGINT UNSIGNED NOT NULL,
          actor_name  VARCHAR(150) NOT NULL,
          level       VARCHAR(20) NOT NULL,
          kind        VARCHAR(20) NOT NULL,
          title       VARCHAR(255) NOT NULL,
          reason      VARCHAR(500) NULL,
          revertable  BOOLEAN NOT NULL DEFAULT TRUE,
          reverts_id  BIGINT UNSIGNED NULL,
          PRIMARY KEY (id),
          UNIQUE KEY uq_change_log_reverts (reverts_id),
          KEY ix_change_log_level (level, id),
          KEY ix_change_log_made (made_at),
          CONSTRAINT fk_change_log_reverts FOREIGN KEY (reverts_id) REFERENCES change_log (id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
    """)
    op.execute("""
        CREATE TABLE change_rows (
          id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          change_id   BIGINT UNSIGNED NOT NULL,
          table_name  VARCHAR(40) NOT NULL,
          row_key     VARCHAR(80) NOT NULL,
          label       VARCHAR(255) NOT NULL,
          old_values  JSON NULL,
          new_values  JSON NULL,
          PRIMARY KEY (id),
          KEY ix_change_rows_row (table_name, row_key, change_id),
          CONSTRAINT fk_change_rows_change FOREIGN KEY (change_id) REFERENCES change_log (id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
    """)


def downgrade() -> None:
    op.execute("DROP TABLE change_rows")
    op.execute("DROP TABLE change_log")

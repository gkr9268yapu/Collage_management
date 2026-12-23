"""Resources: the documents and links of a class (notes, slides, a YouTube lesson, an online compiler).
One row per class. A file added to several sections at once is stored once; each section has its own row.

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-23
"""
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE resources (
          id                BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          class_offering_id BIGINT UNSIGNED NOT NULL,
          title             VARCHAR(200) NOT NULL,
          description       VARCHAR(500) NULL,
          file_id           BIGINT UNSIGNED NULL,
          url               VARCHAR(2000) NULL,
          added_by          BIGINT UNSIGNED NOT NULL,
          created_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          updated_at        DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
          PRIMARY KEY (id),
          KEY ix_resources_class (class_offering_id, created_at),
          CONSTRAINT fk_resources_class FOREIGN KEY (class_offering_id) REFERENCES class_offerings (id),
          CONSTRAINT fk_resources_file  FOREIGN KEY (file_id)  REFERENCES files (id),
          CONSTRAINT fk_resources_user  FOREIGN KEY (added_by) REFERENCES users (id),
          CONSTRAINT ck_resources_one   CHECK ((file_id IS NULL) <> (url IS NULL))
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
    """)


def downgrade() -> None:
    op.execute("DROP TABLE resources")

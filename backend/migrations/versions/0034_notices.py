"""Notices, who opened a document, emojis and questions (Stage 19).

- notices: one message of the admin or a teacher to everybody, programs, sections, subjects or classes.
- notice_people: who got a notice, and when they opened it. Made when the notice is sent.
- resource_views: when a student opened a document or link for the first and the last time.
- resource_reactions: one emoji of one student under a document.
- resource_questions: a question under a document (answer_to is empty) or an answer to one.
- resources.removed_at: a removed document stays in the table, so its questions come back with it.

Revision ID: 0034
Revises: 0033
Create Date: 2027-01-02
"""
from alembic import op

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None

_END = "ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci"


def upgrade() -> None:
    op.execute("ALTER TABLE resources ADD COLUMN removed_at DATETIME NULL, ADD COLUMN reminded_at DATETIME NULL")
    op.execute(f"""
        CREATE TABLE notices (
          id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          written_by  BIGINT UNSIGNED NOT NULL,
          as_admin    TINYINT(1) NOT NULL,
          audience    ENUM('all','programs','sections','subjects','classes') NOT NULL,
          target_ids  JSON NOT NULL,
          with_staff  TINYINT(1) NOT NULL DEFAULT 0,
          sent_to     VARCHAR(300) NOT NULL,
          body        TEXT NOT NULL,
          file_id     BIGINT UNSIGNED NULL,
          event_date  DATE NULL,
          created_at  DATETIME NOT NULL,
          changed_at  DATETIME NULL,
          removed_at  DATETIME NULL,
          PRIMARY KEY (id),
          KEY ix_notices_event (event_date),
          CONSTRAINT fk_notices_writer FOREIGN KEY (written_by) REFERENCES users (id),
          CONSTRAINT fk_notices_file   FOREIGN KEY (file_id)    REFERENCES files (id)
        ) {_END}
    """)
    op.execute(f"""
        CREATE TABLE notice_people (
          notice_id  BIGINT UNSIGNED NOT NULL,
          user_id    BIGINT UNSIGNED NOT NULL,
          opened_at  DATETIME NULL,
          PRIMARY KEY (notice_id, user_id),
          KEY ix_notice_people_user (user_id, opened_at),
          CONSTRAINT fk_notice_people_notice FOREIGN KEY (notice_id) REFERENCES notices (id) ON DELETE CASCADE,
          CONSTRAINT fk_notice_people_user   FOREIGN KEY (user_id)   REFERENCES users (id) ON DELETE CASCADE
        ) {_END}
    """)
    op.execute(f"""
        CREATE TABLE resource_views (
          resource_id  BIGINT UNSIGNED NOT NULL,
          student_id   BIGINT UNSIGNED NOT NULL,
          first_at     DATETIME NOT NULL,
          last_at      DATETIME NOT NULL,
          PRIMARY KEY (resource_id, student_id),
          KEY ix_resource_views_student (student_id),
          CONSTRAINT fk_resource_views_resource FOREIGN KEY (resource_id) REFERENCES resources (id),
          CONSTRAINT fk_resource_views_student  FOREIGN KEY (student_id)  REFERENCES users (id)
        ) {_END}
    """)
    op.execute(f"""
        CREATE TABLE resource_reactions (
          resource_id  BIGINT UNSIGNED NOT NULL,
          student_id   BIGINT UNSIGNED NOT NULL,
          emoji        ENUM('like','heart','idea','thanks','wow','think') NOT NULL,
          PRIMARY KEY (resource_id, student_id),
          KEY ix_resource_reactions_student (student_id),
          CONSTRAINT fk_resource_reactions_resource FOREIGN KEY (resource_id) REFERENCES resources (id),
          CONSTRAINT fk_resource_reactions_student  FOREIGN KEY (student_id)  REFERENCES users (id)
        ) {_END}
    """)
    op.execute(f"""
        CREATE TABLE resource_questions (
          id           BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          resource_id  BIGINT UNSIGNED NOT NULL,
          answer_to    BIGINT UNSIGNED NULL,
          author_id    BIGINT UNSIGNED NOT NULL,
          body         VARCHAR(1000) NOT NULL,
          is_right     TINYINT(1) NOT NULL DEFAULT 0,
          created_at   DATETIME NOT NULL,
          changed_at   DATETIME NULL,
          removed_at   DATETIME NULL,
          removed_by   BIGINT UNSIGNED NULL,
          PRIMARY KEY (id),
          KEY ix_resource_questions_resource (resource_id, answer_to),
          CONSTRAINT fk_resource_questions_resource FOREIGN KEY (resource_id) REFERENCES resources (id),
          CONSTRAINT fk_resource_questions_question FOREIGN KEY (answer_to)   REFERENCES resource_questions (id),
          CONSTRAINT fk_resource_questions_author   FOREIGN KEY (author_id)   REFERENCES users (id),
          CONSTRAINT fk_resource_questions_remover  FOREIGN KEY (removed_by)  REFERENCES users (id)
        ) {_END}
    """)


def downgrade() -> None:
    for table in ("resource_questions", "resource_reactions", "resource_views", "notice_people", "notices"):
        op.execute(f"DROP TABLE {table}")
    op.execute("DELETE FROM resources WHERE removed_at IS NOT NULL")
    op.execute("ALTER TABLE resources DROP COLUMN removed_at, DROP COLUMN reminded_at")

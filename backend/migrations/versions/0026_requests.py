"""Requests of students, first the leave (Stage 12b part 1, rules 9.1 to 9.3 and 9.11).

- student_requests: one request with its reason, its days and the answer. Section changes and study breaks come into
  the same table (part 2), so the kinds and the status 'with_office' are already there.
- request_classes: only for a leave of some classes of one day (whole_days = 0).

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-28
"""
from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None

_END = "ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci"


def upgrade() -> None:
    op.execute(f"""
        CREATE TABLE student_requests (
          id           BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          student_id   BIGINT UNSIGNED NOT NULL,
          kind         ENUM('leave','section_change','study_break') NOT NULL,
          status       ENUM('waiting','with_office','approved','refused','taken_back') NOT NULL DEFAULT 'waiting',
          reason       VARCHAR(1000) NOT NULL,
          first_day    DATE NOT NULL,
          last_day     DATE NOT NULL,
          whole_days   BOOLEAN NOT NULL DEFAULT TRUE,
          sent_late    BOOLEAN NOT NULL DEFAULT FALSE,
          file_id      BIGINT UNSIGNED NULL,
          answer       VARCHAR(500) NULL,
          answered_by  BIGINT UNSIGNED NULL,
          answered_at  DATETIME NULL,
          created_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          updated_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
          PRIMARY KEY (id),
          KEY ix_student_requests_student (student_id, id),
          KEY ix_student_requests_status (status, first_day),
          CONSTRAINT fk_student_requests_student FOREIGN KEY (student_id) REFERENCES users (id),
          CONSTRAINT fk_student_requests_file FOREIGN KEY (file_id) REFERENCES files (id),
          CONSTRAINT fk_student_requests_answered_by FOREIGN KEY (answered_by) REFERENCES users (id),
          CONSTRAINT ck_student_requests_days CHECK (first_day <= last_day)
        ) {_END}
    """)
    op.execute(f"""
        CREATE TABLE request_classes (
          request_id         BIGINT UNSIGNED NOT NULL,
          class_offering_id  BIGINT UNSIGNED NOT NULL,
          PRIMARY KEY (request_id, class_offering_id),
          CONSTRAINT fk_request_classes_request FOREIGN KEY (request_id) REFERENCES student_requests (id) ON DELETE CASCADE,
          CONSTRAINT fk_request_classes_class FOREIGN KEY (class_offering_id) REFERENCES class_offerings (id)
        ) {_END}
    """)


def downgrade() -> None:
    op.execute("DROP TABLE request_classes")
    op.execute("DROP TABLE student_requests")

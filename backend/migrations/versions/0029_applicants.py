"""Inquiry, admission and enrollment (Stage 14).

- applicants: one row for a person, from the first question to the answer of admission. Nobody types the name twice.
- applicant_notes: what was said in each call.
- document_kinds: the papers an application needs. The admin changes the list.
- applicant_documents: the files. `file_id` becomes empty when an old file is deleted for good.
- student_logins: the way of a student from the section to the login, also when somebody comes back.
- sections.seats: how many students fit in. Empty = no limit.
- A student can exist before the ID and the login: users.login_id and student_profiles.student_no may be empty, and
  student_profiles.no_login says that Enrollment has to make (or open) the login.

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-29
"""
from alembic import op

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None

_TIMES = """created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          updated_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"""
_END = "ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci"


def upgrade() -> None:
    op.execute(f"""
        CREATE TABLE document_kinds (
          id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          name        VARCHAR(80) NOT NULL,
          sort_order  INT NOT NULL DEFAULT 0,
          is_active   TINYINT(1) NOT NULL DEFAULT 1,
          {_TIMES},
          PRIMARY KEY (id)
        ) {_END}
    """)
    op.execute("""
        INSERT INTO document_kinds (name, sort_order) VALUES
          ('Citizenship copy', 1), ('Class 12 marksheet', 2), ('Character certificate', 3), ('Passport size photo', 4)
    """)
    op.execute(f"""
        CREATE TABLE applicants (
          id                   BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          full_name            VARCHAR(150) NOT NULL,
          phone                VARCHAR(30) NOT NULL,
          phone_key            VARCHAR(30) NOT NULL,
          gender               VARCHAR(10) NULL,
          province             VARCHAR(80) NULL,
          district             VARCHAR(80) NULL,
          program_id           BIGINT UNSIGNED NOT NULL,
          academic_session_id  BIGINT UNSIGNED NULL,
          wish                 VARCHAR(200) NULL,
          how                  ENUM('phone','college') NULL,
          direct               TINYINT(1) NOT NULL DEFAULT 0,
          asked_on             DATE NOT NULL,
          next_call            DATE NULL,
          status               ENUM('asked','not_coming','applied','accepted','refused') NOT NULL,
          left_why             ENUM('other_college','too_expensive','too_far','other') NULL,
          left_text            VARCHAR(300) NULL,
          applied_at           DATETIME NULL,
          papers_asked_at      DATETIME NULL,
          answer               VARCHAR(500) NULL,
          answered_by          BIGINT UNSIGNED NULL,
          answered_at          DATETIME NULL,
          details              JSON NOT NULL,
          student_id           BIGINT UNSIGNED NULL,
          created_by           BIGINT UNSIGNED NOT NULL,
          {_TIMES},
          PRIMARY KEY (id),
          UNIQUE KEY uq_applicants_student (student_id),
          KEY ix_applicants_status (status, next_call),
          KEY ix_applicants_phone (phone_key),
          CONSTRAINT fk_applicants_program FOREIGN KEY (program_id) REFERENCES programs (id),
          CONSTRAINT fk_applicants_session FOREIGN KEY (academic_session_id) REFERENCES academic_sessions (id),
          CONSTRAINT fk_applicants_answered_by FOREIGN KEY (answered_by) REFERENCES users (id),
          CONSTRAINT fk_applicants_student FOREIGN KEY (student_id) REFERENCES users (id),
          CONSTRAINT fk_applicants_created_by FOREIGN KEY (created_by) REFERENCES users (id)
        ) {_END}
    """)
    op.execute(f"""
        CREATE TABLE applicant_notes (
          id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          applicant_id  BIGINT UNSIGNED NOT NULL,
          body          VARCHAR(1000) NOT NULL,
          written_by    BIGINT UNSIGNED NOT NULL,
          written_at    DATETIME NOT NULL,
          {_TIMES},
          PRIMARY KEY (id),
          KEY ix_applicant_notes_applicant (applicant_id),
          CONSTRAINT fk_applicant_notes_applicant FOREIGN KEY (applicant_id) REFERENCES applicants (id) ON DELETE CASCADE,
          CONSTRAINT fk_applicant_notes_written_by FOREIGN KEY (written_by) REFERENCES users (id)
        ) {_END}
    """)
    op.execute(f"""
        CREATE TABLE applicant_documents (
          id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          applicant_id  BIGINT UNSIGNED NOT NULL,
          kind_id       BIGINT UNSIGNED NOT NULL,
          file_id       BIGINT UNSIGNED NULL,
          is_right      TINYINT(1) NOT NULL DEFAULT 0,
          checked_by    BIGINT UNSIGNED NULL,
          checked_at    DATETIME NULL,
          removed_at    DATETIME NULL,
          {_TIMES},
          PRIMARY KEY (id),
          KEY ix_applicant_documents_applicant (applicant_id),
          CONSTRAINT fk_applicant_documents_applicant FOREIGN KEY (applicant_id) REFERENCES applicants (id),
          CONSTRAINT fk_applicant_documents_kind FOREIGN KEY (kind_id) REFERENCES document_kinds (id),
          CONSTRAINT fk_applicant_documents_file FOREIGN KEY (file_id) REFERENCES files (id) ON DELETE SET NULL,
          CONSTRAINT fk_applicant_documents_checked_by FOREIGN KEY (checked_by) REFERENCES users (id)
        ) {_END}
    """)
    op.execute(f"""
        CREATE TABLE student_logins (
          id              BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          student_id      BIGINT UNSIGNED NOT NULL,
          came_back       TINYINT(1) NOT NULL DEFAULT 0,
          reason          VARCHAR(500) NULL,
          old_section_id  BIGINT UNSIGNED NULL,
          placed_by       BIGINT UNSIGNED NULL,
          placed_at       DATETIME NULL,
          joined_classes  JSON NULL,
          accounts_by     BIGINT UNSIGNED NULL,
          accounts_at     DATETIME NULL,
          made_by         BIGINT UNSIGNED NULL,
          made_at         DATETIME NULL,
          {_TIMES},
          PRIMARY KEY (id),
          KEY ix_student_logins_student (student_id),
          CONSTRAINT fk_student_logins_student FOREIGN KEY (student_id) REFERENCES users (id),
          CONSTRAINT fk_student_logins_section FOREIGN KEY (old_section_id) REFERENCES sections (id),
          CONSTRAINT fk_student_logins_placed_by FOREIGN KEY (placed_by) REFERENCES users (id),
          CONSTRAINT fk_student_logins_accounts_by FOREIGN KEY (accounts_by) REFERENCES users (id),
          CONSTRAINT fk_student_logins_made_by FOREIGN KEY (made_by) REFERENCES users (id)
        ) {_END}
    """)
    op.execute("ALTER TABLE sections ADD COLUMN seats INT NULL AFTER batch_year")
    op.execute("ALTER TABLE users MODIFY login_id VARCHAR(50) NULL")
    op.execute("ALTER TABLE student_profiles MODIFY student_no VARCHAR(50) NULL, "
               "ADD COLUMN no_login TINYINT(1) NOT NULL DEFAULT 0 AFTER study_status")


def downgrade() -> None:
    op.execute("UPDATE student_profiles SET student_no = CONCAT('no-id-', user_id) WHERE student_no IS NULL")
    op.execute("UPDATE users SET login_id = CONCAT('no-id-', id) WHERE login_id IS NULL")
    op.execute("ALTER TABLE student_profiles DROP COLUMN no_login, MODIFY student_no VARCHAR(50) NOT NULL")
    op.execute("ALTER TABLE users MODIFY login_id VARCHAR(50) NOT NULL")
    op.execute("ALTER TABLE sections DROP COLUMN seats")
    for table in ("student_logins", "applicant_documents", "applicant_notes", "applicants", "document_kinds"):
        op.execute(f"DROP TABLE {table}")

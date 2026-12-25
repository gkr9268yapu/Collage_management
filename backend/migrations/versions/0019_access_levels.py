"""Access levels (Stage 11a): which levels each person of the college has.

- users.role gets the value `staff`: a person of the college who is not admin, teacher or student
- users.job_title: the position of such a person (a teacher's position is teacher_profiles.designation)
- user_levels: founder, management, admin, HR, ... One person can have several
- management_rights: what each person in management may see and decide
- program_heads: the one program of a head of program, and what they may change there
- setting requests_answered_by: who answers requests (works from Stage 12b)

Everybody who is an admin today gets the level admin, so their login keeps working.

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-25
"""
from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE users MODIFY role ENUM('admin','teacher','student','staff') NOT NULL, "
               "ADD COLUMN job_title VARCHAR(100) NULL AFTER full_name")
    op.execute("""
        CREATE TABLE user_levels (
          user_id    BIGINT UNSIGNED NOT NULL,
          level      VARCHAR(20) NOT NULL,
          given_by   BIGINT UNSIGNED NULL,
          given_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY (user_id, level),
          KEY ix_user_levels_level (level),
          CONSTRAINT fk_user_levels_user  FOREIGN KEY (user_id)  REFERENCES users (id) ON DELETE CASCADE,
          CONSTRAINT fk_user_levels_giver FOREIGN KEY (given_by) REFERENCES users (id),
          CONSTRAINT ck_user_levels_level CHECK (level IN ('founder','management','admin','head','numbers',
            'records','inquiry','admission','enrollment','reception','hr'))
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
    """)
    op.execute("""
        CREATE TABLE management_rights (
          user_id    BIGINT UNSIGNED NOT NULL,
          right_key  VARCHAR(30) NOT NULL,
          PRIMARY KEY (user_id, right_key),
          CONSTRAINT fk_management_rights_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
          CONSTRAINT ck_management_rights_key CHECK (right_key IN ('see_reports','see_students','see_employees',
            'see_salaries','see_ratings','decide_leave','decide_section','decide_salaries','decide_access'))
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
    """)
    op.execute("""
        CREATE TABLE program_heads (
          user_id      BIGINT UNSIGNED NOT NULL,
          program_id   BIGINT UNSIGNED NOT NULL,
          may_see      BOOLEAN NOT NULL DEFAULT FALSE,
          may_correct  BOOLEAN NOT NULL DEFAULT FALSE,
          may_teachers BOOLEAN NOT NULL DEFAULT FALSE,
          may_move     BOOLEAN NOT NULL DEFAULT FALSE,
          PRIMARY KEY (user_id),
          CONSTRAINT fk_program_heads_user    FOREIGN KEY (user_id)    REFERENCES users (id) ON DELETE CASCADE,
          CONSTRAINT fk_program_heads_program FOREIGN KEY (program_id) REFERENCES programs (id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci
    """)
    op.execute("INSERT INTO user_levels (user_id, level) SELECT id, 'admin' FROM users WHERE role = 'admin'")
    op.execute("INSERT INTO settings (setting_key, setting_value, description) VALUES ('requests_answered_by', "
               "'both', 'Who answers requests: both (founder and management) or management')")


def downgrade() -> None:
    bind = op.get_bind()
    if bind.exec_driver_sql("SELECT COUNT(*) FROM users WHERE role = 'staff'").scalar():
        raise RuntimeError("Some logins have the role staff, which the older version does not know. Nothing was changed.")
    op.execute("DELETE FROM settings WHERE setting_key = 'requests_answered_by'")
    op.execute("DROP TABLE program_heads")
    op.execute("DROP TABLE management_rights")
    op.execute("DROP TABLE user_levels")
    op.execute("ALTER TABLE users DROP COLUMN job_title, MODIFY role ENUM('admin','teacher','student') NOT NULL")

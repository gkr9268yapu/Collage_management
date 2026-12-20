"""Grades (Stage 5b).

- grade_scale: this college's letter grades (the admin can change them).
    90-100 A 4.00, 80-89 B 3.00, 70-79 C 2.00, 60-69 D 1.00, 0-59 F 0.00
- submissions.outside_app: a mark the teacher typed for work sent outside the app
  (e.g. WhatsApp). No late penalty is cut from it.

The mark parts of each subject already have their tables from Stage 1
(grade_components, component_marks). Attendance is always a part (100% = 68, from settings)
and is not stored there.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-17
"""
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE grade_scale (
          id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          letter      VARCHAR(5) NOT NULL,
          min_percent DECIMAL(5,2) NOT NULL,      -- from this percent up to the next letter
          points      DECIMAL(3,2) NOT NULL,      -- grade point (A = 4.00)
          description VARCHAR(255) NULL,
          created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          updated_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
          PRIMARY KEY (id),
          UNIQUE KEY uq_grade_scale_letter (letter),
          UNIQUE KEY uq_grade_scale_min (min_percent),
          CONSTRAINT ck_grade_scale_min CHECK (min_percent >= 0 AND min_percent <= 100),
          CONSTRAINT ck_grade_scale_points CHECK (points >= 0)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    op.execute("""
        INSERT INTO grade_scale (letter, min_percent, points, description) VALUES
        ('A', 90, 4.00, 'The student exceeded expectations; worked above what is required.'),
        ('B', 80, 3.00, 'The student met all expectations as specified for the class very well.'),
        ('C', 70, 2.00, 'The student met minimum class requirements satisfactorily.'),
        ('D', 60, 1.00, 'The student met minimum requirements poorly.'),
        ('F', 0, 0.00, 'The student failed to meet minimum requirements.')
    """)
    op.execute("ALTER TABLE submissions ADD COLUMN outside_app TINYINT(1) NOT NULL DEFAULT 0 AFTER answer_text")


def downgrade() -> None:
    op.execute("ALTER TABLE submissions DROP COLUMN outside_app")
    op.execute("DROP TABLE grade_scale")

"""The work of teachers in the change history, and corrections that stay (Stage 11c).

- change_log.class_offering_id: set when a change is the work of one class (attendance, marks). Empty = the office.
- corrected_by: the admin, or the head of program, who set this value last. A teacher can't change it any more
  (rule 1.27). Empty = the teacher of the class set it.

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-26
"""
from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None

CORRECTED = ("attendance_records", "component_marks", "submissions")


def upgrade() -> None:
    op.execute("""
        ALTER TABLE change_log
          ADD COLUMN class_offering_id BIGINT UNSIGNED NULL AFTER kind,
          ADD KEY ix_change_log_class (class_offering_id, id)
    """)
    for table in CORRECTED:
        op.execute(f"""
            ALTER TABLE {table}
              ADD COLUMN corrected_by BIGINT UNSIGNED NULL,
              ADD CONSTRAINT fk_{table}_corrected_by FOREIGN KEY (corrected_by) REFERENCES users (id)
        """)


def downgrade() -> None:
    for table in CORRECTED:
        op.execute(f"ALTER TABLE {table} DROP FOREIGN KEY fk_{table}_corrected_by, DROP COLUMN corrected_by")
    op.execute("ALTER TABLE change_log DROP KEY ix_change_log_class, DROP COLUMN class_offering_id")

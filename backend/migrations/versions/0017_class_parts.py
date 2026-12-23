"""Extra parts of one class's total (e.g. Class participation in section A only).
class_offering_id empty = a part of the subject, in every class, as before.
Two sections may use the same name, so the name must be unique per subject AND class.

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-23
"""
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE grade_components
          ADD COLUMN class_offering_id BIGINT UNSIGNED NULL AFTER subject_id,
          ADD KEY ix_grade_components_class (class_offering_id),
          ADD CONSTRAINT fk_grade_components_class FOREIGN KEY (class_offering_id)
            REFERENCES class_offerings (id) ON DELETE CASCADE,
          DROP INDEX uq_grade_components_name,
          ADD UNIQUE KEY uq_grade_components_name (subject_id, (IFNULL(class_offering_id, 0)), name)
    """)


def downgrade() -> None:
    op.execute("DELETE m FROM component_marks m JOIN grade_components c ON c.id = m.component_id "
               "WHERE c.class_offering_id IS NOT NULL")
    op.execute("DELETE FROM grade_components WHERE class_offering_id IS NOT NULL")
    op.execute("""
        ALTER TABLE grade_components
          DROP FOREIGN KEY fk_grade_components_class,
          DROP INDEX uq_grade_components_name,
          ADD UNIQUE KEY uq_grade_components_name (subject_id, name),
          DROP INDEX ix_grade_components_class,
          DROP COLUMN class_offering_id
    """)

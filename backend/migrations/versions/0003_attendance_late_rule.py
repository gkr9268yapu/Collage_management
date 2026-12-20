"""Attendance rule of this college (decided in Stage 4):

- LP (late present) counts as present  -> lp_weight = 1
- 3 LPs on back-to-back class days count as 1 absent -> new setting late_streak_absent = 3
  (0 turns this off, so other colleges can use plain lp_weight instead)

Only the default values change; an admin can still edit both in Settings.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-16
"""
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "UPDATE settings SET setting_value = '1', "
        "description = 'How much a Late Present (LP) counts compared to Present (P = 1)' "
        "WHERE setting_key = 'lp_weight' AND setting_value = '0.5'"
    )
    op.execute(
        "INSERT IGNORE INTO settings (setting_key, setting_value, description) VALUES "
        "('late_streak_absent', '3', "
        "'This many LPs on back-to-back class days count as 1 absent (0 = off)')"
    )


def downgrade() -> None:
    op.execute("DELETE FROM settings WHERE setting_key = 'late_streak_absent'")
    op.execute("UPDATE settings SET setting_value = '0.5' WHERE setting_key = 'lp_weight' AND setting_value = '1'")

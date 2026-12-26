"""All details the college keeps about a student (Stage 12a). Every one may be empty.

guardian_name and guardian_phone (emergency contact 1), address (first line of the present address) and
date_of_birth were there before and stay as they are. The list with the names: app/core/student_fields.py.

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-26
"""
from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None

COLUMNS = (
    "title VARCHAR(20)",
    "first_name VARCHAR(50)",
    "middle_name VARCHAR(45)",
    "last_name VARCHAR(50)",
    "preferred_name VARCHAR(100)",
    "gender VARCHAR(10)",
    "national_id VARCHAR(50)",
    "ethnic_group VARCHAR(80)",
    "college_location VARCHAR(100)",
    "mobile_phone VARCHAR(30)",
    "mobile_country VARCHAR(80)",
    "work_phone VARCHAR(30)",
    "second_email VARCHAR(190)",
    "address_line2 VARCHAR(150)",
    "address_city VARCHAR(80)",
    "address_district VARCHAR(80)",
    "address_province VARCHAR(80)",
    "address_country VARCHAR(80)",
    "address_postal_code VARCHAR(20)",
    "permanent_address VARCHAR(255)",
    "permanent_line2 VARCHAR(150)",
    "permanent_city VARCHAR(80)",
    "permanent_district VARCHAR(80)",
    "permanent_province VARCHAR(80)",
    "permanent_country VARCHAR(80)",
    "permanent_postal_code VARCHAR(20)",
    "contact1_relationship VARCHAR(60)",
    "contact1_phone2 VARCHAR(30)",
    "contact1_address VARCHAR(255)",
    "contact1_line2 VARCHAR(150)",
    "contact1_city VARCHAR(80)",
    "contact1_province VARCHAR(80)",
    "contact1_country VARCHAR(80)",
    "contact1_postal_code VARCHAR(20)",
    "contact2_name VARCHAR(150)",
    "contact2_relationship VARCHAR(60)",
    "contact2_phone VARCHAR(30)",
    "contact2_phone2 VARCHAR(30)",
    "contact2_address VARCHAR(255)",
    "contact2_line2 VARCHAR(150)",
    "contact2_city VARCHAR(80)",
    "contact2_province VARCHAR(80)",
    "contact2_country VARCHAR(80)",
    "contact2_postal_code VARCHAR(20)",
    "enrollment_term VARCHAR(50)",
    "enrollment_year SMALLINT UNSIGNED",
    "ea_signed_on DATE",
    "enrolled_address VARCHAR(255)",
    "enrolled_line2 VARCHAR(150)",
    "enrolled_city VARCHAR(80)",
    "enrolled_district VARCHAR(80)",
    "enrolled_province VARCHAR(80)",
    "enrolled_country VARCHAR(80)",
    "enrolled_postal_code VARCHAR(20)",
    "agent VARCHAR(3)",
    "came_source VARCHAR(100)",
    "came_other_source VARCHAR(100)",
    "referred_by VARCHAR(150)",
    "sevis_id VARCHAR(30)",
    "military_status VARCHAR(60)",
    "military_branch VARCHAR(60)",
)


def upgrade() -> None:
    op.execute("ALTER TABLE student_profiles " + ", ".join(f"ADD COLUMN {c} NULL" for c in COLUMNS))


def downgrade() -> None:
    op.execute("ALTER TABLE student_profiles " + ", ".join(f"DROP COLUMN {c.split()[0]}" for c in COLUMNS))

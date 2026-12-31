"""Employees and their leave (Stage 16).

- departments: the short list of the college.
- employees: what the college knows about a person who works there. A person without a row has no details yet, so
  nothing had to be filled in for the teachers and office people who were there before.
- employee_leaves: one leave with its reason, the check of HR and the answer.
- employee_leave_days: the days as they were decided. Paid, sick and with deduction can be in one leave (rule 6.6), and
  a refused leave can have days with deduction (rule 4.14).
- class_changes.leave_id: the substitute was chosen because of this leave, so the class goes back when it is refused.

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-31
"""
from alembic import op

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None

_TIMES = """created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          updated_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"""
_END = "ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci"
_KIND = "ENUM('paid','sick','unpaid')"
_SETTINGS = (
    ("paid_leave_days", "12", "Paid leave days a year of a full-time employee"),
    ("sick_leave_days", "0", "Paid sick days a year, counted apart. 0 = they are part of the paid leave days"),
    ("leave_year_month", "1", "The leave year begins in this month (1 to 12)"),
    ("leave_year_day", "1", "The leave year begins on this day of the month"),
    ("half_day_hour", "13", "The second half of a day begins at this hour"),
)


def upgrade() -> None:
    op.execute(f"""
        CREATE TABLE departments (
          id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          name        VARCHAR(80) NOT NULL,
          is_active   TINYINT(1) NOT NULL DEFAULT 1,
          sort_order  INT NOT NULL DEFAULT 0,
          {_TIMES},
          PRIMARY KEY (id),
          UNIQUE KEY uq_departments_name (name)
        ) {_END}
    """)
    op.execute(f"""
        CREATE TABLE employees (
          user_id               BIGINT UNSIGNED NOT NULL,
          department_id         BIGINT UNSIGNED NULL,
          gender                VARCHAR(10) NULL,
          date_of_birth         DATE NULL,
          address               VARCHAR(255) NULL,
          contact_name          VARCHAR(150) NULL,
          contact_relationship  VARCHAR(60) NULL,
          contact_phone         VARCHAR(30) NULL,
          national_id           VARCHAR(50) NULL,
          pan                   VARCHAR(20) NULL,
          part_time             TINYINT(1) NULL,
          weekdays              VARCHAR(20) NULL,
          first_day             DATE NULL,
          paid_days             DECIMAL(4,1) NULL,
          last_day              DATE NULL,
          left_reason           VARCHAR(500) NULL,
          {_TIMES},
          PRIMARY KEY (user_id),
          KEY ix_employees_department (department_id),
          CONSTRAINT fk_employees_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
          CONSTRAINT fk_employees_department FOREIGN KEY (department_id) REFERENCES departments (id)
        ) {_END}
    """)
    op.execute(f"""
        CREATE TABLE employee_leaves (
          id              BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          employee_id     BIGINT UNSIGNED NOT NULL,
          status          ENUM('waiting','sent','approved','refused','taken_back') NOT NULL DEFAULT 'waiting',
          asked_kind      {_KIND} NULL,
          kind            {_KIND} NULL,
          first_day       DATE NOT NULL,
          last_day        DATE NOT NULL,
          part            ENUM('day','first','second') NOT NULL DEFAULT 'day',
          reason          VARCHAR(1000) NOT NULL,
          sent_late       TINYINT(1) NOT NULL DEFAULT 0,
          asked_by        BIGINT UNSIGNED NULL,
          extra_reason    VARCHAR(500) NULL,
          note            VARCHAR(500) NULL,
          checked_by      BIGINT UNSIGNED NULL,
          checked_at      DATETIME NULL,
          answer          VARCHAR(500) NULL,
          answered_by     BIGINT UNSIGNED NULL,
          answered_level  VARCHAR(20) NULL,
          answered_at     DATETIME NULL,
          admin_told_at   DATETIME NULL,
          reminded_at     DATETIME NULL,
          {_TIMES},
          PRIMARY KEY (id),
          KEY ix_employee_leaves_employee (employee_id, first_day),
          KEY ix_employee_leaves_status (status, first_day),
          CONSTRAINT fk_employee_leaves_employee FOREIGN KEY (employee_id) REFERENCES users (id),
          CONSTRAINT fk_employee_leaves_asked_by FOREIGN KEY (asked_by) REFERENCES users (id),
          CONSTRAINT fk_employee_leaves_checked_by FOREIGN KEY (checked_by) REFERENCES users (id),
          CONSTRAINT fk_employee_leaves_answered_by FOREIGN KEY (answered_by) REFERENCES users (id),
          CONSTRAINT ck_employee_leaves_days CHECK (first_day <= last_day),
          CONSTRAINT ck_employee_leaves_half CHECK (part = 'day' OR first_day = last_day)
        ) {_END}
    """)
    op.execute(f"""
        CREATE TABLE employee_leave_days (
          leave_id  BIGINT UNSIGNED NOT NULL,
          day       DATE NOT NULL,
          kind      {_KIND} NOT NULL,
          amount    DECIMAL(2,1) NOT NULL,
          PRIMARY KEY (leave_id, day, kind),
          KEY ix_employee_leave_days_day (day),
          CONSTRAINT fk_employee_leave_days_leave FOREIGN KEY (leave_id) REFERENCES employee_leaves (id) ON DELETE CASCADE,
          CONSTRAINT ck_employee_leave_days_amount CHECK (amount IN (0.5, 1.0))
        ) {_END}
    """)
    op.execute("""
        ALTER TABLE class_changes
          ADD COLUMN leave_id BIGINT UNSIGNED NULL AFTER teacher_id,
          ADD CONSTRAINT fk_class_changes_leave FOREIGN KEY (leave_id) REFERENCES employee_leaves (id)
    """)
    for key, value, text in _SETTINGS:
        op.execute(f"INSERT INTO settings (setting_key, setting_value, description) VALUES ('{key}', '{value}', '{text}')")


def downgrade() -> None:
    op.execute("DELETE FROM settings WHERE setting_key IN (" + ", ".join(f"'{key}'" for key, *_ in _SETTINGS) + ")")
    op.execute("ALTER TABLE class_changes DROP FOREIGN KEY fk_class_changes_leave, DROP COLUMN leave_id")
    for table in ("employee_leave_days", "employee_leaves", "employees", "departments"):
        op.execute(f"DROP TABLE {table}")

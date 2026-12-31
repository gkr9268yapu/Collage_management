"""Arrival times by QR code (Stage 17).

- qr_screens: a tablet at a door that shows the changing code. Its link works once; after that only this tablet has the key.
- staff_scans: every scan as it happened. Nobody changes or deletes one.
- staff_phones: the phone that a person usually scans with.
- staff_days: the arrival and leaving time of one day. It starts with the scans, and HR can correct it. The work hours of
  that day are kept with it, so another setting later does not make an old day late.
- time_requests: "I forgot to scan", sent by the employee.
- classes_taught: HR confirmed that a class without attendance was taught (rule 7.9).
Times are the clock of the college, not UTC.

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-31
"""
from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None

_TIMES = """created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          updated_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"""
_END = "ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci"
_SETTINGS = (
    ("work_start", "10:00", "The work of employees begins, when a person has no own hours"),
    ("work_end", "17:00", "The work of employees ends, when a person has no own hours"),
    ("late_minutes", "10", "An employee who comes at most this many minutes later is on time"),
    ("scan_reminder_minutes", "10", "Minutes after the start of the class until the teacher is reminded to scan"),
)


def upgrade() -> None:
    op.execute("""
        ALTER TABLE employees
          ADD COLUMN work_start TIME NULL AFTER weekdays,
          ADD COLUMN work_end   TIME NULL AFTER work_start,
          ADD CONSTRAINT ck_employees_hours CHECK ((work_start IS NULL) = (work_end IS NULL))
    """)
    op.execute(f"""
        CREATE TABLE qr_screens (
          id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          name          VARCHAR(80) NOT NULL,
          is_active     TINYINT(1) NOT NULL DEFAULT 1,
          link_hash     CHAR(64) NULL,
          key_hash      CHAR(64) NULL,
          opened_at     DATETIME NULL,
          last_seen_at  DATETIME NULL,
          last_ip       VARCHAR(45) NULL,
          {_TIMES},
          PRIMARY KEY (id),
          UNIQUE KEY uq_qr_screens_name (name),
          UNIQUE KEY uq_qr_screens_link (link_hash),
          UNIQUE KEY uq_qr_screens_key (key_hash)
        ) {_END}
    """)
    op.execute(f"""
        CREATE TABLE staff_scans (
          id           BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          user_id      BIGINT UNSIGNED NOT NULL,
          day          DATE NOT NULL,
          at           DATETIME NOT NULL,
          screen_id    BIGINT UNSIGNED NOT NULL,
          phone_hash   CHAR(64) NOT NULL,
          phone_name   VARCHAR(100) NOT NULL,
          other_phone  TINYINT(1) NOT NULL DEFAULT 0,
          PRIMARY KEY (id),
          KEY ix_staff_scans_user (user_id, day),
          KEY ix_staff_scans_phone (phone_hash, at),
          KEY ix_staff_scans_day (day),
          CONSTRAINT fk_staff_scans_user FOREIGN KEY (user_id) REFERENCES users (id),
          CONSTRAINT fk_staff_scans_screen FOREIGN KEY (screen_id) REFERENCES qr_screens (id)
        ) {_END}
    """)
    op.execute(f"""
        CREATE TABLE staff_phones (
          user_id     BIGINT UNSIGNED NOT NULL,
          phone_hash  CHAR(64) NOT NULL,
          name        VARCHAR(100) NOT NULL,
          since       DATE NOT NULL,
          PRIMARY KEY (user_id),
          CONSTRAINT fk_staff_phones_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        ) {_END}
    """)
    op.execute(f"""
        CREATE TABLE time_requests (
          id           BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          user_id      BIGINT UNSIGNED NOT NULL,
          day          DATE NOT NULL,
          arrived_at   DATETIME NOT NULL,
          left_at      DATETIME NULL,
          reason       VARCHAR(500) NOT NULL,
          status       ENUM('waiting','done','refused','taken_back') NOT NULL DEFAULT 'waiting',
          answer       VARCHAR(500) NULL,
          answered_by  BIGINT UNSIGNED NULL,
          answered_at  DATETIME NULL,
          {_TIMES},
          PRIMARY KEY (id),
          KEY ix_time_requests_user (user_id, day),
          KEY ix_time_requests_status (status, day),
          CONSTRAINT fk_time_requests_user FOREIGN KEY (user_id) REFERENCES users (id),
          CONSTRAINT fk_time_requests_answered_by FOREIGN KEY (answered_by) REFERENCES users (id)
        ) {_END}
    """)
    op.execute(f"""
        CREATE TABLE staff_days (
          user_id      BIGINT UNSIGNED NOT NULL,
          day          DATE NOT NULL,
          arrived_at   DATETIME NULL,
          left_at      DATETIME NULL,
          absent       TINYINT(1) NOT NULL DEFAULT 0,
          reason       VARCHAR(500) NULL,
          typed_by     BIGINT UNSIGNED NULL,
          typed_at     DATETIME NULL,
          request_id   BIGINT UNSIGNED NULL,
          work_start   TIME NULL,
          work_end     TIME NULL,
          allowed      INT NOT NULL DEFAULT 0,
          reminded_at  DATETIME NULL,
          hr_told_at   DATETIME NULL,
          {_TIMES},
          PRIMARY KEY (user_id, day),
          KEY ix_staff_days_day (day),
          CONSTRAINT fk_staff_days_user FOREIGN KEY (user_id) REFERENCES users (id),
          CONSTRAINT fk_staff_days_typed_by FOREIGN KEY (typed_by) REFERENCES users (id),
          CONSTRAINT fk_staff_days_request FOREIGN KEY (request_id) REFERENCES time_requests (id),
          CONSTRAINT ck_staff_days_absent CHECK (absent = 0 OR (arrived_at IS NULL AND left_at IS NULL)),
          CONSTRAINT ck_staff_days_order CHECK (left_at IS NULL OR arrived_at < left_at)
        ) {_END}
    """)
    op.execute(f"""
        CREATE TABLE classes_taught (
          class_offering_id  BIGINT UNSIGNED NOT NULL,
          for_day            DATE NOT NULL,
          teacher_id         BIGINT UNSIGNED NOT NULL,
          reason             VARCHAR(500) NOT NULL,
          confirmed_by       BIGINT UNSIGNED NOT NULL,
          confirmed_at       DATETIME NOT NULL,
          PRIMARY KEY (class_offering_id, for_day),
          CONSTRAINT fk_classes_taught_offering FOREIGN KEY (class_offering_id) REFERENCES class_offerings (id) ON DELETE CASCADE,
          CONSTRAINT fk_classes_taught_teacher FOREIGN KEY (teacher_id) REFERENCES users (id),
          CONSTRAINT fk_classes_taught_confirmed_by FOREIGN KEY (confirmed_by) REFERENCES users (id)
        ) {_END}
    """)
    for key, value, text in _SETTINGS:
        op.execute(f"INSERT INTO settings (setting_key, setting_value, description) VALUES ('{key}', '{value}', '{text}')")


def downgrade() -> None:
    keys = [key for key, *_ in _SETTINGS] + ["college_networks"]
    op.execute("DELETE FROM settings WHERE setting_key IN (" + ", ".join(f"'{key}'" for key in keys) + ")")
    for table in ("classes_taught", "staff_days", "time_requests", "staff_phones", "staff_scans", "qr_screens"):
        op.execute(f"DROP TABLE {table}")
    op.execute("ALTER TABLE employees DROP CHECK ck_employees_hours, DROP COLUMN work_start, DROP COLUMN work_end")

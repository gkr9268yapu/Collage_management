"""Timetable, class control and substitute teachers (Stage 15).

- class_hours: the fixed list of the college, like "Day, 10:30 to 11:30".
- class_times: when and where a class meets. weekday 0 = every class day; another row for one weekday that is different.
- class_actions: one decision of the page Class control (move, cancel, another teacher), with its reason.
- class_changes: what that decision means for one class on one day. `day` is the class day of the timetable, and
  `to_day` the day when the class really takes place (empty = not chosen yet). A class day has at most one open
  move or cancel, and at most one open substitute.
- attendance_sheets.for_day: the class day of the timetable that this attendance belongs to. So a class that moved to a
  day with another class of the same subject has its own attendance there.

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-30
"""
from alembic import op

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None

_TIMES = """created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          updated_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"""
_END = "ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci"
_KIND = "ENUM('move','cancel','substitute') NOT NULL"


def upgrade() -> None:
    op.execute(f"""
        CREATE TABLE class_hours (
          id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          shift       VARCHAR(40) NOT NULL,
          start_time  TIME NOT NULL,
          end_time    TIME NOT NULL,
          is_active   TINYINT(1) NOT NULL DEFAULT 1,
          {_TIMES},
          PRIMARY KEY (id)
        ) {_END}
    """)
    op.execute(f"""
        CREATE TABLE class_times (
          id                 BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          class_offering_id  BIGINT UNSIGNED NOT NULL,
          weekday            TINYINT NOT NULL DEFAULT 0,
          hour_id            BIGINT UNSIGNED NULL,
          start_time         TIME NULL,
          end_time           TIME NULL,
          room               VARCHAR(40) NULL,
          {_TIMES},
          PRIMARY KEY (id),
          UNIQUE KEY uq_class_times_day (class_offering_id, weekday),
          CONSTRAINT fk_class_times_offering FOREIGN KEY (class_offering_id) REFERENCES class_offerings (id) ON DELETE CASCADE,
          CONSTRAINT fk_class_times_hour FOREIGN KEY (hour_id) REFERENCES class_hours (id),
          CONSTRAINT ck_class_times_time CHECK (hour_id IS NOT NULL OR (start_time IS NOT NULL AND end_time IS NOT NULL))
        ) {_END}
    """)
    op.execute(f"""
        CREATE TABLE class_actions (
          id        BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          kind      {_KIND},
          day       DATE NOT NULL,
          reason    VARCHAR(300) NULL,
          warned    TINYINT(1) NOT NULL DEFAULT 0,
          made_by   BIGINT UNSIGNED NOT NULL,
          made_at   DATETIME NOT NULL,
          {_TIMES},
          PRIMARY KEY (id),
          CONSTRAINT fk_class_actions_made_by FOREIGN KEY (made_by) REFERENCES users (id)
        ) {_END}
    """)
    op.execute(f"""
        CREATE TABLE class_changes (
          id                 BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          action_id          BIGINT UNSIGNED NOT NULL,
          class_offering_id  BIGINT UNSIGNED NOT NULL,
          day                DATE NOT NULL,
          kind               {_KIND},
          to_day             DATE NULL,
          start_time         TIME NULL,
          end_time           TIME NULL,
          room               VARCHAR(40) NULL,
          teacher_id         BIGINT UNSIGNED NULL,
          ended_at           DATETIME NULL,
          ended_by           BIGINT UNSIGNED NULL,
          end_reason         VARCHAR(300) NULL,
          open_key           CHAR(1) GENERATED ALWAYS AS (IF(ended_at IS NULL, IF(kind = 'substitute', 's', 't'), NULL)) STORED,
          {_TIMES},
          PRIMARY KEY (id),
          UNIQUE KEY uq_class_changes_open (class_offering_id, day, open_key),
          KEY ix_class_changes_to_day (to_day),
          KEY ix_class_changes_day (day),
          CONSTRAINT fk_class_changes_action FOREIGN KEY (action_id) REFERENCES class_actions (id),
          CONSTRAINT fk_class_changes_offering FOREIGN KEY (class_offering_id) REFERENCES class_offerings (id) ON DELETE CASCADE,
          CONSTRAINT fk_class_changes_teacher FOREIGN KEY (teacher_id) REFERENCES users (id),
          CONSTRAINT fk_class_changes_ended_by FOREIGN KEY (ended_by) REFERENCES users (id)
        ) {_END}
    """)
    op.execute("ALTER TABLE attendance_sheets ADD COLUMN for_day DATE NULL AFTER sheet_date")
    # updated_at is the time shown under "Saved by": it must stay as it is
    op.execute("UPDATE attendance_sheets SET for_day = sheet_date, updated_at = updated_at")
    op.execute("ALTER TABLE attendance_sheets MODIFY for_day DATE NOT NULL, "
               "ADD UNIQUE KEY uq_attendance_sheets_class (class_offering_id, for_day, sheet_date)")
    op.execute("ALTER TABLE attendance_sheets DROP INDEX uq_attendance_sheets_day, "
               "ADD KEY ix_attendance_sheets_day (class_offering_id, sheet_date)")


def downgrade() -> None:
    op.execute("ALTER TABLE attendance_sheets ADD UNIQUE KEY uq_attendance_sheets_day (class_offering_id, sheet_date), "
               "DROP INDEX ix_attendance_sheets_day, DROP INDEX uq_attendance_sheets_class, DROP COLUMN for_day")
    for table in ("class_changes", "class_actions", "class_times", "class_hours"):
        op.execute(f"DROP TABLE {table}")

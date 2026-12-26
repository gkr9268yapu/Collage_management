"""Safe login: known devices, a code by email on a new device, backup codes (Stage 11d, rule 1.25).

- login_devices: a phone or browser where somebody logged in. It is known by a long random key that only this device
  has; here is only its hash. trusted_until: until then the password is enough (only for people who need a code).
- login_codes: a code that was sent and is not used yet, for a login or for a new email address.
- backup_codes: ten codes on paper, each works once instead of the code by email.
- refresh_tokens.device_id, device_tokens.login_device_id: taking a device out of the list ends its login and its
  notifications.
- users.email_confirmed_at: the person typed a code that was sent to this address.

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-26
"""
from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None

_END = "ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci"


def upgrade() -> None:
    op.execute("ALTER TABLE users ADD COLUMN email_confirmed_at DATETIME NULL AFTER email")
    op.execute(f"""
        CREATE TABLE login_devices (
          id             BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          user_id        BIGINT UNSIGNED NOT NULL,
          key_hash       CHAR(64) NOT NULL,
          name           VARCHAR(100) NOT NULL,
          kind           ENUM('web','app') NOT NULL,
          last_ip        VARCHAR(45) NULL,
          trusted_until  DATETIME NULL,
          created_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          last_used_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY (id),
          UNIQUE KEY uq_login_devices_user_key (user_id, key_hash),
          KEY ix_login_devices_used (last_used_at),
          CONSTRAINT fk_login_devices_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        ) {_END}
    """)
    op.execute(f"""
        CREATE TABLE login_codes (
          id             BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          user_id        BIGINT UNSIGNED NOT NULL,
          purpose        ENUM('login','email') NOT NULL,
          ticket_hash    CHAR(64) NOT NULL,
          key_hash       CHAR(64) NULL,
          device_name    VARCHAR(100) NULL,
          kind           ENUM('web','app') NULL,
          email          VARCHAR(190) NULL,
          code_hash      CHAR(64) NULL,
          old_code_hash  CHAR(64) NULL,
          tries          SMALLINT UNSIGNED NOT NULL DEFAULT 0,
          all_tries      SMALLINT UNSIGNED NOT NULL DEFAULT 0,
          sends          SMALLINT UNSIGNED NOT NULL DEFAULT 0,
          sent_at        DATETIME NULL,
          done_at        DATETIME NULL,
          created_at     DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          PRIMARY KEY (id),
          UNIQUE KEY uq_login_codes_ticket (ticket_hash),
          KEY ix_login_codes_user (user_id, created_at),
          KEY ix_login_codes_created (created_at),
          CONSTRAINT fk_login_codes_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        ) {_END}
    """)
    op.execute(f"""
        CREATE TABLE backup_codes (
          id         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          user_id    BIGINT UNSIGNED NOT NULL,
          code_hash  CHAR(64) NOT NULL,
          used_at    DATETIME NULL,
          PRIMARY KEY (id),
          UNIQUE KEY uq_backup_codes_user_code (user_id, code_hash),
          CONSTRAINT fk_backup_codes_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        ) {_END}
    """)
    op.execute("""
        ALTER TABLE refresh_tokens
          ADD COLUMN device_id BIGINT UNSIGNED NULL AFTER user_id,
          ADD CONSTRAINT fk_refresh_tokens_device FOREIGN KEY (device_id)
            REFERENCES login_devices (id) ON DELETE CASCADE
    """)
    op.execute("""
        ALTER TABLE device_tokens
          ADD COLUMN login_device_id BIGINT UNSIGNED NULL AFTER user_id,
          ADD CONSTRAINT fk_device_tokens_login_device FOREIGN KEY (login_device_id)
            REFERENCES login_devices (id) ON DELETE CASCADE
    """)
    op.execute("INSERT INTO settings (setting_key, setting_value, description) VALUES "
               "('known_device_days', '90', 'Days a device stays known, so that no code is needed there')")


def downgrade() -> None:
    op.execute("DELETE FROM settings WHERE setting_key = 'known_device_days'")
    op.execute("ALTER TABLE device_tokens DROP FOREIGN KEY fk_device_tokens_login_device, DROP COLUMN login_device_id")
    op.execute("ALTER TABLE refresh_tokens DROP FOREIGN KEY fk_refresh_tokens_device, DROP COLUMN device_id")
    op.execute("DROP TABLE backup_codes")
    op.execute("DROP TABLE login_codes")
    op.execute("DROP TABLE login_devices")
    op.execute("ALTER TABLE users DROP COLUMN email_confirmed_at")

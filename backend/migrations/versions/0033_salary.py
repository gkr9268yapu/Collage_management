"""Salary (Stage 18).

- salary_terms: what a person earns, from a month on: for a month, for a class or for a day. Old rows stay.
- salary_rates: of a part-time teacher, another amount for the classes of one subject.
- salary_lines: an allowance, a deduction or the tax; every month, or only for some months.
- salary_accounts: the bank account. Only HR, the founder and the person see it.
- salary_slips: the salary of one person in one month, from the moment HR sent it. Its numbers do not change any more.
- salary_questions: the founder asks HR about a salary, or an employee asks about the own one.

Revision ID: 0033
Revises: 0032
Create Date: 2027-01-02
"""
from alembic import op

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None

_TIMES = """created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
          updated_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"""
_END = "ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci"
_SETTINGS = (
    ("salary_day_divisor", "30", "One day of salary is the monthly salary divided by this number"),
    ("salary_late_days", "3", "So many late days in a month cost something (0 = late days cost nothing)"),
    ("salary_late_cost", "0.5", "What these late days cost, in days of salary"),
    ("salary_absent_cost", "1", "What a day of absence without leave costs, in days of salary"),
)


def upgrade() -> None:
    op.execute(f"""
        CREATE TABLE salary_terms (
          id          BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          user_id     BIGINT UNSIGNED NOT NULL,
          from_month  DATE NOT NULL,
          pay_kind    ENUM('month','class','day') NOT NULL,
          amount      DECIMAL(10,2) NOT NULL,
          {_TIMES},
          PRIMARY KEY (id),
          UNIQUE KEY uq_salary_terms (user_id, from_month),
          CONSTRAINT fk_salary_terms_user FOREIGN KEY (user_id) REFERENCES users (id),
          CONSTRAINT ck_salary_terms CHECK (amount >= 0 AND DAYOFMONTH(from_month) = 1)
        ) {_END}
    """)
    op.execute(f"""
        CREATE TABLE salary_rates (
          term_id     BIGINT UNSIGNED NOT NULL,
          subject_id  BIGINT UNSIGNED NOT NULL,
          amount      DECIMAL(10,2) NOT NULL,
          PRIMARY KEY (term_id, subject_id),
          CONSTRAINT fk_salary_rates_term FOREIGN KEY (term_id) REFERENCES salary_terms (id) ON DELETE CASCADE,
          CONSTRAINT fk_salary_rates_subject FOREIGN KEY (subject_id) REFERENCES subjects (id),
          CONSTRAINT ck_salary_rates CHECK (amount >= 0)
        ) {_END}
    """)
    op.execute(f"""
        CREATE TABLE salary_lines (
          id           BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          user_id      BIGINT UNSIGNED NOT NULL,
          line_kind    ENUM('add','deduct','tax') NOT NULL,
          name         VARCHAR(80) NOT NULL,
          amount       DECIMAL(10,2) NOT NULL,
          first_month  DATE NOT NULL,
          last_month   DATE NULL,
          {_TIMES},
          PRIMARY KEY (id),
          KEY ix_salary_lines_user (user_id, first_month),
          CONSTRAINT fk_salary_lines_user FOREIGN KEY (user_id) REFERENCES users (id),
          CONSTRAINT ck_salary_lines CHECK (amount > 0 AND DAYOFMONTH(first_month) = 1
                                            AND (last_month IS NULL OR (DAYOFMONTH(last_month) = 1 AND last_month >= first_month)))
        ) {_END}
    """)
    op.execute(f"""
        CREATE TABLE salary_accounts (
          user_id         BIGINT UNSIGNED NOT NULL,
          bank            VARCHAR(100) NOT NULL,
          account_name    VARCHAR(150) NOT NULL,
          account_number  VARCHAR(40) NOT NULL,
          {_TIMES},
          PRIMARY KEY (user_id),
          CONSTRAINT fk_salary_accounts_user FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
        ) {_END}
    """)
    op.execute(f"""
        CREATE TABLE salary_slips (
          id            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          user_id       BIGINT UNSIGNED NOT NULL,
          month         DATE NOT NULL,
          status        ENUM('open','asked','sent','agreed','paid') NOT NULL,
          pay_kind      ENUM('month','class','day') NULL,
          pay_amount    DECIMAL(10,2) NULL,
          `lines`       JSON NOT NULL,
          special       JSON NOT NULL,
          basis         JSON NOT NULL,
          account       JSON NULL,
          own           DECIMAL(12,2) NOT NULL DEFAULT 0,
          tax           DECIMAL(12,2) NOT NULL DEFAULT 0,
          total         DECIMAL(12,2) NOT NULL DEFAULT 0,
          carry         DECIMAL(12,2) NOT NULL DEFAULT 0,
          sent_by       BIGINT UNSIGNED NULL,
          sent_at       DATETIME NULL,
          agreed_by     BIGINT UNSIGNED NULL,
          agreed_level  VARCHAR(20) NULL,
          agreed_at     DATETIME NULL,
          paid_on       DATE NULL,
          paid_by       BIGINT UNSIGNED NULL,
          paid_at       DATETIME NULL,
          {_TIMES},
          PRIMARY KEY (id),
          UNIQUE KEY uq_salary_slips (user_id, month),
          KEY ix_salary_slips_month (month, status),
          CONSTRAINT fk_salary_slips_user FOREIGN KEY (user_id) REFERENCES users (id),
          CONSTRAINT fk_salary_slips_sent_by FOREIGN KEY (sent_by) REFERENCES users (id),
          CONSTRAINT fk_salary_slips_agreed_by FOREIGN KEY (agreed_by) REFERENCES users (id),
          CONSTRAINT fk_salary_slips_paid_by FOREIGN KEY (paid_by) REFERENCES users (id),
          CONSTRAINT ck_salary_slips CHECK (total >= 0 AND carry <= 0 AND DAYOFMONTH(month) = 1
                                            AND (status NOT IN ('agreed','paid') OR agreed_by IS NOT NULL)
                                            AND (status <> 'paid' OR (paid_by IS NOT NULL AND paid_on IS NOT NULL)))
        ) {_END}
    """)
    op.execute(f"""
        CREATE TABLE salary_questions (
          id           BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
          slip_id      BIGINT UNSIGNED NOT NULL,
          of_employee  TINYINT(1) NOT NULL,
          question     VARCHAR(500) NOT NULL,
          asked_by     BIGINT UNSIGNED NOT NULL,
          asked_at     DATETIME NOT NULL,
          answer       VARCHAR(500) NULL,
          answered_by  BIGINT UNSIGNED NULL,
          answered_at  DATETIME NULL,
          PRIMARY KEY (id),
          KEY ix_salary_questions_slip (slip_id),
          CONSTRAINT fk_salary_questions_slip FOREIGN KEY (slip_id) REFERENCES salary_slips (id),
          CONSTRAINT fk_salary_questions_asked_by FOREIGN KEY (asked_by) REFERENCES users (id),
          CONSTRAINT fk_salary_questions_answered_by FOREIGN KEY (answered_by) REFERENCES users (id)
        ) {_END}
    """)
    for key, value, text in _SETTINGS:
        op.execute(f"INSERT INTO settings (setting_key, setting_value, description) VALUES ('{key}', '{value}', '{text}')")


def downgrade() -> None:
    op.execute("DELETE FROM settings WHERE setting_key IN (" + ", ".join(f"'{key}'" for key, *_ in _SETTINGS) + ")")
    for table in ("salary_questions", "salary_slips", "salary_accounts", "salary_lines", "salary_rates", "salary_terms"):
        op.execute(f"DROP TABLE {table}")

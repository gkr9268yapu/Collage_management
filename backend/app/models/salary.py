"""Salary (Stage 18). The rules: app/services/salary_calc.py (the numbers) and app/services/salary.py (the steps).
A month is its first day. The system never sends money."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import JSON, BigInteger, Date, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.users import User


class SalaryTerm(TimestampMixin, Base):
    """What a person earns from this month on, until the next row begins."""

    __tablename__ = "salary_terms"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    from_month: Mapped[date] = mapped_column(Date)
    pay_kind: Mapped[str] = mapped_column(String(5))  # month / class (part-time teacher) / day (other part-time people)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))  # 0 = gets no salary here

    rates: Mapped[list[SalaryRate]] = relationship(cascade="all, delete-orphan", lazy="selectin", order_by="SalaryRate.subject_id")


class SalaryRate(Base):
    """A class of this subject is paid with another amount."""

    __tablename__ = "salary_rates"

    term_id: Mapped[int] = mapped_column(ForeignKey("salary_terms.id"), primary_key=True)
    subject_id: Mapped[int] = mapped_column(ForeignKey("subjects.id"), primary_key=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))


class SalaryLine(TimestampMixin, Base):
    __tablename__ = "salary_lines"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    line_kind: Mapped[str] = mapped_column(String(6))  # add / deduct / tax
    name: Mapped[str] = mapped_column(String(80))
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    first_month: Mapped[date] = mapped_column(Date)
    last_month: Mapped[date | None] = mapped_column(Date)  # None = every month from then on


class SalaryAccount(TimestampMixin, Base):
    __tablename__ = "salary_accounts"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), primary_key=True)
    bank: Mapped[str] = mapped_column(String(100))
    account_name: Mapped[str] = mapped_column(String(150))
    account_number: Mapped[str] = mapped_column(String(40))


class SalarySlip(TimestampMixin, Base):
    """One person in one month. No row, or open / asked = the numbers are calculated each time. From sent on they stay."""

    __tablename__ = "salary_slips"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    month: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(6))
    pay_kind: Mapped[str | None] = mapped_column(String(5))
    pay_amount: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    lines: Mapped[list] = mapped_column(JSON, default=list)
    special: Mapped[list] = mapped_column(JSON, default=list)  # what the person who agrees must look at first
    basis: Mapped[dict] = mapped_column(JSON, default=dict)  # the settings of then, and the classes that were paid
    account: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))  # the bank account of then
    own: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)  # this month alone: without corrections of other months
    tax: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)
    carry: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=0)  # below 0: goes to a later month
    sent_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    sent_at: Mapped[datetime | None]
    agreed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    agreed_level: Mapped[str | None] = mapped_column(String(20))  # founder / management: who may take it back
    agreed_at: Mapped[datetime | None]
    paid_on: Mapped[date | None] = mapped_column(Date)
    paid_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    paid_at: Mapped[datetime | None]

    user: Mapped[User] = relationship(lazy="joined", foreign_keys=[user_id])
    questions: Mapped[list[SalaryQuestion]] = relationship(back_populates="slip", lazy="selectin", order_by="SalaryQuestion.id")


class SalaryQuestion(Base):
    __tablename__ = "salary_questions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    slip_id: Mapped[int] = mapped_column(ForeignKey("salary_slips.id"))
    of_employee: Mapped[bool]  # False = the founder or management asks HR
    question: Mapped[str] = mapped_column(String(500))
    asked_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    asked_at: Mapped[datetime]
    answer: Mapped[str | None] = mapped_column(String(500))
    answered_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    answered_at: Mapped[datetime | None]

    slip: Mapped[SalarySlip] = relationship(back_populates="questions")

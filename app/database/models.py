"""SQLAlchemy 2.x models for structured operational data in PostgreSQL."""

from __future__ import annotations

from typing import Optional

from sqlalchemy import Boolean, ForeignKey, Index, String, Text, text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""


class Customer(Base):
    """Customer profile and opt-out preference."""

    __tablename__ = "customers"

    customer_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    customer_name: Mapped[str] = mapped_column(String(120), default="")
    phone_number: Mapped[str] = mapped_column(String(32), default="")
    do_not_call: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Technician(Base):
    """Technician roster and availability status."""

    __tablename__ = "technicians"

    technician_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    technician_name: Mapped[str] = mapped_column(String(120), nullable=False)
    skills: Mapped[str] = mapped_column(Text, default="")
    availability_status: Mapped[str] = mapped_column(
        String(32), default="available", nullable=False
    )


class Appointment(Base):
    """Scheduled service visit with DB-level double-booking prevention."""

    __tablename__ = "appointments"

    visit_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    customer_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("customers.customer_id"), nullable=False
    )
    appliance_problem: Mapped[str] = mapped_column(Text, default="")
    appointment_date: Mapped[str] = mapped_column(String(32), nullable=False)
    preferred_time_slot: Mapped[str] = mapped_column(String(64), nullable=False)
    assigned_technician_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("technicians.technician_id"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(32), default="scheduled", nullable=False)

    __table_args__ = (
        # Only active (non-cancelled) appointments with an assigned technician block a slot.
        Index(
            "uq_active_technician_slot",
            "appointment_date",
            "assigned_technician_id",
            "preferred_time_slot",
            unique=True,
            postgresql_where=text(
                "status != 'cancelled' AND assigned_technician_id IS NOT NULL"
            ),
            sqlite_where=text(
                "status != 'cancelled' AND assigned_technician_id IS NOT NULL"
            ),
        ),
    )


class WaitingListEntry(Base):
    """Customer waiting-list request for freed appointment slots."""

    __tablename__ = "waiting_list"

    waiting_list_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    customer_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("customers.customer_id"), nullable=False
    )
    appliance_problem: Mapped[str] = mapped_column(Text, default="")
    preferred_time_slot: Mapped[str] = mapped_column(String(64), default="")
    status: Mapped[str] = mapped_column(String(32), default="waiting", nullable=False)


class HumanReviewTicketModel(Base):
    """Persisted human-review ticket for escalated cases."""

    __tablename__ = "human_review_tickets"

    ticket_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    customer_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("customers.customer_id"), nullable=False
    )
    visit_id: Mapped[Optional[str]] = mapped_column(
        String(64), ForeignKey("appointments.visit_id"), nullable=True
    )
    priority: Mapped[str] = mapped_column(String(16), default="normal", nullable=False)
    human_reason: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)

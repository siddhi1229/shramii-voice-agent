"""Repository layer separating PostgreSQL and MongoDB persistence from agent logic."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.database.models import (
    Appointment,
    Customer,
    HumanReviewTicketModel,
    Technician,
    WaitingListEntry,
)
from app.database.mongo import MongoRepository


class DoubleBookingError(Exception):
    """Raised when a technician is already booked for the same date and time slot."""


class PostgresRepository:
    """Transactional repository for structured operational records in PostgreSQL."""

    def __init__(self, session_factory: sessionmaker) -> None:
        self.session_factory = session_factory

    def upsert_customer(
        self,
        customer_id: str,
        customer_name: str = "",
        phone_number: str = "",
        do_not_call: bool = False,
    ) -> Customer:
        with self.session_factory() as session:
            customer = session.get(Customer, customer_id)
            if customer is None:
                customer = Customer(
                    customer_id=customer_id,
                    customer_name=customer_name,
                    phone_number=phone_number,
                    do_not_call=do_not_call,
                )
                session.add(customer)
            else:
                if customer_name:
                    customer.customer_name = customer_name
                if phone_number:
                    customer.phone_number = phone_number
                customer.do_not_call = customer.do_not_call or do_not_call
            session.commit()
            session.refresh(customer)
            return customer

    def get_customer(self, customer_id: str) -> Optional[Customer]:
        with self.session_factory() as session:
            return session.get(Customer, customer_id)

    def upsert_technician(
        self,
        technician_id: str,
        technician_name: str,
        skills: str = "",
        availability_status: str = "available",
    ) -> Technician:
        with self.session_factory() as session:
            tech = session.get(Technician, technician_id)
            if tech is None:
                tech = Technician(
                    technician_id=technician_id,
                    technician_name=technician_name,
                    skills=skills,
                    availability_status=availability_status,
                )
                session.add(tech)
            else:
                tech.technician_name = technician_name
                tech.skills = skills
                tech.availability_status = availability_status
            session.commit()
            session.refresh(tech)
            return tech

    def book_appointment(
        self,
        visit_id: str,
        customer_id: str,
        appliance_problem: str,
        appointment_date: str,
        preferred_time_slot: str,
        assigned_technician_id: Optional[str],
        status: str = "confirmed",
    ) -> Appointment:
        """Create or update an appointment; raises DoubleBookingError on slot conflict."""
        with self.session_factory() as session:
            try:
                appt = session.get(Appointment, visit_id)
                if appt is None:
                    appt = Appointment(
                        visit_id=visit_id,
                        customer_id=customer_id,
                        appliance_problem=appliance_problem,
                        appointment_date=appointment_date,
                        preferred_time_slot=preferred_time_slot,
                        assigned_technician_id=assigned_technician_id,
                        status=status,
                    )
                    session.add(appt)
                else:
                    appt.customer_id = customer_id
                    appt.appliance_problem = appliance_problem
                    appt.appointment_date = appointment_date
                    appt.preferred_time_slot = preferred_time_slot
                    appt.assigned_technician_id = assigned_technician_id
                    appt.status = status
                session.commit()
                session.refresh(appt)
                return appt
            except IntegrityError as exc:
                session.rollback()
                raise DoubleBookingError(
                    f"Technician '{assigned_technician_id}' is already booked on "
                    f"{appointment_date} for slot '{preferred_time_slot}'."
                ) from exc

    def cancel_appointment(self, visit_id: str) -> Optional[Appointment]:
        """Mark an appointment as cancelled, releasing its DB slot constraint."""
        with self.session_factory() as session:
            appt = session.get(Appointment, visit_id)
            if appt is None:
                return None
            appt.status = "cancelled"
            session.commit()
            session.refresh(appt)
            return appt

    def get_appointment(self, visit_id: str) -> Optional[Appointment]:
        with self.session_factory() as session:
            return session.get(Appointment, visit_id)

    def list_active_appointments(self) -> List[Appointment]:
        with self.session_factory() as session:
            stmt = select(Appointment).where(Appointment.status != "cancelled")
            return list(session.scalars(stmt).all())

    def list_technicians(self) -> List[Technician]:
        """Return persisted technicians and their current availability status."""
        with self.session_factory() as session:
            return list(session.scalars(select(Technician)).all())

    def add_waiting_list_entry(
        self,
        waiting_list_id: str,
        customer_id: str,
        appliance_problem: str,
        preferred_time_slot: str,
        status: str = "waiting",
    ) -> WaitingListEntry:
        with self.session_factory() as session:
            entry = session.get(WaitingListEntry, waiting_list_id)
            if entry is None:
                entry = WaitingListEntry(
                    waiting_list_id=waiting_list_id,
                    customer_id=customer_id,
                    appliance_problem=appliance_problem,
                    preferred_time_slot=preferred_time_slot,
                    status=status,
                )
                session.add(entry)
            else:
                entry.status = status
            session.commit()
            session.refresh(entry)
            return entry

    def save_human_review_ticket(
        self,
        ticket_id: str,
        customer_id: str,
        visit_id: Optional[str],
        priority: str,
        human_reason: str,
        status: str = "pending",
    ) -> HumanReviewTicketModel:
        with self.session_factory() as session:
            ticket = session.get(HumanReviewTicketModel, ticket_id)
            if ticket is None:
                ticket = HumanReviewTicketModel(
                    ticket_id=ticket_id,
                    customer_id=customer_id,
                    visit_id=visit_id or None,
                    priority=priority,
                    human_reason=human_reason,
                    status=status,
                )
                session.add(ticket)
            else:
                ticket.priority = priority
                ticket.human_reason = human_reason
                ticket.status = status
            session.commit()
            session.refresh(ticket)
            return ticket

    def get_ticket(self, ticket_id: str) -> Optional[HumanReviewTicketModel]:
        with self.session_factory() as session:
            return session.get(HumanReviewTicketModel, ticket_id)


class WorkflowPersistenceService:
    """
    Coordinates PostgreSQL (operational) and MongoDB (conversational) persistence.
    PostgreSQL and MongoDB are separate systems (not one distributed atomic transaction):
    - If PostgreSQL fails, we escalate to human_review so no false booking is reported.
    - If MongoDB fails after PostgreSQL succeeds, we record a non-silent warning.
    """

    def __init__(
        self,
        postgres_repo: Optional[PostgresRepository] = None,
        mongo_repo: Optional[MongoRepository] = None,
        default_appointment_date: Optional[str] = None,
    ) -> None:
        self.postgres_repo = postgres_repo
        self.mongo_repo = mongo_repo
        self.default_appointment_date = (
            default_appointment_date or (date.today() + timedelta(days=1)).isoformat()
        )

    def persist_workflow_result(self, state: Dict[str, Any]) -> Dict[str, Any]:
        """Persist final workflow state to PostgreSQL and MongoDB safely."""
        customer_id = str(state.get("customer_id") or "unknown")
        visit_id = str(state.get("visit_id") or f"V_{customer_id}")
        final_decision = str(state.get("final_decision") or "")
        warnings: List[str] = []

        # 1. Structured operational persistence in PostgreSQL
        if self.postgres_repo is not None:
            try:
                self.postgres_repo.upsert_customer(
                    customer_id=customer_id,
                    customer_name=str(state.get("customer_name") or ""),
                    do_not_call=bool(state.get("do_not_call", False)),
                )

                if final_decision in ("confirmed", "rescheduled"):
                    tech_id = str(state.get("assigned_technician_id") or "") or None
                    slot = str(state.get("assigned_slot") or state.get("preferred_time_slot") or "")
                    self.postgres_repo.book_appointment(
                        visit_id=visit_id,
                        customer_id=customer_id,
                        appliance_problem=str(state.get("appliance_problem") or ""),
                        appointment_date=str(
                            state.get("appointment_date") or self.default_appointment_date
                        ),
                        preferred_time_slot=slot,
                        assigned_technician_id=tech_id,
                        status=final_decision,
                    )
                elif final_decision == "cancelled":
                    self.postgres_repo.cancel_appointment(visit_id)

                ticket = state.get("human_review_ticket")
                if ticket:
                    existing_appt = self.postgres_repo.get_appointment(visit_id)
                    self.postgres_repo.save_human_review_ticket(
                        ticket_id=ticket["ticket_id"],
                        customer_id=customer_id,
                        visit_id=visit_id if existing_appt is not None else None,
                        priority=ticket.get("priority", "normal"),
                        human_reason=ticket.get("human_reason", ""),
                        status=ticket.get("status", "pending"),
                    )
            except Exception as exc:
                return {
                    "final_decision": "human_review",
                    "needs_human": True,
                    "human_reason": f"Database persistence failed; human review required ({exc}).",
                    "workflow_status": "human_review",
                    "persistence_error": str(exc),
                }

        # 2. Conversational & event persistence in MongoDB
        if self.mongo_repo is not None:
            try:
                for entry in state.get("transcript", []):
                    self.mongo_repo.log_transcript(
                        customer_id=customer_id,
                        visit_id=visit_id,
                        agent_name=str(entry.get("agent", "unknown")),
                        raw_customer_input=str(
                            entry.get("customer_input")
                            or entry.get("question")
                            or entry.get("transcription")
                            or ""
                        ),
                        agent_response=str(
                            entry.get("agent_response")
                            or entry.get("answer")
                            or entry.get("reason")
                            or ""
                        ),
                        language=str(state.get("language") or ""),
                        event_type=str(
                            entry.get("event_type")
                            or entry.get("final_decision")
                            or entry.get("choice")
                            or (
                                "audio_transcription"
                                if entry.get("agent") == "audio_transcription"
                                else "turn"
                            )
                        ),
                    )

                if state.get("appliance_problem") or state.get("details_complete") is not None:
                    self.mongo_repo.log_extracted_details(
                        customer_id=customer_id,
                        visit_id=visit_id,
                        appliance_problem=str(state.get("appliance_problem") or ""),
                        address_landmark=str(state.get("address_landmark") or ""),
                        preferred_time_slot=str(state.get("preferred_time_slot") or ""),
                        language=str(state.get("language") or ""),
                        details_complete=bool(state.get("details_complete", False)),
                        needs_human=bool(state.get("needs_human", False)),
                    )

                if final_decision:
                    self.mongo_repo.log_decision(
                        customer_id=customer_id,
                        visit_id=visit_id,
                        decision=final_decision,
                        reason=str(state.get("human_reason") or ""),
                        assigned_technician_id=str(state.get("assigned_technician_id") or ""),
                        assigned_slot=str(state.get("assigned_slot") or ""),
                    )
            except Exception as exc:
                warnings.append(f"MongoDB logging failed: {exc}")

        result: Dict[str, Any] = {}
        if warnings:
            result["persistence_warnings"] = warnings
        return result

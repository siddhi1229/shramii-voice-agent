"""Interactive terminal demo for Shramii Voice AI Agent."""

from __future__ import annotations

import os
import re
import uuid
from datetime import date, timedelta
from typing import Any, Optional

from dotenv import load_dotenv

from app.database import (
    MongoRepository,
    PostgresRepository,
    WorkflowPersistenceService,
    create_db_engine,
    get_session_factory,
    init_db,
)
from app.agents.decision_agent import normalize_time_slot
from app.graph import build_graph
from data.mock_data import get_fresh_mock_data


def _redact_sensitive_text(message: str) -> str:
    for key in ("DATABASE_URL", "MONGODB_URI", "GOOGLE_API_KEY", "LANGSMITH_API_KEY"):
        value = os.getenv(key, "")
        if value:
            message = message.replace(value, "[redacted]")
    return re.sub(
        r"(?i)((?:postgres(?:ql)?(?:\+\w+)?|mongodb(?:\+srv)?)://)[^@\s]+@",
        r"\1[redacted]@",
        message,
    )


def _safe_error_message(exc: Exception) -> str:
    """Return useful failure text without exposing credentials."""
    message = _redact_sensitive_text(str(exc))
    return f"{type(exc).__name__}: {message}"


def _build_persistence_service() -> tuple[
    Optional[WorkflowPersistenceService], dict[str, str]
]:
    """
    Attempt to connect to PostgreSQL and MongoDB using .env settings.
    Reports each database independently; no persistence is simulated.
    """
    load_dotenv()
    db_url = os.getenv("DATABASE_URL", "").strip()
    mongo_uri = os.getenv("MONGODB_URI", "mongodb://localhost:27017").strip() or "mongodb://localhost:27017"
    mongo_db = os.getenv("MONGODB_DATABASE", "shramii_voice").strip() or "shramii_voice"

    pg_repo = None
    mongo_repo = None
    status = {"postgres": "unavailable", "mongodb": "unavailable"}

    engine = None
    if db_url:
        try:
            engine = create_db_engine(db_url)
            init_db(engine)
            pg_repo = PostgresRepository(get_session_factory(engine))
            with engine.connect() as connection:
                connection.exec_driver_sql("SELECT 1")
            status["postgres"] = "ready"
        except Exception as exc:
            if engine is not None:
                engine.dispose()
            pg_repo = None
            status["postgres"] = f"unavailable ({_safe_error_message(exc)})"
            print(f"[Notice] PostgreSQL unavailable: {status['postgres']}.")
    else:
        status["postgres"] = "not configured"

    if mongo_uri:
        try:
            mongo_repo = MongoRepository(uri=mongo_uri, database_name=mongo_db)
            mongo_repo._client.admin.command("ping")
            mongo_repo.ensure_indexes()
            status["mongodb"] = "ready"
        except Exception as exc:
            status["mongodb"] = f"unavailable ({_safe_error_message(exc)})"
            print(f"[Notice] MongoDB unavailable: {status['mongodb']}.")
            mongo_repo = None

    if "mongodb" not in os.environ and not status["mongodb"].startswith("unavailable"):
        status["mongodb"] = "ready (localhost default)"

    if pg_repo is None and mongo_repo is None:
        return None, status

    return (
        WorkflowPersistenceService(
            postgres_repo=pg_repo,
            mongo_repo=mongo_repo,
            default_appointment_date=(date.today() + timedelta(days=1)).isoformat(),
        ),
        status,
    )


def _print_persistence_status(
    persistence_status: dict[str, str],
    result: Optional[dict[str, Any]] = None,
) -> None:
    result = result or {}
    if result.get("persistence_error"):
        print(
            "PostgreSQL persistence: failed "
            f"({_redact_sensitive_text(str(result['persistence_error']))})"
        )
    elif persistence_status["postgres"] == "ready":
        print("PostgreSQL persistence: completed")
    else:
        print(f"PostgreSQL persistence: not completed ({persistence_status['postgres']})")

    warnings = result.get("persistence_warnings", [])
    if any("MongoDB" in warning for warning in warnings):
        print(f"MongoDB persistence: failed ({'; '.join(warnings)})")
    elif persistence_status["mongodb"].startswith("ready"):
        print("MongoDB persistence: completed")
    else:
        print(f"MongoDB persistence: not completed ({persistence_status['mongodb']})")


def _print_workflow_result(
    result: dict[str, Any],
    customer_input: str,
    persistence_status: dict[str, str],
) -> None:
    calling_entry = next(
        (
            entry
            for entry in result.get("transcript", [])
            if entry.get("agent") == "calling_agent"
        ),
        {},
    )
    print("\n=== Workflow Result ===")
    print(f"Customer input       : {customer_input}")
    print(f"Calling Agent result : {result.get('customer_choice', calling_entry.get('choice', ''))}")
    print(f"Calling Agent message: {result.get('call_message', calling_entry.get('agent_response', ''))}")
    if result.get("raw_detail_response"):
        print(f"Detail input         : {result['raw_detail_response']}")
    for field, label in (
        ("appliance_problem", "Appliance problem"),
        ("address_landmark", "Address landmark"),
        ("preferred_time_slot", "Preferred time"),
        ("language", "Language"),
    ):
        if result.get(field):
            print(f"{label:21}: {result[field]}")
    print(f"Final decision       : {result.get('final_decision', '')}")
    print(f"Decision reason      : {result.get('human_reason', '')}")
    if result.get("assigned_technician_id") or result.get("assigned_slot"):
        print(f"Assigned technician  : {result.get('assigned_technician_id', '')}")
        print(f"Assigned time slot   : {result.get('assigned_slot', '')}")
    ticket = result.get("human_review_ticket")
    if ticket:
        print(
            "Human review        : "
            f"{ticket.get('status', '')}; priority={ticket.get('priority', '')}; "
            f"ticket={ticket.get('ticket_id', '')}"
        )
    elif result.get("needs_human"):
        print(f"Human review        : required; {result.get('human_reason', '')}")
    _print_persistence_status(persistence_status, result)


def _run_workflow(
    workflow: Any,
    state: dict[str, Any],
    customer_input: str,
    persistence_status: dict[str, str],
) -> None:
    try:
        result = workflow.invoke(state)
    except Exception as exc:
        print(f"\nWorkflow execution failed: {_safe_error_message(exc)}")
        _print_persistence_status(persistence_status)
        return
    _print_workflow_result(result, customer_input, persistence_status)


def _scenario_input(
    scenario_number: int,
    persistence: Optional[WorkflowPersistenceService],
    customer_id: str,
) -> tuple[dict[str, Any], str, str]:
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    scenarios = {
        1: (
            "Invalid keypad input",
            "7",
            "",
        ),
        2: (
            "No answer",
            "no_answer",
            "",
        ),
        3: (
            "Conflicting confirmation",
            "1",
            "Actually, I will not be home tomorrow.",
        ),
        4: (
            "Ambiguous appointment time",
            "1",
            "Come sometime after lunch, maybe.",
        ),
        6: (
            "Burning smell and overheating",
            "1",
            "My refrigerator is producing a burning smell. Something may be overheating.",
        ),
        7: (
            "Unsupported repair cost",
            "1",
            "How much will it cost to repair my refrigerator compressor?",
        ),
        8: (
            "Do not call again",
            "Do not call me again. I do not want any more calls.",
            "",
        ),
    }

    if scenario_number == 5:
        if persistence is None or persistence.postgres_repo is None:
            raise RuntimeError(
                "PostgreSQL is required to select a real occupied appointment slot."
            )
        slot, booking_count = _find_verified_full_slot(persistence, tomorrow)
        if slot is None:
            raise RuntimeError(
                "No fully occupied appointment slot can be verified from "
                "PostgreSQL records for tomorrow; no booking was created."
            )
        details = (
            "My refrigerator is not cooling near City Hospital. "
            f"Please come between {slot}."
        )
        label = "Existing PostgreSQL slot conflict"
        note = (
            f"Using existing PostgreSQL records for {tomorrow}, {slot} "
            f"({booking_count} active booking(s)); no booking was added."
        )
        return {
            "customer_id": customer_id,
            "visit_id": f"V_SCENARIO_5_{uuid.uuid4().hex[:8].upper()}",
            "appointment_date": tomorrow,
            "raw_call_response": "1",
            "raw_detail_response": details,
            "transcript": [],
        }, label, note

    label, raw_call_response, raw_detail_response = scenarios[scenario_number]
    return {
        "customer_id": customer_id,
        "visit_id": f"V_SCENARIO_{scenario_number}_{uuid.uuid4().hex[:8].upper()}",
        "appointment_date": tomorrow,
        "raw_call_response": raw_call_response,
        "raw_detail_response": raw_detail_response,
        "transcript": [],
    }, label, ""


def _find_verified_full_slot(
    persistence: WorkflowPersistenceService,
    appointment_date: str,
) -> tuple[Optional[str], int]:
    """Find a slot whose eligible persisted technicians are all already booked."""
    repository = persistence.postgres_repo
    if repository is None:
        return None, 0

    active = [
        appointment
        for appointment in repository.list_active_appointments()
        if appointment.appointment_date == appointment_date
        and appointment.assigned_technician_id
    ]
    technicians = [
        tech
        for tech in repository.list_technicians()
        if tech.availability_status == "available"
    ]
    _, scheduling_catalog, _ = get_fresh_mock_data()
    supported_slots = {
        tech["technician_id"]: {
            normalize_time_slot(str(slot)).lower()
            for slot in tech.get("available_slots", [])
        }
        for tech in scheduling_catalog
    }

    slots = {
        normalize_time_slot(appointment.preferred_time_slot)
        for appointment in active
        if appointment.preferred_time_slot
    }
    for slot in sorted(slots):
        normalized_slot = normalize_time_slot(slot).lower()
        eligible_ids = {
            tech.technician_id
            for tech in technicians
            if not supported_slots.get(tech.technician_id)
            or normalized_slot in supported_slots[tech.technician_id]
        }
        booked_ids = {
            appointment.assigned_technician_id
            for appointment in active
            if normalize_time_slot(appointment.preferred_time_slot).lower()
            == normalized_slot
        }
        if eligible_ids and eligible_ids.issubset(booked_ids):
            return slot, len(booked_ids)

    return None, 0


def _run_scenario_mode(
    workflow: Any,
    persistence: Optional[WorkflowPersistenceService],
    persistence_status: dict[str, str],
) -> None:
    if persistence is None or persistence.postgres_repo is None:
        print(
            "Scenario mode was not started: PostgreSQL is unavailable. "
            "Real appointment and opt-out checks are required; no mock "
            "persistence will be used."
        )
        _print_persistence_status(persistence_status)
        return

    print("\nAssignment scenarios:")
    for number, name in (
        (1, "Invalid keypad input"),
        (2, "No answer"),
        (3, "Conflicting confirmation"),
        (4, "Ambiguous time"),
        (5, "Occupied PostgreSQL slot"),
        (6, "Burning smell"),
        (7, "Unsupported repair cost"),
        (8, "Do not call again"),
    ):
        print(f"  {number}. {name}")

    selected = input("Select scenario (1-8): ").strip()
    if selected not in {str(number) for number in range(1, 9)}:
        print("Invalid scenario selection; choose a number from 1 to 8.")
        return

    scenario_number = int(selected)
    suffix = uuid.uuid4().hex[:8].upper()
    customer_id = f"SCENARIO_{scenario_number}_{suffix}"
    try:
        state, scenario_name, note = _scenario_input(
            scenario_number, persistence, customer_id
        )
    except Exception as exc:
        print(
            f"Scenario {scenario_number} could not run: "
            f"{_safe_error_message(exc)}"
        )
        _print_persistence_status(persistence_status)
        return

    print(f"\nScenario {scenario_number}: {scenario_name}")
    if note:
        print(f"Data prerequisite: {note}")
    customer_input = (
        state["raw_call_response"]
        if not state["raw_detail_response"]
        else f"{state['raw_call_response']} → {state['raw_detail_response']}"
    )
    print(f"Customer ID: {customer_id}")
    _run_workflow(workflow, state, customer_input, persistence_status)


def _run_interactive_mode(
    workflow: Any,
    persistence: Optional[WorkflowPersistenceService],
    persistence_status: dict[str, str],
) -> None:
    suffix = uuid.uuid4().hex[:6].upper()
    customer_id = input(f"Customer ID [DEMO_{suffix}]: ").strip() or f"DEMO_{suffix}"
    customer_name = input("Customer Name [Demo User]: ").strip() or "Demo User"
    visit_id = f"V_DEMO_{suffix}"

    if persistence is not None and persistence.postgres_repo is not None:
        try:
            customer = persistence.postgres_repo.get_customer(customer_id)
        except Exception as exc:
            print(
                "Call not started; do-not-call status could not be verified: "
                f"{_safe_error_message(exc)}"
            )
            return
        if customer is not None and customer.do_not_call:
            state = {
                "customer_id": customer_id,
                "customer_name": customer_name,
                "visit_id": visit_id,
                "raw_call_response": "",
                "transcript": [],
            }
            _run_workflow(
                workflow,
                state,
                "Call attempt blocked by persisted opt-out",
                persistence_status,
            )
            return

    print("\nSimulated Call Prompt:")
    print("  1: Confirm visit")
    print("  2: Cancel visit")
    print("  3: Reschedule visit")
    print("  (blank): No answer")
    raw_call_response = input("Enter keypad choice (1/2/3): ").strip()

    raw_detail_response = ""
    audio_path = ""
    if raw_call_response in ("1", "3"):
        mode = input("Provide details as (T)yped text or (A)udio file path? [T/A]: ").strip().lower()
        if mode == "a":
            audio_path = input("Enter audio file path (.wav/.mp3/.m4a): ").strip()
        else:
            raw_detail_response = input(
                "Enter repair details or question (English/Hindi/Mixed): "
            ).strip()

    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    initial_state = {
        "customer_id": customer_id,
        "customer_name": customer_name,
        "visit_id": visit_id,
        "appointment_date": tomorrow,
        "raw_call_response": raw_call_response,
        "raw_detail_response": raw_detail_response,
        "transcript": [],
    }
    if audio_path:
        initial_state["audio_path"] = audio_path

    print("\nRunning LangGraph workflow...")
    customer_input = raw_call_response or "No answer"
    if raw_detail_response:
        customer_input += f" → {raw_detail_response}"
    _run_workflow(workflow, initial_state, customer_input, persistence_status)


def main() -> None:
    print("=== Shramii Voice AI Agent — Terminal Demo ===\n")

    persistence, persistence_status = _build_persistence_service()
    print(f"PostgreSQL: {persistence_status['postgres']}")
    print(f"MongoDB   : {persistence_status['mongodb']}")
    if persistence is None:
        print("Persistence: not configured; workflow results will not be persisted.")

    workflow = build_graph(persistence=persistence)
    mode = input(
        "\nChoose mode: 1) Interactive customer simulation  2) Assignment scenario [1/2]: "
    ).strip()
    if mode == "2":
        _run_scenario_mode(workflow, persistence, persistence_status)
    elif mode in ("", "1"):
        _run_interactive_mode(workflow, persistence, persistence_status)
    else:
        print("Invalid mode; choose 1 or 2.")


if __name__ == "__main__":
    main()

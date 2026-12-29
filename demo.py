"""Interactive terminal demo for Shramii Voice AI Agent."""

from __future__ import annotations

import os
import uuid
from datetime import date, timedelta
from typing import Optional

from dotenv import load_dotenv

from app.database import (
    MongoRepository,
    PostgresRepository,
    WorkflowPersistenceService,
    create_db_engine,
    get_session_factory,
    init_db,
)
from app.graph import build_graph


def _build_persistence_service() -> tuple[Optional[WorkflowPersistenceService], bool]:
    """
    Attempt to connect to PostgreSQL and MongoDB using .env settings.
    Falls back to simulation-only mode if databases are unavailable.
    """
    load_dotenv()
    db_url = os.getenv("DATABASE_URL", "").strip()
    mongo_uri = os.getenv("MONGODB_URI", "mongodb://localhost:27017").strip() or "mongodb://localhost:27017"
    mongo_db = os.getenv("MONGODB_DATABASE", "shramii_voice").strip() or "shramii_voice"

    pg_repo = None
    mongo_repo = None

    if db_url:
        try:
            engine = create_db_engine(db_url)
            init_db(engine)
            pg_repo = PostgresRepository(get_session_factory(engine))
        except Exception as exc:
            print(f"[Notice] PostgreSQL unavailable ({exc}).")

    if mongo_uri:
        try:
            mongo_repo = MongoRepository(uri=mongo_uri, database_name=mongo_db)
            mongo_repo._client.admin.command("ping")
            mongo_repo.ensure_indexes()
        except Exception as exc:
            print(f"[Notice] MongoDB unavailable ({exc}).")
            mongo_repo = None

    tomorrow = (date.today() + timedelta(days=1)).isoformat()

    if pg_repo is None and mongo_repo is None:
        return None, False

    return (
        WorkflowPersistenceService(
            postgres_repo=pg_repo,
            mongo_repo=mongo_repo,
            default_appointment_date=tomorrow,
        ),
        True,
    )


def main() -> None:
    print("=== Shramii Voice AI Agent — Terminal Demo (Simulated Call) ===\n")

    persistence, persisted_mode = _build_persistence_service()
    if persisted_mode:
        print("Mode: Database Persistence Enabled (PostgreSQL + MongoDB)\n")
    else:
        print("Mode: SIMULATION-ONLY (Not Persisted — databases unavailable or unconfigured)\n")

    workflow = build_graph(persistence=persistence)

    suffix = uuid.uuid4().hex[:6].upper()
    customer_id = input(f"Customer ID [DEMO_{suffix}]: ").strip() or f"DEMO_{suffix}"
    customer_name = input("Customer Name [Demo User]: ").strip() or "Demo User"
    visit_id = f"V_DEMO_{suffix}"

    print("\nSimulated Call Prompt:")
    print("  1: Confirm visit")
    print("  2: Cancel visit")
    print("  3: Reschedule visit")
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

    print("\nRunning LangGraph workflow...\n")
    result = workflow.invoke(initial_state)

    print("=== Workflow Result ===")
    if audio_path:
        transcribed = next(
            (
                t.get("transcription", "")
                for t in result.get("transcript", [])
                if t.get("agent") == "audio_transcription"
            ),
            "",
        )
        print(f"Transcribed Message : {transcribed or '(transcription failed)'}")

    print(f"Customer ID         : {result.get('customer_id', '')}")
    print(f"Visit ID            : {result.get('visit_id', '')}")
    print(f"Appliance Problem   : {result.get('appliance_problem', '')}")
    print(f"Address Landmark    : {result.get('address_landmark', '')}")
    print(f"Preferred Time      : {result.get('preferred_time_slot', '')}")
    print(f"Language            : {result.get('language', '')}")
    print(f"Final Decision      : {result.get('final_decision', '')}")

    if result.get("assigned_technician_id") or result.get("assigned_slot"):
        print(f"Assigned Technician : {result.get('assigned_technician_id', '')}")
        print(f"Assigned Slot       : {result.get('assigned_slot', '')}")

    if result.get("needs_human") or result.get("human_review_ticket"):
        print(f"Human Review Reason : {result.get('human_reason', '')}")
        if result.get("human_review_ticket"):
            print(f"Human Review Ticket : {result['human_review_ticket']}")

    if result.get("persistence_error"):
        print(f"Persistence Error   : {result['persistence_error']}")
    if result.get("persistence_warnings"):
        print(f"Persistence Warnings: {result['persistence_warnings']}")
    if not persisted_mode:
        print("Persistence Status  : Simulation-only (not persisted to databases)")


if __name__ == "__main__":
    main()

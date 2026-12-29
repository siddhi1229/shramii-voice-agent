"""Stage 4 database persistence tests (isolated SQLite for SQLAlchemy + mocked PyMongo)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from demo import _scenario_input
from app.agents.schemas import RepairDetails
from app.database.mongo import MongoRepository
from app.database.postgres import create_db_engine, get_session_factory, init_db
from app.database.repositories import (
    DoubleBookingError,
    PostgresRepository,
    WorkflowPersistenceService,
)
from app.graph import build_graph


class _InMemoryCollection:
    """Minimal PyMongo-compatible collection stub for offline unit testing."""

    def __init__(self) -> None:
        self.docs = []
        self.indexes = []

    def create_index(self, keys) -> None:
        self.indexes.append(keys)

    def insert_one(self, doc: dict) -> None:
        self.docs.append(dict(doc))

    def find(self, query: dict, projection: dict | None = None):
        matches = []
        for doc in self.docs:
            if all(doc.get(k) == v for k, v in query.items()):
                item = dict(doc)
                if projection and projection.get("_id") == 0:
                    item.pop("_id", None)
                matches.append(item)
        return matches


class _InMemoryMongoClient:
    def __init__(self) -> None:
        self._dbs = {}

    def __getitem__(self, db_name: str):
        if db_name not in self._dbs:
            self._dbs[db_name] = {
                "conversation_transcripts": _InMemoryCollection(),
                "extracted_details": _InMemoryCollection(),
                "decision_logs": _InMemoryCollection(),
            }
        return self._dbs[db_name]


@pytest.fixture()
def pg_repo(tmp_path):
    db_file = tmp_path / "test_shramii.db"
    engine = create_db_engine(f"sqlite:///{db_file}")
    init_db(engine)
    session_factory = get_session_factory(engine)
    repo = PostgresRepository(session_factory)
    repo.upsert_customer("C001", "Aarav Sharma")
    repo.upsert_customer("C002", "Priya Nair")
    repo.upsert_technician("T001", "Ramesh", skills="plumbing,washing_machine")
    repo.upsert_technician("T002", "Suresh", skills="ac,electrical")
    return repo


@pytest.fixture()
def mongo_repo():
    client = _InMemoryMongoClient()
    repo = MongoRepository(uri="mongodb://mock:27017", database_name="test_db", client=client)
    repo.ensure_indexes()
    return repo


def test_first_appointment_booking_succeeds(pg_repo):
    appt = pg_repo.book_appointment(
        visit_id="V001",
        customer_id="C001",
        appliance_problem="Washing machine not spinning",
        appointment_date="2026-12-30",
        preferred_time_slot="10 AM - 12 PM",
        assigned_technician_id="T001",
        status="confirmed",
    )
    assert appt.visit_id == "V001"
    assert appt.status == "confirmed"


def test_second_booking_same_tech_date_slot_fails(pg_repo):
    pg_repo.book_appointment(
        visit_id="V001",
        customer_id="C001",
        appliance_problem="Washer issue",
        appointment_date="2026-12-30",
        preferred_time_slot="10 AM - 12 PM",
        assigned_technician_id="T001",
    )

    with pytest.raises(DoubleBookingError):
        pg_repo.book_appointment(
            visit_id="V002",
            customer_id="C002",
            appliance_problem="Fridge issue",
            appointment_date="2026-12-30",
            preferred_time_slot="10 AM - 12 PM",
            assigned_technician_id="T001",
        )


def test_same_technician_can_take_another_slot(pg_repo):
    pg_repo.book_appointment(
        visit_id="V001",
        customer_id="C001",
        appliance_problem="Washer issue",
        appointment_date="2026-12-30",
        preferred_time_slot="10 AM - 12 PM",
        assigned_technician_id="T001",
    )
    second = pg_repo.book_appointment(
        visit_id="V002",
        customer_id="C002",
        appliance_problem="Fridge issue",
        appointment_date="2026-12-30",
        preferred_time_slot="2 PM - 4 PM",
        assigned_technician_id="T001",
    )
    assert second.visit_id == "V002"


def test_different_technicians_can_work_same_slot(pg_repo):
    pg_repo.book_appointment(
        visit_id="V001",
        customer_id="C001",
        appliance_problem="Washer issue",
        appointment_date="2026-12-30",
        preferred_time_slot="10 AM - 12 PM",
        assigned_technician_id="T001",
    )
    second = pg_repo.book_appointment(
        visit_id="V002",
        customer_id="C002",
        appliance_problem="AC issue",
        appointment_date="2026-12-30",
        preferred_time_slot="10 AM - 12 PM",
        assigned_technician_id="T002",
    )
    assert second.assigned_technician_id == "T002"


def test_cancelling_appointment_releases_slot(pg_repo):
    pg_repo.book_appointment(
        visit_id="V001",
        customer_id="C001",
        appliance_problem="Washer issue",
        appointment_date="2026-12-30",
        preferred_time_slot="10 AM - 12 PM",
        assigned_technician_id="T001",
    )
    cancelled = pg_repo.cancel_appointment("V001")
    assert cancelled.status == "cancelled"

    reused = pg_repo.book_appointment(
        visit_id="V002",
        customer_id="C002",
        appliance_problem="Fridge issue",
        appointment_date="2026-12-30",
        preferred_time_slot="10 AM - 12 PM",
        assigned_technician_id="T001",
    )
    assert reused.visit_id == "V002"


def test_mongo_stores_transcripts_extracted_details_and_decisions(mongo_repo):
    mongo_repo.log_transcript(
        customer_id="C001",
        visit_id="V001",
        agent_name="calling_agent",
        raw_customer_input="1",
        agent_response="Thank you! Your visit is confirmed.",
        language="English",
        event_type="confirm",
    )
    mongo_repo.log_extracted_details(
        customer_id="C001",
        visit_id="V001",
        appliance_problem="Washer not spinning",
        address_landmark="Near City Hospital",
        preferred_time_slot="10 AM - 12 PM",
        language="English",
        details_complete=True,
        needs_human=False,
    )
    mongo_repo.log_decision(
        customer_id="C001",
        visit_id="V001",
        decision="confirmed",
        reason="Visit confirmed with T001",
        assigned_technician_id="T001",
        assigned_slot="10 AM - 12 PM",
    )

    assert len(mongo_repo.get_transcripts("C001")) == 1
    assert len(mongo_repo.get_extracted_details("C001")) == 1
    assert len(mongo_repo.get_decision_logs("C001")) == 1
    assert [("customer_id", 1)] in mongo_repo.transcripts.indexes


def test_mongo_transcripts_are_returned_in_conversation_order(mongo_repo):
    mongo_repo.log_transcript(
        customer_id="C001",
        visit_id="V_ORDER",
        agent_name="calling_agent",
        raw_customer_input="1",
        agent_response="Acknowledged",
        timestamp="2026-12-30T10:00:00+00:00",
    )
    mongo_repo.log_transcript(
        customer_id="C001",
        visit_id="V_ORDER",
        agent_name="customer",
        raw_customer_input="Actually, I will not be home tomorrow.",
        agent_response="",
        timestamp="2026-12-30T10:00:01+00:00",
    )

    transcripts = mongo_repo.get_transcripts("C001")

    assert [entry["agent_name"] for entry in transcripts] == [
        "calling_agent",
        "customer",
    ]


@pytest.mark.parametrize(
    ("raw_response", "expected_choice", "expected_input"),
    [
        ("7", "invalid", "7"),
        ("no_answer", "no_answer", "no_answer"),
    ],
)
def test_invalid_and_no_answer_outcomes_are_persisted(
    pg_repo, mongo_repo, raw_response, expected_choice, expected_input
):
    persistence = WorkflowPersistenceService(
        postgres_repo=pg_repo,
        mongo_repo=mongo_repo,
        default_appointment_date="2026-12-30",
    )
    persisted_graph = build_graph(persistence=persistence)
    visit_id = f"V_{expected_choice.upper()}"

    result = persisted_graph.invoke(
        {
            "customer_id": "C001",
            "visit_id": visit_id,
            "raw_call_response": raw_response,
            "transcript": [],
        }
    )

    assert result["customer_choice"] == expected_choice
    assert result["final_decision"] == "no_action"
    assert pg_repo.get_appointment(visit_id) is None
    event = next(
        entry
        for entry in mongo_repo.get_transcripts("C001")
        if entry["visit_id"] == visit_id and entry["agent_name"] == "calling_agent"
    )
    assert event["raw_customer_input"] == expected_input
    assert event["event_type"] == expected_choice
    assert any(
        entry["visit_id"] == visit_id
        for entry in mongo_repo.get_decision_logs("C001")
    )


def test_workflow_with_persistence_stores_pg_and_mongo(pg_repo, mongo_repo, monkeypatch):
    monkeypatch.setattr(
        "app.agents.detail_agent.extract_repair_details",
        lambda msg: RepairDetails(
            appliance_problem="Washing machine drum not spinning",
            address_landmark="Near City Hospital",
            preferred_time_slot="10 AM - 12 PM",
            language="English",
            details_complete=True,
            needs_human=False,
            human_reason="",
        ),
    )

    persistence = WorkflowPersistenceService(
        postgres_repo=pg_repo,
        mongo_repo=mongo_repo,
        default_appointment_date="2026-12-30",
    )
    persisted_graph = build_graph(persistence=persistence)

    result = persisted_graph.invoke(
        {
            "customer_id": "C001",
            "customer_name": "Aarav Sharma",
            "visit_id": "V_PERSIST_1",
            "raw_call_response": "1",
            "raw_detail_response": "Washing machine drum not spinning near City Hospital at 10 AM - 12 PM.",
            "transcript": [],
        }
    )

    assert result["final_decision"] == "confirmed"
    saved_appt = pg_repo.get_appointment("V_PERSIST_1")
    assert saved_appt is not None
    assert saved_appt.status == "confirmed"
    assert len(mongo_repo.get_transcripts("C001")) == 3
    assert len(mongo_repo.get_extracted_details("C001")) == 1
    assert len(mongo_repo.get_decision_logs("C001")) == 1
    technician = next(tech for tech in pg_repo.list_technicians() if tech.technician_id == "T001")
    assert technician.technician_name == "Ramesh"


def test_human_review_ticket_persisted_in_postgres(pg_repo, mongo_repo, monkeypatch):
    monkeypatch.setattr(
        "app.agents.detail_agent.extract_repair_details",
        lambda msg: RepairDetails(
            appliance_problem="Burning smell from AC",
            address_landmark="Near Metro Gate 2",
            preferred_time_slot="10 AM - 12 PM",
            language="English",
            details_complete=True,
            needs_human=True,
            human_reason="Burning smell safety concern",
        ),
    )

    persistence = WorkflowPersistenceService(postgres_repo=pg_repo, mongo_repo=mongo_repo)
    persisted_graph = build_graph(persistence=persistence)

    result = persisted_graph.invoke(
        {
            "customer_id": "C002",
            "visit_id": "V_PERSIST_2",
            "raw_call_response": "1",
            "raw_detail_response": "Burning smell from AC near Metro Gate 2.",
            "transcript": [],
        }
    )

    ticket_id = result["human_review_ticket"]["ticket_id"]
    saved_ticket = pg_repo.get_ticket(ticket_id)
    assert saved_ticket is not None
    assert saved_ticket.priority == "high"
    assert saved_ticket.status == "pending"


def test_database_failure_does_not_report_false_booking(mongo_repo):
    class BrokenPostgresRepo:
        def upsert_customer(self, **kwargs):
            raise ConnectionError("PostgreSQL connection refused")

    persistence = WorkflowPersistenceService(
        postgres_repo=BrokenPostgresRepo(),
        mongo_repo=mongo_repo,
    )
    update = persistence.persist_workflow_result(
        {
            "customer_id": "C001",
            "visit_id": "V001",
            "final_decision": "confirmed",
            "assigned_technician_id": "T001",
            "assigned_slot": "10 AM - 12 PM",
        }
    )

    assert update["final_decision"] == "human_review"
    assert update["needs_human"] is True
    assert "PostgreSQL connection refused" in update["persistence_error"]


def test_opt_out_persists_and_blocks_a_subsequent_call(pg_repo, mongo_repo):
    persistence = WorkflowPersistenceService(
        postgres_repo=pg_repo,
        mongo_repo=mongo_repo,
        default_appointment_date="2026-12-30",
    )
    persisted_graph = build_graph(persistence=persistence)
    opt_out_result = persisted_graph.invoke(
        {
            "customer_id": "C001",
            "visit_id": "V_OPT_OUT",
            "raw_call_response": (
                "Do not call me again. I do not want any more calls."
            ),
            "transcript": [],
        }
    )

    assert opt_out_result["customer_choice"] == "opt_out"
    assert opt_out_result["final_decision"] == "no_action"
    assert pg_repo.get_customer("C001").do_not_call is True

    later_call = persisted_graph.invoke(
        {
            "customer_id": "C001",
            "visit_id": "V_BLOCKED",
            "raw_call_response": "1",
            "raw_detail_response": "This must not reach detail extraction.",
            "transcript": [],
        }
    )

    assert later_call["pre_call_check"] == "blocked"
    assert later_call["call_blocked"] is True
    assert later_call["call_status"] == "not_started"
    assert later_call["final_decision"] == "no_action"
    assert later_call.get("appliance_problem", "") == ""
    assert len(mongo_repo.get_decision_logs("C001")) == 2
    assert any(
        item["event_type"] == "blocked_call"
        for item in mongo_repo.get_transcripts("C001")
    )


def test_customer_upsert_does_not_clear_opt_out(pg_repo):
    pg_repo.upsert_customer("C001", do_not_call=True)
    customer = pg_repo.upsert_customer("C001", customer_name="Updated Name")

    assert customer.do_not_call is True


def test_scheduling_read_failure_escalates_without_booking(pg_repo, mongo_repo, monkeypatch):
    def failed_list_technicians():
        raise ConnectionError("read failed")

    monkeypatch.setattr(pg_repo, "list_technicians", failed_list_technicians)
    persistence = WorkflowPersistenceService(
        postgres_repo=pg_repo,
        mongo_repo=mongo_repo,
    )
    persisted_graph = build_graph(persistence=persistence)
    monkeypatch.setattr(
        "app.agents.detail_agent.extract_repair_details",
        lambda msg: RepairDetails(
            appliance_problem="Fridge repair",
            address_landmark="Near City Hospital",
            preferred_time_slot="10 AM - 12 PM",
            language="English",
            details_complete=True,
            needs_human=False,
            human_reason="",
        ),
    )

    result = persisted_graph.invoke(
        {
            "customer_id": "C001",
            "visit_id": "V_DB_READ_FAIL",
            "raw_call_response": "1",
            "raw_detail_response": "Fridge repair near City Hospital at 10 AM - 12 PM.",
            "transcript": [],
        }
    )

    assert result["final_decision"] == "human_review"
    assert result["needs_human"] is True
    assert "connectionerror" in result["human_reason"].lower()
    assert result.get("assigned_technician_id", "") == ""


def test_persisted_workflow_does_not_use_mock_appointments(
    pg_repo, mongo_repo, monkeypatch
):
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    monkeypatch.setattr(
        "app.agents.detail_agent.extract_repair_details",
        lambda msg: RepairDetails(
            appliance_problem="Washing machine not spinning",
            address_landmark="Near City Hospital",
            preferred_time_slot="2 PM - 4 PM",
            language="English",
            details_complete=True,
            needs_human=False,
            human_reason="",
        ),
    )
    persistence = WorkflowPersistenceService(
        postgres_repo=pg_repo,
        mongo_repo=mongo_repo,
        default_appointment_date=tomorrow,
    )

    result = build_graph(persistence=persistence).invoke(
        {
            "customer_id": "C002",
            "visit_id": "V_NO_MOCK_BOOKING",
            "appointment_date": tomorrow,
            "raw_call_response": "1",
            "raw_detail_response": (
                "Washing machine not spinning near City Hospital at 2 PM - 4 PM."
            ),
            "transcript": [],
        }
    )

    assert result["final_decision"] == "confirmed"
    assert result["assigned_technician_id"] == "T001"
    assert pg_repo.get_appointment("V_NO_MOCK_BOOKING").status == "confirmed"


def test_persisted_cancellation_updates_the_existing_appointment(pg_repo, mongo_repo):
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    pg_repo.book_appointment(
        visit_id="V_CANCEL_EXISTING",
        customer_id="C001",
        appliance_problem="Washing machine issue",
        appointment_date=tomorrow,
        preferred_time_slot="10 AM - 12 PM",
        assigned_technician_id="T001",
        status="confirmed",
    )
    persistence = WorkflowPersistenceService(
        postgres_repo=pg_repo,
        mongo_repo=mongo_repo,
        default_appointment_date=tomorrow,
    )

    result = build_graph(persistence=persistence).invoke(
        {
            "customer_id": "C001",
            "visit_id": "V_CANCEL_EXISTING",
            "raw_call_response": "2",
            "transcript": [],
        }
    )

    assert result["final_decision"] == "cancelled"
    assert pg_repo.get_appointment("V_CANCEL_EXISTING").status == "cancelled"


def test_audio_transcription_persisted_in_mongo_normal_and_rag(pg_repo, mongo_repo, monkeypatch):
    from app.services.knowledge_answer import KnowledgeAnswer

    # 1. Normal extraction branch with audio_path
    monkeypatch.setattr(
        "app.agents.detail_agent.transcribe_audio_file",
        lambda path: "Meri washing machine ka drum nahi ghoom raha, City Hospital ke paas, 10 AM - 12 PM",
    )
    monkeypatch.setattr(
        "app.agents.detail_agent.extract_repair_details",
        lambda msg: RepairDetails(
            appliance_problem="Washing machine drum not spinning",
            address_landmark="Near City Hospital",
            preferred_time_slot="10 AM - 12 PM",
            language="Mixed",
            details_complete=True,
            needs_human=False,
            human_reason="",
        ),
    )

    persistence = WorkflowPersistenceService(
        postgres_repo=pg_repo,
        mongo_repo=mongo_repo,
        default_appointment_date="2026-12-30",
    )
    persisted_graph = build_graph(persistence=persistence)

    res1 = persisted_graph.invoke(
        {
            "customer_id": "C001",
            "customer_name": "Aarav Sharma",
            "visit_id": "V_AUDIO_1",
            "raw_call_response": "1",
            "audio_path": "sample_audio.wav",
            "transcript": [],
        }
    )

    assert res1["final_decision"] == "confirmed"
    transcripts_c1 = mongo_repo.get_transcripts("C001")
    audio_docs = [t for t in transcripts_c1 if t["agent_name"] == "audio_transcription"]
    assert len(audio_docs) == 1
    assert "Meri washing machine ka drum nahi ghoom raha" in audio_docs[0]["raw_customer_input"]
    assert audio_docs[0]["event_type"] == "audio_transcription"

    # 2. RAG branch with audio_path
    monkeypatch.setattr(
        "app.agents.detail_agent.transcribe_audio_file",
        lambda path: "What is the inspection charge?",
    )
    monkeypatch.setattr(
        "app.agents.detail_agent.answer_customer_question",
        lambda q: KnowledgeAnswer(
            answer="Demo inspection charge is ₹199.",
            supported_by_context=True,
            needs_human=False,
            human_reason="",
        ),
    )

    res2 = persisted_graph.invoke(
        {
            "customer_id": "C002",
            "visit_id": "V_AUDIO_2",
            "raw_call_response": "1",
            "audio_path": "question.wav",
            "transcript": [],
        }
    )
    transcripts_c2 = mongo_repo.get_transcripts("C002")
    assert any(
        t["agent_name"] == "audio_transcription"
        and t["raw_customer_input"] == "What is the inspection charge?"
        for t in transcripts_c2
    )
    assert any(t["agent_name"] == "detail_agent_rag" for t in transcripts_c2)
    assert res2["raw_detail_response"] == "What is the inspection charge?"


def test_audio_transcription_failure_routes_to_human_review(pg_repo, mongo_repo, monkeypatch):
    def broken_transcribe(path):
        raise ValueError("Audio file is empty.")

    monkeypatch.setattr("app.agents.detail_agent.transcribe_audio_file", broken_transcribe)

    persistence = WorkflowPersistenceService(postgres_repo=pg_repo, mongo_repo=mongo_repo)
    persisted_graph = build_graph(persistence=persistence)

    result = persisted_graph.invoke(
        {
            "customer_id": "C001",
            "visit_id": "V_AUDIO_FAIL",
            "raw_call_response": "1",
            "audio_path": "empty.wav",
            "transcript": [],
        }
    )

    assert result["final_decision"] == "human_review"
    assert result["needs_human"] is True
    assert "audio transcription failed" in result["human_reason"].lower()
    assert result.get("appliance_problem", "") == ""
    assert result["human_review_ticket"]["priority"] == "normal"


def test_postgres_conflict_prevents_mock_slot_assignment(pg_repo, mongo_repo, monkeypatch):
    # Pre-book T001 in PostgreSQL for tomorrow 10 AM - 12 PM
    tomorrow = "2026-12-30"
    pg_repo.book_appointment(
        visit_id="V_PRE_1",
        customer_id="C001",
        appliance_problem="Washer",
        appointment_date=tomorrow,
        preferred_time_slot="10 AM - 12 PM",
        assigned_technician_id="T001",
        status="confirmed",
    )

    monkeypatch.setattr(
        "app.agents.detail_agent.extract_repair_details",
        lambda msg: RepairDetails(
            appliance_problem="AC not cooling",
            address_landmark="Near Metro Gate 2",
            preferred_time_slot="10:00 AM - 12:00 PM",
            language="English",
            details_complete=True,
            needs_human=False,
            human_reason="",
        ),
    )

    persistence = WorkflowPersistenceService(
        postgres_repo=pg_repo,
        mongo_repo=mongo_repo,
        default_appointment_date=tomorrow,
    )
    persisted_graph = build_graph(persistence=persistence)

    res = persisted_graph.invoke(
        {
            "customer_id": "C002",
            "visit_id": "V_NEW_2",
            "appointment_date": tomorrow,
            "raw_call_response": "1",
            "raw_detail_response": "AC not cooling near Metro Gate 2 at 10:00 AM - 12:00 PM.",
            "transcript": [],
        }
    )

    # T001 is already booked in PostgreSQL, so decision_node must skip T001 and assign T002
    assert res["final_decision"] == "confirmed"
    assert res["assigned_technician_id"] == "T002"
    assert res["assigned_slot"] == "10 AM - 12 PM"


def test_scenario_5_refuses_to_invent_a_full_slot(pg_repo, mongo_repo):
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    persistence = WorkflowPersistenceService(
        postgres_repo=pg_repo,
        mongo_repo=mongo_repo,
        default_appointment_date=tomorrow,
    )

    with pytest.raises(RuntimeError, match="No fully occupied appointment slot"):
        _scenario_input(5, persistence, "SCENARIO_5")


def test_scenario_5_uses_existing_full_slot_and_real_workflow(
    pg_repo, mongo_repo, monkeypatch
):
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    for visit_id, customer_id, technician_id in (
        ("V_EXISTING_1", "C001", "T001"),
        ("V_EXISTING_2", "C002", "T002"),
    ):
        pg_repo.book_appointment(
            visit_id=visit_id,
            customer_id=customer_id,
            appliance_problem="Existing repair",
            appointment_date=tomorrow,
            preferred_time_slot="10 AM - 12 PM",
            assigned_technician_id=technician_id,
            status="confirmed",
        )

    persistence = WorkflowPersistenceService(
        postgres_repo=pg_repo,
        mongo_repo=mongo_repo,
        default_appointment_date=tomorrow,
    )
    state, label, note = _scenario_input(5, persistence, "SCENARIO_5")
    assert label == "Existing PostgreSQL slot conflict"
    assert "2 active booking(s)" in note

    monkeypatch.setattr(
        "app.agents.detail_agent.extract_repair_details",
        lambda msg: RepairDetails(
            appliance_problem="Refrigerator not cooling",
            address_landmark="Near City Hospital",
            preferred_time_slot="10 AM - 12 PM",
            language="English",
            details_complete=True,
            needs_human=False,
            human_reason="",
        ),
    )

    result = build_graph(persistence=persistence).invoke(state)

    assert result["final_decision"] == "human_review"
    assert "no available technician" in result["human_reason"].lower()
    assert pg_repo.get_appointment(state["visit_id"]) is None

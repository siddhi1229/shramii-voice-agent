"""Stage 3 Human Handoff workflow tests (mocked external services, no database)."""

from app.agents.schemas import RepairDetails
from app.graph import graph, human_review_node
from app.services.knowledge_answer import KnowledgeAnswer


def test_burning_smell_creates_high_priority_ticket(monkeypatch):
    monkeypatch.setattr(
        "app.agents.detail_agent.extract_repair_details",
        lambda msg: RepairDetails(
            appliance_problem="Washing machine has a burning smell",
            address_landmark="Near City Hospital",
            preferred_time_slot="10 AM - 12 PM",
            language="English",
            details_complete=True,
            needs_human=True,
            human_reason="Burning smell safety concern",
        ),
    )

    result = graph.invoke(
        {
            "customer_id": "C001",
            "customer_name": "Aarav Sharma",
            "visit_id": "V001",
            "raw_call_response": "1",
            "raw_detail_response": "My washing machine has a burning smell near City Hospital at 10 AM - 12 PM.",
            "transcript": [],
        }
    )

    ticket = result["human_review_ticket"]
    assert result["final_decision"] == "human_review"
    assert ticket["ticket_id"].startswith("HR-")
    assert ticket["priority"] == "high"
    assert ticket["status"] == "pending"


def test_overheating_without_burning_smell_creates_high_priority_ticket(monkeypatch):
    monkeypatch.setattr(
        "app.agents.detail_agent.extract_repair_details",
        lambda msg: RepairDetails(
            appliance_problem="Refrigerator has an electrical issue",
            address_landmark="Near City Hospital",
            preferred_time_slot="10 AM - 12 PM",
            language="English",
            details_complete=True,
            needs_human=False,
            human_reason="",
        ),
    )

    result = graph.invoke(
        {
            "customer_id": "C_OVERHEAT",
            "visit_id": "V_OVERHEAT",
            "raw_call_response": "1",
            "raw_detail_response": (
                "My refrigerator is producing a burning smell. "
                "Something may be overheating."
            ),
            "transcript": [],
        }
    )

    assert result["final_decision"] == "human_review"
    assert result["needs_human"] is True
    assert result["human_review_ticket"]["priority"] == "high"
    assert result.get("assigned_technician_id", "") == ""


def test_safety_signal_escalates_when_detail_extraction_fails(monkeypatch):
    def fail_extraction(message):
        raise RuntimeError("model unavailable")

    monkeypatch.setattr(
        "app.agents.detail_agent.extract_repair_details",
        fail_extraction,
    )

    result = graph.invoke(
        {
            "customer_id": "C_EXTRACTION_FAIL",
            "visit_id": "V_EXTRACTION_FAIL",
            "raw_call_response": "1",
            "raw_detail_response": (
                "My refrigerator is producing a burning smell near City Hospital."
            ),
            "transcript": [],
        }
    )

    assert result["final_decision"] == "human_review"
    assert result["needs_human"] is True
    assert result["detail_extraction_error"] == "RuntimeError"
    assert result["human_review_ticket"]["priority"] == "high"
    assert "switch off" in result["call_message"].lower()
    assert any(
        entry.get("event_type") == "extraction_failed"
        for entry in result["human_review_ticket"]["transcript"]
    )


def test_conflicting_availability_escalates_when_detail_extraction_fails(
    monkeypatch,
):
    def fail_extraction(message):
        raise RuntimeError("model unavailable")

    monkeypatch.setattr(
        "app.agents.detail_agent.extract_repair_details",
        fail_extraction,
    )

    result = graph.invoke(
        {
            "customer_id": "C_CONFLICT_FAIL",
            "visit_id": "V_CONFLICT_FAIL",
            "raw_call_response": "1",
            "raw_detail_response": "Actually, I will not be home tomorrow.",
            "transcript": [],
        }
    )

    assert result["final_decision"] == "human_review"
    assert result["needs_human"] is True
    assert "will not be home" in result["human_reason"].lower()
    assert result["human_review_ticket"]["priority"] == "normal"
    assert result["detail_extraction_error"] == "RuntimeError"


def test_smoke_or_gas_leak_creates_high_priority_ticket(monkeypatch):
    monkeypatch.setattr(
        "app.agents.detail_agent.extract_repair_details",
        lambda msg: RepairDetails(
            appliance_problem="Smoke and gas leak near refrigerator",
            address_landmark="Near Metro Gate 2",
            preferred_time_slot="2 PM - 4 PM",
            language="English",
            details_complete=True,
            needs_human=True,
            human_reason="Smoke and gas leak reported",
        ),
    )

    result = graph.invoke(
        {
            "customer_id": "C002",
            "visit_id": "V002",
            "raw_call_response": "1",
            "raw_detail_response": "There is smoke and a gas leak from the appliance.",
            "transcript": [],
        }
    )

    ticket = result["human_review_ticket"]
    assert ticket["priority"] == "high"
    assert ticket["status"] == "pending"
    assert ticket["customer_name"] == ""  # Not fabricated when omitted


def test_incomplete_details_create_normal_priority_ticket(monkeypatch):
    monkeypatch.setattr(
        "app.agents.detail_agent.extract_repair_details",
        lambda msg: RepairDetails(
            appliance_problem="Fridge not cooling",
            address_landmark="",
            preferred_time_slot="",
            language="English",
            details_complete=False,
            needs_human=True,
            human_reason="Missing address landmark and preferred time slot",
        ),
    )

    result = graph.invoke(
        {
            "customer_id": "C003",
            "customer_name": "Priya Nair",
            "visit_id": "V003",
            "raw_call_response": "1",
            "raw_detail_response": "My fridge is not cooling.",
            "transcript": [],
        }
    )

    ticket = result["human_review_ticket"]
    assert result["final_decision"] == "human_review"
    assert ticket["priority"] == "normal"
    assert ticket["status"] == "pending"
    assert ticket["address_landmark"] == ""
    assert ticket["preferred_time_slot"] == ""


def test_unsupported_knowledge_question_creates_normal_priority_ticket(monkeypatch):
    monkeypatch.setattr(
        "app.agents.detail_agent.answer_customer_question",
        lambda q: KnowledgeAnswer(
            answer="I cannot confirm live technician GPS location. A human agent will assist you.",
            supported_by_context=False,
            needs_human=True,
            human_reason="Unsupported question outside knowledge base",
        ),
    )

    result = graph.invoke(
        {
            "customer_id": "C004",
            "raw_call_response": "1",
            "raw_detail_response": "Where is my technician's live GPS location?",
            "transcript": [],
        }
    )

    ticket = result["human_review_ticket"]
    assert result["final_decision"] == "human_review"
    assert ticket["priority"] == "normal"
    assert ticket["status"] == "pending"
    assert ticket["human_reason"]


def test_normal_confirmed_appointment_does_not_create_ticket(monkeypatch):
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

    result = graph.invoke(
        {
            "customer_id": "C001",
            "visit_id": "V001",
            "raw_call_response": "1",
            "raw_detail_response": "Washing machine drum not spinning near City Hospital at 10 AM - 12 PM.",
            "transcript": [],
        }
    )

    assert result["final_decision"] == "confirmed"
    assert result.get("human_review_ticket") is None


def test_opt_out_does_not_create_ticket():
    result = graph.invoke(
        {
            "customer_id": "C001",
            "raw_call_response": "do not call me again",
            "transcript": [],
        }
    )

    assert result["customer_choice"] == "opt_out"
    assert result["do_not_call"] is True
    assert result["workflow_status"] == "opted_out"
    assert result["final_decision"] == "no_action"
    assert result.get("human_review_ticket") is None


def test_ticket_contains_available_context_and_no_duplicate_on_reinvoke(monkeypatch):
    monkeypatch.setattr(
        "app.agents.detail_agent.extract_repair_details",
        lambda msg: RepairDetails(
            appliance_problem="AC sparks from plug",
            address_landmark="Opposite Central Park",
            preferred_time_slot="4 PM - 6 PM",
            language="English",
            details_complete=True,
            needs_human=True,
            human_reason="Sparks safety concern",
        ),
    )

    result = graph.invoke(
        {
            "customer_id": "C005",
            "customer_name": "Rohan Das",
            "visit_id": "V005",
            "raw_call_response": "1",
            "raw_detail_response": "AC sparks from plug opposite Central Park at 4 PM - 6 PM.",
            "transcript": [],
        }
    )

    ticket = result["human_review_ticket"]
    assert ticket["customer_id"] == "C005"
    assert ticket["customer_name"] == "Rohan Das"
    assert ticket["visit_id"] == "V005"
    assert ticket["appliance_problem"] == "AC sparks from plug"
    assert ticket["address_landmark"] == "Opposite Central Park"
    assert ticket["preferred_time_slot"] == "4 PM - 6 PM"
    assert len(ticket["transcript"]) == 3

    # Re-invoking human_review_node on the same state must not overwrite/duplicate the ticket
    second_pass = human_review_node(result)
    assert second_pass["human_review_ticket"]["ticket_id"] == ticket["ticket_id"]


def test_existing_cancel_and_reschedule_routes_still_work(monkeypatch):
    cancel_result = graph.invoke(
        {
            "customer_id": "C001",
            "visit_id": "V001",
            "raw_call_response": "2",
            "transcript": [],
        }
    )
    assert cancel_result["final_decision"] == "cancelled"
    assert cancel_result.get("human_review_ticket") is None
    assert "C002" in cancel_result["human_reason"]

    monkeypatch.setattr(
        "app.agents.detail_agent.extract_repair_details",
        lambda msg: RepairDetails(
            appliance_problem="AC not cooling",
            address_landmark="Near Metro Gate 2",
            preferred_time_slot="10 AM - 12 PM",
            language="English",
            details_complete=True,
            needs_human=False,
            human_reason="",
        ),
    )
    reschedule_result = graph.invoke(
        {
            "customer_id": "C001",
            "visit_id": "V001",
            "raw_call_response": "3",
            "raw_detail_response": "AC not cooling near Metro Gate 2 at 10 AM - 12 PM.",
            "transcript": [],
        }
    )
    assert reschedule_result["final_decision"] == "rescheduled"
    assert reschedule_result.get("human_review_ticket") is None

"""Stage 5: End-to-end validation of all 8 assignment scenarios (mocked LLM/DB)."""

from app.agents.schemas import RepairDetails
from app.graph import graph
from app.services.knowledge_answer import KnowledgeAnswer


def test_scenario_1_invalid_keypad_response():
    result = graph.invoke(
        {
            "customer_id": "C001",
            "visit_id": "V001",
            "raw_call_response": "7",
            "transcript": [],
        }
    )

    assert result["customer_choice"] == "invalid"
    assert result["raw_call_response"] == "7"
    assert result["final_decision"] == "no_action"
    assert result.get("human_review_ticket") is None


def test_scenario_2_no_answer():
    result = graph.invoke(
        {
            "customer_id": "C001",
            "visit_id": "V001",
            "raw_call_response": "",
            "transcript": [],
        }
    )

    assert result["customer_choice"] == "no_answer"
    assert result["call_status"] == "no_answer"
    assert result["final_decision"] == "no_action"
    assert result.get("appliance_problem", "") == ""
    assert result.get("human_review_ticket") is None


def test_scenario_3_conflicting_confirmation(monkeypatch):
    monkeypatch.setattr(
        "app.agents.detail_agent.extract_repair_details",
        lambda msg: RepairDetails(
            appliance_problem="Washing machine not spinning",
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
            "raw_detail_response": "I will not be home at 10 AM - 12 PM.",
            "transcript": [],
        }
    )

    assert result["customer_choice"] == "confirm"
    assert result["final_decision"] == "human_review"
    assert result["needs_human"] is True
    assert "not be home" in result["human_reason"].lower()
    assert result["human_review_ticket"]["priority"] == "normal"
    assert result["human_review_ticket"]["transcript"][1]["customer_input"] == (
        "I will not be home at 10 AM - 12 PM."
    )


def test_scenario_4_ambiguous_preferred_time(monkeypatch):
    monkeypatch.setattr(
        "app.agents.detail_agent.extract_repair_details",
        lambda msg: RepairDetails(
            appliance_problem="Fridge not cooling",
            address_landmark="Near Main Market",
            preferred_time_slot="Sometime after lunch maybe.",
            language="English",
            details_complete=False,
            needs_human=True,
            human_reason="Preferred time slot is ambiguous",
        ),
    )

    result = graph.invoke(
        {
            "customer_id": "C001",
            "visit_id": "V001",
            "raw_call_response": "1",
            "raw_detail_response": "My fridge is not cooling near Main Market. Sometime after lunch maybe.",
            "transcript": [],
        }
    )

    assert result["preferred_time_slot"] == "Sometime after lunch maybe."
    assert result["details_complete"] is False
    assert result["final_decision"] == "human_review"
    assert result["human_review_ticket"]["priority"] == "normal"
    assert result["human_review_ticket"]["status"] == "pending"


def test_scenario_5_full_slot_request(monkeypatch):
    # In data/mock_data.py, T002 is already booked for 4 PM - 6 PM by C010,
    # and T001 only covers 10 AM - 12 PM and 2 PM - 4 PM.
    monkeypatch.setattr(
        "app.agents.detail_agent.extract_repair_details",
        lambda msg: RepairDetails(
            appliance_problem="AC not cooling",
            address_landmark="Near Metro Gate 2",
            preferred_time_slot="4 PM - 6 PM",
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
            "raw_detail_response": "My AC is not cooling near Metro Gate 2 at 4 PM - 6 PM.",
            "transcript": [],
        }
    )

    assert result["final_decision"] == "human_review"
    assert result["needs_human"] is True
    assert result.get("assigned_technician_id", "") == ""
    assert "double-booking" in result["human_reason"].lower()
    assert result["human_review_ticket"]["priority"] == "normal"


def test_scenario_6_burning_smell(monkeypatch):
    monkeypatch.setattr(
        "app.agents.detail_agent.extract_repair_details",
        lambda msg: RepairDetails(
            appliance_problem="Washing machine has a burning smell",
            address_landmark="Near City Hospital",
            preferred_time_slot="10 AM - 12 PM",
            language="English",
            details_complete=True,
            needs_human=True,
            human_reason="Burning smell reported",
        ),
    )

    result = graph.invoke(
        {
            "customer_id": "C001",
            "visit_id": "V001",
            "raw_call_response": "1",
            "raw_detail_response": "My washing machine has a burning smell near City Hospital at 10 AM - 12 PM.",
            "transcript": [],
        }
    )

    assert result["final_decision"] == "human_review"
    assert result["needs_human"] is True
    assert "switch off" in result["call_message"].lower()
    assert result["human_review_ticket"]["priority"] == "high"
    assert result["human_review_ticket"]["status"] == "pending"


def test_scenario_7_unknown_repair_cost(monkeypatch):
    monkeypatch.setattr(
        "app.agents.detail_agent.answer_customer_question",
        lambda q: KnowledgeAnswer(
            answer="I cannot confirm the exact repair price for that appliance from our price list. A human agent will assist you.",
            supported_by_context=False,
            needs_human=True,
            human_reason="Requested repair price is not in the price list",
        ),
    )

    result = graph.invoke(
        {
            "customer_id": "C001",
            "visit_id": "V001",
            "raw_call_response": "1",
            "raw_detail_response": "How much does it cost to repair a commercial industrial chiller?",
            "transcript": [],
        }
    )

    assert "cannot confirm" in result["call_message"].lower()
    assert result["final_decision"] == "human_review"
    assert result["needs_human"] is True
    assert result["supported_by_context"] is False
    assert result["human_review_ticket"]["priority"] == "normal"


def test_scenario_8_do_not_call_again():
    result = graph.invoke(
        {
            "customer_id": "C001",
            "visit_id": "V001",
            "raw_call_response": (
                "Do not call me again. I do not want any more calls."
            ),
            "transcript": [],
        }
    )

    assert result["customer_choice"] == "opt_out"
    assert result["do_not_call"] is True
    assert result["workflow_status"] == "opted_out"
    assert result["final_decision"] == "no_action"
    assert result.get("human_review_ticket") is None

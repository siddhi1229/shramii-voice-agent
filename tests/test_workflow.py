"""End-to-end LangGraph integration tests for Milestone 5."""

from app.graph import graph


def _invoke(
    raw_call_response: str,
    raw_detail_response: str = "",
    customer_id: str = "C001",
    customer_name: str = "Aarav Sharma",
):
    return graph.invoke(
        {
            "customer_id": customer_id,
            "customer_name": customer_name,
            "visit_id": "V001",
            "raw_call_response": raw_call_response,
            "raw_detail_response": raw_detail_response,
            "transcript": [],
        }
    )


def test_confirm_details_decision():
    result = _invoke(
        "1",
        "My washing machine drum is not spinning. I live near City Hospital. Please confirm for 10 AM - 12 PM.",
    )

    assert result["customer_choice"] == "confirm"
    assert result["final_decision"] == "confirmed"
    assert result["needs_human"] is False
    assert result["assigned_technician_id"]
    assert result["assigned_slot"]
    assert result["human_reason"]
    assert result.get("human_review_ticket") is None
    assert [t["agent"] for t in result["transcript"]] == [
        "calling_agent",
        "customer",
        "decision_agent",
    ]
    assert "confirmed" not in result["call_message"].lower()
    assert "confirmed" not in result["transcript"][0]["agent_response"].lower()
    assert "confirmed" in result["transcript"][2]["reason"].lower()


def test_reschedule_details_decision():
    result = _invoke(
        "3",
        "My AC is not cooling. Near Metro Gate 2. Please reschedule to 10 AM - 12 PM.",
    )

    assert result["customer_choice"] == "reschedule"
    assert result["final_decision"] == "rescheduled"
    assert result["needs_human"] is False
    assert result["assigned_technician_id"]
    assert result["assigned_slot"]
    assert result["human_reason"]
    assert [t["agent"] for t in result["transcript"]] == [
        "calling_agent",
        "customer",
        "decision_agent",
    ]


def test_cancel_decision_and_waiting_list_allocation():
    result = _invoke("2")

    assert result["customer_choice"] == "cancel"
    assert result["final_decision"] == "cancelled"
    assert result["needs_human"] is False
    assert "C002" in result["human_reason"]
    assert "2 PM - 4 PM" in result["human_reason"]
    assert [t["agent"] for t in result["transcript"]] == ["calling_agent", "decision_agent"]


def test_invalid_input_routes_to_no_action():
    result = _invoke("9")

    assert result["customer_choice"] == "invalid"
    assert result["final_decision"] == "no_action"
    assert result["needs_human"] is False
    assert result["human_reason"]


def test_no_answer_routes_to_no_action():
    result = _invoke("no_answer")

    assert result["customer_choice"] == "no_answer"
    assert result["final_decision"] == "no_action"
    assert result["needs_human"] is False
    assert result["human_reason"]


def test_opt_out_routes_to_no_action():
    result = _invoke("do not call me again")

    assert result["customer_choice"] == "opt_out"
    assert result["do_not_call"] is True
    assert result["workflow_status"] == "opted_out"
    assert result["final_decision"] == "no_action"
    assert result["needs_human"] is False
    assert result["human_reason"]
    assert result.get("human_review_ticket") is None


def test_urgent_safety_concern_routes_to_human_review():
    result = _invoke(
        "1",
        "My washing machine has a burning smell and sparks near City Hospital at 10 AM - 12 PM.",
    )

    assert result["customer_choice"] == "confirm"
    assert result["final_decision"] == "human_review"
    assert result["needs_human"] is True
    assert "safety" in result["human_reason"].lower()
    assert "confirmed" not in result["call_message"].lower()
    assert "confirmed" not in result["transcript"][0]["agent_response"].lower()

    ticket = result["human_review_ticket"]
    assert ticket["ticket_id"].startswith("HR-")
    assert ticket["priority"] == "high"
    assert ticket["status"] == "pending"
    assert ticket["created_at"]
    assert ticket["customer_id"] == "C001"
    assert ticket["customer_name"] == "Aarav Sharma"
    assert ticket["visit_id"] == "V001"
    assert ticket["appliance_problem"]
    assert ticket["address_landmark"]
    assert ticket["preferred_time_slot"]
    assert ticket["human_reason"] == result["human_reason"]
    assert [t["agent"] for t in ticket["transcript"]] == [
        "calling_agent",
        "customer",
        "decision_agent",
    ]
    assert ticket["transcript"][1]["customer_input"] == (
        "My washing machine has a burning smell and sparks near City Hospital at 10 AM - 12 PM."
    )


def test_incomplete_details_create_normal_priority_ticket():
    result = _invoke(
        "1",
        "My fridge is not cooling. Come sometime after lunch maybe.",
    )

    assert result["customer_choice"] == "confirm"
    assert result["final_decision"] == "human_review"
    assert result["needs_human"] is True

    ticket = result["human_review_ticket"]
    assert ticket["ticket_id"].startswith("HR-")
    assert ticket["priority"] == "normal"
    assert ticket["status"] == "pending"
    assert ticket["customer_id"] == "C001"
    assert ticket["customer_name"] == "Aarav Sharma"
    assert ticket["human_reason"] == result["human_reason"]
    assert len(ticket["transcript"]) == 3
    assert ticket["transcript"][1]["customer_input"] == (
        "My fridge is not cooling. Come sometime after lunch maybe."
    )

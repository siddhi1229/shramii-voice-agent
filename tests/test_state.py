
from app.state import VoiceAgentState


def test_state_creation():
    state: VoiceAgentState = {
        "customer_id": "C001",
        "customer_name": "Rahul Sharma",
        "call_status": "answered",
        "customer_choice": "confirm",
        "needs_human": False,
    }

    assert state["customer_id"] == "C001"
    assert state["customer_choice"] == "confirm"
    assert state["needs_human"] is False


def test_state_can_be_updated():
    state: VoiceAgentState = {
        "customer_id": "C001",
        "customer_choice": "confirm",
    }

    state["appliance_problem"] = "Washing machine drum not spinning"

    assert state["appliance_problem"] == (
        "Washing machine drum not spinning"
    )

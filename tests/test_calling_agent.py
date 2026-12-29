
from app.agents.calling_agent import calling_agent
from app.graph import graph


def run_call(response):
    initial_state = {
        "customer_id": "C001",
        "raw_call_response": response,
        "raw_detail_response": (
            "My washing machine drum is not spinning. "
            "I live near City Hospital. "
            "Please come between 10 AM and 12 PM."
        ),
        "transcript": []
    }

    return graph.invoke(initial_state)


def test_customer_confirms():
    result = run_call("1")

    assert result["customer_choice"] == "confirm"
    assert result["call_status"] == "answered"
    assert result["appliance_problem"]
    assert result["address_landmark"]
    assert result["preferred_time_slot"]


def test_customer_cancels():
    result = run_call("2")

    assert result["customer_choice"] == "cancel"
    assert result["workflow_status"] == "cancelled"


def test_customer_reschedules():
    result = run_call("3")

    assert result["customer_choice"] == "reschedule"
    assert result["call_status"] == "answered"
    assert result["appliance_problem"]
    assert result["address_landmark"]
    assert result["preferred_time_slot"]


def test_invalid_key():
    result = run_call("7")

    assert result["customer_choice"] == "invalid"
    assert result["response_saved"] is True


def test_no_answer():
    result = run_call("no_answer")

    assert result["call_status"] == "no_answer"
    assert result["customer_choice"] == "no_answer"


def test_opt_out():
    response = "Do not call me again. I do not want any more calls."
    result = run_call(response)

    assert result["customer_choice"] == "opt_out"
    assert result["do_not_call"] is True
    assert result["workflow_status"] == "opted_out"
    assert result["transcript"][0]["customer_input"] == response


def test_calling_agent_does_not_prematurely_confirm_on_press_1():
    result = calling_agent({"raw_call_response": "1", "transcript": []})

    assert result["customer_choice"] == "confirm"
    assert result["workflow_status"] == "awaiting_details"
    assert "confirmed" not in result["call_message"].lower()
    assert "confirmed" not in result["transcript"][0]["agent_response"].lower()



import re


OPT_OUT_PHRASES = (
    "do not call me again",
    "do not call again",
    "do not contact me",
    "don t call me again",
    "dont call me again",
    "don t call again",
    "dont call again",
    "stop calling",
    "no more calls",
    "opt out",
)


def calling_agent(state: dict) -> dict:
    """
    Simulates a customer phone call.
    Interprets the customer's response and updates shared state.
    """

    raw_response = str(state.get("raw_call_response", "") or "").strip()
    response = raw_response.lower()
    normalized_response = re.sub(r"[\W_]+", " ", response).strip()

    # Default values
    call_status = "answered"
    customer_choice = "invalid"
    message = "Invalid input. Please press 1, 2 or 3."
    workflow_status = "call_completed"
    do_not_call = False

    # Handle no answer
    if response in ["no_answer", "no answer", ""]:
        call_status = "no_answer"
        customer_choice = "no_answer"
        message = "We could not reach you. We will record this attempt."
        workflow_status = "no_answer"

    # Handle opt-out
    elif any(phrase in normalized_response for phrase in OPT_OUT_PHRASES):
        customer_choice = "opt_out"
        do_not_call = True
        message = "Your request has been recorded. We will not call you again."
        workflow_status = "opted_out"

    # Handle keypad choices
    elif response == "1":
        customer_choice = "confirm"
        message = "Thank you! Let us collect your repair details to proceed."
        workflow_status = "awaiting_details"

    elif response == "2":
        customer_choice = "cancel"
        message = "Your repair visit has been cancelled."
        workflow_status = "cancelled"

    elif response == "3":
        customer_choice = "reschedule"
        message = "Sure! Let us collect your preferred time."
        workflow_status = "awaiting_details"

    # Record the interaction
    transcript_entry = {
        "agent": "calling_agent",
        "customer_input": raw_response,
        "agent_response": message,
        "choice": customer_choice
    }

    previous_transcript = state.get("transcript", [])

    return {
        "call_status": call_status,
        "customer_choice": customer_choice,
        "do_not_call": do_not_call,
        "call_message": message,
        "workflow_status": workflow_status,
        "response_saved": True,
        "transcript": previous_transcript + [transcript_entry]
    }

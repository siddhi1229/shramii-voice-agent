

def calling_agent(state: dict) -> dict:
    """
    Simulates a customer phone call.
    Interprets the customer's response and updates shared state.
    """

    response = state.get("raw_call_response", "").strip().lower()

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
    elif response in ["do not call me again", "stop calling", "opt out"]:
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
        "customer_input": response,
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

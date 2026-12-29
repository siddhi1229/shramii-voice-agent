
from typing import TypedDict, Literal


class VoiceAgentState(TypedDict, total=False):
    """
    Shared state passed between all three agents.
    Each agent updates only the fields it is responsible for.
    """

    # Customer identification
    raw_detail_response: str
    audio_path: str
    do_not_call: bool
    call_blocked: bool
    pre_call_error: str
    detail_extraction_error: str
    call_message: str
    response_saved: bool
    customer_id: str
    customer_name: str
    visit_id: str
    appointment_date: str
    customer_question: str

    # Calling agent
    call_status: Literal[
        "not_started",
        "answered",
        "no_answer",
        "failed"
    ]
    pre_call_check: Literal["not_configured", "clear", "blocked", "failed"]

    customer_choice: Literal[
        "confirm",
        "cancel",
        "reschedule",
        "invalid",
        "opt_out",
        "no_answer"
    ]

    raw_call_response: str

    # Detail agent
    appliance_problem: str
    address_landmark: str
    preferred_time_slot: str

    # Extraction and validation
    language: Literal["English", "Hindi", "Mixed"]
    details_complete: bool
    supported_by_context: bool

    # Decision agent
    needs_human: bool
    human_reason: str
    human_review_ticket: dict
    final_decision: Literal[
        "confirmed",
        "cancelled",
        "rescheduled",
        "waiting_list",
        "human_review",
        "no_action"
    ]

    # Scheduling
    assigned_technician_id: str
    assigned_slot: str

    # Workflow tracking
    workflow_status: str
    transcript: list


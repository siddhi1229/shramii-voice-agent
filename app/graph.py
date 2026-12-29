import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Optional

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from langgraph.graph import StateGraph, START, END

from app.state import VoiceAgentState
from app.agents.calling_agent import calling_agent
from app.agents.detail_agent import detail_agent
from app.agents.decision_agent import decision_agent
from app.agents.schemas import HumanReviewTicket
from app.database.repositories import WorkflowPersistenceService
from data.mock_data import get_fresh_mock_data


def route_after_call(
    state: VoiceAgentState,
) -> Literal["details", "decision"]:
    """Route confirm/reschedule to detail_agent, and all other outcomes to decision_node."""
    choice = state.get("customer_choice")

    if choice in ("confirm", "reschedule"):
        return "details"

    return "decision"


def pre_call_check_node(
    state: VoiceAgentState,
    persistence: Optional[WorkflowPersistenceService],
) -> dict:
    """Block known opted-out customers before the Calling Agent runs."""
    if persistence is None or persistence.postgres_repo is None:
        return {"pre_call_check": "not_configured"}

    customer_id = str(state.get("customer_id") or "")
    if not customer_id:
        return {"pre_call_check": "clear"}

    try:
        customer = persistence.postgres_repo.get_customer(customer_id)
    except Exception as exc:
        reason = (
            "Could not verify the customer's do-not-call status "
            f"({type(exc).__name__}); no simulated call was started."
        )
        transcript = list(state.get("transcript", []))
        transcript.append(
            {
                "agent": "calling_agent",
                "customer_input": "",
                "agent_response": reason,
                "choice": "blocked",
                "event_type": "pre_call_check_failed",
            }
        )
        return {
            "pre_call_check": "failed",
            "call_blocked": True,
            "call_status": "failed",
            "call_message": reason,
            "final_decision": "human_review",
            "needs_human": True,
            "human_reason": reason,
            "workflow_status": "human_review",
            "response_saved": True,
            "pre_call_error": type(exc).__name__,
            "transcript": transcript,
        }

    if customer is None or not customer.do_not_call:
        return {"pre_call_check": "clear"}

    reason = "This customer has opted out. No simulated call was started."
    transcript = list(state.get("transcript", []))
    transcript.append(
        {
            "agent": "calling_agent",
            "customer_input": "",
            "agent_response": reason,
            "choice": "opt_out",
            "event_type": "blocked_call",
        }
    )
    return {
        "pre_call_check": "blocked",
        "call_blocked": True,
        "call_status": "not_started",
        "customer_choice": "opt_out",
        "do_not_call": True,
        "call_message": reason,
        "workflow_status": "opted_out",
        "response_saved": True,
        "transcript": transcript,
    }


def route_after_pre_call_check(
    state: VoiceAgentState,
) -> Literal["call", "decision", "human_review"]:
    status = state.get("pre_call_check")
    if status == "failed":
        return "human_review"
    if status == "blocked":
        return "decision"
    return "call"


def _postgres_availability_failure(state: VoiceAgentState, exc: Exception) -> dict:
    """Stop scheduling when PostgreSQL records cannot be read."""
    reason = (
        "PostgreSQL scheduling data could not be loaded "
        f"({type(exc).__name__}); no appointment action was taken."
    )
    transcript = list(state.get("transcript", []))
    transcript.append(
        {
            "agent": "decision_agent",
            "final_decision": "human_review",
            "needs_human": True,
            "reason": reason,
            "assigned_technician_id": "",
            "assigned_slot": "",
        }
    )
    return {
        "final_decision": "human_review",
        "needs_human": True,
        "human_reason": reason,
        "assigned_technician_id": "",
        "assigned_slot": "",
        "workflow_status": "human_review",
        "persistence_error": reason,
        "transcript": transcript,
    }


def decision_node(
    state: VoiceAgentState,
    persistence: Optional[WorkflowPersistenceService] = None,
) -> dict:
    """Supply persisted scheduling records when available, otherwise test/demo fixtures."""
    appointments, technicians, waiting_list = get_fresh_mock_data()

    if persistence is not None and persistence.postgres_repo is not None:
        target_date = str(
            state.get("appointment_date") or persistence.default_appointment_date
        )
        appointments = []
        technicians = []
        waiting_list = []
        try:
            choice = state.get("customer_choice")
            if choice in ("confirm", "reschedule", "cancel"):
                mock_slots = {
                    tech["technician_id"]: tech.get("available_slots")
                    for tech in technicians
                }
                persisted_technicians = persistence.postgres_repo.list_technicians()
                technicians = []
                for tech in persisted_technicians:
                    candidate = {
                        "technician_id": tech.technician_id,
                        "available": tech.availability_status == "available",
                    }
                    if tech.technician_id in mock_slots:
                        candidate["available_slots"] = mock_slots[tech.technician_id]
                    technicians.append(candidate)

                for appt in persistence.postgres_repo.list_active_appointments():
                    if choice == "cancel" or appt.appointment_date == target_date:
                        appointments.append(
                            {
                                "visit_id": appt.visit_id,
                                "customer_id": appt.customer_id,
                                "technician_id": appt.assigned_technician_id,
                                "slot": appt.preferred_time_slot,
                                "status": appt.status,
                            }
                        )
        except Exception as exc:
            return _postgres_availability_failure(state, exc)

    result = decision_agent(state, appointments, technicians, waiting_list)

    if state.get("customer_choice") == "opt_out" and state.get("workflow_status"):
        result["workflow_status"] = state["workflow_status"]

    return result


URGENT_REVIEW_TERMS = (
    "burning smell",
    "burning odor",
    "burning odour",
    "burnt smell",
    "smoke",
    "sparks",
    "fire",
    "overheating",
    "overheated",
    "hot to the touch",
    "short circuit",
    "electric shock",
    "gas leak",
    "urgent safety",
    "जलने की गंध",
    "धुआँ",
    "आग",
)


def route_after_decision(
    state: VoiceAgentState,
) -> Literal["human_review", "end"]:
    """Route escalated cases to human_review_node and all other decisions to END."""
    if state.get("needs_human") is True or state.get("final_decision") == "human_review":
        return "human_review"
    return "end"


def _determine_ticket_priority(state: VoiceAgentState) -> Literal["high", "normal"]:
    """Return 'high' for urgent safety concerns and 'normal' for other review cases."""
    combined = " ".join(
        str(state.get(field, "") or "")
        for field in (
            "human_reason",
            "appliance_problem",
            "raw_detail_response",
            "customer_question",
        )
    ).lower()
    if any(term in combined for term in URGENT_REVIEW_TERMS):
        return "high"
    return "normal"


def _generate_ticket_id() -> str:
    """Create a unique human-review ticket ID."""
    return f"HR-{uuid.uuid4().hex[:8].upper()}"


def human_review_node(state: VoiceAgentState) -> dict:
    """Create a structured human-review ticket once per workflow without fabricating missing fields."""
    existing_ticket = state.get("human_review_ticket")
    if existing_ticket:
        return {
            "human_review_ticket": existing_ticket,
            "workflow_status": "human_review",
        }

    ticket = HumanReviewTicket(
        ticket_id=_generate_ticket_id(),
        customer_id=str(state.get("customer_id") or ""),
        customer_name=str(state.get("customer_name") or ""),
        visit_id=str(state.get("visit_id") or ""),
        appliance_problem=str(state.get("appliance_problem") or ""),
        address_landmark=str(state.get("address_landmark") or ""),
        preferred_time_slot=str(state.get("preferred_time_slot") or ""),
        human_reason=str(state.get("human_reason") or ""),
        priority=_determine_ticket_priority(state),
        transcript=list(state.get("transcript", [])),
        status="pending",
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    return {
        "human_review_ticket": ticket.model_dump(),
        "workflow_status": "human_review",
    }


def build_graph(persistence: Optional[WorkflowPersistenceService] = None):
    """Build and compile the full Shramii Voice AI LangGraph workflow."""
    workflow = StateGraph(VoiceAgentState)

    def _decision_step(state: VoiceAgentState) -> dict:
        return decision_node(state, persistence=persistence)

    def persistence_node(state: VoiceAgentState) -> dict:
        if persistence is None:
            return {}
        return persistence.persist_workflow_result(state)

    # Register nodes
    workflow.add_node("calling_agent", calling_agent)
    def _pre_call_step(state: VoiceAgentState) -> dict:
        return pre_call_check_node(state, persistence)

    workflow.add_node("pre_call_check_node", _pre_call_step)
    workflow.add_node("detail_agent", detail_agent)
    workflow.add_node("decision_node", _decision_step)
    workflow.add_node("human_review_node", human_review_node)
    workflow.add_node("persistence_node", persistence_node)

    # Connect nodes
    workflow.add_edge(START, "pre_call_check_node")

    workflow.add_conditional_edges(
        "pre_call_check_node",
        route_after_pre_call_check,
        {
            "call": "calling_agent",
            "decision": "decision_node",
            "human_review": "human_review_node",
        },
    )

    workflow.add_conditional_edges(
        "calling_agent",
        route_after_call,
        {
            "details": "detail_agent",
            "decision": "decision_node",
        },
    )

    workflow.add_edge("detail_agent", "decision_node")

    workflow.add_conditional_edges(
        "decision_node",
        route_after_decision,
        {
            "human_review": "human_review_node",
            "end": "persistence_node",
        },
    )

    workflow.add_edge("human_review_node", "persistence_node")
    workflow.add_edge("persistence_node", END)

    return workflow.compile()


graph = build_graph()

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


def decision_node(
    state: VoiceAgentState,
    persistence: Optional[WorkflowPersistenceService] = None,
) -> dict:
    """Wrapper node that supplies fresh mock collections plus active PostgreSQL bookings."""
    appointments, technicians, waiting_list = get_fresh_mock_data()

    if persistence is not None and persistence.postgres_repo is not None:
        target_date = str(
            state.get("appointment_date") or persistence.default_appointment_date
        )
        try:
            for appt in persistence.postgres_repo.list_active_appointments():
                if appt.appointment_date == target_date:
                    appointments.append(
                        {
                            "visit_id": appt.visit_id,
                            "customer_id": appt.customer_id,
                            "technician_id": appt.assigned_technician_id,
                            "slot": appt.preferred_time_slot,
                            "status": appt.status,
                        }
                    )
        except Exception:
            pass

    result = decision_agent(state, appointments, technicians, waiting_list)

    if state.get("customer_choice") == "opt_out" and state.get("workflow_status"):
        result["workflow_status"] = state["workflow_status"]

    return result


URGENT_REVIEW_TERMS = (
    "burning smell",
    "smoke",
    "sparks",
    "fire",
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
    workflow.add_node("detail_agent", detail_agent)
    workflow.add_node("decision_node", _decision_step)
    workflow.add_node("human_review_node", human_review_node)
    workflow.add_node("persistence_node", persistence_node)

    # Connect nodes
    workflow.add_edge(START, "calling_agent")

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

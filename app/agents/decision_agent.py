"""Deterministic Decision Agent for Shramii Voice AI Agent (Milestone 4)."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple


URGENT_SAFETY_TERMS = (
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
    "जलने की गंध",
    "धुआँ",
    "आग",
)

AMBIGUOUS_TIME_TERMS = (
    "maybe",
    "sometime",
    "after lunch",
    "anytime",
    "later",
    "not sure",
    "whenever",
)


def _one_line(text: str) -> str:
    """Normalize a reason string into a clean single line."""
    return " ".join(text.split())


_TIME_RANGE_RE = re.compile(
    r"(?:between\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)\s*(?:-|–|—|to|and)\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm)",
    re.IGNORECASE,
)


def normalize_time_slot(slot: str) -> str:
    """
    Normalize equivalent time-slot formats to a canonical form, e.g.:
    '10:00 AM - 12:00 PM', '10 AM to 12 PM', '10 AM - 12 PM' -> '10 AM - 12 PM'.
    """
    cleaned = " ".join(str(slot or "").strip().split())
    if not cleaned:
        return ""

    match = _TIME_RANGE_RE.search(cleaned)
    if not match:
        return cleaned

    h1, m1, p1, h2, m2, p2 = match.groups()
    start_m = f":{m1}" if m1 and m1 != "00" else ""
    end_m = f":{m2}" if m2 and m2 != "00" else ""
    return f"{int(h1)}{start_m} {p1.upper()} - {int(h2)}{end_m} {p2.upper()}"


def _has_urgent_safety_concern(state: Dict[str, Any]) -> bool:
    """Return True if the state mentions burning smell, smoke, sparks, or similar hazards."""
    combined = " ".join(
        str(state.get(field, "") or "")
        for field in ("appliance_problem", "raw_detail_response", "human_reason")
    ).lower()
    return any(term in combined for term in URGENT_SAFETY_TERMS)


def _has_incomplete_or_ambiguous_details(state: Dict[str, Any]) -> bool:
    """Return True if required repair details are missing, incomplete, or ambiguous."""
    if state.get("needs_human") is True:
        return True
    if state.get("details_complete") is False:
        return True

    problem = str(state.get("appliance_problem", "") or "").strip()
    landmark = str(state.get("address_landmark", "") or "").strip()
    slot = str(state.get("preferred_time_slot", "") or "").strip()

    if not problem or not landmark or not slot:
        return True

    slot_lower = slot.lower()
    if any(term in slot_lower for term in AMBIGUOUS_TIME_TERMS):
        return True

    return False


def _is_technician_booked(
    technician_id: str,
    slot: str,
    appointments: List[Dict[str, Any]],
    ignore_customer_id: Optional[str] = None,
) -> bool:
    """Check whether a technician already has an active appointment in the given slot."""
    target_slot = normalize_time_slot(slot).lower()
    for appt in appointments:
        if appt.get("status") == "cancelled":
            continue
        if ignore_customer_id and appt.get("customer_id") == ignore_customer_id:
            continue
        appt_tech = appt.get("technician_id") or appt.get("assigned_technician_id")
        appt_slot = normalize_time_slot(
            str(appt.get("slot") or appt.get("assigned_slot") or "")
        ).lower()
        if appt_tech == technician_id and appt_slot == target_slot:
            return True
    return False


def _find_available_technician(
    slot: str,
    technicians: List[Dict[str, Any]],
    appointments: List[Dict[str, Any]],
    ignore_customer_id: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Find the first available technician who supports the slot and is not double-booked."""
    target_slot = normalize_time_slot(slot).lower()
    for tech in technicians:
        if not tech.get("available", True):
            continue
        available_slots = tech.get("available_slots")
        if available_slots is not None:
            normalized_slots = [normalize_time_slot(str(s)).lower() for s in available_slots]
            if target_slot not in normalized_slots:
                continue
        tech_id = tech.get("technician_id")
        if not tech_id:
            continue
        if not _is_technician_booked(
            tech_id, slot, appointments, ignore_customer_id=ignore_customer_id
        ):
            return tech
    return None


def _find_customer_appointment(
    state: Dict[str, Any],
    appointments: List[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """Locate the customer's active (non-cancelled) appointment."""
    visit_id = state.get("visit_id")
    customer_id = state.get("customer_id")

    for appt in appointments:
        if appt.get("status") == "cancelled":
            continue
        if visit_id and appt.get("visit_id") == visit_id:
            return appt
        if customer_id and appt.get("customer_id") == customer_id:
            return appt
    return None


def _allocate_waiting_list(
    freed_slot: str,
    freed_tech_id: str,
    appointments: List[Dict[str, Any]],
    waiting_list: List[Dict[str, Any]],
) -> Optional[Tuple[str, str]]:
    """Assign a freed slot to the first eligible waiting-list customer if safe."""
    if not freed_slot or not freed_tech_id:
        return None
    if _is_technician_booked(freed_tech_id, freed_slot, appointments):
        return None

    target_slot = normalize_time_slot(freed_slot).lower()
    for entry in waiting_list:
        if entry.get("status", "waiting") != "waiting":
            continue
        preferred = normalize_time_slot(str(entry.get("preferred_time_slot", "") or "")).lower()
        if preferred and preferred != target_slot:
            continue

        waiting_customer_id = str(entry.get("customer_id", "waiting_customer"))
        entry["status"] = "assigned"
        entry["assigned_technician_id"] = freed_tech_id
        entry["assigned_slot"] = freed_slot

        appointments.append(
            {
                "visit_id": entry.get("visit_id") or f"V_WL_{waiting_customer_id}",
                "customer_id": waiting_customer_id,
                "technician_id": freed_tech_id,
                "slot": freed_slot,
                "status": "confirmed",
            }
        )
        return waiting_customer_id, freed_slot

    return None


def _build_decision_result(
    state: Dict[str, Any],
    final_decision: str,
    needs_human: bool,
    reason: str,
    assigned_technician_id: str = "",
    assigned_slot: str = "",
) -> Dict[str, Any]:
    """Construct the state update dictionary with a one-line reason and transcript entry."""
    clean_reason = _one_line(reason)
    transcript_entry = {
        "agent": "decision_agent",
        "final_decision": final_decision,
        "needs_human": needs_human,
        "reason": clean_reason,
        "assigned_technician_id": assigned_technician_id,
        "assigned_slot": assigned_slot,
    }
    previous_transcript = list(state.get("transcript", []))

    return {
        "final_decision": final_decision,
        "needs_human": needs_human,
        "human_reason": clean_reason,
        "assigned_technician_id": assigned_technician_id,
        "assigned_slot": assigned_slot,
        "workflow_status": final_decision,
        "transcript": previous_transcript + [transcript_entry],
    }


def decision_agent(
    state: Dict[str, Any],
    appointments: List[Dict[str, Any]],
    technicians: List[Dict[str, Any]],
    waiting_list: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Make deterministic scheduling decisions based on call outcome, extracted details,
    technician availability, and waiting-list rules without using an LLM.
    """
    if _has_urgent_safety_concern(state):
        return _build_decision_result(
            state=state,
            final_decision="human_review",
            needs_human=True,
            reason="Urgent safety concern reported; escalated for immediate human review.",
        )

    choice = state.get("customer_choice")
    call_status = state.get("call_status")

    if choice in ("no_answer", "opt_out", "invalid") or call_status in ("no_answer", "failed"):
        outcome = choice or call_status or "unknown"
        return _build_decision_result(
            state=state,
            final_decision="no_action",
            needs_human=False,
            reason=f"No scheduling action taken for call outcome '{outcome}'.",
        )

    if choice == "cancel":
        appt = _find_customer_appointment(state, appointments)
        if appt is None:
            return _build_decision_result(
                state=state,
                final_decision="cancelled",
                needs_human=False,
                reason="Visit cancelled; no active appointment slot was booked.",
            )

        appt["status"] = "cancelled"
        freed_slot = str(appt.get("slot") or appt.get("assigned_slot") or "")
        freed_tech_id = str(appt.get("technician_id") or appt.get("assigned_technician_id") or "")

        allocated = _allocate_waiting_list(freed_slot, freed_tech_id, appointments, waiting_list)
        if allocated:
            waiting_customer_id, slot = allocated
            reason = (
                f"Appointment cancelled and freed slot '{slot}' "
                f"assigned to waiting-list customer {waiting_customer_id}."
            )
        else:
            reason = f"Appointment cancelled and slot '{freed_slot}' released."

        return _build_decision_result(
            state=state,
            final_decision="cancelled",
            needs_human=False,
            reason=reason,
        )

    if _has_incomplete_or_ambiguous_details(state):
        existing_reason = str(state.get("human_reason", "") or "").strip()
        reason = existing_reason or "Incomplete or ambiguous repair details; human review required."
        return _build_decision_result(
            state=state,
            final_decision="human_review",
            needs_human=True,
            reason=reason,
        )

    requested_slot = normalize_time_slot(str(state.get("preferred_time_slot", "") or ""))
    customer_id = state.get("customer_id")

    if choice == "confirm":
        existing_appt = _find_customer_appointment(state, appointments)
        if existing_appt is not None:
            existing_tech = str(
                existing_appt.get("technician_id") or existing_appt.get("assigned_technician_id") or ""
            )
            existing_slot = str(
                existing_appt.get("slot") or existing_appt.get("assigned_slot") or ""
            ).strip()
            if (
                existing_tech
                and existing_slot.lower() == requested_slot.lower()
                and not _is_technician_booked(
                    existing_tech,
                    requested_slot,
                    appointments,
                    ignore_customer_id=customer_id,
                )
            ):
                existing_appt["status"] = "confirmed"
                return _build_decision_result(
                    state=state,
                    final_decision="confirmed",
                    needs_human=False,
                    reason=f"Visit confirmed with technician {existing_tech} for {existing_slot}.",
                    assigned_technician_id=existing_tech,
                    assigned_slot=existing_slot,
                )

        tech = _find_available_technician(
            requested_slot, technicians, appointments, ignore_customer_id=customer_id
        )
        if tech is None:
            return _build_decision_result(
                state=state,
                final_decision="human_review",
                needs_human=True,
                reason=f"No available technician for '{requested_slot}' without double-booking.",
            )

        tech_id = str(tech["technician_id"])
        if existing_appt is not None:
            existing_appt["technician_id"] = tech_id
            existing_appt["slot"] = requested_slot
            existing_appt["status"] = "confirmed"
        else:
            appointments.append(
                {
                    "visit_id": state.get("visit_id") or f"V_{customer_id or 'NEW'}",
                    "customer_id": customer_id,
                    "technician_id": tech_id,
                    "slot": requested_slot,
                    "status": "confirmed",
                }
            )

        return _build_decision_result(
            state=state,
            final_decision="confirmed",
            needs_human=False,
            reason=f"Visit confirmed with technician {tech_id} for {requested_slot}.",
            assigned_technician_id=tech_id,
            assigned_slot=requested_slot,
        )

    if choice == "reschedule":
        tech = _find_available_technician(
            requested_slot, technicians, appointments, ignore_customer_id=customer_id
        )
        if tech is None:
            return _build_decision_result(
                state=state,
                final_decision="human_review",
                needs_human=True,
                reason=f"No suitable slot available to reschedule for '{requested_slot}'.",
            )

        tech_id = str(tech["technician_id"])
        existing_appt = _find_customer_appointment(state, appointments)
        if existing_appt is not None:
            existing_appt["technician_id"] = tech_id
            existing_appt["slot"] = requested_slot
            existing_appt["status"] = "rescheduled"
        else:
            appointments.append(
                {
                    "visit_id": state.get("visit_id") or f"V_{customer_id or 'NEW'}",
                    "customer_id": customer_id,
                    "technician_id": tech_id,
                    "slot": requested_slot,
                    "status": "rescheduled",
                }
            )

        return _build_decision_result(
            state=state,
            final_decision="rescheduled",
            needs_human=False,
            reason=f"Visit rescheduled to {requested_slot} with technician {tech_id}.",
            assigned_technician_id=tech_id,
            assigned_slot=requested_slot,
        )

    return _build_decision_result(
        state=state,
        final_decision="human_review",
        needs_human=True,
        reason="Unhandled customer choice; escalated for human review.",
    )

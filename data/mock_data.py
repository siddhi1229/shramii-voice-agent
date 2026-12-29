"""Mock scheduling data for Milestone 5 graph integration (no database required)."""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Tuple


MOCK_APPOINTMENTS: List[Dict[str, Any]] = [
    {
        "visit_id": "V001",
        "customer_id": "C001",
        "technician_id": "T001",
        "slot": "2 PM - 4 PM",
        "status": "scheduled",
    },
    {
        "visit_id": "V010",
        "customer_id": "C010",
        "technician_id": "T002",
        "slot": "4 PM - 6 PM",
        "status": "confirmed",
    },
]

MOCK_TECHNICIANS: List[Dict[str, Any]] = [
    {
        "technician_id": "T001",
        "name": "Ramesh",
        "available_slots": ["10 AM - 12 PM", "2 PM - 4 PM"],
        "available": True,
    },
    {
        "technician_id": "T002",
        "name": "Suresh",
        "available_slots": ["10 AM - 12 PM", "4 PM - 6 PM"],
        "available": True,
    },
    {
        "technician_id": "T003",
        "name": "Vikram",
        "available_slots": ["10 AM - 12 PM", "2 PM - 4 PM", "6 PM - 8 PM"],
        "available": True,
    },
]

MOCK_WAITING_LIST: List[Dict[str, Any]] = [
    {
        "customer_id": "C002",
        "visit_id": "V002",
        "preferred_time_slot": "2 PM - 4 PM",
        "status": "waiting",
    }
]


def get_fresh_mock_data() -> Tuple[
    List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]
]:
    """Return deep copies so separate graph invocations never share mutable state."""
    return (
        copy.deepcopy(MOCK_APPOINTMENTS),
        copy.deepcopy(MOCK_TECHNICIANS),
        copy.deepcopy(MOCK_WAITING_LIST),
    )

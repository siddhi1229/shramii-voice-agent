"""Unit tests for the deterministic Decision Agent (Milestone 4)."""

from app.agents.decision_agent import decision_agent, normalize_time_slot
from data.mock_data import get_fresh_mock_data


def _base_technicians():
    return [
        {
            "technician_id": "T001",
            "name": "Ramesh",
            "available_slots": ["10 AM - 12 PM", "2 PM - 4 PM"],
            "available": True,
        },
        {
            "technician_id": "T002",
            "name": "Suresh",
            "available_slots": ["4 PM - 6 PM"],
            "available": True,
        },
    ]


def test_confirm_with_complete_details():
    state = {
        "customer_id": "C001",
        "visit_id": "V001",
        "call_status": "answered",
        "customer_choice": "confirm",
        "appliance_problem": "Washing machine drum not spinning",
        "address_landmark": "Near City Hospital",
        "preferred_time_slot": "10 AM - 12 PM",
        "details_complete": True,
        "needs_human": False,
        "transcript": [],
    }
    appointments = []
    technicians = _base_technicians()
    waiting_list = []

    result = decision_agent(state, appointments, technicians, waiting_list)

    assert result["final_decision"] == "confirmed"
    assert result["needs_human"] is False
    assert result["assigned_technician_id"] == "T001"
    assert result["assigned_slot"] == "10 AM - 12 PM"
    assert result["human_reason"] and "\n" not in result["human_reason"]
    assert len(appointments) == 1
    assert appointments[0]["status"] == "confirmed"


def test_cancel_releases_slot_and_assigns_waiting_list():
    state = {
        "customer_id": "C001",
        "visit_id": "V001",
        "call_status": "answered",
        "customer_choice": "cancel",
        "transcript": [],
    }
    appointments = [
        {
            "visit_id": "V001",
            "customer_id": "C001",
            "technician_id": "T001",
            "slot": "10 AM - 12 PM",
            "status": "scheduled",
        }
    ]
    technicians = _base_technicians()
    waiting_list = [
        {
            "customer_id": "C002",
            "visit_id": "V002",
            "preferred_time_slot": "10 AM - 12 PM",
            "status": "waiting",
        }
    ]

    result = decision_agent(state, appointments, technicians, waiting_list)

    assert result["final_decision"] == "cancelled"
    assert result["needs_human"] is False
    assert appointments[0]["status"] == "cancelled"
    assert waiting_list[0]["status"] == "assigned"
    assert waiting_list[0]["assigned_slot"] == "10 AM - 12 PM"
    assert waiting_list[0]["assigned_technician_id"] == "T001"
    assert any(
        a["customer_id"] == "C002" and a["status"] == "confirmed"
        for a in appointments
    )
    assert "C002" in result["human_reason"]
    assert "\n" not in result["human_reason"]


def test_reschedule_success_and_no_slot_fallback():
    state = {
        "customer_id": "C001",
        "visit_id": "V001",
        "call_status": "answered",
        "customer_choice": "reschedule",
        "appliance_problem": "AC cooling issue",
        "address_landmark": "Near Metro Gate 2",
        "preferred_time_slot": "4 PM - 6 PM",
        "details_complete": True,
        "needs_human": False,
        "transcript": [],
    }
    appointments = [
        {
            "visit_id": "V001",
            "customer_id": "C001",
            "technician_id": "T001",
            "slot": "10 AM - 12 PM",
            "status": "scheduled",
        }
    ]
    technicians = _base_technicians()

    result = decision_agent(state, appointments, technicians, [])
    assert result["final_decision"] == "rescheduled"
    assert result["assigned_technician_id"] == "T002"
    assert result["assigned_slot"] == "4 PM - 6 PM"
    assert "\n" not in result["human_reason"]

    # Now request a slot with no available technician
    state["preferred_time_slot"] = "8 PM - 10 PM"
    no_slot_result = decision_agent(state, appointments, technicians, [])
    assert no_slot_result["final_decision"] == "human_review"
    assert no_slot_result["needs_human"] is True
    assert "\n" not in no_slot_result["human_reason"]


def test_prevent_double_booking():
    state = {
        "customer_id": "C002",
        "visit_id": "V002",
        "call_status": "answered",
        "customer_choice": "confirm",
        "appliance_problem": "Fridge not cooling",
        "address_landmark": "Opposite Central Park",
        "preferred_time_slot": "10 AM - 12 PM",
        "details_complete": True,
        "needs_human": False,
        "transcript": [],
    }
    # T001 is the only technician for 10 AM - 12 PM and is already booked by C001
    appointments = [
        {
            "visit_id": "V001",
            "customer_id": "C001",
            "technician_id": "T001",
            "slot": "10 AM - 12 PM",
            "status": "confirmed",
        }
    ]
    technicians = _base_technicians()

    result = decision_agent(state, appointments, technicians, [])

    assert result["final_decision"] == "human_review"
    assert result["needs_human"] is True
    assert result["assigned_technician_id"] == ""
    assert len(appointments) == 1
    assert "\n" not in result["human_reason"]


def test_incomplete_details_routes_to_human_review():
    state = {
        "customer_id": "C003",
        "call_status": "answered",
        "customer_choice": "confirm",
        "appliance_problem": "Microwave not heating",
        "address_landmark": "",
        "preferred_time_slot": "maybe after lunch",
        "details_complete": False,
        "needs_human": False,
        "transcript": [],
    }

    result = decision_agent(state, [], _base_technicians(), [])

    assert result["final_decision"] == "human_review"
    assert result["needs_human"] is True
    assert result["human_reason"] and "\n" not in result["human_reason"]


def test_urgent_safety_concern_routes_to_human_review():
    state = {
        "customer_id": "C004",
        "call_status": "answered",
        "customer_choice": "confirm",
        "appliance_problem": "Washing machine has a burning smell and sparks",
        "address_landmark": "Near Main Market",
        "preferred_time_slot": "10 AM - 12 PM",
        "details_complete": True,
        "needs_human": False,
        "transcript": [],
    }

    result = decision_agent(state, [], _base_technicians(), [])

    assert result["final_decision"] == "human_review"
    assert result["needs_human"] is True
    assert "safety" in result["human_reason"].lower()
    assert "\n" not in result["human_reason"]


def test_equivalent_time_slot_formats_normalize_consistently():
    assert normalize_time_slot("10 AM - 12 PM") == "10 AM - 12 PM"
    assert normalize_time_slot("10:00 AM - 12:00 PM") == "10 AM - 12 PM"
    assert normalize_time_slot("10 AM to 12 PM") == "10 AM - 12 PM"

    for slot_variant in ("10 AM - 12 PM", "10:00 AM - 12:00 PM", "10 AM to 12 PM"):
        appointments, technicians, waiting_list = get_fresh_mock_data()
        result = decision_agent(
            {
                "customer_id": "C_FMT",
                "visit_id": "V_FMT",
                "call_status": "answered",
                "customer_choice": "confirm",
                "appliance_problem": "Washer issue",
                "address_landmark": "Near City Hospital",
                "preferred_time_slot": slot_variant,
                "details_complete": True,
                "needs_human": False,
                "transcript": [],
            },
            appointments,
            technicians,
            waiting_list,
        )
        assert result["final_decision"] == "confirmed"
        assert result["assigned_slot"] == "10 AM - 12 PM"


def test_all_three_technicians_considered_and_existing_bookings_protected():
    appointments, technicians, waiting_list = get_fresh_mock_data()
    assert [t["technician_id"] for t in technicians] == ["T001", "T002", "T003"]

    # Requesting 6 PM - 8 PM should assign T003 (the third technician)
    res_t3 = decision_agent(
        {
            "customer_id": "C_T3",
            "visit_id": "V_T3",
            "call_status": "answered",
            "customer_choice": "confirm",
            "appliance_problem": "AC servicing",
            "address_landmark": "Near Main Market",
            "preferred_time_slot": "6 PM - 8 PM",
            "details_complete": True,
            "needs_human": False,
            "transcript": [],
        },
        appointments,
        technicians,
        waiting_list,
    )
    assert res_t3["final_decision"] == "confirmed"
    assert res_t3["assigned_technician_id"] == "T003"

    # Existing booking V010 (C010 on T002 at 4 PM - 6 PM) remains protected for another customer
    res_full = decision_agent(
        {
            "customer_id": "C_OTHER",
            "visit_id": "V_OTHER",
            "call_status": "answered",
            "customer_choice": "confirm",
            "appliance_problem": "Fridge issue",
            "address_landmark": "Near Park",
            "preferred_time_slot": "4 PM - 6 PM",
            "details_complete": True,
            "needs_human": False,
            "transcript": [],
        },
        appointments,
        technicians,
        waiting_list,
    )
    assert res_full["final_decision"] == "human_review"
    assert res_full["needs_human"] is True


def test_fully_occupied_schedule_routes_to_human_review():
    appointments, technicians, waiting_list = get_fresh_mock_data()
    # Occupy 10 AM - 12 PM for all three technicians
    for idx, tech_id in enumerate(("T001", "T002", "T003"), start=1):
        appointments.append(
            {
                "visit_id": f"V_OCC_{idx}",
                "customer_id": f"C_OCC_{idx}",
                "technician_id": tech_id,
                "slot": "10 AM - 12 PM",
                "status": "confirmed",
            }
        )

    result = decision_agent(
        {
            "customer_id": "C_LATE",
            "visit_id": "V_LATE",
            "call_status": "answered",
            "customer_choice": "confirm",
            "appliance_problem": "Washer issue",
            "address_landmark": "Near City Hospital",
            "preferred_time_slot": "10:00 AM - 12:00 PM",
            "details_complete": True,
            "needs_human": False,
            "transcript": [],
        },
        appointments,
        technicians,
        waiting_list,
    )
    assert result["final_decision"] == "human_review"
    assert result["needs_human"] is True
    assert result["assigned_technician_id"] == ""

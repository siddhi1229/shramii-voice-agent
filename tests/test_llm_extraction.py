
from app.agents.detail_agent import extract_repair_details


def test_english_extraction():

    result = extract_repair_details(
        "My washing machine drum is not spinning. "
        "I live near City Hospital. "
        "Please come between 10 AM and 12 PM."
    )

    assert result.appliance_problem
    assert result.address_landmark
    assert result.preferred_time_slot
    assert result.details_complete is True


def test_ambiguous_time():

    result = extract_repair_details(
        "Come sometime after lunch, maybe."
    )

    assert result.details_complete is False
    assert result.needs_human is True


def test_urgent_problem():

    result = extract_repair_details(
        "My appliance has a burning smell."
    )

    assert result.needs_human is True



from app.agents.schemas import RepairDetails


def test_repair_details_schema():

    details = RepairDetails(
        appliance_problem="Drum not spinning",
        address_landmark="Near City Hospital",
        preferred_time_slot="10:00-12:00",
        language="English",
        details_complete=True,
        needs_human=False,
        human_reason=""
    )

    assert details.appliance_problem == "Drum not spinning"
    assert details.details_complete is True


def test_incomplete_details():

    details = RepairDetails(
        appliance_problem="Washing machine issue",
        address_landmark="",
        preferred_time_slot="",
        language="English",
        details_complete=False,
        needs_human=True,
        human_reason="Missing information"
    )

    assert details.details_complete is False
    assert details.needs_human is True


def test_invalid_language():

    from pydantic import ValidationError
    import pytest

    with pytest.raises(ValidationError):
        RepairDetails(
            appliance_problem="Fridge issue",
            address_landmark="Near school",
            preferred_time_slot="10-12",
            language="French",
            details_complete=True,
            needs_human=False,
            human_reason=""
        )


from typing import Literal
from pydantic import BaseModel, Field


class RepairDetails(BaseModel):
    """Structured information extracted from a customer."""

    appliance_problem: str = Field(
        description="The problem reported by the customer"
    )

    address_landmark: str = Field(
        description="A nearby landmark provided by the customer"
    )

    preferred_time_slot: str = Field(
        description="The customer's preferred appointment time"
    )

    language: Literal["English", "Hindi", "Mixed"]

    details_complete: bool = Field(
        description="True only if all three details are sufficiently clear"
    )

    needs_human: bool = Field(
        description="True if information is unclear or requires human attention"
    )

    human_reason: str = Field(
        description="Reason for human handoff, otherwise empty"
    )


class HumanReviewTicket(BaseModel):
    """Structured ticket created when a workflow requires human intervention."""

    ticket_id: str = Field(description="Unique identifier for the human-review ticket")
    customer_id: str = Field(default="", description="Customer identifier if provided")
    customer_name: str = Field(default="", description="Customer name if provided")
    visit_id: str = Field(default="", description="Visit identifier if provided")
    appliance_problem: str = Field(default="", description="Reported appliance problem")
    address_landmark: str = Field(default="", description="Customer address landmark")
    preferred_time_slot: str = Field(default="", description="Requested appointment slot")
    human_reason: str = Field(default="", description="Reason the case requires human review")
    priority: Literal["high", "normal"] = Field(
        description="High for urgent safety concerns, normal for other review cases"
    )
    transcript: list = Field(default_factory=list, description="Recorded conversation turns")
    status: Literal["pending", "resolved", "rejected"] = Field(
        default="pending", description="Current review status"
    )
    created_at: str = Field(description="UTC ISO timestamp when the ticket was created")

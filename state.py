from __future__ import annotations
from typing import Any, TypedDict


class TripState(TypedDict, total=False):
    query: str
    route: str
    run_id: str
    trip_name: str
    origin: str
    destination_mode: str
    destination: str
    start_date: str
    end_date: str
    requested_days: int
    adults: int
    children: int
    budget: float
    nightly_budget: float
    currency: str
    interests: list[str]
    trip_type: str
    pace: str
    transport_preference: str
    stay_preference: str
    food_preference: str
    climate_preference: str
    accessibility: str
    additional_request: str
    destination_plan: dict[str, Any]
    travel_plan: dict[str, Any]
    stay_plan: dict[str, Any]
    itinerary_plan: dict[str, Any]
    validation_plan: dict[str, Any]
    current_stage: str
    completed_stages: list[str]
    awaiting_approval: bool
    approval_prompt: str
    decision: str
    feedback: str
    feedback_interpretation: str
    revision_counts: dict[str, int]
    evidence: list[dict[str, Any]]
    final_response: str
    workflow_status: str
    errors: list[str]

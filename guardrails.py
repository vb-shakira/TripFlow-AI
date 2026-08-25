from __future__ import annotations
import re
from state import TripState

STAGES = ["destination", "travel", "stay", "itinerary", "validation"]
SUPPORTED_DESTINATIONS = ["Goa", "Munnar", "Jaipur", "Manali", "Pondicherry", "Coorg", "Ooty", "Wayanad", "Rishikesh", "Udaipur", "Hampi", "Darjeeling"]
NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
                "seven": 7, "eight": 8, "nine": 9, "ten": 10}


def route_question(query: str) -> str:
    q = query.lower()
    # Complete-plan checks are validation requests even when the sentence also
    # mentions budgets, hotels, transport or activities.
    complete_plan_checks = [
        "check whether", "complete trip plan", "complete plan", "entire trip",
        "whole trip", "satisfies my preferences", "satisfy my preferences",
        "meets my preferences", "all my preferences",
    ]
    if any(phrase in q for phrase in complete_plan_checks):
        return "validation"
    # Route explicit task intent before broad preference words.  For example,
    # "create a nature itinerary" must route to Itinerary, not Destination.
    routes = [
        ("itinerary", ["itinerary", "day-by-day", "day by day", "day plan", "daily plan", "activities", "activity plan", "attractions to visit"]),
        ("stay", ["hotel", "homestay", "hostel", "stay", "room", "accommodation", "resort", "where to sleep"]),
        ("travel", ["flight", "train", "bus", "cab", "car", "transport", "how to reach", "get there", "travel option"]),
        ("validation", ["validate", "validation", "check my trip", "check the plan", "check my plan", "trip plan", "within budget", "under budget", "over budget", "budget check", "policy", "visa", "baggage", "cancel", "refund", "risk", "safe", "compliant"]),
        ("destination", ["destination", "recommend a place", "suggest a place", "where should", "where can i go", "nature", "beach", "mountain"]),
    ]
    for route, phrases in routes:
        if any(phrase in q for phrase in phrases):
            return route
    return "fallback"


def extract_context(query: str) -> TripState:
    state: TripState = {"query": query, "route": route_question(query), "errors": []}
    money = re.search(r"(?:₹|rs\.?|inr)\s*([\d,]+)|([\d,]+)\s*(?:rupees|inr)", query, re.I)
    if money:
        amount = float((money.group(1) or money.group(2)).replace(",", ""))
        if re.search(r"per\s*night|nightly|a\s*night", query, re.I):
            state["nightly_budget"] = amount
        else:
            state["budget"] = amount
    for city in SUPPORTED_DESTINATIONS:
        if city.lower() in query.lower(): state["destination"] = city
    count_pattern = r"(\d+|" + "|".join(NUMBER_WORDS) + r")"
    adults = re.search(rf"\b{count_pattern}\s+adults?\b", query, re.I)
    children = re.search(rf"\b{count_pattern}\s+(?:children|child|kids?)\b", query, re.I)
    travellers = re.search(rf"\b{count_pattern}\s+travell?ers?\b", query, re.I)
    def count(match):
        value = match.group(1).lower()
        return int(value) if value.isdigit() else NUMBER_WORDS[value]
    if adults:
        state["adults"] = max(1, min(count(adults), 20))
    elif travellers:
        state["adults"] = max(1, min(count(travellers), 20))
    if children:
        state["children"] = max(0, min(count(children), 20))
    interests = [x for x in ["nature", "waterfalls", "peaceful", "beach", "food", "nightlife", "heritage", "culture", "shopping", "adventure", "snow"] if x in query.lower()]
    if interests: state["interests"] = interests
    for mode in ["flight", "train", "bus", "car", "cab"]:
        if re.search(rf"\b{mode}\b", query, re.I):
            state["transport_preference"] = mode
            break
    for stay in ["homestay", "resort", "hostel", "hotel"]:
        if re.search(rf"\b{stay}\b", query, re.I):
            state["stay_preference"] = stay
            break
    for pace in ["relaxed", "balanced", "fast"]:
        if re.search(rf"\b{pace}\b", query, re.I):
            state["pace"] = pace
            break
    for climate in ["cool", "cold", "mild", "warm"]:
        if re.search(rf"\b{climate}\b", query, re.I):
            state["climate_preference"] = climate
            break
    if re.search(r"\b(vegetarian|veg)\b", query, re.I): state["food_preference"] = "vegetarian"
    elif re.search(r"\bvegan\b", query, re.I): state["food_preference"] = "vegan"
    duration = re.search(r"\b(\d+)\s*[- ]?days?\b", query, re.I)
    word_duration = re.search(r"\b(" + "|".join(NUMBER_WORDS) + r")\s*[- ]?days?\b", query, re.I)
    if duration:
        state["requested_days"] = max(1, min(int(duration.group(1)), 30))
    elif word_duration:
        state["requested_days"] = NUMBER_WORDS[word_duration.group(1).lower()]
    return state


def apply_stage_feedback(state: TripState, stage: str, feedback: str) -> TripState:
    """Convert an explicit human choice into structured state before rerunning an agent."""
    text = feedback.strip()
    q = text.lower()
    positive_choice = any(term in q for term in ["choose", "prefer", "want", "select", "pick", "go with"])
    applied = ""

    if stage == "destination" and positive_choice:
        for city in SUPPORTED_DESTINATIONS:
            if re.search(rf"\b{re.escape(city.lower())}\b", q):
                state["destination"] = city
                state["destination_mode"] = "specific"
                rejected = state.get("destination_plan", {}).get("rejected", [])
                state.setdefault("destination_plan", {})["rejected"] = [x for x in rejected if str(x).lower() != city.lower()]
                applied = f"Explicit destination selected: {city}"
                break
    elif stage == "travel" and positive_choice:
        for mode in ["flight", "train", "bus", "car", "cab"]:
            if re.search(rf"\b{mode}\b", q):
                state["transport_preference"] = mode
                applied = f"Explicit transport selected: {mode}"
                break
    elif stage == "stay" and positive_choice:
        for stay in ["homestay", "resort", "hostel", "hotel"]:
            if re.search(rf"\b{stay}\b", q):
                state["stay_preference"] = stay
                applied = f"Explicit stay type selected: {stay}"
                break

    state["feedback"] = text
    state["feedback_interpretation"] = applied or "Preference feedback used for re-ranking"
    return state

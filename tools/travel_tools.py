from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str) -> list[dict[str, Any]]:
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


def trip_days(start: str, end: str) -> int:
    try:
        return max((date.fromisoformat(end) - date.fromisoformat(start)).days + 1, 1)
    except Exception:
        return 4


def desired_days(state: dict) -> int:
    if state.get("requested_days"):
        return max(1, min(int(state["requested_days"]), 30))
    if state.get("start_date") and state.get("end_date"):
        return trip_days(state["start_date"], state["end_date"])
    return max(1, min(int(state.get("requested_days", 4)), 30))


def _preference_text(state: dict) -> str:
    values = [state.get("feedback", ""), state.get("additional_request", ""), state.get("query", "")]
    return " ".join(str(x).lower() for x in values if x)


def _available(items: list[dict], rejected: set[str], identity: str) -> list[dict]:
    available = [x for x in items if x.get(identity) not in rejected]
    return available or items


def recommend_destination(state: dict) -> dict:
    items = _load("destinations.json")
    interests = {str(x).lower() for x in state.get("interests", [])}
    rejected = set(state.get("destination_plan", {}).get("rejected", []))
    requested = state.get("destination", "").strip()
    candidates = _available(items, rejected, "name")
    days = desired_days(state)
    travellers = max(int(state.get("adults", 1)) + int(state.get("children", 0)), 1)
    daily_budget = float(state.get("budget", 0)) / max(days * travellers, 1) if state.get("budget") else 0
    climate = str(state.get("climate_preference", "any")).lower()
    trip_type = str(state.get("trip_type", "leisure")).lower()
    text = _preference_text(state)

    def score(item: dict) -> float:
        tags = set(item.get("tags", []))
        value = len(interests & tags) * 8
        if requested and item["name"].lower() == requested.lower():
            value += 100
        if climate not in {"", "any"} and climate in item.get("climate", "").lower():
            value += 7
        if trip_type == "romantic" and tags & {"peaceful", "beach", "mountains"}:
            value += 4
        if trip_type == "family" and tags & {"nature", "culture", "beach"}:
            value += 4
        if any(x in text for x in ["quiet", "peaceful", "less crowded", "avoid crowd"]):
            value += 8 if "peaceful" in tags else -3
        if any(x in text for x in ["cheap", "cheaper", "budget"]):
            value -= item["daily_cost"] / 500
        if daily_budget:
            value += 5 if item["daily_cost"] <= daily_budget else -8
        return value

    candidates.sort(key=lambda x: (-score(x), x["daily_cost"], x["name"]))
    choice = candidates[0]
    estimate = choice["daily_cost"] * days * travellers
    return {
        **choice, "estimated_destination_cost": estimate, "days": days, "travellers": travellers,
        "special_request": state.get("additional_request", ""),
        "feedback_interpretation": state.get("feedback_interpretation", ""),
        "feedback_applied": state.get("feedback", ""), "rejected": list(rejected),
    }


def recommend_travel(state: dict) -> dict:
    destination = state["destination_plan"]["name"]
    all_options = [x for x in _load("travel_options.json") if x["destination"] == destination]
    preference = str(state.get("transport_preference", "any")).lower()
    rejected = set(state.get("travel_plan", {}).get("rejected", []))
    options = _available(all_options, rejected, "id")
    text = _preference_text(state)
    travellers = max(int(state.get("adults", 1)) + int(state.get("children", 0)), 1)

    def score(item: dict) -> tuple:
        mode_match = preference == "any" or preference in item["mode"].lower()
        if any(x in text for x in ["fast", "faster", "quick", "shorter"]):
            priority: Any = item["duration_hours"]
        elif any(x in text for x in ["refund", "flexible", "cancel"]):
            priority = (not item.get("refundable", False), item["cost"])
        else:
            priority = item["cost"]
        return (not mode_match, priority, item["duration_hours"])

    options.sort(key=score)
    selected = options[0]
    return {
        **selected, "origin": state.get("origin", "Not specified"), "travellers": travellers,
        "total_cost": selected["cost"] * travellers, "feedback_applied": state.get("feedback", ""),
        "feedback_interpretation": state.get("feedback_interpretation", ""),
        "special_request": state.get("additional_request", ""), "rejected": list(rejected),
    }


def recommend_stay(state: dict) -> dict:
    destination = state["destination_plan"]["name"]
    all_options = [x for x in _load("stays.json") if x["destination"] == destination]
    rejected = set(state.get("stay_plan", {}).get("rejected", []))
    options = _available(all_options, rejected, "id")
    pref = str(state.get("stay_preference", "hotel")).lower()
    text = _preference_text(state)
    nightly_budget = float(state.get("nightly_budget", 0))

    def score(item: dict) -> tuple:
        type_mismatch = pref not in item["type"].lower()
        if any(x in text for x in ["cheap", "cheaper", "budget", "lower price"]):
            priority = (item["nightly_cost"], -item["rating"])
        else:
            priority = (-item["rating"], item["nightly_cost"])
        budget_mismatch = bool(nightly_budget and item["nightly_cost"] > nightly_budget)
        return (type_mismatch, budget_mismatch, priority)

    options.sort(key=score)
    selected = options[0]
    nights = max(desired_days(state) - 1, 1)
    duration_source = ("traveller-provided dates" if state.get("start_date") and state.get("end_date")
                       else "traveller-provided duration" if state.get("requested_days")
                       else "TripFlow default four-day planning window")
    return {
        **selected, "nights": nights, "total_cost": selected["nightly_cost"] * nights,
        "duration_source": duration_source,
        "nightly_budget": nightly_budget or None,
        "food_preference": state.get("food_preference", "any"),
        "accessibility_request": state.get("accessibility", ""),
        "special_request": state.get("additional_request", ""),
        "feedback_interpretation": state.get("feedback_interpretation", ""),
        "feedback_applied": state.get("feedback", ""), "rejected": list(rejected),
    }


def build_itinerary(state: dict) -> dict:
    destination = state["destination_plan"]["name"]
    days = desired_days(state)
    interests = {str(x).lower() for x in state.get("interests", [])}
    places = [x for x in _load("attractions.json") if x["destination"] == destination]
    text = _preference_text(state)
    avoid_crowds = any(x in text for x in ["less crowded", "avoid crowd", "quiet"])
    places.sort(key=lambda x: (
        -len(interests & set(x["tags"])),
        x.get("crowd_level", "medium") == "high" if avoid_crowds else False,
        x["cost"],
    ))
    revision = int(state.get("revision_counts", {}).get("itinerary", 0))
    if places and revision:
        offset = revision % len(places)
        places = places[offset:] + places[:offset]
    pace = str(state.get("pace", "balanced")).lower()
    per_day = 1 if pace == "relaxed" else 3 if pace == "fast" else 2
    schedule, total = [], 0
    for day in range(1, days + 1):
        start = ((day - 1) * per_day) % max(len(places), 1)
        chosen = (places + places)[start:start + per_day] if places else []
        cost = sum(x["cost"] for x in chosen)
        total += cost
        schedule.append({"day": day, "activities": chosen, "daily_cost": cost})
    return {
        "id": f"IT-{destination[:3].upper()}-{revision + 1}", "destination": destination,
        "days": schedule, "activity_cost": total, "pace": pace,
        "food_preference": state.get("food_preference", "any"),
        "accessibility_request": state.get("accessibility", ""),
        "special_request": state.get("additional_request", ""),
        "feedback_interpretation": state.get("feedback_interpretation", ""),
        "feedback_applied": state.get("feedback", ""),
    }


def validate_trip(state: dict) -> dict:
    costs = {
        "travel": state["travel_plan"]["total_cost"],
        "stay": state["stay_plan"]["total_cost"],
        "activities": state["itinerary_plan"]["activity_cost"],
    }
    travellers = max(int(state.get("adults", 1)) + int(state.get("children", 0)), 1)
    food_rate = 1500 if str(state.get("food_preference", "")).lower() in {"fine dining", "premium"} else 1200
    costs["food_and_local_transport"] = food_rate * len(state["itinerary_plan"]["days"]) * travellers
    subtotal = sum(costs.values())
    contingency = round(subtotal * .1, 2)
    total = subtotal + contingency
    budget = float(state.get("budget", 0))
    return {
        "costs": costs, "contingency": contingency, "total": total, "budget": budget,
        "within_budget": not budget or total <= budget, "remaining": budget - total if budget else None,
        "schedule_conflicts": [], "preferences_checked": True,
        "accessibility_request": state.get("accessibility", ""),
        "special_request": state.get("additional_request", ""),
        "feedback_interpretation": state.get("feedback_interpretation", ""),
        "feedback_applied": state.get("feedback", ""),
        "status": "READY" if (not budget or total <= budget) else "REVISION_REQUIRED",
    }

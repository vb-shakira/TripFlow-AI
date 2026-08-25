from __future__ import annotations
import json
from typing import Any
from llm_client import compose_response
from rag import KnowledgeBase


def evidence_for(question: str, data_source: str) -> list[dict[str, Any]]:
    evidence = [{"document": data_source, "page": 1, "text": "Verified TripFlow demonstration catalogue record."}]
    evidence.extend(KnowledgeBase().retrieve(question, top_k=2))
    return evidence


def considered_preferences(state: dict) -> list[str]:
    """Produce an auditable list of user inputs considered by every agent."""
    labels = {
        "origin": "Origin", "start_date": "Start date", "end_date": "End date",
        "adults": "Adults", "children": "Children", "budget": "Total budget",
        "nightly_budget": "Nightly stay budget", "currency": "Currency", "interests": "Interests", "trip_type": "Trip type",
        "pace": "Pace", "transport_preference": "Transport preference",
        "stay_preference": "Stay preference", "food_preference": "Food preference",
        "climate_preference": "Climate preference", "accessibility": "Accessibility",
        "additional_request": "Additional request", "feedback": "Latest revision feedback",
        "feedback_interpretation": "Feedback applied as",
    }
    rows = []
    for key, label in labels.items():
        value = state.get(key)
        if value in (None, "", [], "any"):
            continue
        if isinstance(value, list):
            value = ", ".join(map(str, value))
        if key in {"budget", "nightly_budget"}:
            value = f"{state.get('currency', 'INR')} {float(value):,.0f}"
        rows.append(f"{label}: {value}")
    return rows


def explain(agent: str, query: str, plan: dict, evidence: list[dict], state: dict | None = None) -> str:
    plan.setdefault("preferences_considered", considered_preferences(state or {}))
    facts = json.dumps(plan, indent=2, ensure_ascii=False)
    return compose_response(agent, query, facts, evidence)

from tools.travel_tools import build_itinerary
from .common import evidence_for, explain

def run(state: dict) -> dict:
    plan = build_itinerary(state)
    evidence = evidence_for("attraction visitor safety and local travel guidance", "TripFlow places catalogue")
    plan["why"] = ["Uses the approved destination and hotel context", "Respects the approved arrival and departure window",
                   f"Prioritises: {', '.join(state.get('interests', [])) or 'general sightseeing'}",
                   f"Uses the requested {plan['pace']} pace across {len(plan['days'])} day(s)",
                   f"Food/accessibility requests retained: {state.get('food_preference', 'any')} / {state.get('accessibility') or 'none'}"]
    if state.get("feedback"): plan["why"].append(f"Revision feedback applied by changing the activity sequence: {state['feedback']}")
    plan["explanation"] = explain("Itinerary Agent", state.get("query", "Create itinerary"), plan, evidence, state)
    return {"plan": plan, "evidence": evidence}

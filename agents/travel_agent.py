from tools.travel_tools import recommend_travel
from .common import evidence_for, explain

def run(state: dict) -> dict:
    plan = recommend_travel(state)
    evidence = evidence_for("transport cancellation baggage policy", "TripFlow transport catalogue")
    plan["why"] = [f"Connects {state.get('origin','your origin')} to {plan['destination']}",
                   f"₹{plan['total_cost']:,.0f} total for {plan['travellers']} traveller(s)",
                   f"{plan['duration_hours']} hour journey; refundable: {plan['refundable']}",
                   f"Transport preference considered: {state.get('transport_preference', 'any')}"]
    if state.get("feedback"): plan["why"].append(f"Revision feedback applied: {state['feedback']}")
    plan["explanation"] = explain("Travel Agent", state.get("query", "Recommend travel"), plan, evidence, state)
    return {"plan": plan, "evidence": evidence}

from tools.travel_tools import recommend_destination
from .common import evidence_for, explain

def run(state: dict) -> dict:
    plan = recommend_destination(state)
    evidence = evidence_for(f"destination safety seasonal guidance {plan['name']}", plan["source"])
    why = [f"Matches: {', '.join(sorted(set(state.get('interests', [])) & set(plan['tags']))) or 'your general trip preferences'}",
           f"Estimated destination spend ₹{plan['estimated_destination_cost']:,.0f} for {plan['days']} days",
           f"Climate: {plan['climate']}; requested climate: {state.get('climate_preference', 'any')}",
           plan["best_for"]]
    if state.get("feedback"): why.append(f"Revision feedback applied: {state['feedback']}")
    plan["why"] = why
    plan["explanation"] = explain("Destination Agent", state.get("query", "Recommend a destination"), plan, evidence, state)
    return {"plan": plan, "evidence": evidence}

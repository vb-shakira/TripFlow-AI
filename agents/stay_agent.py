from tools.travel_tools import recommend_stay
from .common import evidence_for, explain

def run(state: dict) -> dict:
    plan = recommend_stay(state)
    evidence = evidence_for("hotel stay cancellation accessibility policy", "TripFlow stay catalogue")
    plan["why"] = [f"Located in {plan['area']}", f"Rated {plan['rating']}/5",
                   f"₹{plan['total_cost']:,.0f} for {plan['nights']} nights", plan["cancellation"],
                   f"Stay preference considered: {state.get('stay_preference', 'hotel')}",
                   f"Food/accessibility requests retained: {state.get('food_preference', 'any')} / {state.get('accessibility') or 'none'}"]
    if state.get("feedback"): plan["why"].append(f"Revision feedback applied: {state['feedback']}")
    plan["explanation"] = explain("Stay Agent", state.get("query", "Recommend a stay"), plan, evidence, state)
    return {"plan": plan, "evidence": evidence}

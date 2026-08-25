from tools.travel_tools import validate_trip
from .common import evidence_for, explain

def run(state: dict) -> dict:
    plan = validate_trip(state)
    evidence = evidence_for("baggage cancellation refund travel document emergency policy", "TripFlow calculation engine")
    plan["why"] = ["Recalculates every approved component", "Checks the original budget and constraints",
                   "Adds a 10% contingency and retrieves applicable policy evidence",
                   f"Final status: {plan['status']}; total ₹{plan['total']:,.0f} against budget ₹{plan['budget']:,.0f}"]
    if state.get("feedback"): plan["why"].append(f"Re-validation feedback applied: {state['feedback']}")
    plan["explanation"] = explain("Validation Agent", state.get("query", "Validate trip"), plan, evidence, state)
    return {"plan": plan, "evidence": evidence}

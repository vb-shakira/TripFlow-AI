from __future__ import annotations
from guardrails import route_question
from rag import KnowledgeBase
from tools.travel_tools import build_itinerary, recommend_destination, recommend_stay, recommend_travel, validate_trip
from observability import traced


def fixture_state():
    state={"origin":"Bengaluru","start_date":"2026-09-10","end_date":"2026-09-13","adults":2,"children":0,"budget":50000,"interests":["nature","waterfalls"],"transport_preference":"any","stay_preference":"hotel","pace":"relaxed"}
    state["destination_plan"]=recommend_destination(state)
    state["travel_plan"]=recommend_travel(state)
    state["stay_plan"]=recommend_stay(state)
    state["itinerary_plan"]=build_itinerary(state)
    state["validation_plan"]=validate_trip(state)
    return state


@traced("TripFlow 16-Check Quality Evaluation", "chain")
def run_evaluation():
    check_results=[]

    def record(name, category, passed):
        check_results.append({"name": name, "category": category, "passed": bool(passed)})

    routes=[("suggest a nature destination","destination"),("find a flight","travel"),("recommend a hotel","stay"),("make an itinerary","itinerary"),("check my budget and cancellation policy","validation")]
    for query, expected in routes:
        record(f"Routes '{query}' to {expected.title()} Agent", "routing_accuracy", route_question(query)==expected)

    state=fixture_state()
    for key in ["destination_plan","travel_plan","stay_plan","itinerary_plan","validation_plan"]:
        record(f"{key.removesuffix('_plan').replace('_', ' ').title()} tool returns a structured plan", "tool_accuracy", bool(state[key]))

    selected_destination=state["destination_plan"]["name"]
    record("Travel receives the approved destination", "dependent_handoff_accuracy", state["travel_plan"]["destination"]==selected_destination)
    record("Stay receives the approved destination", "dependent_handoff_accuracy", state["stay_plan"]["destination"]==selected_destination)
    record("Itinerary receives the approved destination", "dependent_handoff_accuracy", state["itinerary_plan"]["destination"]==selected_destination)
    record("Validation calculates a positive trip total", "validation_accuracy", state["validation_plan"]["total"]>0)
    record("Validation returns a boolean budget decision", "validation_accuracy", isinstance(state["validation_plan"]["within_budget"],bool))
    record("RAG retrieves evidence for cancellation policy", "rag_retrieval_accuracy", bool(KnowledgeBase().retrieve("cancellation policy",2)))

    passed=sum(item["passed"] for item in check_results)
    total=len(check_results)
    score=round(passed/total*100,1)
    metrics={}
    for category in ["routing_accuracy","dependent_handoff_accuracy","tool_accuracy","validation_accuracy","rag_retrieval_accuracy"]:
        group=[item for item in check_results if item["category"]==category]
        metrics[category]=round(100*sum(item["passed"] for item in group)/len(group),1)
    return {"overall_quality_score":score,"checks_passed":passed,"checks_total":total,"metrics":metrics,"check_results":check_results}

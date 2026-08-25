from __future__ import annotations
from uuid import uuid4
from langgraph.graph import END, START, StateGraph
from agents import destination_agent, itinerary_agent, stay_agent, travel_agent, validation_agent
from guardrails import STAGES, extract_context, route_question
from logger_config import log_event
from observability import traced
from state import TripState

AGENTS = {
    "destination": traced("TripFlow Destination Agent")(destination_agent.run),
    "travel": traced("TripFlow Travel Agent")(travel_agent.run),
    "stay": traced("TripFlow Stay Agent")(stay_agent.run),
    "itinerary": traced("TripFlow Itinerary Agent")(itinerary_agent.run),
    "validation": traced("TripFlow Validation Agent")(validation_agent.run),
}
PLAN_KEYS = {stage: f"{stage}_plan" for stage in STAGES}


def supervisor(state: TripState) -> TripState:
    state.setdefault("run_id", str(uuid4()))
    state.setdefault("completed_stages", [])
    state.setdefault("revision_counts", {})
    state.setdefault("errors", [])
    state.setdefault("current_stage", "destination")
    log_event("supervisor_route", {"run_id": state["run_id"], "route": state["current_stage"]})
    return state


def run_stage(stage: str):
    def node(state: TripState) -> TripState:
        try:
            result = AGENTS[stage](state)
            state[PLAN_KEYS[stage]] = result["plan"]
            state["evidence"] = result["evidence"]
            state["current_stage"] = stage
            state["awaiting_approval"] = True
            state["workflow_status"] = "PAUSED_FOR_APPROVAL"
            log_event("agent_result", {"run_id": state.get("run_id"), "agent": stage, "success": True})
        except Exception as exc:
            state.setdefault("errors", []).append(f"{stage}: {exc}")
            state["workflow_status"] = "ERROR"
            log_event("agent_result", {"run_id": state.get("run_id"), "agent": stage, "success": False, "error": str(exc)})
        return state
    return node


def checkpoint(state: TripState) -> TripState:
    stage = state["current_stage"]
    state["approval_prompt"] = f"Review the {stage} recommendation. Accept it to continue or request another option."
    return state


def build_workflow_graph():
    graph = StateGraph(TripState)
    graph.add_node("supervisor", supervisor)
    graph.add_node("checkpoint", checkpoint)
    for stage in STAGES: graph.add_node(stage, run_stage(stage))
    graph.add_edge(START, "supervisor")
    graph.add_conditional_edges("supervisor", lambda s: s["current_stage"], {x: x for x in STAGES})
    for stage in STAGES: graph.add_edge(stage, "checkpoint")
    graph.add_edge("checkpoint", END)
    return graph.compile()


def prepare_ask_state(query: str, context: dict | None = None) -> TripState:
    extracted = extract_context(query)
    # Explicit information in the new question must override an older saved trip.
    state: TripState = {**(context or {}), **extracted, "query": query}
    # A saved/finalized workflow may contain another agent's rendered answer.
    # Preserve its approved plans as context, but always generate a fresh Ask
    # response for the newly selected specialist.
    state.pop("final_response", None)
    route = route_question(query)
    state["route"] = route
    explicit_destination = extracted.get("destination")
    existing_destination = state.get("destination_plan", {}).get("name")
    if explicit_destination and explicit_destination.lower() != str(existing_destination or "").lower():
        state.pop("destination_plan", None)
    if route in {"travel", "stay", "itinerary", "validation"} and not state.get("destination_plan"):
        if state.get("destination"):
            state["destination_plan"] = destination_agent.run(state)["plan"]
        else:
            state["final_response"] = "Please provide a destination so I can answer this question with verified trip context."
    if route == "validation" and not all(state.get(f"{x}_plan") for x in ["destination", "travel", "stay", "itinerary"]):
        state["final_response"] = "A complete approved destination, travel, stay and itinerary is required for validation. Run or resume the Full Workflow first."
    return state


workflow_graph = build_workflow_graph()

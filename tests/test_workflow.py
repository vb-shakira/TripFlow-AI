from langgraph_workflow import PLAN_KEYS, workflow_graph

def base(): return {"trip_name":"Test Trip","origin":"Bengaluru","start_date":"2026-09-10","end_date":"2026-09-13","adults":2,"children":0,"budget":50000,"interests":["nature"],"current_stage":"destination","completed_stages":[],"revision_counts":{},"errors":[]}

def test_destination_checkpoint():
 r=workflow_graph.invoke(base()); assert r["current_stage"]=="destination" and r["awaiting_approval"]
def test_each_stage_can_execute():
 s=workflow_graph.invoke(base())
 for stage in ["travel","stay","itinerary","validation"]:
  s["current_stage"]=stage; s=workflow_graph.invoke(s); assert PLAN_KEYS[stage] in s
def test_all_outputs_are_structured():
 s=workflow_graph.invoke(base())
 for stage in ["travel","stay","itinerary","validation"]: s["current_stage"]=stage; s=workflow_graph.invoke(s)
 assert all(isinstance(s[k],dict) for k in PLAN_KEYS.values())
def test_validation_uses_prior_costs():
 s=workflow_graph.invoke(base())
 for stage in ["travel","stay","itinerary","validation"]: s["current_stage"]=stage; s=workflow_graph.invoke(s)
 assert s["validation_plan"]["costs"]["travel"]==s["travel_plan"]["total_cost"]


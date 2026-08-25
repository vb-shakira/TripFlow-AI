import json
from fastapi.testclient import TestClient
from api.index import app
from memory import MemoryStore
c=TestClient(app)

def payload(): return {"trip_name":"API Trip","origin":"Bengaluru","start_date":"2026-09-10","end_date":"2026-09-13","adults":2,"budget":50000,"interests":["nature"]}
def result(response): return next(json.loads(x)["state"] for x in response.text.splitlines() if json.loads(x)["type"]=="result")
def test_health():
 r=c.get('/api/health'); assert r.status_code==200 and r.json()["agents"]==5 and r.json()["orchestration"]=="LangGraph"
 assert r.json()["langsmith"]["project"]=="TripFlow-AI" and "enabled" in r.json()["langsmith"]
def test_langsmith_status_when_configured(monkeypatch):
 monkeypatch.setenv("LANGSMITH_TRACING","true"); monkeypatch.setenv("LANGSMITH_API_KEY","test-key")
 status=c.get('/api/health').json()["langsmith"]
 assert status["enabled"] and status["status"]=="Connected"
def test_dashboard():
 r=c.get('/api/dashboard'); assert r.status_code==200 and "drafts" in r.json() and "updated_at" in r.json()
 assert r.headers["cache-control"].startswith("no-store")
def test_ask_destination(): assert c.post('/api/ask',json={"query":"I love nature recommend a place"}).json()["route"]=="destination"
def test_ask_itinerary_overrides_old_trip_context():
 old={"destination":"Coorg","destination_plan":{"name":"Coorg"},"start_date":"2026-09-10","end_date":"2026-09-13"}
 r=c.post('/api/ask',json={"query":"Create a three-day itinerary for Munnar covering nature and waterfalls.","context":old}).json()
 assert r["route"]=="itinerary" and r["itinerary_plan"]["destination"]=="Munnar" and len(r["itinerary_plan"]["days"])==3
 assert "## Recommendation" in r["final_response"] and "## Why this fits" in r["final_response"]
def test_ask_stay_uses_natural_language_type_and_nightly_budget():
 r=c.post('/api/ask',json={"query":"Recommend a homestay in Munnar under INR 3,000 per night."}).json()
 assert r["route"]=="stay" and r["stay_plan"]["type"]=="Homestay" and r["stay_plan"]["nightly_cost"]<=3000
 assert r["stay_plan"]["duration_source"]=="TripFlow default four-day planning window"
def test_ask_travel_does_not_reuse_saved_validation_response():
 old={"destination":"Pondicherry","destination_plan":{"name":"Pondicherry"},
      "adults":3,"final_response":"OLD VALIDATION RESPONSE","validation_plan":{"status":"READY"}}
 r=c.post('/api/ask',json={"query":"Find the best travel option from Bengaluru to Pondicherry for two adults.","context":old}).json()
 assert r["route"]=="travel" and "travel_plan" in r
 assert r["final_response"]!="OLD VALIDATION RESPONSE"
 assert r["travel_plan"]["destination"]=="Pondicherry"
 assert r["travel_plan"]["travellers"]==2
def test_ask_missing_context_followup(): assert "provide a destination" in c.post('/api/ask',json={"query":"find a cheap flight"}).json()["final_response"].lower()
def test_stream_start_order():
 events=[json.loads(x) for x in c.post('/api/workflow/start',json=payload()).text.splitlines()]; assert [x.get("stage") for x in events if x["type"]=="stage"]==["supervisor","supervisor","destination","destination"]
def test_accept_unlocks_travel():
 s=result(c.post('/api/workflow/start',json=payload())); n=result(c.post('/api/workflow/decision',json={"state":s,"decision":"ACCEPT"})); assert n["current_stage"]=="travel" and "destination" in n["completed_stages"]
def test_alternative_stays_same_stage():
 s=result(c.post('/api/workflow/start',json=payload())); old=s["destination_plan"]["name"]; n=result(c.post('/api/workflow/decision',json={"state":s,"decision":"ALTERNATIVE","feedback":"another place"})); assert n["current_stage"]=="destination" and n["destination_plan"]["name"]!=old
def test_alternative_records_and_applies_feedback():
 s=result(c.post('/api/workflow/start',json=payload())); n=result(c.post('/api/workflow/decision',json={"state":s,"decision":"ALTERNATIVE","feedback":"choose a quieter cheaper place"}))
 assert n["destination_plan"]["feedback_applied"]=="choose a quieter cheaper place"
 assert any("Latest revision feedback" in x for x in n["destination_plan"]["preferences_considered"])
def test_explicit_destination_feedback_keeps_title_and_plan_consistent():
 s=result(c.post('/api/workflow/start',json=payload()))
 n=result(c.post('/api/workflow/decision',json={"state":s,"decision":"ALTERNATIVE","feedback":"I choose Goa"}))
 assert n["destination"]=="Goa" and n["destination_plan"]["name"]=="Goa"
 assert n["destination_plan"]["feedback_interpretation"]=="Explicit destination selected: Goa"
def test_explicit_travel_feedback_selects_requested_available_mode():
 p={**payload(),"destination_mode":"specific","destination":"Goa","transport_preference":"flight"}
 s=result(c.post('/api/workflow/start',json=p)); s=result(c.post('/api/workflow/decision',json={"state":s,"decision":"ACCEPT"}))
 n=result(c.post('/api/workflow/decision',json={"state":s,"decision":"ALTERNATIVE","feedback":"I choose train"}))
 assert "train" in n["travel_plan"]["mode"].lower()
def test_explicit_stay_feedback_selects_requested_available_type():
 p={**payload(),"destination_mode":"specific","destination":"Munnar","stay_preference":"hotel"}
 s=result(c.post('/api/workflow/start',json=p)); s=result(c.post('/api/workflow/decision',json={"state":s,"decision":"ACCEPT"})); s=result(c.post('/api/workflow/decision',json={"state":s,"decision":"ACCEPT"}))
 n=result(c.post('/api/workflow/decision',json={"state":s,"decision":"ALTERNATIVE","feedback":"I choose homestay"}))
 assert n["stay_plan"]["type"]=="Homestay"
def test_full_form_preferences_are_visible_in_recommendation():
 p={**payload(),"children":1,"trip_type":"family","pace":"relaxed","transport_preference":"train","stay_preference":"homestay","food_preference":"vegetarian","climate_preference":"cool","accessibility":"step-free access","additional_request":"avoid crowded places"}
 s=result(c.post('/api/workflow/start',json=p)); considered=" ".join(s["destination_plan"]["preferences_considered"])
 assert all(x in considered for x in ["family","relaxed","train","homestay","vegetarian","cool","step-free access","avoid crowded places"])
def test_knowledge():
 r=c.get('/api/knowledge').json()
 assert len(r["documents"])>=5 and r["catalogue"]=={"destinations":12,"travel_options":34,"stays":34,"attractions":72}
def test_evaluation():
 r=c.post('/api/evaluation').json(); assert r["overall_quality_score"]==100 and r["checks_passed"]==r["checks_total"]==16
 assert r["evaluation_id"].startswith("EVAL-") and len(r["check_results"])==16
 assert all(item["passed"] for item in r["check_results"])
def test_dashboard_document_count_matches_knowledge_base():
 assert c.get('/api/dashboard').json()["metrics"]["documents"]==len(c.get('/api/knowledge').json()["documents"])
def test_save_exit_creates_resumable_dashboard_trip():
 s=result(c.post('/api/workflow/start',json={**payload(),"trip_name":"Pause Resume Test"}))
 paused=result(c.post('/api/workflow/decision',json={"state":s,"decision":"SAVE_EXIT"}))
 assert paused["workflow_status"]=="SAVED" and not paused["awaiting_approval"]
 dashboard=c.get('/api/dashboard').json()
 draft=next(x for x in dashboard["drafts"] if x["entity_id"]==paused["run_id"])
 resumed=c.post('/api/workflow/resume',json={"state":draft["payload"]}).json()
 assert resumed["workflow_status"]=="PAUSED_FOR_APPROVAL" and resumed["awaiting_approval"]
 assert resumed["current_stage"]==paused["current_stage"]
def test_dashboard_trip_delete_removes_saved_and_draft_copies():
 store=MemoryStore(); entity="DELETE-TRIP-TEST"
 store.remember("draft_trip","Delete Test",entity,{"trip_name":"Delete Test"})
 store.remember("saved_trip","Delete Test",entity,{"trip_name":"Delete Test"})
 r=c.post('/api/trips/delete',json={"entity_id":entity})
 assert r.status_code==200 and r.json()["deleted"]==2
 dashboard=c.get('/api/dashboard').json()
 assert not any(x.get("entity_id")==entity for x in dashboard["trips"]+dashboard["drafts"])
def test_validation_is_final_and_cannot_request_another_option():
 from evaluation.quality import fixture_state
 s=fixture_state(); s.update({"current_stage":"validation","awaiting_approval":True})
 r=c.post('/api/workflow/decision',json={"state":s,"decision":"ALTERNATIVE","feedback":"another option"})
 assert r.status_code==400 and "final check" in r.json()["detail"]
def test_finalized_trip_pdf_download():
 from evaluation.quality import fixture_state
 s=fixture_state(); s.update({"workflow_status":"FINALIZED","trip_name":"PDF Test","start_date":"2026-09-10","end_date":"2026-09-13"})
 r=c.post('/api/trips/pdf',json={"state":s})
 assert r.status_code==200 and r.headers["content-type"]=="application/pdf" and r.content.startswith(b"%PDF")

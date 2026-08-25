from evaluation.quality import fixture_state
from tools.travel_tools import recommend_destination, trip_days

def test_trip_days_inclusive(): assert trip_days("2026-09-10","2026-09-13")==4
def test_nature_recommends_matching_destination(): assert "nature" in recommend_destination({"interests":["nature"],"start_date":"2026-09-10","end_date":"2026-09-13","adults":1})["tags"]
def test_destination_handoff():
 s=fixture_state(); assert s["travel_plan"]["destination"]==s["destination_plan"]["name"]
def test_stay_handoff():
 s=fixture_state(); assert s["stay_plan"]["destination"]==s["destination_plan"]["name"]
def test_itinerary_handoff():
 s=fixture_state(); assert s["itinerary_plan"]["destination"]==s["destination_plan"]["name"]
def test_budget_has_contingency(): assert fixture_state()["validation_plan"]["contingency"]>0
def test_validation_total():
 p=fixture_state()["validation_plan"]; assert p["total"]==sum(p["costs"].values())+p["contingency"]


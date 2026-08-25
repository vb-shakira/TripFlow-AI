import pytest
from guardrails import apply_stage_feedback, extract_context, route_question

@pytest.mark.parametrize("query,route",[
 ("suggest a nature destination","destination"),("where should I go for beaches","destination"),
 ("find a flight to Goa","travel"),("is train cheaper","travel"),("recommend a hotel","stay"),
 ("find a resort room","stay"),("make a three day itinerary","itinerary"),("activities to visit","itinerary"),
 ("check my trip budget","validation"),("what is the baggage policy","validation"),
 ("recommend an affordable hotel","stay"),("suggest an affordable nature destination","destination"),
 ("hello there","fallback")])
def test_route(query,route): assert route_question(query)==route

def test_extract_budget(): assert extract_context("budget INR 50,000")["budget"]==50000
def test_extract_destination(): assert extract_context("hotel in Goa")["destination"]=="Goa"
def test_extract_interests(): assert "nature" in extract_context("I love nature and waterfalls")["interests"]
def test_explicit_itinerary_beats_destination_preferences():
 assert route_question("Create a three-day itinerary for Munnar covering nature and waterfalls.")=="itinerary"
def test_complete_plan_budget_question_routes_to_validation():
 assert route_question("Check whether my complete trip plan is within the ₹50,000 budget and satisfies my preferences.")=="validation"
def test_extract_word_duration(): assert extract_context("Create a three-day itinerary")["requested_days"]==3
def test_extract_explicit_traveller_counts():
 assert extract_context("Find travel for two adults and one child")["adults"]==2
 assert extract_context("Find travel for two adults and one child")["children"]==1
 assert extract_context("Plan transport for 4 travellers")["adults"]==4
def test_extract_natural_stay_preferences():
 s=extract_context("Recommend a homestay in Munnar under INR 3,000 per night")
 assert s["stay_preference"]=="homestay" and s["nightly_budget"]==3000 and "budget" not in s
def test_explicit_feedback_becomes_structured_choice():
 assert apply_stage_feedback({},"destination","I choose Goa")["destination"]=="Goa"
 assert apply_stage_feedback({},"travel","I prefer train")["transport_preference"]=="train"
 assert apply_stage_feedback({},"stay","I want a hotel")["stay_preference"]=="hotel"

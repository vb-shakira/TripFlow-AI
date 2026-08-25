from __future__ import annotations
import json, os, shutil, tempfile, time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel, Field
ROOT = Path(__file__).resolve().parents[1]
if os.getenv("VERCEL"):
    runtime_documents = Path(tempfile.gettempdir()) / "tripflow_documents"
    runtime_documents.mkdir(parents=True, exist_ok=True)
    for source in (ROOT / "documents").glob("*"):
        if source.is_file() and not (runtime_documents / source.name).exists(): shutil.copy2(source, runtime_documents / source.name)
    os.environ.setdefault("TRIPFLOW_DOCUMENTS_DIR", str(runtime_documents))
    os.environ.setdefault("TRIPFLOW_VECTOR_DIR", str(Path(tempfile.gettempdir()) / "tripflow_vectors"))

from evaluation import run_evaluation
from guardrails import STAGES, apply_stage_feedback
from langgraph_workflow import AGENTS, PLAN_KEYS, prepare_ask_state, workflow_graph
from logger_config import log_event, read_recent_logs
from memory import MemoryStore
from observability import langsmith_status
from pdf_report import build_trip_pdf
from rag import KnowledgeBase

app = FastAPI(title="TripFlow AI", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class AskRequest(BaseModel):
    query: str = Field(min_length=2, max_length=2000)
    context: dict[str, Any] = {}


class WorkflowRequest(BaseModel):
    trip_name: str = "My Trip"
    origin: str
    destination_mode: str = "recommend"
    destination: str = ""
    start_date: str
    end_date: str
    adults: int = Field(default=1, ge=1, le=20)
    children: int = Field(default=0, ge=0, le=20)
    budget: float = Field(gt=0)
    currency: str = "INR"
    interests: list[str] = []
    trip_type: str = "leisure"
    pace: str = "balanced"
    transport_preference: str = "any"
    stay_preference: str = "hotel"
    food_preference: str = "any"
    climate_preference: str = "any"
    accessibility: str = ""
    additional_request: str = ""


class DecisionRequest(BaseModel):
    state: dict[str, Any]
    decision: str
    feedback: str = ""
    updates: dict[str, Any] = {}


class TripPdfRequest(BaseModel):
    state: dict[str, Any]


class DeleteTripRequest(BaseModel):
    entity_id: str = ""
    record_id: int | None = None


def _event(payload: dict) -> str: return json.dumps(payload, ensure_ascii=False) + "\n"


@app.get("/api/health")
def health(): return {"status":"ok","service":"TripFlow AI","orchestration":"LangGraph","agents":5,"llm":"OpenAI" if os.getenv("OPENAI_API_KEY") else "deterministic fallback","langsmith":langsmith_status()}


@app.get("/api/dashboard")
def dashboard(response: Response):
    store = MemoryStore()
    trips = store.recent("saved_trip", 50)
    finalized_ids = {trip.get("entity_id") for trip in trips if trip.get("entity_id")}
    drafts = []
    seen_draft_ids = set()
    for draft in store.recent("draft_trip", 50):
        entity_id = draft.get("entity_id")
        if entity_id in finalized_ids or entity_id in seen_draft_ids:
            continue
        if entity_id:
            seen_draft_ids.add(entity_id)
        if draft.get("outcome") == "SAVED":
            draft["outcome"] = draft.get("payload", {}).get("trip_name", "Paused Trip")
        drafts.append(draft)
    documents = KnowledgeBase().list_documents()
    response.headers["Cache-Control"] = "no-store, max-age=0"
    return {
        "metrics": {"saved_trips":len(trips),"paused_trips":len(drafts),"agents":5,
                    "documents":len(documents),"workflow_health":100,"langsmith":langsmith_status()},
        "trips":trips,"drafts":drafts,"activity":list(reversed(read_recent_logs(8))),
        "updated_at":datetime.now(timezone.utc).isoformat(),
    }


@app.post("/api/ask")
def ask(request: AskRequest):
    state = prepare_ask_state(request.query, request.context)
    route = state["route"]
    if state.get("final_response"): return state
    if route not in AGENTS:
        state["final_response"] = "Ask about destinations, travel, stays, itineraries, budgets, policies or trip risks."
        return state
    result = AGENTS[route](state)
    state[PLAN_KEYS[route]] = result["plan"]
    state["evidence"] = result["evidence"]
    state["final_response"] = result["plan"]["explanation"]
    return state


def _stream_graph(state: dict):
    stage = state.get("current_stage", "destination")
    yield _event({"type":"stage","stage":"supervisor","status":"active"})
    yield _event({"type":"stage","stage":"supervisor","status":"completed"})
    yield _event({"type":"stage","stage":stage,"status":"active"})
    result = workflow_graph.invoke(state)
    yield _event({"type":"stage","stage":stage,"status":"completed" if not result.get("errors") else "failed"})
    yield _event({"type":"result","state":result})


@app.post("/api/workflow/start")
def start_workflow(request: WorkflowRequest):
    state = request.model_dump()
    state.update({"query":"Create a complete dependent trip plan","current_stage":"destination","completed_stages":[],"revision_counts":{},"errors":[]})
    return StreamingResponse(_stream_graph(state), media_type="application/x-ndjson", headers={"Cache-Control":"no-store","X-Accel-Buffering":"no"})


@app.post("/api/workflow/decision")
def workflow_decision(request: DecisionRequest):
    state = {**request.state, **request.updates}
    stage = state["current_stage"]
    decision = request.decision.upper()
    if stage == "validation" and decision != "ACCEPT":
        raise HTTPException(400, "Validation is the final check. Finish and save the plan, or restart to change an earlier choice.")
    if decision == "SAVE_EXIT":
        state.update({"awaiting_approval":False,"workflow_status":"SAVED"})
        MemoryStore().remember("draft_trip", state.get("trip_name", "Paused Trip"), state.get("run_id"), state)
        log_event("workflow_paused", {"run_id":state.get("run_id"),"trip_name":state.get("trip_name"),
                                      "stage":stage,"success":True})
        return StreamingResponse(iter([_event({"type":"result","state":state})]), media_type="application/x-ndjson")
    if decision in {"ALTERNATIVE", "REVISE"}:
        key = PLAN_KEYS[stage]
        old = state.get(key, {})
        identity = old.get("name") or old.get("id")
        if identity: old["rejected"] = [*old.get("rejected", []), identity]
        state[key] = old
        state.setdefault("revision_counts", {})[stage] = state.get("revision_counts", {}).get(stage, 0) + 1
        state = apply_stage_feedback(state, stage, request.feedback or f"Recommend another {stage} option")
        state["query"] = state["feedback"]
    elif decision == "ACCEPT":
        state["feedback"] = ""
        if stage not in state.setdefault("completed_stages", []): state["completed_stages"].append(stage)
        if stage == "validation":
            state.update({"awaiting_approval":False,"workflow_status":"FINALIZED","final_response":state["validation_plan"]["explanation"]})
            MemoryStore().remember("saved_trip", state.get("trip_name","Saved Trip"), state.get("run_id"), state)
            return StreamingResponse(iter([_event({"type":"stage","stage":"validation","status":"completed"}),_event({"type":"result","state":state})]), media_type="application/x-ndjson")
        state["current_stage"] = STAGES[STAGES.index(stage)+1]
    else: raise HTTPException(400, "Decision must be ACCEPT, ALTERNATIVE, REVISE, or SAVE_EXIT")
    state["awaiting_approval"] = False
    return StreamingResponse(_stream_graph(state), media_type="application/x-ndjson", headers={"Cache-Control":"no-store","X-Accel-Buffering":"no"})


@app.post("/api/workflow/resume")
def resume_workflow(request: TripPdfRequest):
    state = dict(request.state)
    if state.get("workflow_status") != "SAVED":
        raise HTTPException(400, "Only a paused trip can be resumed.")
    state.update({"awaiting_approval":True,"workflow_status":"PAUSED_FOR_APPROVAL"})
    log_event("workflow_resumed", {"run_id":state.get("run_id"),"trip_name":state.get("trip_name"),
                                   "stage":state.get("current_stage"),"success":True})
    return state


@app.post("/api/trips/delete")
def delete_trip(request: DeleteTripRequest):
    if not request.entity_id and request.record_id is None:
        raise HTTPException(400, "A trip identifier is required.")
    try:
        deleted = MemoryStore().delete_trip(request.entity_id or None, request.record_id)
    except Exception as exc:
        raise HTTPException(502, f"Could not delete the trip: {exc}") from exc
    log_event("trip_deleted", {"entity_id": request.entity_id, "record_id": request.record_id,
                               "deleted_records": deleted, "success": True})
    return {"deleted": deleted}


@app.get("/api/knowledge")
def knowledge():
    kb = KnowledgeBase()
    catalogue = {}
    for name in ["destinations", "travel_options", "stays", "attractions"]:
        catalogue[name] = len(json.loads((ROOT / "data" / f"{name}.json").read_text(encoding="utf-8")))
    return {"documents":kb.list_documents(),"index":kb.index(),"catalogue":catalogue}


@app.post("/api/knowledge/upload")
async def upload(file: UploadFile=File(...)):
    if not file.filename or Path(file.filename).suffix.lower() not in {".pdf",".txt",".md"}: raise HTTPException(400,"Only PDF, TXT and Markdown are supported")
    content=await file.read()
    if len(content)>4_000_000: raise HTTPException(413,"Maximum file size is 4 MB")
    try:
        return KnowledgeBase().save_document(file.filename, content, file.content_type)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc


@app.delete("/api/knowledge/{filename}")
def delete(filename:str):
    try:return KnowledgeBase().delete_document(filename)
    except FileNotFoundError:raise HTTPException(404,"Document not found")
    except ValueError as exc:raise HTTPException(400,str(exc)) from exc
    except RuntimeError as exc:raise HTTPException(502,str(exc)) from exc


@app.post("/api/evaluation")
def evaluation():
    started = time.perf_counter()
    result = run_evaluation()
    result.update({"status":"COMPLETED","evaluation_id":f"EVAL-{time.time_ns()}",
                   "duration_ms":round((time.perf_counter()-started)*1000,2),
                   "evaluated_at":datetime.now(timezone.utc).isoformat()})
    log_event("evaluation_run", {"success":True,"score":result["overall_quality_score"],
                                  "checks_passed":result["checks_passed"],"checks_total":result["checks_total"],
                                  "evaluation_id":result["evaluation_id"],"duration_ms":result["duration_ms"]})
    return result

@app.get("/api/logs")
def logs(): return read_recent_logs(200)


@app.post("/api/trips/pdf")
def trip_pdf(request: TripPdfRequest):
    state = request.state
    if state.get("workflow_status") != "FINALIZED":
        raise HTTPException(400, "Finalize the trip before downloading its PDF plan.")
    content = build_trip_pdf(state)
    safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in state.get("trip_name", "TripFlow_Plan"))
    log_event("trip_pdf_download", {"run_id": state.get("run_id"), "trip_name": state.get("trip_name"), "success": True})
    return Response(content=content, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{safe_name}.pdf"'})

@app.get("/")
def root(): return FileResponse(ROOT/"index.html",headers={"Cache-Control":"no-store"})
@app.get("/styles.css")
def styles(): return FileResponse(ROOT/"styles.css",media_type="text/css",headers={"Cache-Control":"no-store"})
@app.get("/app.js")
def client(): return FileResponse(ROOT/"app.js",media_type="application/javascript",headers={"Cache-Control":"no-store"})

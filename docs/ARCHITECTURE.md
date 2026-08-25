# TripFlow AI Architecture

![TripFlow AI architecture](TripFlow_Architecture.svg)

## System overview

TripFlow AI is an interactive, dependent multi-agent trip-planning system. The browser calls a FastAPI service, which invokes a LangGraph supervisor and five specialist agents. Verified Python tools calculate and select operational facts; RAG retrieves policy evidence; OpenAI turns those verified inputs into readable explanations.

## Orchestration modes

### Ask TripFlow

The supervisor analyses the question and routes it to exactly one relevant specialist: Destination, Travel, Stay, Itinerary or Validation. The selected agent can use the current approved trip context, verified tools and RAG evidence. This route answers a question without advancing the full trip-planning workflow.

### Full dependent workflow

```text
START
  ↓
Supervisor → Destination Agent → approval checkpoint
                                      ↓ Accept
             Travel Agent      → approval checkpoint
                                      ↓ Accept
             Stay Agent        → approval checkpoint
                                      ↓ Accept
             Itinerary Agent   → approval checkpoint
                                      ↓ Accept
             Validation Agent  → Finish and save → END
```

Each accepted agent result is stored as structured `TripState`. Downstream agents require this state:

- Travel uses the approved destination and traveller origin.
- Stay uses the approved destination, dates, party size and accommodation preferences.
- Itinerary uses the approved destination, travel and stay context.
- Validation uses every approved plan and calculates the complete budget decision.

“Request an Alternative” updates the feedback and revision history, then executes the same specialist again. “Save & Exit” stores the current state so the Dashboard can resume at the same approval checkpoint.

## Human-in-the-loop implementation

Human approval is enforced by the FastAPI workflow endpoints around short LangGraph executions. A graph invocation runs the supervisor, the current specialist and the checkpoint node, then returns control to the UI. The next graph invocation is allowed only after the traveller accepts or revises the result. This is a persisted approval-checkpoint design; it does not claim to use LangGraph's native `interrupt()` primitive.

## Grounding and AI boundary

- **Verified Python tools:** destination ranking, transport selection, stay selection, itinerary construction and cost validation.
- **RAG:** policy and travel-document retrieval with document/page evidence. In cloud mode, original files live in private Supabase Storage, lifecycle metadata/tombstones live in `knowledge_documents`, and embeddings live in `knowledge_chunks`.
- **OpenAI:** human-friendly reasoning based on verified facts. Deterministic guardrails handle routing, and the LLM is not the source of numeric prices or totals.
- **Memory:** SQLite locally; optional Supabase persistence for deployed environments.
- **Observability:** structured audit logs plus LangSmith traces for graph, agent, LLM and evaluation runs.
- **Quality:** 63 automated tests and a visible 16-check evaluation.

## Deployment topology

```text
Browser
   ↓
Vercel static UI + FastAPI serverless function
   ├── OpenAI API
   ├── LangSmith tracing
   └── Supabase PostgreSQL / pgvector
```

Azure App Service is the supported fallback. Supabase credentials and `supabase/schema.sql` must be configured before relying on durable cloud memory or uploaded-document persistence. Upload writes the original file and its chunks; delete removes both and keeps a metadata tombstone so bundled documents do not return after a serverless cold start.

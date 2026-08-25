# TripFlow AI

TripFlow AI is a professional, dependent multi-agent travel-planning platform. Five specialist agents collaborate through structured LangGraph state: Destination, Travel, Stay, Itinerary and Validation. Every recommendation pauses for explicit traveller approval before the next agent can run.

## Problem

Trip planning requires disconnected searches across destinations, transport, stays, attractions, budgets and policies. Generic chatbots may generate attractive text without preserving approvals, verifying operational values or proving why a recommendation was made. TripFlow produces a traceable plan from verified demonstration tools, RAG evidence and human decisions.

## Core workflow

`Destination → approval → Travel → approval → Stay → approval → Itinerary → approval → Validation → final approval`

The approved destination is required by Travel and Stay. The approved transport schedule and stay are used by Itinerary. Validation consumes every approved upstream plan and recomputes the complete budget.

## Features

- Professional dark-blue top-navigation UI
- Dashboard with named saved trip plans that reopen as complete, readable plans
- Live Dashboard metrics, resumable paused trips and automatically refreshed agent activity
- Ask TripFlow supervisor routing to one of five agents
- Specific-intent routing (for example, an itinerary request outranks broad words such as nature)
- Preference-aware ranking and feedback-driven alternatives with structured AI explanations
- Expanded demonstration data: 12 destinations, 34 travel options, 34 stays and 72 attractions
- Full dependent LangGraph workflow with live node visualization
- Accept, Recommend Another and Save & Exit for Destination, Travel, Stay and Itinerary
- Final Validation is read-only: Finish and save ends the workflow without another recommendation loop
- Day-by-day itinerary cards and downloadable finalized PDF trip plans
- “Why this?” explanations and evidence cards
- RAG upload/delete for PDF, TXT and Markdown sources, with cited evidence
- SQLite local fallback plus permanent Supabase Storage, document metadata and pgvector chunks
- Active audit logs and a visibly running 16-check evaluation with individual pass/fail evidence
- Optional LangSmith tracing for LangGraph, all five specialist agents and quality evaluation
- Human-controlled finalization; no automatic booking or payment
- Vercel-ready FastAPI adapter and Azure App Service instructions

## Run locally

```cmd
cd /d "C:\path\to\TripFlow_AI"
python -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install -r requirements.txt
python -m uvicorn api.index:app --host 127.0.0.1 --port 8040
```

Open `http://127.0.0.1:8040`.

To enable LangSmith, add `LANGSMITH_API_KEY` to `.env`, set `LANGSMITH_TRACING=true`, and keep `LANGSMITH_PROJECT=TripFlow-AI`. Never commit the populated `.env` file.

## Verification

```cmd
python -m pytest -q
python run_evaluation.py
```

## Deployment

See `docs/DEPLOYMENT.md`. Production travel availability requires approved live provider APIs. The included catalogue is explicitly demonstration data.

## Project documentation

- [Architecture and workflow](docs/ARCHITECTURE.md)
- [Architecture diagram](docs/TripFlow_Architecture.svg)
- [Requirements matrix](docs/REQUIREMENTS_MATRIX.md)
- [Verification report](docs/TEST_REPORT.md)
- [Vercel and Azure deployment](docs/DEPLOYMENT.md)

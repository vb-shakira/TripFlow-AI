# Deployment

## Vercel

1. Push `TripFlow_AI` to a GitHub repository.
2. Import the repository in Vercel.
3. Run `supabase/schema.sql` in the target Supabase project. It creates the private `tripflow-knowledge` Storage bucket, `knowledge_documents`, `knowledge_chunks`, the vector search function and service-role permissions.
4. Configure `OPENAI_API_KEY`, `OPENAI_MODEL`, `LANGSMITH_TRACING=true`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT=TripFlow-AI`, `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` in Vercel. Never commit these values.
5. Confirm that `vercel.json` and `requirements.txt` are present at the imported project root.
6. Deploy and verify `/api/health`, LangSmith traces, Ask TripFlow, all five approvals, Save and Exit, resume, Knowledge Base upload/delete, PDF download, Audit Logs and Evaluation.

Vercel functions have ephemeral local storage. Configure Supabase for durable saved trips, permanent source documents and pgvector RAG. Prefer `SUPABASE_SECRET_KEY`; the legacy `SUPABASE_SERVICE_ROLE_KEY` is also supported. Either key must remain a server-side environment variable and must never be exposed in browser code.

## Azure App Service fallback

Create a Python 3.12 Linux Web App, configure the same environment variables, set `WEBSITES_PORT=8000` and use this startup command:

`python -m uvicorn api.index:app --host 0.0.0.0 --port 8000`

Deploy the repository using GitHub Actions, Azure CLI or Deployment Center. Standard OpenAI API is supported; Azure OpenAI is not required.

## Production boundary

The included destination, transport, stay and attraction records are realistic demonstration data. Replace them with approved live APIs before representing price or availability as current. Booking and payment remain outside automatic agent authority.

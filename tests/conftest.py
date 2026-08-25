import os
import tempfile
# Automated tests must never consume a developer's real API key from .env.
os.environ["OPENAI_API_KEY"] = ""
# Tests also stay local and must not create LangSmith traces or consume trace quota.
os.environ["LANGSMITH_TRACING"] = "false"
# Test workflow saves use an isolated database instead of polluting the user's Dashboard.
os.environ["TRIPFLOW_MEMORY_DB"] = os.path.join(tempfile.gettempdir(), f"tripflow_test_{os.getpid()}.sqlite")
os.environ["TRIPFLOW_LOG_DIR"] = os.path.join(tempfile.gettempdir(), f"tripflow_test_logs_{os.getpid()}")

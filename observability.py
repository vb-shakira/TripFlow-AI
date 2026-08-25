"""Optional LangSmith observability helpers for TripFlow AI."""
from __future__ import annotations

import os
from typing import Callable

from langsmith import traceable


def langsmith_status() -> dict[str, str | bool]:
    enabled_value = os.getenv("LANGSMITH_TRACING", "false").strip().lower()
    enabled = enabled_value in {"1", "true", "yes", "on"}
    configured = bool(os.getenv("LANGSMITH_API_KEY"))
    return {
        "configured": configured,
        "enabled": enabled and configured,
        "project": os.getenv("LANGSMITH_PROJECT", "TripFlow-AI"),
        "status": "Connected" if enabled and configured else "Not Configured",
    }


def traced(name: str, run_type: str = "chain") -> Callable:
    """Decorate a function for LangSmith while remaining a no-op when tracing is disabled."""
    return traceable(name=name, run_type=run_type, metadata={"application": "TripFlow AI"})
